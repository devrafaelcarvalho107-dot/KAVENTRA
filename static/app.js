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
      { campo: "ambito_iva", titulo: "IVA: Nacional ou Internacional", opcoes: "ambitos_despesa", extra: true, ajuda: "Internacional / UE: despesa paga noutro país da UE (ex.: gasóleo em Espanha). O IVA não entra no IVA português; recupera-se no portal da AT (reembolso UE)." },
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
      { campo: "ambito_iva", titulo: "IVA: Nacional ou Internacional", opcoes: "ambitos_despesa", extra: true, ajuda: "Internacional / UE: despesa paga noutro país da UE (ex.: gasóleo em Espanha). O IVA não entra no IVA português; recupera-se no portal da AT (reembolso UE)." },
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
      { campo: "rota", titulo: "Rota", extra: true, ajuda: "Origem e destino, para a rentabilidade por rota (ex.: Porto → Madrid)." },
      { campo: "num_fatura", titulo: "Nº Fatura", extra: true, ajuda: "O número da fatura emitida." },
      { campo: "prazo_dias", titulo: "Prazo de pagamento (dias)", tipo: "int", extra: true },
      { campo: "data_vencimento", titulo: "Data de vencimento (vazio = data + prazo)", tipo: "date", extra: true },
      { campo: "estado_pagamento", titulo: "Estado do pagamento", opcoes: "estados_pagamento", extra: true },
      { campo: "data_recebimento", titulo: "Data de recebimento (se Paga)", tipo: "date", extra: true },
      { campo: "ambito_iva", titulo: "IVA: Nacional ou Internacional", opcoes: "ambitos_faturacao", extra: true, ajuda: "Internacional / UE: transporte para um cliente sujeito passivo noutro país da UE (isento, autoliquidação pelo cliente); a taxa de IVA passa a 0 %." },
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
      { campo: "ambito_iva", titulo: "IVA: Nacional ou Internacional", opcoes: "ambitos_despesa", extra: true, ajuda: "Internacional / UE: despesa paga noutro país da UE (ex.: gasóleo em Espanha). O IVA não entra no IVA português; recupera-se no portal da AT (reembolso UE)." },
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
  const base = {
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
    dash: { kpis: {}, linhas: [], alertas: [], tesouraria: null, alertas_manutencao: [], alertas_contratos: [], evolucao: null, rentabilidade: null },
    rentabilidadeVista: "clientes", // v6.16: «Rentabilidade por Cliente & Rota»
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
    aviso: { texto: "", erro: false, desfazer: null },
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
        gravarLocal("kaventra.habitual", s.matricula_habitual || "");
      } catch (e) {
        // Sem rede: continua com o último perfil conhecido para poder lançar despesas offline
        this.online = false;
        this.sessao = { verificada: true, auth_ativa: true, perfil: lerLocal("kaventra.perfil", null),
          matricula_habitual: lerLocal("kaventra.habitual", "") };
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
    /** v6.16: rótulo legível de uma opção (ex.: «nacional» → «Nacional (PT)»); o valor gravado é o código. */
    rotuloOpcao(o) { return (this.config.rotulos_opcoes || {})[o] || o; },
    async mudarModo(modo) {
      const antes = this.sessao.modo_interface || "simples";
      if (modo === antes) return;
      this.sessao.modo_interface = modo; // instantâneo: a vista muda já, o servidor grava em segundo plano
      try {
        await api("/api/utilizadores/me/interface", json("PATCH", { modo_interface: modo }));
        if (this.tab === "dashboard") this.$nextTick(() => { if (grafico) grafico.resize(); if (graficoEvolucao) graficoEvolucao.resize(); });
        // v6.15: o separador aberto pode deixar de existir (Impostos só no Avançado)
        if (this.tab !== "definicoes" && !this.abas().some((t) => t.id === this.tab)) await this.abrirTab(this.abas()[0].id);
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
    abas() {
      if (!this.ehGestao()) return TABS_MOTORISTA;
      // v6.15: no Dia a Dia o administrador vê 4 separadores (Impostos só no Avançado); a contabilidade vê sempre os 5
      return this.modoSimples() && !this.ehContab() ? TABS.filter((t) => t.id !== "impostos") : TABS;
    },
    // v6.15: botão grande «Ler QR Code» no topo do formulário (telemóvel, Dia a Dia e Modo Motorista)
    qrTopo() {
      return (this.modoSimples() || !this.ehGestao()) && TIPOS_QR.includes(this.form.tabela) && !this.form.qrInfo && !this.form.id;
    },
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
        this.sessao = { verificada: true, auth_ativa: r.auth_ativa, perfil: r.perfil, nome: r.nome, modo_interface: r.modo_interface || "simples",
          matricula_habitual: r.matricula_habitual || "" };
        gravarLocal("kaventra.perfil", r.perfil);
        gravarLocal("kaventra.habitual", r.matricula_habitual || "");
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
      this.dash = { kpis: {}, linhas: [], alertas: [], tesouraria: null, alertas_manutencao: [], alertas_contratos: [], evolucao: null, rentabilidade: null };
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
    // desfazer = {tabela, id}: o aviso verde mostra «Desfazer» durante 10 s (v6.15)
    avisar(texto, erro = false, desfazer = null) {
      this.aviso = { texto, erro, desfazer };
      clearTimeout(this._avisoTimer);
      this._avisoTimer = setTimeout(() => { this.aviso.texto = ""; this.aviso.desfazer = null; },
        desfazer ? 10000 : erro ? 6000 : 4000);
    },
    async desfazerRegisto() {
      const d = this.aviso.desfazer;
      if (!d) return;
      this.aviso.desfazer = null;
      try {
        await api(`/api/registos/${d.tabela}/${d.id}?desfazer=1`, { method: "DELETE" });
        this.avisar("Registo anulado");
        await this.recarregarTudo().catch(() => {});
      } catch (e) { this.erro(e); } // ex.: 403 se o mês entretanto foi fechado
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

    // ------------------------------------------------ ligar telemóvel
    async abrirAcesso() {
      this.acesso = { carregando: true };
      try { this.acesso = await api("/api/acesso"); } catch (e) { this.acesso = null; this.erro(e); }
    },

    async copiarTexto(texto) {
      try { await navigator.clipboard.writeText(texto); this.avisar("Copiado"); } catch (_) { prompt("Copie:", texto); }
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
    utilizadores: { lista: [], nome: "", perfil: "motorista", credencial: "", todas: true, sel: [], habitual: "" },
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
          matricula_habitual: u.perfil === "contabilidade" ? "" : u.habitual,
        }));
        u.nome = ""; u.credencial = ""; u.todas = true; u.sel = []; u.habitual = "";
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
    /** v6.16: viaturas que podem ser a habitual de um utilizador (as permitidas, sem GERAL). */
    viaturasHabitual(perfil, permitidas) {
      const todas = this.viaturasPara("gasoleo");
      if (perfil !== "motorista" || !permitidas || permitidas === "*") return todas;
      const lista = Array.isArray(permitidas) ? permitidas : String(permitidas).split(",");
      return todas.filter((v) => lista.includes(v.matricula));
    },
    async mudarHabitual(u, matricula) {
      try {
        this.utilizadores.lista = await api("/api/utilizadores/" + u.id, json("PUT", { matricula_habitual: matricula }));
        this.avisar(matricula ? `Viatura habitual de ${u.nome}: ${matricula}` : `${u.nome} ficou sem viatura habitual`);
      } catch (e) { this.erro(e); this.carregarUtilizadores(); }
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

    backups: { lista: [], pasta_externa: "", pasta_local: "", pasta_configurada: "", pasta_edit: "", retencao: 30, selecionado: "", a_trabalhar: false,
      pasta_mensal: "", ultima_externa: null },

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
        this.backups.pasta_mensal = r.pasta_mensal || "";
        this.backups.ultima_externa = r.ultima_copia_externa || null;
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
  // v6.15: métodos repartidos por static/js/*.js (api, registos, frota, fiscal, importacao)
  for (const modulo of window.KAVENTRA_MODULOS || []) {
    Object.defineProperties(base, Object.getOwnPropertyDescriptors(modulo()));
  }
  return base;
};
