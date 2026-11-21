/* KAVENTRA — lógica do frontend (Alpine.js) */
"use strict";

const MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto",
  "Setembro", "Outubro", "Novembro", "Dezembro"];

const TABELAS = {
  gasoleo: {
    nome: "Gasóleo / AdBlue", curto: "Gasóleo", comprovativo: true,
    campos: [
      { campo: "produto", titulo: "Produto", opcoes: "produtos" },
      { campo: "km", titulo: "Km (conta-quilómetros)", tipo: "int" },
      { campo: "quantidade", titulo: "Quantidade (L)", tipo: "num" },
      { campo: "preco_base", titulo: "Preço base (€/L)", tipo: "num4" },
      { campo: "preco_acordado", titulo: "Preço acordado (€/L)", tipo: "num4" },
    ],
    colunas: [
      { campo: "data", titulo: "Data", tipo: "data" }, { campo: "matricula", titulo: "Matrícula" },
      { campo: "produto", titulo: "Produto" }, { campo: "km", titulo: "Km", tipo: "int" },
      { campo: "quantidade", titulo: "Litros", tipo: "num" }, { campo: "valor_sem_iva", titulo: "S/IVA", tipo: "eur" },
      { campo: "taxa_iva", titulo: "IVA %", tipo: "taxa" }, { campo: "valor_final", titulo: "Final", tipo: "eur" },
    ],
  },
  oficina: {
    nome: "Oficina", curto: "Oficina", comprovativo: true, estados: "estados_oficina",
    campos: [
      { campo: "fornecedor", titulo: "Fornecedor" },
      { campo: "descricao", titulo: "Descrição" },
      { campo: "estado_efatura", titulo: "Estado e-Fatura", opcoes: "estados_oficina" },
    ],
    colunas: [
      { campo: "data", titulo: "Data", tipo: "data" }, { campo: "matricula", titulo: "Matrícula" },
      { campo: "fornecedor", titulo: "Fornecedor" }, { campo: "descricao", titulo: "Descrição" },
      { campo: "valor_sem_iva", titulo: "S/IVA", tipo: "eur" }, { campo: "valor_final", titulo: "Final", tipo: "eur" },
      { campo: "estado_efatura", titulo: "e-Fatura" },
    ],
  },
  faturacao: {
    nome: "Faturação", curto: "Faturação", comprovativo: false,
    campos: [
      { campo: "cliente", titulo: "Cliente" },
      { campo: "descricao", titulo: "Descrição" },
      { campo: "num_fatura", titulo: "Nº Fatura" },
    ],
    colunas: [
      { campo: "data", titulo: "Data", tipo: "data" }, { campo: "matricula", titulo: "Matrícula" },
      { campo: "cliente", titulo: "Cliente" }, { campo: "num_fatura", titulo: "Nº Fatura" },
      { campo: "descricao", titulo: "Descrição" }, { campo: "valor_sem_iva", titulo: "S/IVA", tipo: "eur" },
      { campo: "valor_final", titulo: "Final", tipo: "eur" },
    ],
  },
  outros_gastos: {
    nome: "Outros Gastos", curto: "Outros", comprovativo: true, estados: "estados_outros",
    campos: [
      { campo: "categoria", titulo: "Categoria", opcoes: "categorias_outros" },
      { campo: "descricao", titulo: "Descrição" },
      { campo: "estado_efatura", titulo: "Estado e-Fatura", opcoes: "estados_outros" },
    ],
    colunas: [
      { campo: "data", titulo: "Data", tipo: "data" }, { campo: "matricula", titulo: "Matrícula" },
      { campo: "categoria", titulo: "Categoria" }, { campo: "descricao", titulo: "Descrição" },
      { campo: "valor_sem_iva", titulo: "S/IVA", tipo: "eur" }, { campo: "valor_final", titulo: "Final", tipo: "eur" },
      { campo: "estado_efatura", titulo: "e-Fatura" },
    ],
  },
};

const TIPOS_MOTORISTA = ["gasoleo", "oficina", "outros_gastos"];
const TABS_MOTORISTA = [{ id: "meus", nome: "Os meus registos" }];
const TABS = [
  { id: "dashboard", nome: "Painel" },
  { id: "gasoleo", nome: "Gasóleo" },
  { id: "oficina", nome: "Oficina" },
  { id: "faturacao", nome: "Faturação" },
  { id: "outros_gastos", nome: "Outros Gastos" },
  { id: "efatura", nome: "Faturas em Falta" },
  { id: "iuc", nome: "IUC" },
  { id: "impostos", nome: "Impostos" },
  { id: "definicoes", nome: "Definições" },
];

const fmtEur = new Intl.NumberFormat("pt-PT", { style: "currency", currency: "EUR" });
const fmtNum = new Intl.NumberFormat("pt-PT", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const fmtInt = new Intl.NumberFormat("pt-PT", { maximumFractionDigits: 0 });
const fmt4 = new Intl.NumberFormat("pt-PT", { minimumFractionDigits: 3, maximumFractionDigits: 4 });

let grafico = null; // fora do Alpine para não ser envolvido em Proxy

function hojeISO() {
  const d = new Date();
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

function lerNumero(v) {
  if (v === null || v === undefined) return null;
  if (typeof v === "number") return v;
  let s = String(v).replace(/[€%\s ]/g, "");
  if (!s) return null;
  if (s.includes(",")) s = s.replace(/\./g, "").replace(",", ".");
  const n = Number(s);
  return Number.isFinite(n) ? n : NaN;
}

function arred(v, casas = 2) {
  const f = 10 ** casas;
  return Math.round((v + (v >= 0 ? 1e-9 : -1e-9)) * f) / f;
}

class ErroRede extends Error {}

async function api(url, opcoes = {}) {
  let r;
  try {
    r = await fetch(url, { credentials: "same-origin", ...opcoes });
  } catch (_) {
    throw new ErroRede("Sem ligação ao PC servidor");
  }
  if (!r.ok) {
    let msg = `Erro ${r.status}`;
    try { const j = await r.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch (_) { /* */ }
    if (r.status === 401 && !url.startsWith("/api/login")) window.dispatchEvent(new CustomEvent("kaventra-401"));
    if (r.status >= 502 && r.status <= 504) throw new ErroRede(msg); // túnel ativo mas PC desligado
    const e = new Error(msg);
    e.status = r.status;
    throw e;
  }
  const tipo = r.headers.get("content-type") || "";
  return tipo.includes("json") ? r.json() : r.text();
}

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

/** Reduz fotografias para no máximo 1600 px de largura em JPEG 0,75 (rápido em 4G). */
async function comprimirImagem(ficheiro, larguraMax = 1600, qualidade = 0.75) {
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
    const escala = Math.min(1, larguraMax / fonte.width);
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

function formVazio(tabela = "gasoleo") {
  return {
    aberto: false, tabela, id: null, f: {}, modo: "sem_iva", valor: "", taxaModo: "23", taxaManual: "",
    ficheiro: null, preview: null, comprovativoAtual: null, aGuardar: false,
  };
}

window.kaventra = function () {
  const hoje = new Date();
  return {
    MESES, TABELAS,
    tab: "dashboard",
    sessao: { verificada: false, auth_ativa: false, perfil: null },
    login: { password: "", erro: "", aEntrar: false },
    online: navigator.onLine,
    filaItens: [],
    aSincronizar: false,
    meus: [],
    acesso: null,
    viaturaForm: null,
    ano: hoje.getFullYear(),
    mes: String(hoje.getMonth() + 1),
    anos: [hoje.getFullYear()],
    config: {},
    viaturas: [],
    dash: { kpis: {}, linhas: [], alertas: [] },
    lista: { itens: [], total: 0, soma_sem_iva: 0, soma_final: 0 },
    filtros: { matricula: "", q: "", estado: "" },
    pendentes: { itens: [], total: 0, valor_sem_iva: 0 },
    demo: { carregado: false, registos: 0 },
    importacao: null,
    novaViatura: { matricula: "", descricao: "" },
    form: formVazio(),
    viewer: null,
    iucAno: hoje.getFullYear(),
    iuc: { itens: [], resumo: {} },
    iucForm: null,
    impostos: { modo: "trimestral", periodo: String(Math.floor(hoje.getMonth() / 3) + 1), iva: null, irc: null, cfg: null },
    aviso: { texto: "", erro: false },
    _avisoTimer: null,

    async iniciar() {
      if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
      window.addEventListener("kaventra-401", () => {
        if (this.sessao.auth_ativa) this.sessao.perfil = null;
      });
      window.addEventListener("online", () => { this.online = true; this.sincronizar(); });
      window.addEventListener("offline", () => { this.online = false; });
      setInterval(() => this.sincronizar(), 30000);
      await this.atualizarFila();
      try {
        const s = await api("/api/sessao");
        this.sessao = { verificada: true, ...s };
        gravarLocal("kaventra.perfil", s.perfil);
      } catch (e) {
        // Sem rede: continua com o último perfil conhecido para poder lançar despesas offline
        this.online = false;
        this.sessao = { verificada: true, auth_ativa: true, perfil: lerLocal("kaventra.perfil", null) };
        this.config = lerLocal("kaventra.config", {});
        this.viaturas = lerLocal("kaventra.viaturas", []);
        this.tab = this.ehAdmin() ? "dashboard" : "meus";
        if (this.sessao.perfil) this.avisar("Sem ligação ao PC. Os registos ficam guardados no telemóvel.", true);
        return;
      }
      if (this.sessao.perfil) await this.entrarNaApp();
    },

    ehAdmin() { return this.sessao.perfil === "admin"; },
    abas() { return this.ehAdmin() ? TABS : TABS_MOTORISTA; },
    tiposPermitidos() {
      return Object.keys(TABELAS).filter((t) => this.ehAdmin() || TIPOS_MOTORISTA.includes(t));
    },

    async entrarNaApp() {
      try { this.tab = localStorage.getItem("kaventra.tab") || "dashboard"; } catch (_) { /* */ }
      if (!this.abas().some((t) => t.id === this.tab)) this.tab = this.abas()[0].id;
      try {
        this.config = await api("/api/config");
        gravarLocal("kaventra.config", this.config);
        await this.carregarViaturas();
        if (this.ehAdmin()) {
          this.anos = await api("/api/anos");
          await Promise.all([this.carregarDemoEstado(), this.carregarPendentes()]);
        }
        await this.abrirTab(this.tab);
      } catch (e) { this.erro(e); }
      this.sincronizar();
    },

    async entrar() {
      this.login.erro = "";
      this.login.aEntrar = true;
      try {
        const r = await api("/api/login", json("POST", { password: this.login.password }));
        this.login.password = "";
        this.sessao = { verificada: true, auth_ativa: r.auth_ativa, perfil: r.perfil };
        gravarLocal("kaventra.perfil", r.perfil);
        await this.entrarNaApp();
      } catch (e) {
        this.login.erro = e.message;
      } finally {
        this.login.aEntrar = false;
      }
    },

    async sair() {
      if (this.filaItens.length && !confirm("Há registos por sincronizar neste telemóvel. Sair mesmo assim? (Os registos não se perdem.)")) return;
      try { await api("/api/logout", { method: "POST" }); } catch (_) { /* */ }
      gravarLocal("kaventra.perfil", null);
      this.sessao.perfil = null;
      this.dash = { kpis: {}, linhas: [], alertas: [] };
      this.lista = { itens: [], total: 0, soma_sem_iva: 0, soma_final: 0 };
    },

    // ------------------------------------------------ utilitários de apresentação
    eur(v) { return v === null || v === undefined || v === "" ? "—" : fmtEur.format(v); },
    num(v) { return v === null || v === undefined ? "—" : fmtNum.format(v); },
    pct(v) { return v === null || v === undefined ? "—" : fmtNum.format(v) + " %"; },
    cor(v) { return v === null || v === undefined ? "" : v < 0 ? "text-red-700" : "text-green-700"; },
    fundo(v) { return v === null || v === undefined ? "" : v < 0 ? "bg-red-100 text-red-700" : "bg-green-100 text-green-700"; },
    dataPT(iso) { return iso ? iso.split("-").reverse().join("/") : ""; },
    formatar(v, tipo) {
      if (v === null || v === undefined || v === "") return "—";
      switch (tipo) {
        case "eur": return fmtEur.format(v);
        case "num": return fmtNum.format(v);
        case "int": return fmtInt.format(v);
        case "num4": return fmt4.format(v);
        case "taxa": return fmtInt.format(v) + "%";
        case "data": return this.dataPT(v);
        default: return v;
      }
    },
    classeEstado(campo, v) {
      if (campo !== "estado_efatura") return "";
      if (v === "Sem Fatura") return "text-red-700 font-semibold";
      if (v === "Pedir 2ª Via") return "text-amber-700 font-semibold";
      return "text-slate-500";
    },
    periodoTexto() { return this.mes ? `${MESES[Number(this.mes) - 1]} ${this.ano}` : `Ano Completo ${this.ano}`; },
    urlExcel() { return `/api/exportar/excel?ano=${this.ano}` + (this.mes ? `&mes=${this.mes}` : ""); },
    paramsPeriodo() { const p = new URLSearchParams({ ano: this.ano }); if (this.mes) p.set("mes", this.mes); return p; },
    avisar(texto, erro = false) {
      this.aviso = { texto, erro };
      clearTimeout(this._avisoTimer);
      this._avisoTimer = setTimeout(() => (this.aviso.texto = ""), erro ? 6000 : 3000);
    },
    erro(e) { this.avisar(e.message || String(e), true); },

    viaturasPara(tabela, incluirInativas = false) {
      return this.viaturas.filter((v) =>
        (incluirInativas || v.ativa) && (!v.geral || tabela === "outros_gastos" || tabela === undefined));
    },

    // ------------------------------------------------ navegação e carregamentos
    async abrirTab(id) {
      if (!this.abas().some((t) => t.id === id)) id = this.abas()[0].id;
      if (id !== this.tab) this.filtros = { matricula: "", q: "", estado: "" };
      this.tab = id;
      try { localStorage.setItem("kaventra.tab", id); } catch (_) { /* */ }
      try {
        if (id === "dashboard") await this.carregarDashboard();
        else if (TABELAS[id]) await this.carregarLista();
        else if (id === "efatura") await this.carregarPendentes();
        else if (id === "definicoes") await Promise.all([this.carregarViaturas(), this.carregarDemoEstado()]);
        else if (id === "meus") await this.carregarMeus();
        else if (id === "iuc") await this.carregarIuc();
        else if (id === "impostos") await this.carregarImpostos();
      } catch (e) { this.erro(e); }
    },

    async periodoMudou() { await this.abrirTab(this.tab); },

    async recarregarTudo() {
      if (!this.ehAdmin()) {
        await Promise.all([this.carregarViaturas(), this.carregarMeus()]);
        return;
      }
      await Promise.all([this.carregarViaturas(), this.carregarPendentes(), this.carregarDemoEstado(),
        api("/api/anos").then((a) => (this.anos = a))]);
      await this.abrirTab(this.tab);
    },

    async carregarViaturas() {
      this.viaturas = await api("/api/viaturas");
      gravarLocal("kaventra.viaturas", this.viaturas.map(({ matricula, descricao, ativa, geral }) => ({ matricula, descricao, ativa, geral })));
    },
    async carregarMeus() { this.meus = await api("/api/meus-registos?limite=40"); },
    async carregarDemoEstado() { this.demo = await api("/api/demo"); },

    async carregarDashboard() {
      this.dash = await api("/api/dashboard?" + this.paramsPeriodo());
      this.$nextTick(() => this.desenharGrafico());
    },

    desenharGrafico() {
      const canvas = document.getElementById("grafico");
      if (!canvas || typeof Chart === "undefined") return;
      const linhas = this.dash.linhas;
      const dados = {
        labels: linhas.map((l) => l.matricula),
        datasets: [
          { label: "Faturação", data: linhas.map((l) => l.faturacao), backgroundColor: "#2563eb" },
          { label: "Total Gastos", data: linhas.map((l) => l.total_gastos), backgroundColor: "#f97316" },
          {
            label: "Resultado", data: linhas.map((l) => l.resultado),
            backgroundColor: linhas.map((l) => (l.resultado < 0 ? "#dc2626" : "#16a34a")),
          },
        ],
      };
      if (grafico) { grafico.data = dados; grafico.update(); return; }
      grafico = new Chart(canvas, {
        type: "bar", data: dados,
        options: {
          responsive: true, maintainAspectRatio: false,
          plugins: { tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${fmtEur.format(c.raw)}` } } },
          scales: { y: { ticks: { callback: (v) => fmtEur.format(v) } } },
        },
      });
    },

    async carregarLista() {
      const p = this.paramsPeriodo();
      for (const k of ["matricula", "q", "estado"]) if (this.filtros[k]) p.set(k, this.filtros[k]);
      this.lista = await api(`/api/registos/${this.tab}?` + p);
    },

    async carregarPendentes() {
      const p = this.filtros.matricula && this.tab === "efatura" ? "?matricula=" + encodeURIComponent(this.filtros.matricula) : "";
      this.pendentes = await api("/api/efatura/pendentes" + p);
    },

    // ------------------------------------------------ formulário
    novo(tabela) {
      let t = tabela || (TABELAS[this.tab] ? this.tab : "gasoleo");
      if (!this.tiposPermitidos().includes(t)) t = "gasoleo";
      this.form = formVazio(t);
      this.form.f = this.camposIniciais(t);
      this.form.aberto = true;
    },

    camposIniciais(t) {
      const f = { matricula: "", data: hojeISO() };
      for (const c of TABELAS[t].campos) f[c.campo] = c.opcoes ? (this.config[c.opcoes] || [""])[0] : "";
      const ativas = this.viaturasPara(t);
      if (ativas.length === 1) f.matricula = ativas[0].matricula;
      return f;
    },

    mudarTipo(t) {
      const { matricula, data } = this.form.f;
      this.form.tabela = t;
      this.form.f = { ...this.camposIniciais(t), data };
      if (this.viaturasPara(t).some((v) => v.matricula === matricula)) this.form.f.matricula = matricula;
    },

    estadoMudou(campo) {
      if (campo === "estado_efatura" && this.form.f.estado_efatura === "Isento IVA") this.form.taxaModo = "0";
    },

    editar(tabela, r) {
      this.form = formVazio(tabela);
      const f = { matricula: r.matricula, data: r.data };
      for (const c of TABELAS[tabela].campos) {
        const v = r[c.campo];
        f[c.campo] = v === null || v === undefined ? "" : c.tipo ? String(v).replace(".", ",") : v;
      }
      this.form.f = f;
      this.form.id = r.id;
      this.form.valor = String(r.valor_sem_iva).replace(".", ",");
      const taxa = Number(r.taxa_iva);
      this.form.taxaModo = taxa === 23 ? "23" : taxa === 0 ? "0" : "manual";
      this.form.taxaManual = this.form.taxaModo === "manual" ? String(taxa).replace(".", ",") : "";
      this.form.comprovativoAtual = r.comprovativo_path || null;
      this.form.aberto = true;
    },

    taxa() {
      if (this.form.taxaModo === "manual") {
        const t = lerNumero(this.form.taxaManual);
        return t === null || Number.isNaN(t) ? null : t;
      }
      return Number(this.form.taxaModo);
    },

    calculo() {
      const v = lerNumero(this.form.valor);
      const t = this.taxa();
      if (v === null || Number.isNaN(v) || t === null || t < 0) return { valor_sem_iva: null, valor_iva: null, valor_final: null };
      if (this.form.modo === "final") {
        const base = arred(v / (1 + t / 100));
        return { valor_sem_iva: base, valor_iva: arred(v - base), valor_final: arred(v) };
      }
      const iva = arred(v * t / 100);
      return { valor_sem_iva: arred(v), valor_iva: iva, valor_final: arred(v + iva) };
    },

    escolherFicheiro(ev) {
      const f = ev.target.files && ev.target.files[0];
      ev.target.value = "";
      if (!f) return;
      if (this.form.preview) URL.revokeObjectURL(this.form.preview);
      this.form.ficheiro = f;
      this.form.preview = f.type.startsWith("image/") && !/hei[cf]/i.test(f.type) ? URL.createObjectURL(f) : null;
    },

    async guardar() {
      const fm = this.form;
      if (!fm.f.matricula) return this.avisar("Escolha a matrícula", true);
      const t = this.taxa();
      if (t === null || t < 0) return this.avisar("Indique uma taxa de IVA válida", true);
      const v = lerNumero(fm.valor);
      if (v === null || Number.isNaN(v)) return this.avisar("Indique um valor válido", true);

      const dados = { ...fm.f, taxa_iva: t };
      for (const c of TABELAS[fm.tabela].campos) if (dados[c.campo] === "") dados[c.campo] = null;
      if (fm.modo === "final") dados.valor_final = v; else dados.valor_sem_iva = v;

      fm.aGuardar = true;
      try {
        const ficheiro = fm.ficheiro ? await comprimirImagem(fm.ficheiro) : null;
        if (fm.id) {
          // Edição (só administrador, com ligação ao PC)
          const reg = await api(`/api/registos/${fm.tabela}/${fm.id}`, json("PUT", dados));
          if (ficheiro) await this.enviarFicheiro(fm.tabela, reg.id, ficheiro);
          this.avisar("Registo atualizado");
          fm.aberto = false;
          await this.recarregarTudo();
          return;
        }
        // Registo novo: primeiro fica guardado no telemóvel, depois é enviado.
        // O client_uuid garante que um reenvio nunca cria duplicados no PC.
        dados.client_uuid = novoUUID();
        await fila.guardar({
          client_uuid: dados.client_uuid, tabela: fm.tabela, dados, ficheiro,
          nomeFicheiro: ficheiro ? ficheiro.name || "comprovativo.jpg" : null,
          registoId: null, criado: new Date().toISOString(), erro: null,
        });
        fm.aberto = false;
        await this.atualizarFila();
        const r = await this.sincronizar();
        if (r.enviados) this.avisar("Registo guardado");
        else if (r.erro) this.avisar("Não foi possível guardar: " + r.erro, true);
        else this.avisar("Sem ligação: registo guardado no telemóvel. Pendente de sincronização com o PC.", true);
      } catch (e) {
        this.erro(e);
      } finally {
        fm.aGuardar = false;
      }
    },

    async enviarFicheiro(tabela, id, ficheiro, nome) {
      const corpo = new FormData();
      corpo.append("ficheiro", ficheiro, nome || ficheiro.name || "comprovativo.jpg");
      return api(`/api/registos/${tabela}/${id}/comprovativo`, { method: "POST", body: corpo });
    },

    // ------------------------------------------------ sincronização offline
    async atualizarFila() {
      try {
        this.filaItens = (await fila.todos()).sort((a, b) => a.criado.localeCompare(b.criado));
      } catch (_) { this.filaItens = []; }
    },

    async sincronizar() {
      const res = { enviados: 0, erro: null };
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
          } catch (e) {
            if (e instanceof ErroRede || e.status === 401) throw e;
            // Dados recusados pelo servidor (ex.: valor inválido): fica na fila com o motivo
            item.erro = e.message;
            res.erro = e.message;
            await fila.guardar(item);
          }
        }
      } catch (e) {
        if (e instanceof ErroRede) this.online = false;
      } finally {
        this.aSincronizar = false;
        await this.atualizarFila();
      }
      if (res.enviados) {
        if (!this.form.aberto) await this.recarregarTudo().catch(() => {});
        if (res.enviados > 1) this.avisar(`${res.enviados} registos sincronizados com o PC`);
      }
      return res;
    },

    async descartarPendente(item) {
      if (!confirm("Apagar este registo que ainda não foi enviado para o PC?")) return;
      await fila.apagar(item.client_uuid);
      await this.atualizarFila();
    },

    // ------------------------------------------------ ligar telemóvel
    async abrirAcesso() {
      this.acesso = { carregando: true };
      try { this.acesso = await api("/api/acesso"); } catch (e) { this.acesso = null; this.erro(e); }
    },

    async copiarTexto(texto) {
      try { await navigator.clipboard.writeText(texto); this.avisar("Copiado"); } catch (_) { prompt("Copie:", texto); }
    },

    // ------------------------------------------------ prazos das viaturas
    PRAZOS: [
      { campo: "validade_seguro", nome: "Seguro" }, { campo: "validade_ipo", nome: "Inspeção (IPO)" },
      { campo: "validade_iuc", nome: "IUC" }, { campo: "validade_tacografo", nome: "Tacógrafo" },
    ],
    textoAlerta(a) {
      if (a.dias < 0) return `expirou há ${-a.dias} dia(s)`;
      if (a.dias === 0) return "expira hoje";
      return `expira em ${a.dias} dia(s)`;
    },
    kmFmt(v) { return v === null || v === undefined ? "—" : fmtInt.format(v) + " km"; },
    eurKm(v) { return v === null || v === undefined ? "—" : fmt4.format(v) + " €/km"; },

    async removerComprovativo() {
      if (!confirm("Remover o comprovativo deste registo?")) return;
      try {
        await api(`/api/registos/${this.form.tabela}/${this.form.id}/comprovativo`, { method: "DELETE" });
        this.form.comprovativoAtual = null;
        this.avisar("Comprovativo removido");
        await this.recarregarTudo();
      } catch (e) { this.erro(e); }
    },

    async apagar(tabela, r) {
      if (!confirm(`Apagar este registo de ${r.matricula} (${this.dataPT(r.data)}, ${this.eur(r.valor_final)})?`)) return;
      try {
        await api(`/api/registos/${tabela}/${r.id}`, { method: "DELETE" });
        this.avisar("Registo apagado");
        await this.recarregarTudo();
      } catch (e) { this.erro(e); }
    },

    verComprovativo(nome) { this.viewer = "/api/comprovativos/" + encodeURIComponent(nome); },

    // ------------------------------------------------ e-Fatura
    async confirmarEfatura(p) {
      try {
        await api(`/api/registos/${p.tabela}/${p.id}`, json("PUT", { estado_efatura: "Confirmada e-Fatura" }));
        this.avisar("Marcada como confirmada no e-Fatura");
        await this.carregarPendentes();
      } catch (e) { this.erro(e); }
    },

    async copiarPedido() {
      const linhas = this.pendentes.itens.map((p) =>
        `- ${this.dataPT(p.data)} · ${p.matricula} · ${p.entidade || ""} · ${p.descricao || ""} · ${this.eur(p.valor_final)}`);
      const texto = "Bom dia,\n\nSolicito a emissão/2ª via das seguintes faturas (NIF da empresa):\n\n"
        + linhas.join("\n") + "\n\nObrigado,\nRafael Transportes";
      try {
        await navigator.clipboard.writeText(texto);
        this.avisar("Lista copiada");
      } catch (_) {
        prompt("Copie o texto:", texto);
      }
    },

    // ------------------------------------------------ viaturas
    async criarViatura() {
      try {
        await api("/api/viaturas", json("POST", this.novaViatura));
        this.avisar("Viatura adicionada");
        this.novaViatura = { matricula: "", descricao: "" };
        await this.carregarViaturas();
      } catch (e) { this.erro(e); }
    },

    editarViatura(v) {
      const f = {
        original: v.matricula, matricula: v.matricula, descricao: v.descricao || "",
        tipo_viatura: v.tipo_viatura || "Pesado de Mercadorias",
        mes_matricula: v.mes_matricula ? String(v.mes_matricula) : "",
        valor_iuc_anual: v.valor_iuc_anual === null || v.valor_iuc_anual === undefined ? "" : String(v.valor_iuc_anual).replace(".", ","),
      };
      for (const p of this.PRAZOS) f[p.campo] = v[p.campo] || "";
      this.viaturaForm = f;
    },

    async guardarViatura() {
      const f = this.viaturaForm;
      const dados = {
        matricula: f.matricula, descricao: f.descricao, tipo_viatura: f.tipo_viatura,
        mes_matricula: f.mes_matricula ? Number(f.mes_matricula) : null,
        valor_iuc_anual: f.valor_iuc_anual === "" ? null : f.valor_iuc_anual,
      };
      for (const p of this.PRAZOS) dados[p.campo] = f[p.campo] || null;
      try {
        await api(`/api/viaturas/${encodeURIComponent(f.original)}`, json("PUT", dados));
        this.viaturaForm = null;
        this.avisar("Viatura atualizada");
        await this.recarregarTudo();
      } catch (e) { this.erro(e); }
    },

    proximoPrazo(v) {
      const datas = this.PRAZOS.filter((p) => v[p.campo]).map((p) => ({ ...p, data: v[p.campo] }));
      if (!datas.length) return "";
      datas.sort((a, b) => a.data.localeCompare(b.data));
      return `${datas[0].nome}: ${this.dataPT(datas[0].data)}`;
    },

    async alternarViatura(v) {
      try {
        await api(`/api/viaturas/${encodeURIComponent(v.matricula)}`, json("PUT", { ativa: !v.ativa }));
        await this.carregarViaturas();
      } catch (e) { this.erro(e); }
    },

    async apagarViatura(v) {
      if (!confirm(`Apagar a viatura ${v.matricula}?`)) return;
      try {
        await api(`/api/viaturas/${encodeURIComponent(v.matricula)}`, { method: "DELETE" });
        this.avisar("Viatura apagada");
        await this.carregarViaturas();
      } catch (e) { this.erro(e); }
    },

    // ------------------------------------------------ IUC
    anosIuc() {
      const a = new Date().getFullYear();
      return [...new Set([...this.anos, a, a + 1, this.iucAno])].sort((x, y) => y - x);
    },
    async carregarIuc() { this.iuc = await api(`/api/iuc?ano=${this.iucAno}`); },

    classeIuc(i) {
      return { pago: "bg-green-100 text-green-800", a_vencer: "bg-amber-100 text-amber-900",
        atraso: "bg-red-100 text-red-800" }[i.alerta] || "bg-slate-100 text-slate-700";
    },
    bordaIuc(i) {
      return { pago: "border-green-500", a_vencer: "border-amber-400", atraso: "border-red-500" }[i.alerta] || "border-slate-300";
    },
    textoIuc(i) {
      if (i.alerta === "pago") return "Pago" + (i.data_pagamento ? " a " + this.dataPT(i.data_pagamento) : "");
      if (i.alerta === "atraso") return `Em Atraso há ${-i.dias} dia(s)`;
      if (i.alerta === "a_vencer") return i.dias === 0 ? "Vence hoje" : `Vence em ${i.dias} dia(s)`;
      return "Agendado";
    },

    async gerarIuc() {
      try {
        const r = await api("/api/iuc/gerar", json("POST", { ano: this.iucAno }));
        let msg = `${r.criados.length} IUC criado(s) para ${r.ano}`;
        if (r.existentes.length) msg += ` · ${r.existentes.length} já existiam`;
        if (r.sem_dados.length) msg += ` · sem mês/valor na viatura: ${r.sem_dados.join(", ")}`;
        this.avisar(msg, r.sem_dados.length > 0 && !r.criados.length);
        await this.carregarIuc();
      } catch (e) { this.erro(e); }
    },

    novoIuc() {
      const ativas = this.viaturasPara("gasoleo");
      this.iucForm = {
        id: null, matricula: ativas.length === 1 ? ativas[0].matricula : "", ano: this.iucAno,
        prestacao: "Única", mes_vencimento: String(new Date().getMonth() + 1), data_limite: "",
        valor: "", estado: "Agendado", data_pagamento: "", comprovativo_path: null, ficheiro: null, aGuardar: false,
      };
    },

    iucViaturaMudou() {
      const v = this.viaturas.find((x) => x.matricula === this.iucForm.matricula);
      if (!v || this.iucForm.id) return;
      if (v.mes_matricula) this.iucForm.mes_vencimento = String(v.mes_matricula);
      if (v.valor_iuc_anual !== null && v.valor_iuc_anual !== undefined && this.iucForm.valor === "")
        this.iucForm.valor = String(v.valor_iuc_anual).replace(".", ",");
    },

    editarIuc(i) {
      this.iucForm = {
        id: i.id, matricula: i.matricula, ano: i.ano, prestacao: i.prestacao,
        mes_vencimento: String(i.mes_vencimento), data_limite: i.data_limite || "",
        valor: String(i.valor).replace(".", ","), estado: i.estado === "Em Atraso" ? "Agendado" : i.estado,
        data_pagamento: i.data_pagamento || "", comprovativo_path: i.comprovativo_path, ficheiro: null, aGuardar: false,
      };
    },

    escolherFicheiroIuc(ev) {
      const f = ev.target.files && ev.target.files[0];
      ev.target.value = "";
      if (f) this.iucForm.ficheiro = f;
    },

    async enviarComprovativoIuc(id, ficheiro) {
      const corpo = new FormData();
      const f = await comprimirImagem(ficheiro);
      corpo.append("ficheiro", f, f.name || "comprovativo.jpg");
      return api(`/api/iuc/${id}/comprovativo`, { method: "POST", body: corpo });
    },

    async guardarIuc() {
      const f = this.iucForm;
      if (!f.matricula) return this.avisar("Escolha a matrícula", true);
      const dados = {
        matricula: f.matricula, ano: Number(f.ano), prestacao: f.prestacao,
        mes_vencimento: Number(f.mes_vencimento), data_limite: f.data_limite || null,
        valor: f.valor, estado: f.estado, data_pagamento: f.estado === "Pago" ? f.data_pagamento || null : null,
      };
      f.aGuardar = true;
      try {
        const reg = f.id ? await api(`/api/iuc/${f.id}`, json("PUT", dados)) : await api("/api/iuc", json("POST", dados));
        if (f.ficheiro) await this.enviarComprovativoIuc(reg.id, f.ficheiro);
        this.iucForm = null;
        this.avisar(f.id ? "IUC atualizado" : "IUC adicionado");
        await this.carregarIuc();
      } catch (e) { this.erro(e); } finally { f.aGuardar = false; }
    },

    async marcarIucPago(i) {
      try {
        await api(`/api/iuc/${i.id}`, json("PUT", { estado: "Pago", data_pagamento: hojeISO() }));
        this.avisar(`IUC de ${i.matricula} marcado como pago (lançado em Outros Gastos)`);
        await this.carregarIuc();
      } catch (e) { this.erro(e); }
    },

    async carregarComprovativoIuc(i, ev) {
      const f = ev.target.files && ev.target.files[0];
      ev.target.value = "";
      if (!f) return;
      try {
        await this.enviarComprovativoIuc(i.id, f);
        this.avisar("Comprovativo guardado");
        await this.carregarIuc();
      } catch (e) { this.erro(e); }
    },

    async removerComprovativoIuc() {
      if (!confirm("Remover o comprovativo deste IUC?")) return;
      try {
        await api(`/api/iuc/${this.iucForm.id}/comprovativo`, { method: "DELETE" });
        this.iucForm.comprovativo_path = null;
        this.avisar("Comprovativo removido");
        await this.carregarIuc();
      } catch (e) { this.erro(e); }
    },

    async apagarIuc(i) {
      if (!confirm(`Apagar o IUC ${i.ano} de ${i.matricula} (${this.eur(i.valor)})?`
        + (i.estado === "Pago" ? " O lançamento em Outros Gastos também é removido." : ""))) return;
      try {
        await api(`/api/iuc/${i.id}`, { method: "DELETE" });
        this.avisar("IUC apagado");
        await this.carregarIuc();
      } catch (e) { this.erro(e); }
    },

    // ------------------------------------------------ impostos (IVA e IRC)
    mudarModoImpostos(modo) {
      const h = new Date();
      this.impostos.modo = modo;
      this.impostos.periodo = modo === "mensal" ? String(h.getMonth() + 1) : String(Math.floor(h.getMonth() / 3) + 1);
      this.carregarImpostos().catch((e) => this.erro(e));
    },

    periodosImpostos() {
      return this.impostos.modo === "mensal"
        ? MESES.map((n, i) => ({ v: String(i + 1), n }))
        : [1, 2, 3, 4].map((t) => ({ v: String(t), n: `${t}º Trimestre` }));
    },
    periodoImpostosTexto() {
      const p = this.impostos.periodo;
      if (!p) return `Ano ${this.ano}`;
      return this.impostos.modo === "mensal" ? `${MESES[Number(p) - 1]} ${this.ano}` : `${p}º Trimestre ${this.ano}`;
    },

    async carregarImpostos() {
      const p = new URLSearchParams({ ano: this.ano });
      if (this.impostos.periodo) p.set(this.impostos.modo === "mensal" ? "mes" : "trimestre", this.impostos.periodo);
      const [iva, irc] = await Promise.all([api("/api/impostos/iva?" + p), api(`/api/impostos/irc?ano=${this.ano}`)]);
      this.impostos.iva = iva;
      this.impostos.irc = irc;
      const c = irc.configuracoes;
      this.impostos.cfg = {
        taxa_irc_pme: String(c.taxa_irc_pme).replace(".", ","),
        taxa_irc_normal: String(c.taxa_irc_normal).replace(".", ","),
        derrama: String(c.derrama).replace(".", ","),
      };
    },

    async guardarConfigFiscal() {
      try {
        await api("/api/configuracoes", json("PUT", { ...this.impostos.cfg }));
        this.avisar("Taxas de IRC guardadas");
        await this.carregarImpostos();
      } catch (e) { this.erro(e); }
    },

    // ------------------------------------------------ importação, demo e backups
    async importarCSV(ev) {
      const f = ev.target.files && ev.target.files[0];
      ev.target.value = "";
      if (!f) return;
      const corpo = new FormData();
      corpo.append("ficheiro", f);
      try {
        this.importacao = await api("/api/importar/gasoleo-csv", { method: "POST", body: corpo });
        this.avisar(`${this.importacao.importados} abastecimento(s) importado(s)`);
        await this.recarregarTudo();
      } catch (e) { this.importacao = null; this.erro(e); }
    },

    async carregarDemo() {
      if (!confirm("Carregar dados de exemplo (3 viaturas fictícias)? Os seus dados reais não são alterados.")) return;
      try {
        const r = await api("/api/demo", { method: "POST" });
        this.avisar(`${r.registos} registos de exemplo carregados`);
        await this.recarregarTudo();
      } catch (e) { this.erro(e); }
    },

    async limparDemo() {
      if (!confirm("Apagar todos os dados de exemplo? Os dados reais não são afetados.")) return;
      try {
        const r = await api("/api/demo", { method: "DELETE" });
        this.avisar(`${r.apagados} registos de exemplo apagados`);
        await this.recarregarTudo();
      } catch (e) { this.erro(e); }
    },

    async backup() {
      try {
        const r = await api("/api/backup", { method: "POST" });
        this.avisar("Backup criado: " + r.ficheiro);
      } catch (e) { this.erro(e); }
    },
  };
};
