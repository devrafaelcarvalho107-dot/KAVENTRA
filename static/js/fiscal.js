// KAVENTRA · static/js/fiscal.js — meses fechados, impostos (IVA, IRC, TA, PPC) e mapa trimestral ISP.
// Carregado depois de /app.js (as constantes globais já existem); os métodos juntam-se ao componente
// Alpine `kaventra` através de window.KAVENTRA_MODULOS.
"use strict";

(window.KAVENTRA_MODULOS = window.KAVENTRA_MODULOS || []).push(() => ({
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
        retencoes_fonte_anterior: f(cfg.retencoes_fonte_anterior),
        primeiros_dois_anos_atividade: !!Number(cfg.primeiros_dois_anos_atividade),
        regime_iva_caixa: !!Number(cfg.regime_iva_caixa),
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
    textoTaViatura(v) {
      const custo = v.custo_aquisicao ? this.eur(v.custo_aquisicao) + " · " : "custo de aquisição não indicado · ";
      const agr = v.agravamento ? " + " + v.agravamento + " p.p." : "";
      return custo + v.escalao + " · "
        + this.pct(v.taxa_base) + agr + " × " + this.eur(v.despesas);
    },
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
      if (d.passageiros && d.origem !== "gasoleo") return { texto: "Não dedutível · Art. 21.º", cls: "bg-red-100 text-red-800" };
      if (d.iva_retido) return { texto: "Retido · sem fatura", cls: "bg-amber-100 text-amber-800" };
      if (d.pct_deducao !== null && d.pct_deducao < 100) return { texto: `Dedutível ${d.pct_deducao} %`, cls: "bg-slate-100 text-slate-700" };
      return { texto: "Dedutível", cls: "bg-emerald-100 text-emerald-800" };
    },

    async guardarConfigFiscal() {
      try {
        const c = this.impostos.cfg;
        await api("/api/impostos/config", json("PUT", { ...c,
          primeiros_dois_anos_atividade: c.primeiros_dois_anos_atividade ? 1 : 0,
          regime_iva_caixa: c.regime_iva_caixa ? 1 : 0 }));
        this.avisar("Parâmetros fiscais guardados · valores recalculados");
        await this.carregarImpostos();
      } catch (e) { this.erro(e); }
    },
}));
