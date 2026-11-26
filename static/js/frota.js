// KAVENTRA · static/js/frota.js — frota, prazos documentais, e-Fatura, viaturas, IUC e manutenção preventiva.
// Carregado depois de /app.js (as constantes globais já existem); os métodos juntam-se ao componente
// Alpine `kaventra` através de window.KAVENTRA_MODULOS.
"use strict";

(window.KAVENTRA_MODULOS = window.KAVENTRA_MODULOS || []).push(() => ({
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
        peso_bruto_kg: v.peso_bruto_kg === null || v.peso_bruto_kg === undefined ? "40000" : String(v.peso_bruto_kg),
        cartao_frota_ativo: v.cartao_frota_ativo === undefined ? true : !!v.cartao_frota_ativo,
        custo_aquisicao: v.custo_aquisicao ? String(v.custo_aquisicao).replace(".", ",") : "",
        tipo_motorizacao: v.tipo_motorizacao || "combustao",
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
        peso_bruto_kg: f.peso_bruto_kg === "" ? 0 : lerKm(f.peso_bruto_kg),
        cartao_frota_ativo: !!f.cartao_frota_ativo,
        custo_aquisicao: f.custo_aquisicao === "" ? 0 : f.custo_aquisicao,
        tipo_motorizacao: f.tipo_motorizacao,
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
}));
