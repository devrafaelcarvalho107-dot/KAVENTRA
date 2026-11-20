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

const TABS = [
  { id: "dashboard", nome: "Painel" },
  { id: "gasoleo", nome: "Gasóleo" },
  { id: "oficina", nome: "Oficina" },
  { id: "faturacao", nome: "Faturação" },
  { id: "outros_gastos", nome: "Outros Gastos" },
  { id: "efatura", nome: "Faturas em Falta" },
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

async function api(url, opcoes = {}) {
  const r = await fetch(url, opcoes);
  if (!r.ok) {
    let msg = `Erro ${r.status}`;
    try { const j = await r.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch (_) { /* */ }
    throw new Error(msg);
  }
  const tipo = r.headers.get("content-type") || "";
  return tipo.includes("json") ? r.json() : r.text();
}

const json = (metodo, dados) => ({ method: metodo, headers: { "Content-Type": "application/json" }, body: JSON.stringify(dados) });

function formVazio(tabela = "gasoleo") {
  return {
    aberto: false, tabela, id: null, f: {}, modo: "sem_iva", valor: "", taxaModo: "23", taxaManual: "",
    ficheiro: null, preview: null, comprovativoAtual: null, aGuardar: false,
  };
}

window.kaventra = function () {
  const hoje = new Date();
  return {
    MESES, TABELAS, TABS,
    tab: "dashboard",
    ano: hoje.getFullYear(),
    mes: String(hoje.getMonth() + 1),
    anos: [hoje.getFullYear()],
    config: {},
    viaturas: [],
    dash: { kpis: {}, linhas: [] },
    lista: { itens: [], total: 0, soma_sem_iva: 0, soma_final: 0 },
    filtros: { matricula: "", q: "", estado: "" },
    pendentes: { itens: [], total: 0, valor_sem_iva: 0 },
    demo: { carregado: false, registos: 0 },
    importacao: null,
    novaViatura: { matricula: "", descricao: "" },
    form: formVazio(),
    viewer: null,
    aviso: { texto: "", erro: false },
    _avisoTimer: null,

    async iniciar() {
      try {
        this.tab = localStorage.getItem("kaventra.tab") || "dashboard";
      } catch (_) { /* */ }
      try {
        [this.config, this.anos] = await Promise.all([api("/api/config"), api("/api/anos")]);
        await Promise.all([this.carregarViaturas(), this.carregarDemoEstado(), this.carregarPendentes()]);
        await this.abrirTab(this.tab);
      } catch (e) { this.erro(e); }
      if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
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
      if (!TABS.some((t) => t.id === id)) id = "dashboard";
      if (id !== this.tab) this.filtros = { matricula: "", q: "", estado: "" };
      this.tab = id;
      try { localStorage.setItem("kaventra.tab", id); } catch (_) { /* */ }
      try {
        if (id === "dashboard") await this.carregarDashboard();
        else if (TABELAS[id]) await this.carregarLista();
        else if (id === "efatura") await this.carregarPendentes();
        else if (id === "definicoes") await Promise.all([this.carregarViaturas(), this.carregarDemoEstado()]);
      } catch (e) { this.erro(e); }
    },

    async periodoMudou() { await this.abrirTab(this.tab); },

    async recarregarTudo() {
      await Promise.all([this.carregarViaturas(), this.carregarPendentes(), this.carregarDemoEstado(),
        api("/api/anos").then((a) => (this.anos = a))]);
      await this.abrirTab(this.tab);
    },

    async carregarViaturas() { this.viaturas = await api("/api/viaturas"); },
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
      const t = tabela || (TABELAS[this.tab] ? this.tab : "gasoleo");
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
        const reg = fm.id
          ? await api(`/api/registos/${fm.tabela}/${fm.id}`, json("PUT", dados))
          : await api(`/api/registos/${fm.tabela}`, json("POST", dados));
        let falhou = false;
        if (fm.ficheiro) {
          const corpo = new FormData();
          corpo.append("ficheiro", fm.ficheiro, fm.ficheiro.name || "comprovativo.jpg");
          try {
            await api(`/api/registos/${fm.tabela}/${reg.id}/comprovativo`, { method: "POST", body: corpo });
          } catch (e) {
            falhou = true;
            this.avisar("Registo guardado, mas o comprovativo falhou: " + e.message, true);
          }
        }
        if (!falhou) this.avisar(fm.id ? "Registo atualizado" : "Registo guardado");
        fm.aberto = false;
        await this.recarregarTudo();
      } catch (e) {
        this.erro(e);
      } finally {
        fm.aGuardar = false;
      }
    },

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

    async editarViatura(v) {
      const matricula = prompt("Matrícula:", v.matricula);
      if (matricula === null) return;
      const descricao = prompt("Descrição:", v.descricao || "");
      if (descricao === null) return;
      try {
        await api(`/api/viaturas/${encodeURIComponent(v.matricula)}`, json("PUT", { matricula, descricao }));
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
