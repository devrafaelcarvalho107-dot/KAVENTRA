// KAVENTRA · static/js/api.js — pedidos à API, cache de frescura, fila offline (IndexedDB) e sincronização.
// Carregado depois de /app.js (as constantes globais já existem); os métodos juntam-se ao componente
// Alpine `kaventra` através de window.KAVENTRA_MODULOS.
"use strict";

class ErroRede extends Error {}

// Perfis agrupados no ecrã de login: PIN (motorista) ou password (administração)
const GRUPO_PERFIL = { motorista: "motorista", admin: "gestao", contabilidade: "gestao" };

async function api(url, opcoes = {}) {
  let r;
  try {
    r = await fetch(url, { credentials: "same-origin", ...opcoes });
  } catch (_) {
    throw new ErroRede("Sem ligação ao PC servidor");
  }
  if (!r.ok) {
    let msg = `Erro ${r.status}`;
    let corpo = null;
    try { corpo = await r.json(); msg = typeof corpo.detail === "string" ? corpo.detail : JSON.stringify(corpo.detail); } catch (_) { /* */ }
    if (r.status === 401 && !url.startsWith("/api/login")) window.dispatchEvent(new CustomEvent("kaventra-401"));
    if (r.status >= 502 && r.status <= 504) throw new ErroRede(msg); // túnel ativo mas PC desligado
    const e = new Error(msg);
    e.status = r.status;
    e.corpo = corpo;
    throw e;
  }
  if ((opcoes.method || "GET").toUpperCase() !== "GET") versaoDados++; // uma gravação torna os dados em memória antigos
  const tipo = r.headers.get("content-type") || "";
  return tipo.includes("json") ? r.json() : r.text();
}

// Dados já lidos não se pedem de novo ao trocar de separador se têm menos de FRESCO_MS e nenhuma gravação
// (POST/PUT/PATCH/DELETE bem-sucedido) aconteceu entretanto. recarregarTudo, o período e o logout limpam tudo.
const FRESCO_MS = 30000;
let versaoDados = 0;
let lidoEm = {};
async function seDesatualizado(chave, carregar) {
  const c = lidoEm[chave];
  if (c && c.versao === versaoDados && Date.now() - c.t < FRESCO_MS) return;
  const versao = versaoDados;
  await carregar();
  lidoEm[chave] = { t: Date.now(), versao };
}
function invalidarDados() { lidoEm = {}; }

const json = (metodo, dados) => ({ method: metodo, headers: { "Content-Type": "application/json" }, body: JSON.stringify(dados) });

// ---------------------------------------------------------------- utilitários offline
function novoUUID() {
  if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
  // crypto.randomUUID só existe em HTTPS; em http://192.168.x.x usamos getRandomValues
  const b = crypto.getRandomValues(new Uint8Array(16));
  b[6] = (b[6] & 0x0f) | 0x40; b[8] = (b[8] & 0x3f) | 0x80;
  const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

const IMG_LADO_MAX = 1600;
const IMG_QUALIDADE = 0.78;

/** Reduz fotografias para no máximo 1600 px no lado maior, em JPEG 0,78 (rápido em 4G).
 *  PDFs e outros ficheiros que não sejam imagem seguem sem alteração. */
async function comprimirImagem(ficheiro, ladoMax = IMG_LADO_MAX, qualidade = IMG_QUALIDADE) {
  if (!ficheiro || !ficheiro.type.startsWith("image/") || ficheiro.type === "image/gif") return ficheiro;
  try {
    let fonte;
    if (window.createImageBitmap) {
      fonte = await createImageBitmap(ficheiro, { imageOrientation: "from-image" });
    } else {
      fonte = await new Promise((ok, falha) => {
        const img = new Image();
        img.onload = () => ok(img); img.onerror = falha;
        img.src = URL.createObjectURL(ficheiro);
      });
    }
    const escala = Math.min(1, ladoMax / Math.max(fonte.width, fonte.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(fonte.width * escala);
    canvas.height = Math.round(fonte.height * escala);
    canvas.getContext("2d").drawImage(fonte, 0, 0, canvas.width, canvas.height);
    if (fonte.close) fonte.close();
    const blob = await new Promise((ok) => canvas.toBlob(ok, "image/jpeg", qualidade));
    if (!blob || (blob.size >= ficheiro.size && escala === 1)) return ficheiro;
    const nome = (ficheiro.name || "comprovativo").replace(/\.[^.]+$/, "") + ".jpg";
    return new File([blob], nome, { type: "image/jpeg" });
  } catch (_) {
    return ficheiro; // formato que o browser não descodifica (ex.: HEIC): envia o original
  }
}

function tamanhoKB(bytes) {
  return bytes >= 1048576 ? (bytes / 1048576).toFixed(1).replace(".", ",") + " MB" : Math.max(1, Math.round(bytes / 1024)) + " KB";
}

/** Fila de envios guardada no telemóvel (IndexedDB) para quando não há rede. */
const fila = {
  _db: null,
  abrir() {
    if (this._db) return this._db;
    this._db = new Promise((ok, falha) => {
      const pedido = indexedDB.open("kaventra", 1);
      pedido.onupgradeneeded = () => pedido.result.createObjectStore("fila", { keyPath: "client_uuid" });
      pedido.onsuccess = () => ok(pedido.result);
      pedido.onerror = () => falha(pedido.error);
    });
    return this._db;
  },
  async _op(modo, fn) {
    const db = await this.abrir();
    return new Promise((ok, falha) => {
      const tx = db.transaction("fila", modo);
      const r = fn(tx.objectStore("fila"));
      tx.oncomplete = () => ok(r && r.result);
      tx.onerror = () => falha(tx.error);
    });
  },
  guardar(item) {
    // Os itens vindos do Alpine são Proxies (não clonáveis pelo IndexedDB): grava uma cópia simples.
    const limpo = { ...item, dados: JSON.parse(JSON.stringify(item.dados)) };
    return this._op("readwrite", (st) => st.put(limpo));
  },
  apagar(uid) { return this._op("readwrite", (st) => st.delete(uid)); },
  todos() { return this._op("readonly", (st) => st.getAll()); },
};

function lerLocal(chave, padrao) {
  try { const v = localStorage.getItem(chave); return v ? JSON.parse(v) : padrao; } catch (_) { return padrao; }
}
function gravarLocal(chave, valor) {
  try { localStorage.setItem(chave, JSON.stringify(valor)); } catch (_) { /* */ }
}


(window.KAVENTRA_MODULOS = window.KAVENTRA_MODULOS || []).push(() => ({
    // ------------------------------------------------ sincronização offline
    async atualizarFila() {
      try {
        this.filaItens = (await fila.todos()).sort((a, b) => a.criado.localeCompare(b.criado));
      } catch (_) { this.filaItens = []; }
    },

    async sincronizar() {
      const res = { enviados: 0, erro: null, criados: [] };
      if (this.aSincronizar || !this.sessao.perfil) return res;
      await this.atualizarFila();
      if (!this.filaItens.length) return res;
      this.aSincronizar = true;
      try {
        await api("/api/health");
        this.online = true;
        for (const item of [...this.filaItens]) {
          try {
            if (!item.registoId) {
              const reg = await api(`/api/registos/${item.tabela}`, json("POST", item.dados));
              item.registoId = reg.id;
              await fila.guardar(item);
            }
            if (item.ficheiro) {
              await this.enviarFicheiro(item.tabela, item.registoId, item.ficheiro, item.nomeFicheiro);
            }
            await fila.apagar(item.client_uuid);
            res.enviados += 1;
            res.criados.push({ tabela: item.tabela, id: item.registoId });
          } catch (e) {
            if (e instanceof ErroRede || e.status === 401) throw e;
            // 403 pode ser sessão revogada/expirada (o registo NUNCA se descarta) ou recusa real dos dados
            if (e.status === 403 && !(await this.sessaoValida())) throw Object.assign(new Error("Sessão terminada"), { status: 401 });
            // Dados recusados pelo servidor (ex.: valor inválido): fica na fila com o motivo
            item.erro = e.message;
            res.erro = e.message;
            await fila.guardar(item);
          }
        }
      } catch (e) {
        if (e instanceof ErroRede) this.online = false;
        else if (e.status === 401 || e.status === 403) this.sessaoTerminou(); // registos ficam na fila, à espera de novo login
      } finally {
        this.aSincronizar = false;
        await this.atualizarFila();
      }
      if (res.enviados) {
        if (!this.form.aberto) await this.recarregarTudo().catch(() => {});
        else { invalidarDados(); await this.carregarViaturas().catch(() => {}); } // km atual da Frota já sincronizado
        if (res.enviados > 1) this.avisar(`${res.enviados} registos sincronizados com o PC`);
      }
      return res;
    },

    // A sessão continua válida no servidor? (distingue 403 de sessão expirada de 403 de permissão)
    async sessaoValida() {
      try { const s = await api("/api/sessao"); return !!s.perfil; } catch (e) { return !(e.status === 401); }
    },

    // Sessão expirou/foi revogada: volta ao login sem perder a fila (o aviso do topo mostra quantos registos esperam)
    sessaoTerminou() {
      if (!this.sessao.auth_ativa || !this.sessao.perfil) return;
      this.limparEstado();
      this.sessao.perfil = null;
      this.aguardaLogin = true;
      gravarLocal("kaventra.perfil", null);
      this.carregarPerfis();
    },

    /** v6.16: texto da faixa âmbar persistente da fila offline. */
    textoFilaOffline() {
      return `Tem ${this.filaItens.length} registo(s) guardados no telemóvel à espera de ligação — não limpe os dados do navegador até sincronizar.`;
    },

    // Registos guardados no telemóvel que só seguem depois de um novo início de sessão
    registosEmEspera() {
      return this.filaItens.length && (!this.sessao.perfil || this.aguardaLogin) ? this.filaItens.length : 0;
    },

    async descartarPendente(item) {
      if (!confirm("Apagar este registo que ainda não foi enviado para o PC?")) return;
      await fila.apagar(item.client_uuid);
      await this.atualizarFila();
    },
}));
