/* KAVENTRA — lógica do frontend (Alpine.js) */
"use strict";

const MESES = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto",
  "Setembro", "Outubro", "Novembro", "Dezembro"];

const TABELAS = {
  gasoleo: {
    nome: "Gasóleo / AdBlue", curto: "Gasóleo", comprovativo: true,
    campos: [
      { campo: "produto", titulo: "Produto", opcoes: "produtos", ajuda: "Gasóleo ou AdBlue." },
      { campo: "km", titulo: "Quilómetros (conta-quilómetros)", tipo: "int", ajuda: "O número que aparece no painel do camião." },
      { campo: "quantidade", titulo: "Litros", tipo: "num", ajuda: "Os litros que estão na fatura." },
      { campo: "fornecedor", titulo: "Fornecedor (posto)", extra: true, ajuda: "Por exemplo: Galp, Repsol, Prio." },
      { campo: "documento_ref", titulo: "Nº da fatura", extra: true, ajuda: "Aparece no topo da fatura (ex.: FT 2026/123)." },
      { campo: "preco_base", titulo: "Preço base (€/L)", tipo: "num4", extra: true },
      { campo: "preco_acordado", titulo: "Preço acordado (€/L)", tipo: "num4", extra: true },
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
      { campo: "descricao", titulo: "O que foi feito", ajuda: "Por exemplo: troca de pneus, revisão dos 100.000 km." },
      { campo: "km", titulo: "Quilómetros (conta-quilómetros)", tipo: "int", ajuda: "O número que aparece no painel do camião." },
      { campo: "fornecedor", titulo: "Fornecedor (oficina)", extra: true, ajuda: "O nome da oficina." },
      { campo: "documento_ref", titulo: "Nº da fatura", extra: true, ajuda: "Aparece no topo da fatura." },
      { campo: "estado_efatura", titulo: "Estado e-Fatura", opcoes: "estados_oficina", extra: true, ajuda: "Se já tem a fatura certa no e-Fatura." },
      { campo: "estado_pagamento", titulo: "Pagamento ao fornecedor", opcoes: "estados_pagamento_despesa", gestao: true, extra: true },
      { campo: "data_vencimento", titulo: "Data de vencimento (vazio = data + 30 dias)", tipo: "date", gestao: true, extra: true },
      { campo: "data_pagamento", titulo: "Data de pagamento (se Pago; vazio = hoje)", tipo: "date", gestao: true, extra: true },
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
      { campo: "cliente", titulo: "Cliente", ajuda: "A empresa a quem fez o serviço." },
      { campo: "descricao", titulo: "Serviço", ajuda: "Por exemplo: transporte Porto–Lisboa." },
      { campo: "num_fatura", titulo: "Nº Fatura", extra: true, ajuda: "O número da fatura emitida." },
      { campo: "prazo_dias", titulo: "Prazo de pagamento (dias)", tipo: "int", extra: true },
      { campo: "data_vencimento", titulo: "Data de vencimento (vazio = data + prazo)", tipo: "date", extra: true },
      { campo: "estado_pagamento", titulo: "Estado do pagamento", opcoes: "estados_pagamento", extra: true },
      { campo: "data_recebimento", titulo: "Data de recebimento (se Paga)", tipo: "date", extra: true },
    ],
    cobranca: true,
    colunas: [
      { campo: "data", titulo: "Data", tipo: "data" }, { campo: "matricula", titulo: "Matrícula" },
      { campo: "cliente", titulo: "Cliente" }, { campo: "num_fatura", titulo: "Nº Fatura" },
      { campo: "descricao", titulo: "Descrição" }, { campo: "valor_sem_iva", titulo: "S/IVA", tipo: "eur" },
      { campo: "valor_final", titulo: "Final", tipo: "eur" },
      { campo: "data_vencimento", titulo: "Vencimento", tipo: "data" }, { campo: "estado_pagamento", titulo: "Pagamento" },
    ],
  },
  outros_gastos: {
    nome: "Outros Gastos", curto: "Outros", comprovativo: true, estados: "estados_outros",
    campos: [
      { campo: "categoria", titulo: "Tipo de gasto", opcoes: "categorias_outros", ajuda: "Portagens, seguro, escritório…" },
      { campo: "descricao", titulo: "Descrição", ajuda: "Uma nota curta para se lembrar do gasto." },
      { campo: "documento_ref", titulo: "Nº da fatura", extra: true, ajuda: "Aparece no topo da fatura." },
      { campo: "estado_efatura", titulo: "Estado e-Fatura", opcoes: "estados_outros", extra: true, ajuda: "Se já tem a fatura certa no e-Fatura." },
      { campo: "estado_pagamento", titulo: "Pagamento ao fornecedor", opcoes: "estados_pagamento_despesa", gestao: true, extra: true },
      { campo: "data_vencimento", titulo: "Data de vencimento (vazio = data + 30 dias)", tipo: "date", gestao: true, extra: true },
      { campo: "data_pagamento", titulo: "Data de pagamento (se Pago; vazio = hoje)", tipo: "date", gestao: true, extra: true },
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
const TIPOS_QR = ["gasoleo", "oficina", "outros_gastos"];
const FILTROS_COBRANCA = [
  { v: "", n: "Todas" }, { v: "Recebidas", n: "Recebidas" }, { v: "A Vencer", n: "A Vencer" }, { v: "Vencidas", n: "Vencidas" },
];
const JSQR_URL = "/static/vendor/jsQR.js";
const TABS_MOTORISTA = [{ id: "meus", nome: "Os meus registos" }];
const TABS = [
  { id: "dashboard", nome: "Resultados", svg: "chart" },
  { id: "despesas", nome: "Despesas", svg: "receipt" },
  { id: "faturacao", nome: "Faturação", svg: "file-text" },
  { id: "frota", nome: "Frota", svg: "truck" },
  { id: "impostos", nome: "Impostos", svg: "landmark" },
];

// v6.14: ícones lineares uniformes (traço 1,75, estilo Lucide), sempre acompanhados de texto. Gerados em JS e sem
// atributo xmlns para o index.html continuar sem qualquer endereço externo.
const ICONES = {
  truck: '<path d="M14 18V6a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2v11a1 1 0 0 0 1 1h2"/><path d="M15 18H9"/><path d="M19 18h2a1 1 0 0 0 1-1v-3.65a1 1 0 0 0-.22-.62l-3.48-4.35A1 1 0 0 0 17.52 8H14"/><circle cx="17" cy="18" r="2"/><circle cx="7" cy="18" r="2"/>',
  fuel: '<path d="M3 22h12"/><path d="M4 9h10"/><path d="M14 22V4a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v18"/><path d="M14 13h2a2 2 0 0 1 2 2v2a2 2 0 0 0 4 0V9.83a2 2 0 0 0-.59-1.42L18 5"/>',
  wrench: '<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>',
  receipt: '<path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z"/><path d="M16 8h-6a2 2 0 1 0 0 4h4a2 2 0 1 1 0 4H8"/><path d="M12 17.5v-11"/>',
  "file-text": '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M10 9H8"/><path d="M16 13H8"/><path d="M16 17H8"/>',
  landmark: '<path d="M3 22h18"/><path d="M6 18v-7"/><path d="M10 18v-7"/><path d="M14 18v-7"/><path d="M18 18v-7"/><path d="M12 2l8 5H4z"/>',
  chart: '<path d="M3 3v16a2 2 0 0 0 2 2h16"/><path d="M18 17V9"/><path d="M13 17V5"/><path d="M8 17v-3"/>',
  upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="M17 8l-5-5-5 5"/><path d="M12 3v12"/>',
  plus: '<path d="M5 12h14"/><path d="M12 5v14"/>',
  settings: '<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/>',
  smartphone: '<rect width="14" height="20" x="5" y="2" rx="2"/><path d="M12 18h.01"/>',
  "log-out": '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="M16 17l5-5-5-5"/><path d="M21 12H9"/>',
  alert: '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
  "chevron-right": '<path d="m9 18 6-6-6-6"/>',
  "chevron-down": '<path d="m6 9 6 6 6-6"/>',
  "arrow-left": '<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/>',
  "check-circle": '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><path d="m9 11 3 3L22 4"/>',
  clock: '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
  trash: '<path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/>',
  pencil: '<path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/><path d="m15 5 4 4"/>',
  copy: '<rect width="14" height="14" x="8" y="8" rx="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>',
  wallet: '<path d="M19 7V4a1 1 0 0 0-1-1H5a2 2 0 0 0 0 4h15a1 1 0 0 1 1 1v4h-3a2 2 0 0 0 0 4h3a1 1 0 0 0 1-1v-2a1 1 0 0 0-1-1"/><path d="M3 5v14a2 2 0 0 0 2 2h15a1 1 0 0 0 1-1v-4"/>',
  "arrow-down-left": '<path d="M17 7 7 17"/><path d="M17 17H7V7"/>',
  "arrow-up-right": '<path d="M7 7h10v10"/><path d="M7 17 17 7"/>',
  x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  qr: '<path d="M3 7V5a2 2 0 0 1 2-2h2"/><path d="M17 3h2a2 2 0 0 1 2 2v2"/><path d="M21 17v2a2 2 0 0 1-2 2h-2"/><path d="M7 21H5a2 2 0 0 1-2-2v-2"/><path d="M7 12h10"/>',
  gauge: '<path d="m12 14 4-4"/><path d="M3.34 19a10 10 0 1 1 17.32 0"/>',
  lock: '<rect width="18" height="11" x="3" y="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
  calendar: '<path d="M8 2v4"/><path d="M16 2v4"/><rect width="18" height="18" x="3" y="4" rx="2"/><path d="M3 10h18"/>',
  shield: '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/>',
  euro: '<path d="M4 10h12"/><path d="M4 14h9"/><path d="M19 6a7.7 7.7 0 0 0-5.2-2A7.9 7.9 0 0 0 6 12c0 4.4 3.5 8 7.8 8 2 0 3.8-.8 5.2-2"/>',
  paperclip: '<path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l8.57-8.57A4 4 0 1 1 18 8.84l-8.59 8.57a2 2 0 0 1-2.83-2.83l8.49-8.48"/>',
  camera: '<path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2.5-3z"/><circle cx="12" cy="13" r="3"/>',
};
function iconeSvg(nome, classe = "w-5 h-5") {
  return `<svg class="${classe}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" ` +
    `stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${ICONES[nome] || ICONES["file-text"]}</svg>`;
}
const PILLS_DESPESAS = [
  { v: "todas", n: "Todas" }, { v: "gasoleo", n: "Gasóleo / AdBlue" }, { v: "oficina", n: "Oficina" },
  { v: "outros", n: "Portagens & Outros" }, { v: "fixos", n: "Custos Fixos Mensais" },
  { v: "falta", n: "⚠️ Faturas em Falta (e-Fatura)" },
];
const ORDEM_TIPOS = ["gasoleo", "oficina", "outros_gastos", "faturacao"];

// Euros como na contabilidade portuguesa: 1.250,00 € (o pt-PT do browser usa espaço e não agrupa 4 dígitos)
const _fmtEurBase = new Intl.NumberFormat("pt-PT", { style: "currency", currency: "EUR", useGrouping: "always" });
const fmtEur = {
  format: (v) => _fmtEurBase.formatToParts(v).map((p) => (p.type === "group" ? "." : p.value)).join(""),
};

// "1.250,50", "450,5", "450.50" -> número (null se vazio ou inválido)
function paraNumero(v) {
  if (v === null || v === undefined) return null;
  let t = String(v).trim().replace(/[\s€]/g, "");
  if (!t) return null;
  if (t.includes(",")) t = t.replace(/\./g, "").replace(",", ".");
  const n = Number(t);
  return Number.isFinite(n) ? n : null;
}
const arred2 = (x) => Math.round((x + (x >= 0 ? 1e-9 : -1e-9)) * 100) / 100;
const fmtNum = new Intl.NumberFormat("pt-PT", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const fmtInt = new Intl.NumberFormat("pt-PT", { maximumFractionDigits: 0 });
const fmt4 = new Intl.NumberFormat("pt-PT", { minimumFractionDigits: 3, maximumFractionDigits: 4 });

let grafico = null; // fora do Alpine para não ser envolvido em Proxy
let graficoEvolucao = null;
const leitor = { stream: null, ativo: false, detetor: null, canvas: null, cameras: [], atual: null }; // câmara do leitor de QR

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

function novoExtrato() {
  return { tipo: "via_verde", destino: "outros_gastos", categoria: "Outros", ficheiro: null, analise: null,
    mapa: {}, atrib: {}, aAnalisar: false, aGravar: false, resultado: null,
    filtro: "todas", limite: 100, lote: { matricula: "", destino: "", categoria: "" } };
}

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

/** Km do conta-quilómetros (igual a calculos.parse_km): "1.712.450", "1 712 450 km" e "150.000" → inteiro */
function lerKm(v) {
  if (v === null || v === undefined) return null;
  if (typeof v === "number") return Math.round(v);
  let s = String(v).replace(/[\s   ]+/g, "").replace(/(quil[oó]metros?|kms?)\.?$/i, "");
  if (!s) return null;
  if (/^\d{1,3}([.,]\d{3})+$/.test(s)) s = s.replace(/[.,]/g, "");
  const n = lerNumero(s);
  return n === null || Number.isNaN(n) ? n : Math.round(n);
}

function arred(v, casas = 2) {
  const f = 10 ** casas;
  return Math.round((v + (v >= 0 ? 1e-9 : -1e-9)) * f) / f;
}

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

// v6.14: escapa texto do utilizador antes de o pôr em x-html (resumo do formulário)
function escHtml(v) {
  return String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

function formVazio(tabela = "gasoleo") {
  chaveKmRef = ""; // formulário novo: volta a pedir a leitura de referência ao PC
  return {
    aberto: false, tabela, id: null, f: {}, modo: "sem_iva", valor: "", taxaModo: "23", taxaManual: "",
    ficheiro: null, preview: null, comprovativoAtual: null, aGuardar: false,
    qr: null, qrInfo: null, planosSel: [],
    kmRef: null, kmRefCarregado: false, forcarKm: false,
    maisOpcoes: false, // v6.14: passo 3 do formulário guiado (recolhido no modo Dia a Dia)
  };
}

// v6.8: limites do conta-quilómetros (iguais aos de app/odometro.py)
const KM_MAXIMO = 3500000;
const KM_SALTO_MAXIMO = 25000;
let chaveKmRef = ""; // última leitura de referência pedida ao servidor (fora do estado reativo)
/** 1701000 → "1.701.000" (como nas mensagens do servidor) */
const kmPontos = (n) => String(Math.round(Number(n))).replace(/\B(?=(\d{3})+(?!\d))/g, ".");

/** Diferença face à leitura anterior e motivo de suspeita (mesmas regras de app/odometro.py). */
function avisoKm(valor, ref) {
  const km = lerKm(valor);
  if (km === null || Number.isNaN(km) || km <= 0) return null;
  const delta = ref ? Math.round(km - ref.km) : null;
  let msg = "";
  if (ref && km < ref.km) {
    msg = `Quilometragem (${kmPontos(km)} km) inferior ao último registo válido (${kmPontos(ref.km)} km).`;
  } else if (ref && delta > KM_SALTO_MAXIMO) {
    msg = `Salto suspeito de quilometragem: de ${kmPontos(ref.km)} km para ${kmPontos(km)} km `
      + `(+${kmPontos(delta)} km). Confirma se digitaste um zero a mais.`;
  } else if (km > KM_MAXIMO) {
    msg = `Quilometragem irrealista: ${kmPontos(km)} km ultrapassa o limite de ${kmPontos(KM_MAXIMO)} km. `
      + "Confirma se digitaste um zero a mais.";
  }
  const deltaTexto = delta === null ? "" : (delta >= 0 ? "+" : "−") + kmPontos(Math.abs(delta)) + " km";
  return { km, delta, deltaTexto, msg, suspeito: !!msg };
}

window.kaventra = function () {
  const hoje = new Date();
  return {
    MESES, TABELAS, FILTROS_COBRANCA, TIPOS_QR,
    tab: "dashboard",
    sessao: { verificada: false, auth_ativa: false, perfil: null },
    login: { password: "", erro: "", aEntrar: false, ver: false, perfis: [], grupo: "motorista", uid: null, outro: false, bloqueio: 0 },
    _bloqueioTimer: null,
    ocupado: {},
    online: navigator.onLine,
    filaItens: [],
    aSincronizar: false,
    aguardaLogin: false,
    meus: [],
    painelMot: { viaturas: [], carregado: false },   // v6.12: Modo Motorista (viaturas, documentos, manutenção)
    fechados: [],   // v6.12: meses fechados para contabilidade [{periodo, fechado_em, fechado_por, nota}]
    // v6.13: identificação da empresa (login, cabeçalho, rodapé), formulário de Definições e painel RGPD
    empresa: lerLocal("kaventra.empresa", { nome: "Rafael Transportes", nif: "" }),
    empresaForm: { nome: "", nif: "", morada: "", alvara: "", aGuardar: false },
    rgpdAberto: false,
    tabAnterior: "dashboard",
    _focoAntes: null,
    acesso: null,
    viaturaForm: null,
    kmEdit: { matricula: null, km: "", forcar: false, ref: null, aGuardar: false },
    ano: hoje.getFullYear(),
    mes: String(hoje.getMonth() + 1),
    anos: [hoje.getFullYear()],
    config: {},
    viaturas: [],
    dash: { kpis: {}, linhas: [], alertas: [], tesouraria: null, alertas_manutencao: [], alertas_contratos: [], evolucao: null },
    lista: { itens: [], total: 0, soma_sem_iva: 0, soma_final: 0 },
    fatResumo: {}, // v6.9: cartões da Faturação com o filtro de matrícula da lista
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
    custos: { itens: [], total_mensal_sem_iva: 0, total_mensal_final: 0 },
    custoForm: null,
    manut: { itens: [], limiar_aviso_km: 2500 },
    manutForm: null,
    desp: { tipo: "todas", itens: [], soma_sem_iva: 0, soma_iva: 0, soma_final: 0, importar: false },
    frota: { nova: false },
    alertasAberto: true,
    abertos: {}, // v6.14: cartões com «Ver detalhes» abertos no modo Dia a Dia (chave → true)
    alertasVer: false, // v6.14: no modo Dia a Dia os alertas ficam numa faixa discreta até serem abertos
    movimentos: [],
    movimento: null,
    extrato: novoExtrato(),
    qr: { aberto: false, estado: "", erro: "", camara: false },
    impostos: { modo: "trimestral", trimestre: null, iva: null, irc: null, iuc: null, cfg: null, docs: null, docsAberto: false, isp: null, ispTrimestre: null },
    aviso: { texto: "", erro: false },
    _avisoTimer: null,

    async iniciar() {
      if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
      window.addEventListener("kaventra-401", () => this.sessaoTerminou());
      window.addEventListener("online", () => { this.online = true; this.sincronizar(); });
      window.addEventListener("offline", () => { this.online = false; });
      // v6.13: Tab / Shift+Tab ficam dentro do diálogo aberto; ao abrir, foco no primeiro campo editável
      window.addEventListener("keydown", (e) => this.prenderTab(e));
      this.$watch("modalTopo()", (atual, anterior) => this.focarModal(atual, anterior));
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
        this.tab = this.ehGestao() ? "dashboard" : "meus";
        if (this.sessao.perfil) this.avisar("Sem ligação ao PC. Os registos ficam guardados no telemóvel.", true);
        else await this.carregarPerfis();
        return;
      }
      if (this.sessao.perfil) await this.entrarNaApp();
      else await this.carregarPerfis();
    },

    // Três perfis: admin (tudo), contabilidade (lê e exporta, importa extratos/SAF-T, confirma e-Fatura e marca faturas
    // pagas; não cria nem apaga registos) e motorista (só lançamento rápido e os seus registos).
    ehAdmin() { return this.sessao.perfil === "admin"; },
    ehContab() { return this.sessao.perfil === "contabilidade"; },
    ehGestao() { return this.ehAdmin() || this.ehContab(); },
    icone(nome, classe) { return iconeSvg(nome, classe); },
    // v6.14: modo de interface por utilizador — «simples» (Dia a Dia, omissão) ou «avancado» (vista completa)
    modoSimples() { return this.sessao.modo_interface !== "avancado"; },
    async mudarModo(modo) {
      const antes = this.sessao.modo_interface || "simples";
      if (modo === antes) return;
      this.sessao.modo_interface = modo; // instantâneo: a vista muda já, o servidor grava em segundo plano
      try {
        await api("/api/utilizadores/me/interface", json("PATCH", { modo_interface: modo }));
        if (this.tab === "dashboard") this.$nextTick(() => { if (grafico) grafico.resize(); if (graficoEvolucao) graficoEvolucao.resize(); });
      } catch (e) {
        this.sessao.modo_interface = antes;
        this.avisar("Não foi possível mudar o modo de visualização: " + (e.message || e), true);
      }
    },
    // Estado e-Fatura e confirmação da contabilidade (linhas e cartões de Despesas)
    classeEfatura(r) { return ["Pedir 2ª Via", "Sem Fatura"].includes(r.estado_efatura) ? "bg-red-100 text-red-700" : "bg-green-100 text-green-800"; },
    podeConfirmar(r) { return this.ehGestao() && (!r.confirmado_por || this.ehAdmin()); },
    classeConfirmado(r) { return r.confirmado_por ? "bg-green-100 text-green-800" : "bg-emerald-700 text-white"; },
    textoConfirmado(r) { return r.confirmado_por ? "✔ Confirmado" : "Confirmar"; },
    perfilTexto() {
      const nome = this.sessao.nome ? " · " + this.sessao.nome : "";
      return ({ admin: "Administrador", contabilidade: "Contabilidade", motorista: "Motorista" }[this.sessao.perfil] || "") + nome;
    },
    abas() { return this.ehGestao() ? TABS : TABS_MOTORISTA; },
    tiposPermitidos() {
      if (this.ehContab()) return [];
      return ORDEM_TIPOS.filter((t) => this.ehAdmin() || TIPOS_MOTORISTA.includes(t));
    },

    async entrarNaApp() {
      try { this.tab = localStorage.getItem("kaventra.tab") || "dashboard"; } catch (_) { /* */ }
      if (!this.abas().some((t) => t.id === this.tab) && !(this.ehAdmin() && this.tab === "definicoes")) this.tab = this.abas()[0].id;
      try {
        this.config = await api("/api/config");
        gravarLocal("kaventra.config", this.config);
        this.definirEmpresa(this.config.empresa);
        await Promise.all([this.carregarViaturas(), this.carregarFechados()]);
        if (this.ehGestao()) {
          this.anos = await api("/api/anos");
          await Promise.all([this.ehAdmin() ? this.carregarDemoEstado() : null, this.carregarPendentes()]);
        }
        await this.abrirTab(this.tab);
      } catch (e) { this.erro(e); }
      this.aguardaLogin = false;
      this.sincronizar();
    },

    // ------------------------------------------------ login
    // Ecrã de login: escolhe-se o utilizador (lista pública id/nome/perfil) e escreve-se só a credencial.
    // O motorista usa PIN (teclado numérico); administrador e contabilidade usam password.
    async carregarPerfis() {
      let perfis;
      try {
        const r = await api("/api/auth/perfis");
        perfis = r.perfis || [];
        gravarLocal("kaventra.perfis", perfis);
        this.definirEmpresa(r.empresa);
      } catch (_) {
        perfis = lerLocal("kaventra.perfis", []); // sem rede: usa a última lista conhecida
      }
      this.login.perfis = perfis;
      const ult = lerLocal("kaventra.ultimoUtilizador", null);
      const lembrado = ult && perfis.find((p) => p.id === ult.id);
      if (lembrado) {
        this.login.grupo = GRUPO_PERFIL[lembrado.perfil];
        this.login.uid = lembrado.id;
        this.login.outro = false;
      } else {
        this.mudarGrupo(perfis.some((p) => p.perfil === "motorista") ? "motorista" : "gestao");
      }
    },

    perfisDoGrupo() { return this.login.perfis.filter((p) => GRUPO_PERFIL[p.perfil] === this.login.grupo); },
    loginMotorista() { return this.login.grupo === "motorista" && !this.login.outro; },
    loginEscolher() { return !this.login.outro && this.login.uid === null && this.perfisDoGrupo().length > 0; },
    loginRotulo() {
      if (this.login.outro) return "Password ou PIN de acesso";
      return this.login.grupo === "motorista" ? "PIN" : "Password";
    },

    mudarGrupo(grupo) {
      this.login.grupo = grupo;
      this.login.password = "";
      this.login.erro = "";
      this.login.ver = false;
      const lista = this.perfisDoGrupo();
      const ult = lerLocal("kaventra.ultimoUtilizador", null);
      const lembrado = ult && lista.find((p) => p.id === ult.id);
      this.login.outro = lista.length === 0; // sem utilizadores na base de dados: só a credencial de arranque (.env)
      this.login.uid = lembrado ? lembrado.id : (lista.length === 1 ? lista[0].id : null);
      this.focarLogin();
    },

    escolherUtilizador(p) {
      this.login.uid = p.id;
      this.login.outro = false;
      this.login.password = "";
      this.login.erro = "";
      this.focarLogin();
    },

    usarOutroAcesso() {
      this.login.uid = null;
      this.login.outro = true;
      this.login.password = "";
      this.login.erro = "";
      this.focarLogin();
    },

    focarLogin() {
      this.$nextTick(() => { const el = document.getElementById("login-credencial"); if (el) el.focus(); });
    },

    bloqueioTexto() {
      const s = this.login.bloqueio;
      return s >= 60 ? `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s` : `${s} s`;
    },

    iniciarBloqueio(segundos) {
      clearInterval(this._bloqueioTimer);
      this.login.bloqueio = Math.max(0, Math.ceil(segundos));
      if (!this.login.bloqueio) return;
      this._bloqueioTimer = setInterval(() => {
        this.login.bloqueio -= 1;
        if (this.login.bloqueio <= 0) {
          this.login.bloqueio = 0;
          this.login.erro = "";
          clearInterval(this._bloqueioTimer);
        }
      }, 1000);
    },

    async entrar() {
      if (this.login.aEntrar || this.login.bloqueio > 0) return; // evita cliques duplos
      if (this.loginEscolher()) { this.login.erro = "Escolha primeiro o utilizador."; return; }
      if (!this.login.password.trim()) { this.login.erro = `Escreva ${this.login.grupo === "motorista" && !this.login.outro ? "o PIN" : "a password"}.`; this.focarLogin(); return; }
      this.login.erro = "";
      this.login.aEntrar = true;
      try {
        const corpo = { password: this.login.password };
        if (!this.login.outro && this.login.uid !== null) corpo.utilizador_id = this.login.uid;
        const r = await api("/api/login", json("POST", corpo));
        this.login.password = "";
        this.login.ver = false;
        this.limparEstado();
        this.sessao = { verificada: true, auth_ativa: r.auth_ativa, perfil: r.perfil, nome: r.nome, modo_interface: r.modo_interface || "simples" };
        gravarLocal("kaventra.perfil", r.perfil);
        if (corpo.utilizador_id !== undefined) gravarLocal("kaventra.ultimoUtilizador", { id: corpo.utilizador_id, nome: r.nome, perfil: r.perfil });
        await this.entrarNaApp();
      } catch (e) {
        this.login.password = "";
        if (e.status === 429 && e.corpo && e.corpo.segundos) {
          this.iniciarBloqueio(e.corpo.segundos); // o aviso com a contagem decrescente substitui a mensagem de erro
          this.login.erro = "";
        } else {
          this.login.erro = e instanceof ErroRede ? "Sem ligação ao PC servidor. Verifique a rede e tente de novo." : e.message;
        }
        this.focarLogin();
      } finally {
        this.login.aEntrar = false;
      }
    },

    // Limpa tudo o que o utilizador anterior viu (evita mostrar dados dele ao próximo a entrar). A fila offline fica.
    limparEstado() {
      invalidarDados();
      if (grafico) { try { grafico.destroy(); } catch (_) { /* */ } grafico = null; }
      if (graficoEvolucao) { try { graficoEvolucao.destroy(); } catch (_) { /* */ } graficoEvolucao = null; }
      this.dash = { kpis: {}, linhas: [], alertas: [], tesouraria: null, alertas_manutencao: [], alertas_contratos: [], evolucao: null };
      this.movimentos = [];
      this.movimento = null;
      this.alertasVer = false;
      this.abertos = {};
      this.kmEdit = { matricula: null, km: "", forcar: false, ref: null, aGuardar: false };
      this.lista = { itens: [], total: 0, soma_sem_iva: 0, soma_final: 0 };
      this.pendentes = { itens: [], total: 0, valor_sem_iva: 0 };
      this.desp = { tipo: "todas", itens: [], soma_sem_iva: 0, soma_iva: 0, soma_final: 0, importar: false };
      this.iuc = { itens: [], resumo: {} };
      this.custos = { itens: [], total_mensal_sem_iva: 0, total_mensal_final: 0 };
      this.manut = { itens: [], limiar_aviso_km: 2500 };
      this.impostos = { modo: "trimestral", trimestre: null, iva: null, irc: null, iuc: null, cfg: null, docs: null, docsAberto: false, isp: null, ispTrimestre: null };
      this.filtros = { matricula: "", q: "", estado: "" };
      this.meus = [];
      this.painelMot = { viaturas: [], carregado: false };
      this.fechados = [];
      this.viaturas = [];
      this.config = {};
      this.acesso = null;
      this.viewer = null;
      this.importacao = null;
      this.viaturaForm = null; this.iucForm = null; this.custoForm = null; this.manutForm = null;
      this.extrato = novoExtrato();
      this.form = formVazio();
      this.frota = { nova: false };
    },

    async sair() {
      if (this.filaItens.length && !confirm("Há registos por sincronizar neste telemóvel. Sair mesmo assim? (Os registos não se perdem.)")) return;
      try { await api("/api/logout", { method: "POST" }); } catch (_) { /* */ }
      gravarLocal("kaventra.perfil", null);
      this.limparEstado();
      this.sessao = { verificada: true, auth_ativa: this.sessao.auth_ativa, perfil: null };
      this.aguardaLogin = this.filaItens.length > 0;
      this.login.password = ""; this.login.erro = "";
      await this.carregarPerfis();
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
    celula(r, c) {
      if (c.campo === "estado_pagamento") {
        if (r.vencida) return `Vencida · ${this.diasAtraso(r.dias_atraso)}`;
        if (r.estado_pagamento === "Paga") return "Recebida" + (r.data_recebimento ? " " + this.dataPT(r.data_recebimento) : "");
        return "A vencer" + (r.data_vencimento ? " " + this.dataPT(r.data_vencimento) : "");
      }
      return this.formatar(r[c.campo], c.tipo);
    },
    diasAtraso(n) { return `${n} dia${n === 1 ? "" : "s"} em atraso`; },
    // v6.12: pagamento de uma despesa a fornecedor (oficina / outros gastos)
    temPagamento(r) { return ["oficina", "outros_gastos"].includes(r._tabela) && !!r.estado_pagamento_atual; },
    textoPagamento(r) {
      if (r.estado_pagamento_atual === "Vencido") return "Vencido · " + this.diasAtraso(r.dias_atraso);
      if (r.estado_pagamento_atual === "Pendente") return "Por pagar" + (r.data_vencimento ? " até " + this.dataPT(r.data_vencimento) : "");
      return "Pago" + (r.data_pagamento ? " " + this.dataPT(r.data_pagamento) : "");
    },
    classePagamento(r) {
      if (r.estado_pagamento_atual === "Vencido") return "bg-red-600 text-white font-bold";
      if (r.estado_pagamento_atual === "Pendente") return "bg-amber-100 text-amber-900";
      return "bg-slate-100 text-slate-600";
    },
    async marcarDespesaPaga(r) {
      return this.comEstado("pagd" + r._tabela + r.id, async () => {
        try {
          await api(`/api/registos/${r._tabela}/${r.id}/pagar`, json("POST", { data_pagamento: hojeISO() }));
          this.avisar(`Despesa marcada como paga (${this.dataPT(hojeISO())})`);
          await this.carregarDespesas();
        } catch (e) { this.erro(e); }
      });
    },
    fluxo() { return this.dash.fluxo_caixa || {}; },
    classeEstado(campo, v, r) {
      if (campo === "estado_pagamento") {
        if (r && r.vencida) return "inline-block rounded-full px-2 py-0.5 text-xs font-bold bg-red-600 text-white whitespace-nowrap";
        if (v === "Paga") return "inline-block rounded-full px-2 py-0.5 text-xs bg-green-100 text-green-800 whitespace-nowrap";
        return "inline-block rounded-full px-2 py-0.5 text-xs bg-amber-100 text-amber-900 whitespace-nowrap";
      }
      if (campo !== "estado_efatura") return "";
      if (v === "Sem Fatura") return "text-red-700 font-semibold";
      if (v === "Pedir 2ª Via") return "text-amber-700 font-semibold";
      return "text-slate-600";
    },
    periodoTexto() { return this.mes ? `${MESES[Number(this.mes) - 1]} ${this.ano}` : `Ano Completo ${this.ano}`; },
    urlContabilidade() { return `/api/exportar/contabilidade?ano=${this.ano}` + (this.mes ? `&mes=${this.mes}` : ""); },
    urlExcel() { return `/api/exportar/excel?ano=${this.ano}` + (this.mes ? `&mes=${this.mes}` : ""); },
    paramsPeriodo() { const p = new URLSearchParams({ ano: this.ano }); if (this.mes) p.set("mes", this.mes); return p; },
    avisar(texto, erro = false) {
      this.aviso = { texto, erro };
      clearTimeout(this._avisoTimer);
      this._avisoTimer = setTimeout(() => (this.aviso.texto = ""), erro ? 6000 : 4000);
    },
    erro(e) { this.avisar(e.message || String(e), true); },

    viaturasPara(tabela, incluirInativas = false) {
      return this.viaturas.filter((v) =>
        (incluirInativas || v.ativa) && (!v.geral || tabela === "outros_gastos" || tabela === "faturacao" || tabela === undefined));
    },

    // ------------------------------------------------ navegação e carregamentos
    async abrirTab(id) {
      if (!this.abas().some((t) => t.id === id) && !(this.ehAdmin() && id === "definicoes")) id = this.abas()[0].id;
      if (id !== this.tab) this.filtros = { matricula: "", q: "", estado: "" };
      if (id === "definicoes" && this.tab !== "definicoes") this.tabAnterior = this.tab;
      this.tab = id;
      try { localStorage.setItem("kaventra.tab", id); } catch (_) { /* */ }
      try {
        if (id === "dashboard") {
          await seDesatualizado("dashboard:" + this.paramsPeriodo(), () => this.carregarDashboard());
          this.$nextTick(() => { if (grafico) grafico.resize(); if (graficoEvolucao) graficoEvolucao.resize(); });
        } else if (id === "despesas") await this.carregarDespesas();
        else if (id === "faturacao") await this.carregarLista();
        else if (id === "frota") {
          await Promise.all([seDesatualizado("viaturas", () => this.carregarViaturas()),
            seDesatualizado("iuc:" + this.iucAno, () => this.carregarIuc()),
            seDesatualizado("manutencao", () => this.carregarManutencao())]);
        } else if (id === "definicoes") {
          await Promise.all([seDesatualizado("viaturas", () => this.carregarViaturas()),
            seDesatualizado("demo", () => this.carregarDemoEstado())]);
        } else if (id === "meus") await Promise.all([this.carregarMeus(), this.carregarPainelMotorista()]);
        else if (id === "impostos") await seDesatualizado("impostos:" + this.paramsPeriodo(), () => this.carregarImpostos());
      } catch (e) { this.erro(e); }
    },

    async periodoMudou() { this.impostos.trimestre = null; this.impostos.ispTrimestre = null; invalidarDados(); await this.abrirTab(this.tab); },

    async recarregarTudo() {
      invalidarDados();
      if (!this.ehGestao()) {
        await Promise.all([this.carregarViaturas(), this.carregarMeus(), this.carregarFechados(), this.carregarPainelMotorista()]);
        return;
      }
      await Promise.all([this.carregarViaturas(), this.carregarPendentes(), this.carregarFechados(), this.ehAdmin() ? this.carregarDemoEstado() : null,
        api("/api/anos").then((a) => (this.anos = a))]);
      await this.abrirTab(this.tab);
    },

    async carregarViaturas() {
      this.viaturas = await api("/api/viaturas");
      gravarLocal("kaventra.viaturas", this.viaturas.map(({ matricula, descricao, ativa, geral }) => ({ matricula, descricao, ativa, geral })));
    },
    async carregarMeus() { this.meus = await api("/api/meus-registos?limite=10"); },   // v6.12: os últimos 10
    // ------------------------------------------------ v6.12: Modo Motorista
    async carregarPainelMotorista() {
      try { this.painelMot = { ...(await api("/api/motorista/painel")), carregado: true }; }
      catch (e) { if (!(e instanceof ErroRede)) throw e; }   // offline: mantém o último painel
    },
    abrirKmMotorista(m) {
      const v = this.painelMot.viaturas.find((x) => x.matricula === m) || this.painelMot.viaturas[0];
      if (!v) return this.avisar("Não tem viaturas atribuídas. Fale com o administrador.", true);
      this.abrirKmEdit(v);
      this.kmEdit.motorista = true;
    },
    mudarViaturaKm(m) { this.abrirKmMotorista(m); },
    classeEstadoViatura(v) {
      return { alerta: "border-red-500 bg-red-50", aviso: "border-amber-400 bg-amber-50" }[v.estado] || "border-emerald-400 bg-white";
    },
    textoEstadoViatura(v) { return { alerta: "⛔ Atenção", aviso: "⚠ Em breve" }[v.estado] || "✓ Tudo em dia"; },
    classeDocumento(d) {
      return { caducado: "bg-red-600 text-white", a_expirar: "bg-amber-200 text-amber-900", em_dia: "bg-emerald-100 text-emerald-800" }[d.estado]
        || "bg-slate-100 text-slate-600";
    },
    textoManutencao(p) {
      if (p.km_restantes == null) return "sem leitura de km";
      return p.km_restantes <= 0 ? `em atraso ${this.kmFmt(-p.km_restantes)}` : `faltam ${this.kmFmt(p.km_restantes)}`;
    },
    // ------------------------------------------------ v6.12: meses fechados para contabilidade
    async carregarFechados() {
      try { this.fechados = await api("/api/periodos-fechados"); }
      catch (e) { if (!(e instanceof ErroRede)) throw e; }   // offline: mantém a lista anterior
    },
    periodoDe(ano, mes) { return `${ano}-${String(mes).padStart(2, "0")}`; },
    periodoCabecalho() { return this.mes ? this.periodoDe(this.ano, this.mes) : null; },
    mesFechado(p) { return !!p && this.fechados.some((f) => f.periodo === p); },
    infoFechado(p) { return this.fechados.find((f) => f.periodo === p) || null; },
    periodoFecho() { return this.periodoDe(this.ano, this.mesBaseIva()); },
    textoPeriodo(p) { return p ? `${MESES[Number(p.slice(5, 7)) - 1]} ${p.slice(0, 4)}` : ""; },
    async fecharMes() {
      const p = this.periodoFecho();
      if (!confirm(`Fechar ${this.textoPeriodo(p)} para contabilidade?\n\nDepois de fechado, ninguém pode criar, editar, apagar nem importar registos com data nesse mês até ser reaberto.`)) return;
      return this.comEstado("fecho", async () => {
        try {
          await api("/api/periodos-fechados", json("POST", { periodo: p }));
          await this.carregarFechados();
          this.avisar(`🔒 ${this.textoPeriodo(p)} fechado para contabilidade`);
        } catch (e) { this.erro(e); }
      });
    },
    async reabrirMes() {
      const p = this.periodoFecho();
      if (!confirm(`Reabrir ${this.textoPeriodo(p)}? Os registos desse mês voltam a poder ser alterados.`)) return;
      return this.comEstado("fecho", async () => {
        try {
          await api(`/api/periodos-fechados/${p}`, { method: "DELETE" });
          await this.carregarFechados();
          this.avisar(`${this.textoPeriodo(p)} reaberto`);
        } catch (e) { this.erro(e); }
      });
    },
    async carregarDemoEstado() { this.demo = await api("/api/demo"); },

    async carregarDashboard() {
      const [dash] = await Promise.all([api("/api/dashboard?" + this.paramsPeriodo()),
        this.carregarMovimentos().catch((e) => { console.warn("Últimos movimentos indisponíveis", e); this.movimentos = []; })]);
      this.dash = dash;
      if (this.dash.custos_fixos_gerados) this.avisar(`${this.dash.custos_fixos_gerados} custo(s) fixo(s) lançado(s) automaticamente em Outros Gastos`);
      this.$nextTick(() => {
        this.desenharGrafico(); this.desenharEvolucao();
        if (this.tab === "dashboard") { if (grafico) grafico.resize(); if (graficoEvolucao) graficoEvolucao.resize(); }
      });
    },

    // Evolução anual: 12 meses do ano escolhido (S/IVA), independente do filtro de mês
    desenharEvolucao() {
      const canvas = document.getElementById("grafico-evolucao");
      const ev = this.dash.evolucao;
      if (!canvas || !ev || typeof Chart === "undefined") return;
      const meses = ev.meses || [];
      const dados = {
        labels: meses.map((m) => MESES[m.mes - 1].slice(0, 3)),
        datasets: [
          { type: "bar", label: "Faturação", data: meses.map((m) => m.faturacao), backgroundColor: "#2563eb", order: 2 },
          { type: "bar", label: "Total Despesas", data: meses.map((m) => m.despesas), backgroundColor: "#f97316", order: 2 },
          { type: "line", label: "Resultado Líquido", data: meses.map((m) => m.resultado), borderColor: "#16a34a",
            backgroundColor: "#16a34a", tension: 0.25, pointRadius: 3, order: 1 },
        ],
      };
      if (graficoEvolucao) { graficoEvolucao.data = dados; graficoEvolucao.update(); return; }
      graficoEvolucao = new Chart(canvas, {
        data: dados,
        options: {
          responsive: true, maintainAspectRatio: false,
          interaction: { mode: "index", intersect: false },
          plugins: { tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${fmtEur.format(c.raw)}` } } },
          scales: { y: { ticks: { callback: (v) => fmtEur.format(v) } } },
        },
      });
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
      const pedidos = [api(`/api/registos/${this.tab}?` + p)];
      if (this.tab === "faturacao") {
        const r = this.paramsPeriodo();
        if (this.filtros.matricula) r.set("matricula", this.filtros.matricula);
        pedidos.push(api("/api/faturacao/resumo?" + r).then((x) => (this.fatResumo = x)));
      }
      [this.lista] = await Promise.all(pedidos);
    },

    /** Barra/cartões de tesouraria: do Dashboard (sem argumento) ou do resumo filtrado da Faturação. */
    tesouraria(fonte) {
      const t = fonte || this.dash.tesouraria || {};
      const total = (t.recebido || 0) + (t.por_receber || 0) + (t.vencidas || 0);
      const pct = (v) => (total > 0 ? Math.max(0, (v || 0) / total * 100) : 0);
      return { ...t, total, p_recebido: pct(t.recebido), p_por_receber: pct(t.por_receber), p_vencidas: pct(t.vencidas) };
    },

    async verVencidas() {
      this.filtros = { matricula: "", q: "", estado: "Vencidas" };
      this.tab = "faturacao";
      try { localStorage.setItem("kaventra.tab", "faturacao"); } catch (_) { /* */ }
      try { await this.carregarLista(); } catch (e) { this.erro(e); }
    },

    // Estado "a trabalhar" por ação: desativa o botão (sem cliques duplos) e mostra o indicador de progresso
    async comEstado(chave, fn) {
      if (this.ocupado[chave]) return undefined;
      this.ocupado[chave] = true;
      try { return await fn(); } finally { this.ocupado[chave] = false; }
    },

    async marcarPaga(r) {
      return this.comEstado("paga" + r.id, async () => {
        try {
          await api(`/api/faturacao/${r.id}/pagar`, json("POST", { data_recebimento: hojeISO() }));
          this.avisar(`Fatura ${r.num_fatura || ""} marcada como recebida (${this.dataPT(hojeISO())})`);
          await this.carregarLista();
        } catch (e) { this.erro(e); }
      });
    },

    async pagarTodas() {
      const mat = this.filtros.matricula ? ` da viatura ${this.filtros.matricula}` : "";
      if (!confirm(`Marcar como PAGAS todas as faturas pendentes e vencidas${mat} de ${this.periodoTexto()}?\n\n`
        + "Fica registado no registo de auditoria. Cada fatura pode ser reposta individualmente.")) return;
      return this.comEstado("pagarTodas", async () => {
        try {
          const r = await api("/api/faturacao/pagar-todas", json("POST", {
            ano: this.ano, mes: this.mes || null, matricula: this.filtros.matricula || null }));
          this.avisar(r.marcadas ? `${r.marcadas} fatura(s) marcada(s) como paga(s) · ${this.eur(r.valor_total)}`
                                 : "Nenhuma fatura pendente ou vencida neste período.");
          await this.carregarLista();
        } catch (e) { this.erro(e); }
      });
    },

    async carregarPendentes() {
      const p = this.filtros.matricula && this.tab === "despesas" ? "?matricula=" + encodeURIComponent(this.filtros.matricula) : "";
      this.pendentes = await api("/api/efatura/pendentes" + p);
    },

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
      if (ativas.length === 1) f.matricula = ativas[0].matricula;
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
        if (r.enviados) this.avisar("Registo guardado com sucesso");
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

    // Registos guardados no telemóvel que só seguem depois de um novo início de sessão
    registosEmEspera() {
      return this.filaItens.length && (!this.sessao.perfil || this.aguardaLogin) ? this.filaItens.length : 0;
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
    // ------------------------------------------------ v6.14: modo Dia a Dia (atalhos e últimos movimentos)
    atalhos() {
      const t = this.tiposPermitidos();
      const lista = [];
      if (t.includes("gasoleo")) lista.push({ id: "gasoleo", nome: "Registar Gasóleo", sub: "Abastecimento e quilómetros", svg: "fuel", cor: "bg-blue-50 text-blue-700" });
      if (t.includes("oficina")) lista.push({ id: "oficina", nome: "Registar Oficina", sub: "Reparação ou revisão", svg: "wrench", cor: "bg-slate-100 text-slate-700" });
      if (t.includes("faturacao")) lista.push({ id: "faturacao", nome: "Emitir Fatura", sub: "Serviço feito a um cliente", svg: "file-text", cor: "bg-green-50 text-green-700" });
      if (this.ehGestao()) lista.push({ id: "importar", nome: "Carregar Ficheiro", sub: "Extrato, Via Verde ou e-Fatura", svg: "upload", cor: "bg-slate-100 text-slate-700" });
      return lista;
    },
    usarAtalho(id) { return id === "importar" ? this.irImportar() : this.novo(id); },
    async carregarMovimentos() {
      const tabelas = ["gasoleo", "oficina", "outros_gastos", "faturacao"];
      const p = this.paramsPeriodo();
      const listas = await Promise.all(tabelas.map((t) => api(`/api/registos/${t}?` + p)));
      const itens = [];
      listas.forEach((l, n) => (l.itens || []).forEach((r) => itens.push({ ...r, _tabela: tabelas[n] })));
      itens.sort((a, b) => String(b.data).localeCompare(String(a.data)) || b.id - a.id);
      this.movimentos = itens.slice(0, 12);
    },
    dataLegivel(iso) {
      if (!iso) return "";
      const d = new Date(String(iso).slice(0, 10) + "T00:00:00");
      if (isNaN(d)) return this.dataPT(iso);
      const hoje = new Date(); hoje.setHours(0, 0, 0, 0);
      const dias = Math.round((hoje - d) / 86400000);
      if (dias === 0) return "Hoje";
      if (dias === 1) return "Ontem";
      const opcoes = { day: "numeric", month: "long" };
      if (d.getFullYear() !== hoje.getFullYear()) opcoes.year = "numeric";
      return d.toLocaleDateString("pt-PT", opcoes);
    },
    matriculaTexto(m) { return m === "GERAL" ? "Geral" : m || ""; },
    tituloMovimento(m) {
      const mat = this.matriculaTexto(m.matricula);
      if (m._tabela === "gasoleo") return `${m.produto && m.produto !== "Gasóleo" ? m.produto : "Gasóleo"} · ${mat}`;
      if (m._tabela === "oficina") return `Oficina · ${mat}`;
      if (m._tabela === "faturacao") return `Fatura · ${m.cliente || mat}`;
      return `${m.categoria || "Outros gastos"} · ${mat}`;
    },
    subMovimento(m) {
      if (m._tabela === "faturacao") return m.cliente ? this.matriculaTexto(m.matricula) : "";
      return m.fornecedor || (m._tabela === "outros_gastos" ? "" : m.descricao) || "";
    },
    iconeMovimento(m) { return { gasoleo: "fuel", oficina: "wrench", faturacao: "file-text" }[m._tabela] || "receipt"; },
    corMovimento(m) {
      if (m._tabela === "faturacao") return "bg-green-50 text-green-700";
      if (m._tabela === "gasoleo") return "bg-blue-50 text-blue-700";
      return "bg-slate-100 text-slate-700";
    },
    // Etiqueta única e legível: âmbar = falta fazer algo; vermelho = atraso real; verde = tudo certo
    etiquetaMovimento(m) {
      const verde = "bg-green-100 text-green-800", ambar = "bg-amber-100 text-amber-900", vermelho = "bg-red-100 text-red-800";
      if (m._tabela === "faturacao") {
        if (m.estado_pagamento === "Paga") return { texto: "Paga", classe: verde };
        if (m.vencida) return { texto: "Em atraso", classe: vermelho };
        return { texto: "Por receber", classe: ambar };
      }
      if (["Pedir 2ª Via", "Sem Fatura"].includes(m.estado_efatura)) return { texto: "Falta fatura", classe: ambar };
      if (m.estado_pagamento_atual === "Vencido") return { texto: "Pagamento em atraso", classe: vermelho };
      if (m.estado_pagamento_atual === "Pendente") return { texto: "Por pagar", classe: ambar };
      if (m.confirmado_por || m.estado_efatura === "Confirmada e-Fatura" || m.estado_efatura === "Isento IVA") return { texto: "Confirmada", classe: verde };
      return { texto: "Registada", classe: "bg-slate-100 text-slate-700" };
    },
    detalhesMovimento(m) {
      const linhas = [
        ["Camião", this.matriculaTexto(m.matricula)],
        ["Data", this.dataPT(String(m.data || "").slice(0, 10))],
        [m._tabela === "faturacao" ? "Cliente" : "Fornecedor", m._tabela === "faturacao" ? m.cliente : m.fornecedor],
        ["Categoria", m.categoria],
        ["Descrição", m.descricao],
        ["Produto", m._tabela === "gasoleo" ? m.produto : ""],
        ["Litros", m.quantidade ? this.num(m.quantidade) + " L" : ""],
        ["Quilómetros", m.km ? this.kmFmt(m.km) : ""],
        ["Nº do documento", m.documento_ref || m.num_fatura],
        ["Taxa de IVA", m.taxa_iva !== null && m.taxa_iva !== undefined ? this.num(m.taxa_iva) + " %" : ""],
        ["Fatura (e-Fatura)", m.estado_efatura],
        ["Pagamento", m._tabela === "faturacao" ? this.celula(m, { campo: "estado_pagamento" }) : (this.temPagamento(m) ? this.textoPagamento(m) : "")],
        ["Registado por", m.registado_por],
        ["Confirmado por", m.confirmado_por],
      ];
      return linhas.filter((l) => l[1] !== null && l[1] !== undefined && String(l[1]).trim() !== "");
    },
    abrirMovimento(m) { this.movimento = m; },
    editarMovimento() {
      const m = this.movimento;
      this.movimento = null;
      if (m) this.editar(m._tabela, m);
    },
    async apagarMovimento() {
      const m = this.movimento;
      if (m && await this.apagar(m._tabela, m)) this.movimento = null;
    },

    async irImportar() {
      this.desp.importar = true;
      await this.abrirTab("despesas");
    },
    async carregarDespesas() {
      const t = this.desp.tipo;
      if (t === "falta") { await this.carregarPendentes(); return; }
      if (t === "fixos") await this.carregarCustos();
      const tabelas = { todas: ["gasoleo", "oficina", "outros_gastos"], gasoleo: ["gasoleo"], oficina: ["oficina"],
        outros: ["outros_gastos"], fixos: ["outros_gastos"] }[t] || ["gasoleo", "oficina", "outros_gastos"];
      const p = this.paramsPeriodo();
      for (const k of ["matricula", "q"]) if (this.filtros[k]) p.set(k, this.filtros[k]);
      // v6.9: a contagem de «Faturas em Falta» acompanha o filtro de matrícula também nas outras pills
      const [listas] = await Promise.all([Promise.all(tabelas.map((tb) => api(`/api/registos/${tb}?` + p))),
        this.carregarPendentes().catch(() => {})]);
      let itens = [];
      listas.forEach((l, n) => l.itens.forEach((r) => itens.push({ ...r, _tabela: tabelas[n] })));
      if (t === "outros") itens = itens.filter((r) => !this.categoriaFixa(r.categoria));
      if (t === "fixos") itens = itens.filter((r) => this.categoriaFixa(r.categoria));
      itens.sort((a, b) => String(b.data).localeCompare(String(a.data)) || b.id - a.id);
      const soma = (f) => Math.round(itens.reduce((acc, r) => acc + (f(r) || 0), 0) * 100) / 100;
      this.desp = { ...this.desp, itens, soma_sem_iva: soma((r) => r.valor_sem_iva), soma_final: soma((r) => r.valor_final),
        soma_iva: soma((r) => this.ivaDespesa(r)) };
    },
    ivaDespesa(r) {
      if (r.valor_iva !== null && r.valor_iva !== undefined) return r.valor_iva;
      return Math.round(((r.valor_final || 0) - (r.valor_sem_iva || 0)) * 100) / 100;
    },
    etiquetaDespesa(r) {
      if (r._tabela === "gasoleo") return { nome: "Gasóleo", classe: "bg-orange-100 text-orange-800" };
      if (r._tabela === "oficina") return { nome: "Oficina", classe: "bg-blue-100 text-blue-800" };
      if (this.categoriaFixa(r.categoria)) return { nome: "Custo fixo", classe: "bg-purple-100 text-purple-800" };
      return { nome: "Outros", classe: "bg-slate-200 text-slate-700" };
    },

    // Tabelas de duas linhas (v6.3): linha principal, sublinha técnica e totais das linhas visíveis
    principalDespesa(r) {
      if (r._tabela === "gasoleo") return [r.fornecedor, r.produto].filter(Boolean).join(" · ") || "Gasóleo";
      if (r._tabela === "oficina") return r.fornecedor || r.descricao || "Oficina";
      return r.descricao || r.categoria || "Outros";
    },
    precoLitro(r) {
      return r.quantidade > 0 && r.valor_sem_iva != null ? fmt4.format(r.valor_sem_iva / r.quantidade) + " €/L" : "";
    },
    subDespesa(r) {
      const partes = [];
      if (r.documento_ref) partes.push(r.documento_ref);
      if (r._tabela === "gasoleo") {
        if (r.quantidade) partes.push(fmtNum.format(r.quantidade) + " L");
        const pl = this.precoLitro(r);
        if (pl) partes.push(pl);
        if (r.km) partes.push(fmtInt.format(r.km) + " km");
      } else if (r._tabela === "oficina") {
        if (r.fornecedor && r.descricao) partes.push(r.descricao);
      } else if (r.descricao && r.categoria) {
        partes.push(r.categoria);
      }
      return partes.join(" · ");
    },
    totaisLinhas(itens) {
      const s = (f) => Math.round((itens || []).reduce((acc, r) => acc + (Number(f(r)) || 0), 0) * 100) / 100;
      return { sem: s((r) => r.valor_sem_iva), iva: s((r) => this.ivaDespesa(r)), final: s((r) => r.valor_final) };
    },
    estadoPagamentoTexto(r) { return this.celula(r, { campo: "estado_pagamento" }); },

    // ------------------------------------------------ alertas unificados (Resultados)
    alertasUnif() {
      const prazos = (this.dash.alertas || []).length;
      const manut = (this.dash.alertas_manutencao || []).length;
      const venc = (this.dash.tesouraria || {}).n_vencidas || 0;
      const contr = (this.dash.alertas_contratos || []).length;
      const partes = [];
      if (prazos) partes.push(`${prazos} prazo(s) legal(is)`);
      if (manut) partes.push(`${manut} manutenção(ões)`);
      if (contr) partes.push(`${contr} contrato(s) a terminar`);
      if (venc) partes.push(`${venc} fatura(s) vencida(s)`);
      return { total: prazos + manut + contr + venc, resumo: partes.join(" · ") };
    },
    textoContrato(c) {
      if (c.dias < 0) return `terminou há ${-c.dias} dia(s)`;
      if (c.dias === 0) return "termina hoje";
      return `termina em ${c.dias} dia(s)`;
    },

    // ------------------------------------------------ frota (cartões por matrícula)
    frotaViaturas() { return this.viaturas.filter((v) => !v.geral); },
    prazosViatura(v) {
      return this.PRAZOS.map((p) => {
        const val = v[p.campo];
        if (!val) return { ...p, texto: "—", estado: "Sem data", classe: "bg-slate-100 text-slate-600" };
        const dias = Math.round((new Date(val) - new Date(hojeISO())) / 86400000);
        const classe = dias < 0 ? "bg-red-100 text-red-800" : dias <= 30 ? "bg-amber-100 text-amber-900" : "bg-green-50 text-green-800";
        return { ...p, texto: this.dataPT(val), estado: this.textoAlerta({ dias }), classe };
      });
    },
    // v6.14: «Ver detalhes» — no modo Avançado está sempre tudo visível
    verDetalhes(k) { return !this.modoSimples() || !!this.abertos[k]; },
    alternarDetalhes(k) { this.abertos = { ...this.abertos, [k]: !this.abertos[k] }; },
    revisaoViatura(v) {
      const planos = this.planosDaMatricula(v.matricula);
      if (!planos.length) return { texto: "Sem plano de revisão", classe: "bg-slate-100 text-slate-700" };
      const p = planos.reduce((a, b) => (b.km_restantes < a.km_restantes ? b : a));
      const km = fmtInt.format(Math.abs(p.km_restantes));
      if (p.km_restantes <= 0) return { texto: `${p.tipo_servico}: em atraso ${km} km`, classe: "bg-red-50 text-red-800" };
      if (p.alerta === "urgente" || p.alerta === "aviso") return { texto: `${p.tipo_servico}: faltam ${km} km`, classe: "bg-amber-50 text-amber-900" };
      return { texto: `Revisão em dia · faltam ${km} km`, classe: "bg-green-50 text-green-800" };
    },
    etiquetasViatura(v) {
      const curtos = { validade_ipo: "IPO", validade_seguro: "Seguro", validade_tacografo: "Tacógrafo" };
      return this.prazosViatura(v).filter((p) => curtos[p.campo]).map((p) => ({
        ...p, curto: curtos[p.campo], estadoCurto: p.estado === "Sem data" ? "sem data" : p.estado === "Em dia" ? "em dia" : p.estado.toLowerCase(),
      }));
    },
    iucDaViatura(m) { return (this.iuc.itens || []).filter((i) => i.matricula === m); },
    planosDaMatricula(m) { return (this.manut.itens || []).filter((p) => p.matricula === m); },
    progressoManut(p) {
      if (!p.intervalo_km) return 0;
      return Math.max(0, Math.min(100, Math.round((1 - p.km_restantes / p.intervalo_km) * 100)));
    },
    corBarraManut(p) {
      return p.alerta === "urgente" ? "bg-red-600" : p.alerta === "aviso" ? "bg-amber-500" : "bg-green-600";
    },

    // ------------------------------------------------ prazos das viaturas
    PILLS_DESPESAS,
    PRAZOS: [
      { campo: "validade_seguro", nome: "Seguro" }, { campo: "validade_ipo", nome: "Inspeção (IPO)" },
      { campo: "validade_iuc", nome: "IUC" }, { campo: "validade_tacografo", nome: "Tacógrafo" },
      { campo: "validade_licenca", nome: "Licença / Alvará" },
    ],
    // v6.12: o mesmo texto no cartão da Frota, nos alertas e no Modo Motorista
    textoAlerta(a) {
      if (a.dias < 0) return `Caducado há ${-a.dias} dia(s)`;
      if (a.dias === 0) return "Expira hoje";
      if (a.dias <= 30) return `Expira em ${a.dias} dia(s)`;
      return "Em dia";
    },
    kmFmt(v) { return v === null || v === undefined ? "—" : kmPontos(v) + " km"; },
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
        return true;
      } catch (e) { this.erro(e); return false; }
    },

    // Motorista: corrige/apaga os seus próprios registos nas primeiras 24 h (o servidor confirma dono, prazo e e-Fatura)
    async corrigirMeu(r) {
      try {
        const reg = await api(`/api/registos/${r.tabela}/${r.id}`);
        this.editar(r.tabela, reg);
      } catch (e) { this.erro(e); await this.carregarMeus().catch(() => {}); }
    },

    // Contabilidade: só altera o estado e-Fatura (nunca os valores S/IVA)
    async mudarEstadoEfatura(r, tabela, estado) {
      if (!estado || estado === r.estado_efatura) return;
      try {
        await api(`/api/registos/${tabela}/${r.id}`, json("PUT", { estado_efatura: estado }));
        this.avisar("Estado e-Fatura atualizado");
      } catch (e) { this.erro(e); }
      await this.recarregarTudo();
    },
    // Conferência do registo (bloqueia a correção pelo motorista); admin e contabilidade confirmam, só o admin repõe
    async alternarConfirmacao(r) {
      return this.comEstado("conf" + r._tabela + r.id, async () => {
        try {
          const confirmar = !r.confirmado_por;
          await api(`/api/registos/${r._tabela}/${r.id}/confirmar`, { method: confirmar ? "POST" : "DELETE" });
          this.avisar(confirmar ? "Registo confirmado" : "Confirmação retirada");
          await this.recarregarTudo();
        } catch (e) { this.erro(e); }
      });
    },
    estadosEfatura(tabela) { return this.config[tabela === "oficina" ? "estados_oficina" : "estados_outros"] || []; },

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
    // O período do IVA acompanha SEMPRE o seletor Ano/Mês do cabeçalho: no regime mensal é o mês escolhido,
    // no trimestral é o trimestre desse mês (ou o escolhido nos botões, até o cabeçalho voltar a mudar).
    // Sem mês no cabeçalho usa-se o mês atual (ano corrente) ou dezembro (anos passados).
    mesBaseIva() {
      if (this.mes) return Number(this.mes);
      const h = new Date();
      return Number(this.ano) === h.getFullYear() ? h.getMonth() + 1 : 12;
    },
    trimestreIva() { return this.impostos.trimestre || Math.ceil(this.mesBaseIva() / 3); },
    ivaMensal() { return this.impostos.modo === "mensal"; },
    periodoImpostosTexto() {
      if (this.ivaMensal()) return `${MESES[this.mesBaseIva() - 1]} ${this.ano}`;
      return `${this.trimestreIva()}.º Trimestre ${this.ano}`;
    },
    trimestresIva() {
      return [["1.º Trimestre", "Jan–Mar"], ["2.º Trimestre", "Abr–Jun"], ["3.º Trimestre", "Jul–Set"], ["4.º Trimestre", "Out–Dez"]]
        .map(([nome, meses], i) => ({ t: i + 1, nome, meses }));
    },
    prazoIvaTexto() {
      const p = this.impostos.iva && this.impostos.iva.prazo;
      if (!p) return "";
      const d = p.dias;
      const quando = d < 0 ? `em atraso há ${-d} dia${d === -1 ? "" : "s"}` : d === 0 ? "termina hoje" : `faltam ${d} dia${d === 1 ? "" : "s"}`;
      return `${this.dataPT(p.data_limite)} (${quando})`;
    },

    async mudarMesImpostos() { await this.periodoMudou(); },
    async escolherTrimestre(t) {
      this.impostos.trimestre = t;
      await this.carregarImpostos().catch((e) => this.erro(e));
    },
    async mudarRegimeIva(regime) {
      if (!this.ehAdmin() || regime === this.impostos.modo) return;
      try {
        await api("/api/impostos/config", json("PUT", { regime_iva: regime }));
        this.impostos.trimestre = null;
        this.avisar(regime === "mensal" ? "Regime de IVA mensal guardado" : "Regime de IVA trimestral guardado");
        await this.carregarImpostos();
      } catch (e) { this.erro(e); }
    },

    async carregarImpostos() {
      const seq = (this._impSeq = (this._impSeq || 0) + 1);
      const cfg = await api("/api/impostos/config");
      this.impostos.modo = cfg.regime_iva === "mensal" ? "mensal" : "trimestral";
      const p = new URLSearchParams({ ano: this.ano });
      p.set(this.ivaMensal() ? "mes" : "trimestre", this.ivaMensal() ? this.mesBaseIva() : this.trimestreIva());
      const [iva, irc, iuc, isp] = await Promise.all([
        api("/api/impostos/iva?" + p), api(`/api/impostos/irc?ano=${this.ano}`), api(`/api/iuc?ano=${this.ano}`),
        api(`/api/relatorios/isp-trimestral?ano=${this.ano}&trimestre=${this.trimestreIsp()}`),
      ]);
      if (seq !== this._impSeq) return;   // resposta de um pedido antigo (o período já mudou)
      this.impostos.iva = iva;
      this.impostos.irc = irc;
      this.impostos.iuc = iuc;
      this.impostos.isp = isp;
      const f = (v) => String(v ?? "").replace(".", ",");
      this.impostos.cfg = {
        taxa_irc_pme: f(cfg.taxa_irc_pme), taxa_irc_normal: f(cfg.taxa_irc_normal),
        derrama: f(cfg.derrama), taxa_tributacao_autonoma: f(cfg.taxa_tributacao_autonoma),
        taxa_reembolso_isp: f(cfg.taxa_reembolso_isp),
      };
      if (this.impostos.docsAberto) await this.carregarDocumentosIva(p);
      else this.impostos.docs = null;
    },

    // ------------------------------------------------ v6.12: mapa trimestral ISP (gasóleo profissional)
    trimestreIsp() { return this.impostos.ispTrimestre || Math.ceil(this.mesBaseIva() / 3); },
    async escolherTrimestreIsp(t) {
      this.impostos.ispTrimestre = t;
      try { this.impostos.isp = await api(`/api/relatorios/isp-trimestral?ano=${this.ano}&trimestre=${t}`); }
      catch (e) { this.erro(e); }
    },
    urlIsp(formato) { return `/api/relatorios/isp-trimestral?ano=${this.ano}&trimestre=${this.trimestreIsp()}&formato=${formato}`; },
    litros(v) { return Number(v || 0).toLocaleString("pt-PT", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " L"; },

    async alternarDocumentosIva() {
      this.impostos.docsAberto = !this.impostos.docsAberto;
      if (!this.impostos.docsAberto) return;
      try { await this.carregarDocumentosIva(); } catch (e) { this.erro(e); }
    },
    async carregarDocumentosIva(p) {
      if (!p) {
        p = new URLSearchParams({ ano: this.ano });
        p.set(this.ivaMensal() ? "mes" : "trimestre", this.ivaMensal() ? this.mesBaseIva() : this.trimestreIva());
      }
      this.impostos.docs = await api("/api/impostos/iva/documentos?" + p);
    },
    estadoDocumentoIva(d) {
      if (d.origem === "faturacao") return { texto: "Liquidado", cls: "bg-blue-100 text-blue-800" };
      if (d.iva_retido) return { texto: "Retido · sem fatura", cls: "bg-amber-100 text-amber-800" };
      if (d.pct_deducao !== null && d.pct_deducao < 100) return { texto: `Dedutível ${d.pct_deducao} %`, cls: "bg-slate-100 text-slate-700" };
      return { texto: "Dedutível", cls: "bg-emerald-100 text-emerald-800" };
    },

    async guardarConfigFiscal() {
      try {
        await api("/api/impostos/config", json("PUT", { ...this.impostos.cfg }));
        this.avisar("Parâmetros fiscais guardados · valores recalculados");
        await this.carregarImpostos();
      } catch (e) { this.erro(e); }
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

    // ------------------------------------------------ manutenção preventiva
    async carregarManutencao() { this.manut = await api("/api/manutencao"); },

    textoManut(p) {
      if (p.km_restantes <= 0) return `Em atraso ${fmtInt.format(-p.km_restantes)} km`;
      return `Faltam ${fmtInt.format(p.km_restantes)} km`;
    },

    novoPlano(matricula) {
      const ativas = this.viaturasPara("gasoleo");
      this.manutForm = {
        id: null, matricula: matricula || (ativas.length === 1 ? ativas[0].matricula : ""), tipo_servico: "",
        km_ultima_revisao: "", data_ultima_revisao: hojeISO(), intervalo_km: "", notas: "", aGuardar: false,
      };
    },

    editarPlano(p) {
      this.manutForm = {
        id: p.id, matricula: p.matricula, tipo_servico: p.tipo_servico, km_ultima_revisao: String(p.km_ultima_revisao),
        data_ultima_revisao: p.data_ultima_revisao || "", intervalo_km: String(p.intervalo_km), notas: p.notas || "", aGuardar: false,
      };
    },

    async guardarPlano() {
      const f = this.manutForm;
      const dados = {
        matricula: f.matricula, tipo_servico: f.tipo_servico, km_ultima_revisao: f.km_ultima_revisao,
        data_ultima_revisao: f.data_ultima_revisao || null, intervalo_km: f.intervalo_km, notas: f.notas,
      };
      f.aGuardar = true;
      try {
        if (f.id) await api(`/api/manutencao/${f.id}`, json("PUT", dados));
        else await api("/api/manutencao", json("POST", dados));
        this.manutForm = null;
        this.avisar(f.id ? "Plano de manutenção atualizado" : "Plano de manutenção criado");
        await this.carregarManutencao();
      } catch (e) { this.erro(e); } finally { f.aGuardar = false; }
    },

    async apagarPlano(p) {
      if (!confirm(`Apagar o plano "${p.tipo_servico}" de ${p.matricula}?`)) return;
      try {
        await api(`/api/manutencao/${p.id}`, { method: "DELETE" });
        this.avisar("Plano apagado");
        await this.carregarManutencao();
      } catch (e) { this.erro(e); }
    },

    // ------------------------------------------------ importar extratos (CSV / Excel)
    escolherExtrato(ev) {
      const f = ev.target.files && ev.target.files[0];
      ev.target.value = "";
      if (!f) return;
      this.extrato.ficheiro = f;
      this.extrato.resultado = null;
      this.extrato.atrib = {};
      this.analisarExtrato(false);
    },

    tipoExtratoMudou() {
      this.extrato.resultado = null;
      this.extrato.atrib = {};
      if (this.extrato.tipo === "cartao_frota") this.extrato.destino = "gasoleo";
      if (this.extrato.tipo === "via_verde") this.extrato.destino = "outros_gastos";
      if (this.extrato.tipo === "personalizado") this.extrato.destino = "auto";
      if (this.extrato.ficheiro) this.analisarExtrato(false);
    },

    _corpoExtrato(comMapa) {
      const e = this.extrato;
      const corpo = new FormData();
      corpo.append("ficheiro", e.ficheiro, e.ficheiro.name);
      corpo.append("tipo", e.tipo);
      if (e.tipo === "personalizado") corpo.append("destino", e.destino);
      if (e.tipo === "personalizado" && e.destino === "outros_gastos") corpo.append("categoria", e.categoria);
      if (comMapa) {
        const mapa = {};
        for (const [campo, col] of Object.entries(e.mapa)) if (col !== "" && col !== null) mapa[campo] = Number(col);
        corpo.append("mapeamento", JSON.stringify(mapa));
      }
      if (Object.keys(e.atrib).length) corpo.append("atribuicoes", JSON.stringify(e.atrib));
      return corpo;
    },

    // Correções por linha na pré-visualização (qualquer tipo): data, destino, categoria, matrícula,
    // fornecedor, nº documento, valores e incluir/excluir. `mudancas` = {nº da linha: {campo: valor}}.
    _aplicarMudancas(mudancas) {
      const atrib = { ...this.extrato.atrib };
      for (const [n, campos] of Object.entries(mudancas)) atrib[n] = { ...(atrib[n] || {}), ...campos };
      this.extrato.atrib = atrib;
      return this.analisarExtrato(true);
    },
    _mudancaLinha(l, campo, valor) {
      const m = { [campo]: valor };
      const mat = (this.extrato.atrib[l.linha] || {}).matricula ?? l.matricula ?? "";
      if (campo === "destino" && valor === "outros_gastos" && !mat) m.matricula = "GERAL";
      if (campo === "destino" && valor !== "outros_gastos" && mat === "GERAL") m.matricula = "";
      if (campo === "valor_sem_iva") m.valor_iva = "";  // o IVA recalcula-se pela taxa da linha
      return m;
    },
    atribuirLinha(l, campo, valor) { return this._aplicarMudancas({ [l.linha]: this._mudancaLinha(l, campo, valor) }); },
    linhaIncluida(l) { return !["ignorado", "sobreposto", "duplicado"].includes(l.estado); },
    linhaFixa(l) { return l.estado === "duplicado" || (l.mensagem || "").startsWith("Nota de crédito"); },
    linhaAtencao(l) { return ["pendente_matricula", "matricula_desconhecida", "erro"].includes(l.estado); },
    linhasFiltradas() {
      const p = (this.extrato.analise && this.extrato.analise.previsao) || [];
      return this.extrato.filtro === "atencao" ? p.filter((l) => this.linhaAtencao(l)) : p;
    },
    linhasVisiveis() { return this.linhasFiltradas().slice(0, this.extrato.limite); },
    matriculaLinha(l) { return ((this.extrato.atrib[l.linha] || {}).matricula ?? l.matricula) || ""; },

    // Aplicar a todas as linhas filtradas (matrícula, destino e/ou categoria numa só ação)
    aplicarLote() {
      const e = this.extrato;
      const { matricula, destino, categoria } = e.lote;
      if (!matricula && !destino && !categoria) { this.avisar("Escolha uma matrícula, um destino ou uma categoria."); return; }
      const mudancas = {};
      let saltadas = 0;
      for (const l of this.linhasFiltradas()) {
        if (this.linhaFixa(l)) continue;
        const dest = destino || l.destino;
        const m = {};
        if (destino) Object.assign(m, this._mudancaLinha(l, "destino", destino));
        if (matricula) {
          if (matricula === "GERAL" && dest !== "outros_gastos") saltadas++;
          else m.matricula = matricula;
        }
        if (categoria && dest === "outros_gastos") m.categoria = categoria;
        if (Object.keys(m).length) mudancas[l.linha] = m;
      }
      this._aplicarMudancas(mudancas).then(() => {
        if (saltadas) this.avisar(`${saltadas} linha(s) de Gasóleo/Oficina ficaram sem alteração: não aceitam GERAL.`);
      });
      e.lote = { matricula: "", destino: "", categoria: "" };
    },

    async analisarExtrato(comMapa) {
      const e = this.extrato;
      if (!e.ficheiro) return;
      e.aAnalisar = true;
      try {
        const r = await api("/api/importar/extrato/analisar", { method: "POST", body: this._corpoExtrato(comMapa) });
        e.analise = r;
        const mapa = {};
        for (const c of r.campos) mapa[c.campo] = r.mapeamento[c.campo] === undefined ? "" : String(r.mapeamento[c.campo]);
        e.mapa = mapa;
      } catch (err) { e.analise = null; this.erro(err); } finally { e.aAnalisar = false; }
    },

    async confirmarExtrato() {
      const e = this.extrato;
      if (!e.analise || e.analise.em_falta.length) return;
      const a = e.analise;
      const partes = [[a.importados_gasoleo, "Gasóleo/AdBlue"], [a.importados_oficina, "Oficina"], [a.importados_outros, "Outros Gastos"]]
        .filter(([n]) => n).map(([n, nome]) => `${n} em ${nome}`);
      const aviso = a.pendentes ? `\n${a.pendentes} linha(s) a aguardar viatura NÃO serão importadas.` : "";
      if (!confirm(`Importar ${a.importados} registo(s) (${partes.join(", ")})?${aviso}`)) return;
      e.aGravar = true;
      try {
        const r = await api("/api/importar/extrato/confirmar", { method: "POST", body: this._corpoExtrato(true) });
        e.resultado = r;
        e.analise = null;
        e.ficheiro = null;
        this.avisar(r.mensagem);
        // v6.9: km atual, alertas de manutenção e totais mudam com a importação
        this.recarregarTudo().catch(() => {});
      } catch (err) { this.erro(err); } finally { e.aGravar = false; }
    },

    limparExtrato() { this.extrato = novoExtrato(); },

    estadoLinha(l) {
      return {
        novo: ["Novo", "bg-green-100 text-green-800"], duplicado: ["Duplicado", "bg-slate-200 text-slate-600"],
        matricula_desconhecida: ["Matrícula desconhecida", "bg-amber-100 text-amber-900"],
        pendente_matricula: ["Falta matrícula", "bg-amber-100 text-amber-900"],
        sobreposto: ["Portagem (já no Via Verde)", "bg-slate-200 text-slate-600"],
        ignorado: ["Ignorado", "bg-slate-200 text-slate-600"],
        erro: [l.mensagem || "Erro", "bg-red-100 text-red-700"],
      }[l.estado] || [l.estado, ""];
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

    zerarEstado: { aberto: false, password: "", confirmacao: "", a_trabalhar: false },

    zerarAbrir() { this.zerarEstado = { aberto: true, password: "", confirmacao: "", a_trabalhar: false }; },

    async zerarConfirmar() {
      const z = this.zerarEstado;
      if (z.confirmacao.trim() !== "ZERAR" || !z.password) return;
      if (!confirm("Última confirmação: apagar TODOS os dados operacionais (viaturas, despesas, faturas, comprovativos)?")) return;
      z.a_trabalhar = true;
      try {
        const r = await api("/api/sistema/zerar", json("POST", { password: z.password, confirmacao: z.confirmacao.trim() }));
        this.zerarEstado = { aberto: false, password: "", confirmacao: "", a_trabalhar: false };
        this.avisar("Sistema zerado. Cópia de segurança: " + r.backup);
        await this.recarregarTudo();
      } catch (e) { z.password = ""; z.a_trabalhar = false; this.erro(e); }
    },

    async backup() {
      return this.comEstado("backup", async () => {
        try {
          const r = await api("/api/backup", { method: "POST" });
          this.avisar("Backup criado: " + r.ficheiro);
        } catch (e) { this.erro(e); }
      });
    },

    saft: { previsao: null, a_trabalhar: false, marcar_pagas: false },

    async analisarSaft(ev) {
      const f = ev.target.files[0];
      ev.target.value = "";
      if (!f) return;
      this.saft.a_trabalhar = true;
      try {
        const fd = new FormData();
        fd.append("ficheiro", f);
        this.saft.previsao = await api("/api/faturacao/saft/analisar", { method: "POST", body: fd });
        const r = this.saft.previsao.resumo;
        if (!r.novas) this.avisar("Nenhuma fatura nova no ficheiro (" + r.duplicadas + " já importadas).");
      } catch (e) { this.erro(e); }
      this.saft.a_trabalhar = false;
    },

    async importarSaft() {
      const faturas = (this.saft.previsao?.faturas || []).filter(f => f.estado === "nova");
      if (!faturas.length) { this.saft.previsao = null; return; }
      this.saft.a_trabalhar = true;
      try {
        const r = await api("/api/faturacao/saft/importar", json("POST", { faturas, marcar_pagas: !!this.saft.marcar_pagas }));
        this.saft.previsao = null;
        this.saft.marcar_pagas = false;
        this.avisar(r.importadas + " fatura(s) importada(s)" + (r.duplicadas ? " · " + r.duplicadas + " duplicada(s)" : "")
          + (r.sem_viatura ? " · " + r.sem_viatura + " em GERAL (sem viatura)" : ""));
        await this.recarregarTudo();
      } catch (e) { this.erro(e); }
      this.saft.a_trabalhar = false;
    },

    // ------------------------------------------------ v6.13: dados da empresa, RGPD e acessibilidade
    definirEmpresa(e) {
      if (!e || !e.nome) return;
      this.empresa = { nome: e.nome, nif: e.nif || "" };
      gravarLocal("kaventra.empresa", this.empresa);
      document.title = "KAVENTRA · " + e.nome;
    },
    empresaTexto() { return this.empresa.nome + (this.empresa.nif ? " · NIF " + this.empresa.nif : ""); },
    async carregarEmpresa() {
      if (!this.ehAdmin()) return;
      try { Object.assign(this.empresaForm, await api("/api/empresa")); } catch (e) { this.erro(e); }
    },
    async guardarEmpresa() {
      const f = this.empresaForm;
      f.aGuardar = true;
      try {
        const r = await api("/api/empresa", json("PUT", { nome: f.nome, nif: f.nif, morada: f.morada, alvara: f.alvara }));
        Object.assign(f, r);
        this.config.empresa = r;
        this.definirEmpresa(r);
        this.avisar("Dados da empresa guardados");
      } catch (e) { this.erro(e); }
      f.aGuardar = false;
    },
    urlRgpd(u, formato) { return `/api/utilizadores/${u.id}/exportar-rgpd?formato=${formato}`; },
    async anonimizarUtilizador(u) {
      if (!confirm(`Anonimizar ${u.nome}?\n\nO nome passa a «Utilizador Anonimizado #${u.id}» e o acesso fica revogado de vez. `
        + "Os registos históricos e a auditoria mantêm-se (obrigação fiscal). Não se pode desfazer.")) return;
      try {
        this.utilizadores.lista = await api(`/api/utilizadores/${u.id}/anonimizar`, { method: "POST" });
        this.avisar("Utilizador anonimizado");
      } catch (e) { this.erro(e); }
    },

    // Diálogo de cima (o mais recente/sobreposto). Escape fecha-o; sem diálogos fecha o painel aberto.
    modalTopo() {
      if (this.qr.aberto) return "qr";
      if (this.viewer) return "viewer";
      if (this.rgpdAberto) return "rgpd";
      if (this.kmEdit.motorista && this.kmEdit.matricula) return "kmEdit";
      for (const k of ["iucForm", "viaturaForm", "manutForm", "custoForm", "acesso", "movimento"]) if (this[k]) return k;
      return this.form.aberto ? "form" : "";
    },
    fecharTopo() {
      const m = this.modalTopo();
      if (m === "qr") return this.fecharQR();
      if (m === "kmEdit") return this.fecharKmEdit();
      if (m === "rgpd") { this.rgpdAberto = false; return; }
      if (m === "form") { this.form.aberto = false; return; }
      if (m) { this[m] = null; return; }
      if (!this.sessao.perfil) return;
      if (this.kmEdit.matricula) return this.fecharKmEdit();
      if (this.zerarEstado.aberto) { this.zerarEstado.aberto = false; return; }
      if (this.saft.previsao) { this.saft.previsao = null; return; }
      if (this.tab === "despesas" && this.desp.importar) { this.desp.importar = false; return; }
      if (this.tab === "definicoes") this.abrirTab(this.tabAnterior || "dashboard");
    },
    _focaveis(raiz) {
      const sel = 'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), '
        + 'textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
      return [...raiz.querySelectorAll(sel)].filter((el) => el.getClientRects().length && getComputedStyle(el).visibility !== "hidden");
    },
    focarModal(atual, anterior) {
      if (atual && !anterior) {
        const ativo = document.activeElement;
        this._focoAntes = ativo && !ativo.closest("[data-dialogo]") ? ativo : null;
      }
      if (!atual) {
        const el = this._focoAntes;
        this._focoAntes = null;
        // Depois de o Alpine esconder o diálogo: devolve o foco ao botão que o abriu, ou larga-o se ficou lá dentro
        setTimeout(() => {
          const ativo = document.activeElement;
          if (el && el.isConnected && el !== document.body && el.getClientRects().length) el.focus({ preventScroll: true });
          else if (ativo && ativo !== document.body && (ativo.closest("[data-dialogo]") || !ativo.getClientRects().length)) ativo.blur();
        }, 0);
        return;
      }
      // O diálogo só fica visível depois de o Alpine aplicar x-show/x-if: tenta até 10 vezes (≈ 0,5 s)
      const tentar = (restantes) => {
        if (this.modalTopo() !== atual) return;
        const raiz = document.querySelector(`[data-dialogo="${atual}"]`);
        if (!raiz || !raiz.getClientRects().length) {
          if (restantes > 0) setTimeout(() => tentar(restantes - 1), 50);
          return;
        }
        const ativo = document.activeElement;
        if (ativo && ativo !== raiz && raiz.contains(ativo) && ativo.getClientRects().length) return;
        // Ecrã tátil: não abre o teclado virtual sozinho; foca o diálogo (o leitor de ecrã anuncia-o)
        const editavel = window.matchMedia("(pointer: fine)").matches && this._focaveis(raiz).find((el) =>
          /^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName) && !el.readOnly && el.type !== "file" && el.type !== "checkbox");
        if (!editavel && ativo && ativo !== document.body && !ativo.getClientRects().length) ativo.blur();
        (editavel || raiz).focus({ preventScroll: !editavel });
      };
      setTimeout(() => tentar(10), 30);
    },
    prenderTab(e) {
      if (e.key !== "Tab") return;
      const m = this.modalTopo();
      const raiz = m && document.querySelector(`[data-dialogo="${m}"]`);
      if (!raiz) return;
      const campos = this._focaveis(raiz);
      if (!campos.length) return;
      const primeiro = campos[0];
      const ultimo = campos[campos.length - 1];
      const ativo = document.activeElement;
      if (!raiz.contains(ativo)) { e.preventDefault(); primeiro.focus(); }
      else if (e.shiftKey && (ativo === primeiro || ativo === raiz)) { e.preventDefault(); ultimo.focus(); }
      else if (!e.shiftKey && ativo === ultimo) { e.preventDefault(); primeiro.focus(); }
    },

    // ------------------------------------------------ utilizadores, perfis e auditoria (só administrador)
    utilizadores: { lista: [], nome: "", perfil: "motorista", credencial: "", todas: true, sel: [] },
    auditoria: { itens: [], acoes: [], utilizador: "", acao: "", tabela: "", aberto: false },

    perfilNome(p) { return { admin: "Administrador", contabilidade: "Contabilidade", motorista: "Motorista" }[p] || p; },
    viaturasTexto(u) {
      if (u.perfil !== "motorista") return "—";
      return !u.viaturas_permitidas || u.viaturas_permitidas === "*" ? "Todas as viaturas" : u.viaturas_permitidas.split(",").join(", ");
    },
    alternarViaturaNova(m) {
      const s = this.utilizadores.sel;
      const i = s.indexOf(m);
      if (i >= 0) s.splice(i, 1); else s.push(m);
    },

    async carregarUtilizadores() {
      if (!this.ehAdmin()) return;
      try { this.utilizadores.lista = await api("/api/utilizadores"); } catch (e) { this.erro(e); }
    },
    async criarUtilizador() {
      const u = this.utilizadores;
      if (u.perfil === "motorista" && !u.todas && !u.sel.length) return this.avisar("Escolha pelo menos uma viatura ou marque «Todas».", true);
      try {
        u.lista = await api("/api/utilizadores", json("POST", {
          nome: u.nome, perfil: u.perfil, credencial: u.credencial,
          viaturas_permitidas: u.perfil === "motorista" && !u.todas ? u.sel : "*",
        }));
        u.nome = ""; u.credencial = ""; u.todas = true; u.sel = [];
        this.avisar("Utilizador criado");
      } catch (e) { this.erro(e); }
    },
    async mudarCredencial(u) {
      const req = u.perfil === "motorista" ? "PIN com 4 a 12 caracteres" : "password com 8 a 64 caracteres";
      const nova = prompt(`Nova credencial para ${u.nome} (${req}).\nAs sessões atuais deste utilizador terminam.`);
      if (!nova) return;
      try {
        this.utilizadores.lista = await api("/api/utilizadores/" + u.id, json("PUT", { credencial: nova }));
        this.avisar("Credencial alterada; sessões anteriores terminadas");
      } catch (e) { this.erro(e); }
    },
    async mudarViaturasUtilizador(u) {
      const atual = !u.viaturas_permitidas || u.viaturas_permitidas === "*" ? "*" : u.viaturas_permitidas;
      const t = prompt("Viaturas permitidas a " + u.nome + ": «*» para todas ou matrículas separadas por vírgula.", atual);
      if (t === null) return;
      try {
        this.utilizadores.lista = await api("/api/utilizadores/" + u.id, json("PUT", { viaturas_permitidas: t.trim() || "*" }));
        this.avisar("Viaturas atualizadas");
      } catch (e) { this.erro(e); }
    },
    async ativarUtilizador(u, ativo) {
      if (!ativo && !confirm(`Desativar ${u.nome}? As sessões dele terminam já.`)) return;
      try { this.utilizadores.lista = await api("/api/utilizadores/" + u.id, json("PUT", { ativo })); } catch (e) { this.erro(e); }
    },
    async terminarSessoes(u) {
      if (!confirm(`Terminar todas as sessões de ${u.nome}? Os telemóveis dele pedem a credencial no próximo pedido.`)) return;
      try {
        this.utilizadores.lista = await api(`/api/utilizadores/${u.id}/terminar-sessoes`, { method: "POST" });
        this.avisar("Sessões terminadas");
      } catch (e) { this.erro(e); }
    },

    async carregarAuditoria() {
      const a = this.auditoria;
      const p = new URLSearchParams({ limite: 200 });
      for (const k of ["utilizador", "acao", "tabela"]) if (a[k]) p.set(k, a[k]);
      try {
        const r = await api("/api/auditoria?" + p);
        a.itens = r.itens;
        a.acoes = r.acoes;
      } catch (e) { this.erro(e); }
    },
    detalhesTexto(d) {
      if (d === null || d === undefined) return "";
      return typeof d === "string" ? d : JSON.stringify(d);
    },

    backups: { lista: [], pasta_externa: "", pasta_local: "", pasta_configurada: "", pasta_edit: "", retencao: 30, selecionado: "", a_trabalhar: false },

    async carregarBackups() {
      if (!this.ehAdmin()) return;
      try {
        const r = await api("/api/backups");
        this.backups.lista = r.backups;
        this.backups.pasta_externa = r.pasta_externa;
        this.backups.pasta_local = r.pasta_local || "";
        this.backups.pasta_configurada = r.pasta_configurada || "";
        this.backups.pasta_edit = r.pasta_configurada || "";
        this.backups.retencao = r.retencao_auto_dias || 30;
        if (!r.backups.some(b => b.origem + "|" + b.nome === this.backups.selecionado)) this.backups.selecionado = "";
      } catch (e) { this.erro(e); }
    },

    async guardarPastaBackup() {
      this.backups.a_trabalhar = true;
      try {
        const r = await api("/api/backups/destino", json("PUT", { pasta: this.backups.pasta_edit.trim() }));
        this.avisar(r.pasta_configurada ? "Cópia extra ativa em " + r.pasta_configurada : "Cópia extra desativada");
        await api("/api/backups/automatico", { method: "POST" });  // já faz a cópia de hoje para a nova pasta
        await this.carregarBackups();
      } catch (e) { this.erro(e); }
      this.backups.a_trabalhar = false;
    },

    async criarBackupZip() {
      this.backups.a_trabalhar = true;
      try {
        const r = await api("/api/backups/zip", { method: "POST" });
        const ext = r.externa || {};
        if (ext.erro) this.erro(new Error("Backup local criado (" + r.ficheiro + "), mas a cópia externa falhou: " + ext.erro));
        else this.avisar("Backup criado: " + r.ficheiro + (ext.copiado ? " · base de dados copiada para a pasta externa" : ""));
        await this.carregarBackups();
      } catch (e) { this.erro(e); }
      this.backups.a_trabalhar = false;
    },

    _aposRestauro(r) {
      this.avisar("Restaurado: " + r.restaurado + (r.salvaguarda ? " · salvaguarda " + r.salvaguarda : ""));
      return this.recarregarTudo();
    },

    async restaurarBackup() {
      const sel = this.backups.selecionado;
      if (!sel) return;
      const [origem, nome] = sel.split("|");
      if (!confirm("Restaurar " + nome + "?\n\nOs dados atuais são substituídos (fica uma salvaguarda pre_restore_*.db).")) return;
      this.backups.a_trabalhar = true;
      try {
        const r = await api("/api/backups/restaurar", json("POST", { origem, nome }));
        await this._aposRestauro(r);
      } catch (e) { this.erro(e); }
      this.backups.a_trabalhar = false;
    },

    async restaurarBackupFicheiro(ev) {
      const f = ev.target.files[0];
      ev.target.value = "";
      if (!f) return;
      if (!confirm("Restaurar a partir de " + f.name + "?\n\nOs dados atuais são substituídos (fica uma salvaguarda pre_restore_*.db).")) return;
      this.backups.a_trabalhar = true;
      try {
        const fd = new FormData();
        fd.append("ficheiro", f);
        const r = await api("/api/backups/restaurar-ficheiro", { method: "POST", body: fd });
        await this._aposRestauro(r);
      } catch (e) { this.erro(e); }
      this.backups.a_trabalhar = false;
    },
  };
};
