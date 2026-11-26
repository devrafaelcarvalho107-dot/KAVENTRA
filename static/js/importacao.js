// KAVENTRA · static/js/importacao.js — importação de extratos (CSV/Excel), SAF-T, demo e cópias de segurança.
// Carregado depois de /app.js (as constantes globais já existem); os métodos juntam-se ao componente
// Alpine `kaventra` através de window.KAVENTRA_MODULOS.
"use strict";

function novoExtrato() {
  return { tipo: "via_verde", destino: "outros_gastos", categoria: "Outros", ficheiro: null, analise: null,
    mapa: {}, atrib: {}, aAnalisar: false, aGravar: false, resultado: null,
    filtro: "todas", limite: 100, lote: { matricula: "", destino: "", categoria: "" } };
}

(window.KAVENTRA_MODULOS = window.KAVENTRA_MODULOS || []).push(() => ({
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
}));
