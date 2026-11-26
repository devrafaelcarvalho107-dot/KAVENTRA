// KAVENTRA · static/js/registos.js — leitura do QR Code AT, formulário «Novo Registo» (guiado), conta-quilómetros, despesas e custos fixos.
// Carregado depois de /app.js (as constantes globais já existem); os métodos juntam-se ao componente
// Alpine `kaventra` através de window.KAVENTRA_MODULOS.
"use strict";

/** Interpreta o QR Code das faturas portuguesas (AT). Igual a app/qr_at.py (pré-visualização no telemóvel). */
function interpretarQrAT(texto) {
  const c = {};
  for (const parte of String(texto || "").trim().split("*")) {
    const i = parte.indexOf(":");
    if (i > 0) c[parte.slice(0, i).trim().toUpperCase()] = parte.slice(i + 1).trim();
  }
  if (!c.A || !c.F || !c.O) throw new Error("Este QR Code não é de uma fatura portuguesa (faltam os campos A, F ou O)");
  const num = (k) => {
    if (c[k] === undefined || c[k] === "") return 0;
    const n = Number(String(c[k]).replace(",", "."));
    if (!Number.isFinite(n)) throw new Error(`Valor inválido no campo ${k} do QR Code`);
    return n;
  };
  const f = c.F;
  const data = `${f.slice(0, 4)}-${f.slice(4, 6)}-${f.slice(6, 8)}`;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(data) || Number.isNaN(Date.parse(data))) throw new Error("Data inválida no QR Code (campo F)");
  const bases = ["I2", "I3", "I5", "I7", "J2", "J3", "J5", "J7", "K2", "K3", "K5", "K7", "L"];
  let base = arred(bases.reduce((s, k) => s + num(k), 0));
  const total = arred(num("O"));
  const iva = arred(num("N") - num("M"));
  if (base <= 0 && total > 0) base = arred(total - iva);
  let taxa = 0, mista = false;
  if (base > 0) {
    const ef = iva / base * 100;
    const legal = [0, 6, 13, 23].find((t) => Math.abs(ef - t) <= 0.15);
    if (legal !== undefined) taxa = legal; else { taxa = arred(ef); mista = true; }
  }
  const partes = [c.G || c.D, c.H && c.H !== "0" ? `ATCUD ${c.H}` : ""].filter(Boolean);
  return {
    data, nif_emitente: c.A, documento: c.G || null, valor_sem_iva: base, valor_iva: iva, valor_final: total,
    taxa_iva: taxa, taxa_mista: mista, estado_efatura: "Confirmada e-Fatura", referencia: partes.join(" · ") || null,
  };
}

let _jsqr = null;
function carregarJsQR() {
  if (window.jsQR) return Promise.resolve(window.jsQR);
  if (!_jsqr) {
    _jsqr = new Promise((ok, falha) => {
      const sc = document.createElement("script");
      sc.src = JSQR_URL;
      sc.onload = () => (window.jsQR ? ok(window.jsQR) : falha(new Error("jsQR indisponível")));
      sc.onerror = () => { _jsqr = null; falha(new Error("Sem ligação para carregar o leitor de QR")); };
      document.head.appendChild(sc);
    });
  }
  return _jsqr;
}

async function detetorNativo() {
  if (leitor.detetor !== null) return leitor.detetor;
  leitor.detetor = false;
  try {
    if ("BarcodeDetector" in window) {
      const formatos = await window.BarcodeDetector.getSupportedFormats();
      if (formatos.includes("qr_code")) leitor.detetor = new window.BarcodeDetector({ formats: ["qr_code"] });
    }
  } catch (_) { leitor.detetor = false; }
  return leitor.detetor;
}

/** Lê um QR Code de um vídeo, imagem ou canvas. Devolve o texto ou null. */
async function lerQrDe(fonte, largura, altura) {
  const nativo = await detetorNativo();
  if (nativo) {
    try {
      const r = await nativo.detect(fonte);
      if (r.length) return r[0].rawValue;
      return null;
    } catch (_) { /* tenta com jsQR */ }
  }
  const jsQR = await carregarJsQR();
  if (!leitor.canvas) leitor.canvas = document.createElement("canvas");
  const escala = Math.min(1, 1280 / Math.max(largura, altura));
  const cv = leitor.canvas;
  cv.width = Math.round(largura * escala);
  cv.height = Math.round(altura * escala);
  const ctx = cv.getContext("2d", { willReadFrequently: true });
  ctx.drawImage(fonte, 0, 0, cv.width, cv.height);
  const img = ctx.getImageData(0, 0, cv.width, cv.height);
  const r = jsQR(img.data, img.width, img.height, { inversionAttempts: "attemptBoth" });
  return r ? r.data : null;
}

function pararCamara() {
  leitor.ativo = false;
  if (leitor.stream) leitor.stream.getTracks().forEach((t) => t.stop());
  leitor.stream = null;
}

/** Pede foco automático contínuo à câmara (sem isto, muitos telemóveis Android ficam com foco fixo e desfocado). */
async function afinarFoco(stream) {
  const faixa = stream && stream.getVideoTracks && stream.getVideoTracks()[0];
  if (!faixa || !faixa.getCapabilities) return;
  try {
    const cap = faixa.getCapabilities();
    if (cap.focusMode && cap.focusMode.includes("continuous")) {
      await faixa.applyConstraints({ advanced: [{ focusMode: "continuous" }] });
    }
  } catch (_) { /* o navegador não deixa controlar o foco: fica o automático por omissão */ }
}

/** Toque no ecrã: força nova focagem (onde o navegador o permite) e volta ao foco contínuo. */
async function refocar() {
  const faixa = leitor.stream && leitor.stream.getVideoTracks()[0];
  if (!faixa || !faixa.getCapabilities) return;
  try {
    const cap = faixa.getCapabilities();
    if (cap.focusMode && cap.focusMode.includes("single-shot")) {
      await faixa.applyConstraints({ advanced: [{ focusMode: "single-shot" }] });
      setTimeout(() => afinarFoco(leitor.stream), 1500);
    } else {
      await afinarFoco(leitor.stream);
    }
  } catch (_) { /* */ }
}

(window.KAVENTRA_MODULOS = window.KAVENTRA_MODULOS || []).push(() => ({
    // ------------------------------------------------ formulário
    novo(tabela) {
      if (!this.tiposPermitidos().length) return this.avisar("O perfil Contabilidade não cria registos.", true);
      let t = tabela;
      if (!t) {
        if (TABELAS[this.tab]) t = this.tab;
        else if (this.tab === "despesas") t = { gasoleo: "gasoleo", oficina: "oficina", outros: "outros_gastos", fixos: "outros_gastos" }[this.desp.tipo] || "gasoleo";
        else t = "gasoleo";
      }
      if (!this.tiposPermitidos().includes(t)) t = "gasoleo";
      this.form = formVazio(t);
      this.form.f = this.camposIniciais(t);
      this.form.aberto = true;
      this.prepararPlanos();
    },

    camposIniciais(t) {
      const f = { matricula: "", data: hojeISO() };
      for (const c of TABELAS[t].campos) f[c.campo] = c.opcoes ? (this.config[c.opcoes] || [""])[0] : "";
      if (t === "faturacao") f.prazo_dias = String(this.config.prazo_pagamento_padrao || 30);
      const ativas = this.viaturasPara(t);
      const habitual = this.sessao.matricula_habitual; // v6.16: camião habitual definido pelo admin
      if (habitual && ativas.some((v) => v.matricula === habitual)) f.matricula = habitual;
      else if (ativas.length === 1) f.matricula = ativas[0].matricula;
      return f;
    },

    mudarTipo(t) {
      const { matricula, data } = this.form.f;
      this.form.tabela = t;
      this.form.f = { ...this.camposIniciais(t), data };
      if (this.viaturasPara(t).some((v) => v.matricula === matricula)) this.form.f.matricula = matricula;
      this.form.planosSel = [];
      if (this.form.qr && TIPOS_QR.includes(t)) this.aplicarQR(this.form.qr, false);
      else { this.form.qr = null; this.form.qrInfo = null; }
      this.prepararPlanos();
    },

    // ------------------------------------------------ planos de manutenção no formulário da oficina
    prepararPlanos() {
      if (this.ehAdmin() && this.form.tabela === "oficina") this.carregarManutencao().catch(() => {});
    },
    planosDaViatura() {
      if (this.form.tabela !== "oficina" || !this.ehAdmin()) return [];
      return this.manut.itens.filter((p) => p.matricula === this.form.f.matricula);
    },

    // ------------------------------------------------ conta-quilómetros (v6.8)
    /** Vai buscar ao PC a leitura anterior (maior km válido até à data); o registo em edição não conta. */
    async carregarKmRef(tabela, matricula, data, id) {
      const chave = [tabela, matricula, data, id].join("|");
      if (chave === chaveKmRef) return;
      chaveKmRef = chave;
      this.form.kmRef = null;
      this.form.kmRefCarregado = false;
      this.form.forcarKm = false;
      if (!["gasoleo", "oficina"].includes(tabela) || !matricula || matricula === "GERAL") return;
      const p = new URLSearchParams({ tabela });
      if (data) p.set("data", data);
      if (id) p.set("id", id);
      try {
        const r = await api(`/api/viaturas/${encodeURIComponent(matricula)}/km?${p}`);
        if (chaveKmRef !== chave) return; // entretanto mudou a matrícula ou a data
        this.form.kmRef = r.anterior;
        this.form.kmRefCarregado = true;
      } catch (_) { /* sem ligação: o PC valida ao sincronizar */ }
    },

    /** Diferença em direto face à leitura anterior e motivo de suspeita (mesmas regras do servidor). */
    kmAviso() {
      const fm = this.form;
      if (!["gasoleo", "oficina"].includes(fm.tabela)) return null;
      return avisoKm(fm.f.km, fm.kmRef);
    },

    // Frota: «Atualizar Km» (leitura manual do conta-quilómetros)
    origemKm(v) {
      return "via " + v.km_origem + (v.km_atualizado_em ? " em " + this.dataPT(v.km_atualizado_em) : "");
    },
    abrirKmEdit(v) {
      this.kmEdit = { matricula: v.matricula, km: "", forcar: false,
                      ref: v.km_atual ? { km: v.km_atual } : null, aGuardar: false };
    },
    fecharKmEdit() { this.kmEdit = { matricula: null, km: "", forcar: false, ref: null, aGuardar: false }; },
    kmEditAviso() { return this.kmEdit.matricula ? avisoKm(this.kmEdit.km, this.kmEdit.ref) : null; },
    async guardarKmEdit() {
      const k = this.kmEdit;
      const aviso = this.kmEditAviso();
      if (!aviso || aviso.km !== Math.round(aviso.km)) return this.avisar("Indique os km do conta-quilómetros (número inteiro)", true);
      if (aviso.suspeito && !k.forcar) return this.avisar(aviso.msg + " Corrija ou marque «Confirmar mesmo esta quilometragem».", true);
      k.aGuardar = true;
      try {
        const r = await api(`/api/viaturas/${encodeURIComponent(k.matricula)}/km`,
          json("PATCH", { km: aviso.km, forcar_km: !!k.forcar }));
        this.avisar(`Km atualizados: ${k.matricula} · ${this.kmFmt(r.km_atual)}`);
        this.fecharKmEdit();
        await Promise.all([this.carregarViaturas(), this.tab === "meus" ? this.carregarPainelMotorista() : null]);
      } catch (e) {
        if (e.corpo && e.corpo.km_suspeito) k.ref = e.corpo.anterior;
        this.erro(e);
      } finally {
        k.aGuardar = false;
      }
    },

    // ------------------------------------------------ QR Code da fatura (AT)
    async abrirQR(deviceId) {
      this.qr = { aberto: true, estado: "A abrir a câmara…", erro: "", camara: false, varias: false };
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
        this.qr.estado = "";
        this.qr.erro = "Este endereço não permite usar a câmara em direto. Use \"Fotografar o QR Code\".";
        return;
      }
      // Resolução alta: o pedido por omissão dá ~640×480, que desfoca o QR Code pequeno da fatura.
      const resolucao = { width: { ideal: 1920 }, height: { ideal: 1080 } };
      const video0 = deviceId
        ? { deviceId: { exact: deviceId }, ...resolucao }
        : { facingMode: { ideal: "environment" }, ...resolucao };
      try {
        leitor.stream = await navigator.mediaDevices.getUserMedia({ video: video0, audio: false });
      } catch (_) {
        try {
          leitor.stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } }, audio: false });
        } catch (_2) {
          this.qr.estado = "";
          this.qr.erro = "Sem acesso à câmara. Autorize a câmara ou use \"Fotografar o QR Code\".";
          return;
        }
      }
      if (!this.qr.aberto) return pararCamara();
      await afinarFoco(leitor.stream);
      try {
        const todas = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "videoinput" && !/front|frontal|user|selfie/i.test(d.label));
        leitor.cameras = todas;
        leitor.atual = (leitor.stream.getVideoTracks()[0].getSettings() || {}).deviceId || null;
        this.qr.varias = todas.length > 1;
      } catch (_) { /* sem lista de câmaras: fica a câmara atual */ }
      const video = document.getElementById("qr-video");
      video.srcObject = leitor.stream;
      try { await video.play(); } catch (_) { /* */ }
      this.qr.camara = true;
      this.qr.estado = "Aponte a câmara ao QR Code da fatura";
      leitor.ativo = true;
      const ciclo = async () => {
        if (!leitor.ativo) return;
        try {
          if (video.readyState >= 2 && video.videoWidth) {
            const texto = await lerQrDe(video, video.videoWidth, video.videoHeight);
            if (texto && leitor.ativo) return this.qrLido(texto);
          }
        } catch (e) {
          this.qr.erro = e.message;
        }
        if (leitor.ativo) setTimeout(ciclo, 250);
      };
      ciclo();
    },

    fecharQR() {
      pararCamara();
      this.qr = { aberto: false, estado: "", erro: "", camara: false, varias: false };
    },

    /** Passa à câmara traseira seguinte (a principal pode estar desfocada de perto se o telemóvel escolheu a grande-angular). */
    async trocarCamara() {
      const lista = leitor.cameras || [];
      if (lista.length < 2) return;
      const i = lista.findIndex((d) => d.deviceId === leitor.atual);
      const proxima = lista[(i + 1) % lista.length];
      pararCamara();
      await this.abrirQR(proxima.deviceId);
    },

    refocarQR() { refocar(); },

    async lerQrFoto(ev) {
      const f = ev.target.files && ev.target.files[0];
      ev.target.value = "";
      if (!f) return;
      this.qr.erro = "";
      this.qr.estado = "A procurar o QR Code na fotografia…";
      try {
        const img = await createImageBitmap(f, { imageOrientation: "from-image" });
        const texto = await lerQrDe(img, img.width, img.height);
        if (img.close) img.close();
        if (!texto) throw new Error("Não foi encontrado nenhum QR Code. Tire a fotografia mais perto e com boa luz.");
        this.qrLido(texto);
      } catch (e) {
        this.qr.estado = "";
        this.qr.erro = e.message || "Não foi possível ler a fotografia";
      }
    },

    qrLido(texto) {
      try {
        this.aplicarQR(texto, true);
        this.fecharQR();
      } catch (e) {
        this.qr.erro = e.message;
        if (this.qr.camara) setTimeout(() => { if (this.qr.aberto) { leitor.ativo = true; this.abrirQR(); } }, 1500);
        pararCamara();
      }
    },

    aplicarQR(texto, avisar) {
      const q = interpretarQrAT(texto);
      const fm = this.form;
      fm.qr = texto;
      fm.qrInfo = q;
      fm.f.data = q.data;
      fm.modo = "sem_iva";
      fm.valor = String(q.valor_sem_iva).replace(".", ",");
      if (q.taxa_iva === 23 || q.taxa_iva === 0) { fm.taxaModo = String(q.taxa_iva); fm.taxaManual = ""; }
      else { fm.taxaModo = "manual"; fm.taxaManual = String(q.taxa_iva).replace(".", ","); }
      if ("estado_efatura" in fm.f) fm.f.estado_efatura = q.estado_efatura;
      if (fm.tabela === "oficina" && !fm.f.fornecedor) fm.f.fornecedor = `NIF ${q.nif_emitente}`;
      if ("documento_ref" in fm.f && !fm.f.documento_ref && q.documento) fm.f.documento_ref = q.documento;
      if (avisar) this.avisar(`Fatura lida: ${this.eur(q.valor_final)} · NIF ${q.nif_emitente}`);
    },

    removerQR() { this.form.qr = null; this.form.qrInfo = null; },

    estadoMudou(campo) {
      if (campo === "estado_efatura" && this.form.f.estado_efatura === "Isento IVA") this.form.taxaModo = "0";
      if (campo === "ambito_iva" && this.form.f.ambito_iva === "isento_intracomunitario") this.form.taxaModo = "0";
    },

    editar(tabela, r) {
      this.form = formVazio(tabela);
      const f = { matricula: r.matricula, data: r.data };
      for (const c of TABELAS[tabela].campos) {
        const v = r[c.campo];
        f[c.campo] = v === null || v === undefined ? "" : c.tipo ? String(v).replace(".", ",") : v;
      }
      if ("ambito_iva" in f && !f.ambito_iva) f.ambito_iva = "nacional"; // registos anteriores à v6.16
      this.form.f = f;
      this.form.id = r.id;
      this.form.valor = String(r.valor_sem_iva).replace(".", ",");
      const taxa = Number(r.taxa_iva);
      this.form.taxaModo = taxa === 23 ? "23" : taxa === 0 ? "0" : "manual";
      this.form.taxaManual = this.form.taxaModo === "manual" ? String(taxa).replace(".", ",") : "";
      this.form.comprovativoAtual = r.comprovativo_path || null;
      this.form.registadoPor = r.registado_por || null;
      this.form.aberto = true;
      this.prepararPlanos();
    },

    // Duplicar: abre o modal «Novo Registo» com os mesmos dados, mas data de hoje, sem nº de documento e sem comprovativo
    duplicar(tabela, r) {
      if (!this.tiposPermitidos().includes(tabela)) return this.avisar("Sem permissão para criar este tipo de registo.", true);
      this.form = formVazio(tabela);
      const f = { matricula: r.matricula, data: hojeISO() };
      for (const c of TABELAS[tabela].campos) {
        const v = r[c.campo];
        f[c.campo] = v === null || v === undefined ? "" : c.tipo ? String(v).replace(".", ",") : v;
      }
      if (tabela === "faturacao") {
        f.num_fatura = "";
        f.data_vencimento = "";
        f.data_recebimento = "";
        f.estado_pagamento = (this.config.estados_pagamento || ["Pendente"])[0];
      }
      if ("data_pagamento" in f) { f.data_vencimento = ""; f.data_pagamento = ""; }
      if ("ambito_iva" in f && !f.ambito_iva) f.ambito_iva = "nacional";
      if ("documento_ref" in f) f.documento_ref = "";
      this.form.f = f;
      this.form.valor = String(r.valor_sem_iva).replace(".", ",");
      const taxa = Number(r.taxa_iva);
      this.form.taxaModo = taxa === 23 ? "23" : taxa === 0 ? "0" : "manual";
      this.form.taxaManual = this.form.taxaModo === "manual" ? String(taxa).replace(".", ",") : "";
      this.form.aberto = true;
      this.prepararPlanos();
      this.avisar("Registo duplicado: confirme a data e os valores antes de gravar");
    },

    // Motorista: duplica um dos seus registos (vai buscar os dados completos ao servidor)
    async duplicarMeu(r) {
      try {
        const reg = await api(`/api/registos/${r.tabela}/${r.id}`);
        this.duplicar(r.tabela, reg);
      } catch (e) { this.erro(e); }
    },

    // ------------------------------------------------ v6.14: formulário guiado
    tituloForm() {
      const t = this.form.tabela;
      const gas = `Abastecimento de ${this.form.f && this.form.f.produto === "AdBlue" ? "AdBlue" : "Gasóleo"}`;
      if (this.form.id) return "Editar " + ({ gasoleo: gas, oficina: "Reparação na Oficina", outros_gastos: "Outro Gasto", faturacao: "Fatura a Cliente" }[t] || "Registo");
      return { gasoleo: "Registar " + gas, oficina: "Registar Reparação na Oficina", outros_gastos: "Registar Outro Gasto", faturacao: "Emitir Fatura a Cliente" }[t] || "Novo Registo";
    },
    subtituloForm() {
      if (this.form.id) return this.form.registadoPor ? `Registado por ${this.form.registadoPor}. Altere o que precisar e guarde.` : "Altere o que precisar e guarde.";
      return TIPOS_QR.includes(this.form.tabela) ? "Leia o QR Code da fatura ou preencha os passos abaixo." : "Preencha os passos abaixo. O IVA é calculado sozinho.";
    },
    tituloPasso2() {
      return { gasoleo: "Valor e Quilómetros", oficina: "Valor e Quilómetros", outros_gastos: "Tipo de Gasto e Valor", faturacao: "Cliente e Valor" }[this.form.tabela] || "Valor";
    },
    textoMaisOpcoes() {
      return { gasoleo: "fornecedor, nº fatura, anexo", oficina: "fornecedor, nº fatura, anexo", outros_gastos: "nº fatura, anexo, pagamento", faturacao: "nº fatura, prazo, pagamento" }[this.form.tabela] || "";
    },
    camposForm(extra) {
      return (TABELAS[this.form.tabela]?.campos || []).filter((c) => !!c.extra === extra && (!c.gestao || this.ehGestao()));
    },
    // Frase final em linguagem natural: «Vai registar 245,00 € (+ IVA) de Gasóleo no camião 12-RZ-06 com 1.714.200 km.»
    resumoRegisto() {
      const fm = this.form, f = fm.f || {};
      const c = this.calculo();
      if (!f.matricula || c.valor_sem_iva === null) return "";
      const b = (t) => `<b>${escHtml(t)}</b>`;
      const valor = fm.modo === "final" ? `${b(this.eur(c.valor_final))} (IVA incluído)` : `${b(this.eur(c.valor_sem_iva))} (+ IVA)`;
      const d = f.data ? this.dataLegivel(f.data) : "";
      const quando = !d ? "" : d === "Hoje" ? ", hoje" : d === "Ontem" ? ", ontem" : `, a ${escHtml(d)}`;
      const geral = f.matricula === "GERAL";
      const verbo = fm.id ? "Vai alterar para" : "Vai registar";
      if (fm.tabela === "faturacao") {
        const cli = f.cliente ? ` ao cliente ${b(f.cliente)}` : "";
        return `${fm.id ? "Vai alterar a fatura para" : "Vai faturar"} ${valor}${cli}${geral ? " (sem camião associado)" : ` pelo camião ${b(f.matricula)}`}${quando}.`;
      }
      let oque = "";
      if (fm.tabela === "gasoleo") {
        const l = lerNumero(f.quantidade);
        oque = `de ${b(f.produto || "Gasóleo")}` + (l !== null && !Number.isNaN(l) && l > 0 ? ` (${b(this.num(l) + " L")})` : "");
      } else if (fm.tabela === "oficina") oque = `de ${b("Oficina")}` + (f.descricao ? ` (${escHtml(f.descricao)})` : "");
      else oque = `de ${b(f.categoria || "Outros gastos")}`;
      const km = "km" in f ? lerKm(f.km) : null;
      const camiao = geral ? " sem camião associado (Geral)" : ` no camião ${b(f.matricula)}`;
      return `${verbo} ${valor} ${oque}${camiao}${km ? ` com ${b(this.kmFmt(km))}` : ""}${quando}.`;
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
      if (!fm.f.matricula) return this.avisar("Falta escolher o camião (passo 1).", true);
      if (!fm.f.data) return this.avisar("Falta a data da fatura (passo 1).", true);
      const t = this.taxa();
      if (t === null || t < 0 || t > 100) return this.avisar("A taxa de IVA tem de ser um número entre 0 e 100 (por exemplo 23).", true);
      const v = lerNumero(fm.valor);
      if (v === null || Number.isNaN(v)) return this.avisar("Falta o valor: escreva o montante em euros, por exemplo 245,00.", true);
      if (v < 0) return this.avisar("O valor não pode ser negativo.", true);

      const dados = { ...fm.f, taxa_iva: t };
      for (const c of TABELAS[fm.tabela].campos) if (dados[c.campo] === "") dados[c.campo] = null;
      if (fm.modo === "final") dados.valor_final = v; else dados.valor_sem_iva = v;
      if (fm.qr && TIPOS_QR.includes(fm.tabela)) dados.qr_at = fm.qr;
      if (fm.tabela === "oficina" && fm.planosSel.length) {
        if (lerKm(fm.f.km) === null) return this.avisar("Indique os km para atualizar o plano de manutenção", true);
        dados.atualizar_planos = [...fm.planosSel];
      }
      const aviso = this.kmAviso();
      if (aviso && aviso.suspeito && !fm.forcarKm) {
        return this.avisar(aviso.msg + " Corrija os km ou marque «Confirmar mesmo esta quilometragem».", true);
      }
      if (fm.forcarKm && aviso) dados.forcar_km = true;

      fm.aGuardar = true;
      try {
        const ficheiro = fm.ficheiro ? await comprimirImagem(fm.ficheiro) : null;
        if (ficheiro && ficheiro !== fm.ficheiro) {
          this.avisar(`Foto otimizada: ${tamanhoKB(fm.ficheiro.size)} → ${tamanhoKB(ficheiro.size)}`);
        }
        if (fm.id) {
          // Edição (só administrador, com ligação ao PC)
          const reg = await api(`/api/registos/${fm.tabela}/${fm.id}`, json("PUT", dados));
          if (ficheiro) await this.enviarFicheiro(fm.tabela, reg.id, ficheiro);
          this.avisar("Alterações guardadas com sucesso" + (reg.planos_atualizados && reg.planos_atualizados.length
            ? ` · ${reg.planos_atualizados.length} plano(s) de manutenção atualizado(s)` : ""));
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
        if (r.enviados) this.avisar("Registo guardado com sucesso", false, r.criados.length === 1 ? r.criados[0] : null);
        else if (r.erro) this.avisar("Não foi possível guardar: " + r.erro, true);
        else this.avisar("Sem ligação: registo guardado no telemóvel. Pendente de sincronização com o PC.", true);
      } catch (e) {
        // km suspeito recusado pelo PC: mostra a leitura anterior e a caixa de confirmação no formulário
        if (e.corpo && e.corpo.km_suspeito && fm.aberto) { fm.kmRef = e.corpo.anterior; fm.kmRefCarregado = true; }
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

    // ------------------------------------------------ despesas (gasóleo + oficina + outros + custos fixos + faturas em falta)
    categoriaFixa(c) {
      return (this.config.categorias_fixos || []).includes(c) || (this.config.categorias_fixos_antigas || []).includes(c);
    },
    async mudarPillDespesas(t) {
      this.desp.tipo = t;
      try { await this.carregarDespesas(); } catch (e) { this.erro(e); }
    },
    async irDespesas(tipo) {
      this.desp.tipo = tipo || "todas";
      await this.abrirTab("despesas");
    },

    // ------------------------------------------------ custos fixos
    async carregarCustos() { this.custos = await api("/api/custos-fixos"); },

    mesGeracao() { return this.mes ? Number(this.mes) : new Date().getMonth() + 1; },

    async gerarCustosMes() {
      const mes = this.mesGeracao();
      return this.comEstado("gerarCustos", async () => {
        try {
          const r = await api("/api/custos-fixos/gerar", json("POST", { ano: this.ano, mes }));
          this.avisar(`${r.criados} custo(s) fixo(s) lançado(s) em Outros Gastos (${MESES[mes - 1]} ${this.ano})`
            + (r.existentes ? ` · ${r.existentes} já estavam lançados` : "")
            + (r.fora_vigencia ? ` · ${r.fora_vigencia} fora de vigência` : ""));
          await this.carregarCustos();
        } catch (e) { this.erro(e); }
      });
    },

    // lança todos os meses em falta de um custo fixo (da data de início até ao mês atual ou data de fim)
    async gerarMesesEmFalta(c) {
      return this.comEstado("falta" + c.id, async () => {
        try {
          const r = await api(`/api/custos-fixos/${c.id}/gerar-em-falta`, json("POST", {}));
          this.avisar(r.criados ? `${r.criados} mês(es) lançado(s) em Outros Gastos` : "Não havia meses em falta");
          await this.carregarCustos();
        } catch (e) { this.erro(e); }
      });
    },

    // totais mensais dos custos fixos em vigor (rodapé da tabela)
    totaisCustos() {
      const v = (this.custos.itens || []).filter((c) => c.ativo && c.estado_vigencia === "Ativo");
      const soma = (k) => arred2(v.reduce((s, c) => s + (Number(c[k]) || 0), 0));
      return { sem: soma("valor_sem_iva"), iva: soma("valor_iva"), final: soma("valor_final") };
    },

    // 2026-01-31 -> "01/2026"
    mesAno(d) { return d ? `${String(d).slice(5, 7)}/${String(d).slice(0, 4)}` : ""; },

    // "01/2026 → 12/2028" ou "Desde 01/2026 · Contínuo"
    vigenciaCusto(c) {
      const ini = this.mesAno(c.data_inicio || (c.inicio ? c.inicio + "-01" : ""));
      return c.data_fim ? `${ini} → ${this.mesAno(c.data_fim)}` : `Desde ${ini} · Contínuo`;
    },

    classeVigencia(estado) {
      return { Ativo: "bg-green-100 text-green-800", Agendado: "bg-blue-100 text-blue-800",
        Terminado: "bg-slate-200 text-slate-600" }[estado] || "bg-slate-200 text-slate-600";
    },

    pctTaxa(t) { return String(Number(t) || 0).replace(".", ","); },

    regraCusto(cat) { return (this.config.regras_custos_fixos || {})[cat ?? this.custoForm?.categoria] || {}; },

    // categorias do formulário: as atuais e, ao editar um registo antigo, a categoria antiga dele
    categoriasCustoForm() {
      const lista = [...(this.config.categorias_fixos || [])];
      const atual = this.custoForm?.categoria;
      if (atual && !lista.includes(atual)) lista.push(atual);
      return lista;
    },

    categoriaAntiga(cat) { return (this.config.categorias_fixos_antigas || []).includes(cat); },

    // Ao mudar a categoria: IVA habitual e matrícula sugerida (GERAL), sem desfazer uma escolha manual da matrícula
    categoriaCustoMudou() {
      const f = this.custoForm, r = this.regraCusto(f.categoria);
      if (r.taxa_iva !== undefined) {
        f.regime = r.taxa_iva > 0 ? "sujeito" : "isento";
        if (r.taxa_iva > 0) f.taxa = r.taxa_iva;
      }
      const geral = this.config.matricula_geral || "GERAL";
      if (r.matricula === "GERAL" && !f.matriculaManual) f.matricula = geral;
    },

    // leasing, crédito e seguro ficam em GERAL só se for mesmo global: destaca o seletor para lembrar o camião
    realcarMatriculaCusto() {
      const f = this.custoForm;
      return !!f && this.regraCusto(f.categoria).matricula === "viatura" && f.matricula === (this.config.matricula_geral || "GERAL");
    },

    mudarRegimeCusto(regime) {
      const f = this.custoForm;
      f.regime = regime;
      if (regime === "sujeito" && !(Number(f.taxa) > 0)) f.taxa = 23;
    },

    // valores que vão ser gravados (iguais ao cálculo do servidor)
    resumoCusto() {
      const f = this.custoForm;
      const v = paraNumero(f?.valor);
      if (v === null || v < 0) return null;
      if (f.regime !== "sujeito") return { sem: arred2(v), iva: 0, final: arred2(v), taxa: 0 };
      const t = Number(f.taxa) || 0;
      if (f.base === "com") {
        const sem = arred2(v / (1 + t / 100));
        return { sem, iva: arred2(v - sem), final: arred2(v), taxa: t };
      }
      const iva = arred2(v * t / 100);
      return { sem: arred2(v), iva, final: arred2(v + iva), taxa: t };
    },

    novoCusto() {
      this.custoForm = {
        id: null, matricula: this.config.matricula_geral || "GERAL", matriculaManual: false,
        categoria: (this.config.categorias_fixos || [""])[0], descricao: "",
        regime: "isento", taxa: 23, base: "sem", valor: "", dia_vencimento: "1", ativo: true,
        data_inicio: hojeISO(), data_fim: "", aGuardar: false,
      };
      this.categoriaCustoMudou();
    },

    editarCusto(c) {
      const sujeito = Number(c.taxa_iva) > 0;
      this.custoForm = {
        id: c.id, matricula: c.matricula, matriculaManual: true, categoria: c.categoria, descricao: c.descricao || "",
        regime: sujeito ? "sujeito" : "isento", taxa: sujeito ? Number(c.taxa_iva) : 23, base: "sem",
        valor: String(c.valor_sem_iva).replace(".", ","),
        dia_vencimento: String(c.dia_vencimento), ativo: !!c.ativo,
        data_inicio: c.data_inicio || (c.inicio ? c.inicio + "-01" : ""), data_fim: c.data_fim || "", aGuardar: false,
      };
    },

    async guardarCusto() {
      const f = this.custoForm;
      const v = paraNumero(f.valor);
      if (v === null || v < 0) { this.erro(new Error("Indique um valor mensal válido")); return; }
      if (!f.data_inicio) { this.erro(new Error("Indique a data de início")); return; }
      if (f.data_fim && f.data_fim < f.data_inicio) {
        this.erro(new Error("A data de fim não pode ser anterior à data de início")); return;
      }
      const dados = {
        matricula: f.matricula, categoria: f.categoria, descricao: f.descricao,
        dia_vencimento: f.dia_vencimento, ativo: f.ativo, data_inicio: f.data_inicio, data_fim: f.data_fim || null,
      };
      if (f.regime !== "sujeito") Object.assign(dados, { valor_sem_iva: v, taxa_iva: 0 });
      else if (f.base === "com") Object.assign(dados, { valor_final: v, taxa_iva: Number(f.taxa) });
      else Object.assign(dados, { valor_sem_iva: v, taxa_iva: Number(f.taxa) });
      f.aGuardar = true;
      try {
        if (f.id) await api(`/api/custos-fixos/${f.id}`, json("PUT", dados));
        else await api("/api/custos-fixos", json("POST", dados));
        this.custoForm = null;
        this.avisar(f.id ? "Custo fixo atualizado (os meses já lançados mantêm o valor)" : "Custo fixo adicionado");
        await this.carregarCustos();
      } catch (e) { this.erro(e); } finally { f.aGuardar = false; }
    },

    async alternarCusto(c) {
      try {
        await api(`/api/custos-fixos/${c.id}`, json("PUT", { ativo: !c.ativo }));
        await this.carregarCustos();
      } catch (e) { this.erro(e); }
    },

    async apagarCusto(c) {
      if (!confirm(`Apagar o custo fixo "${c.descricao || c.categoria}"? Os meses já lançados ficam em Outros Gastos.`)) return;
      try {
        await api(`/api/custos-fixos/${c.id}`, { method: "DELETE" });
        this.avisar("Custo fixo apagado");
        await this.carregarCustos();
      } catch (e) { this.erro(e); }
    },
}));
