# CLAUDE.md · KAVENTRA (Rafael Transportes)

> **REGRA OBRIGATÓRIA (ATUALIZAR CLAUDE.md):** antes de cada `git commit`, atualizar este ficheiro sempre que o commit
> altere a **base de dados** (tabelas/colunas/índices/migrações), os **separadores ou rotas** (UI e API), as **regras
> fiscais** ou os **scripts de arranque** (tray, `.bat`, `.vbs`, tarefa agendada). Sem isso o commit está incompleto.

Gestão financeira e de frota de uma transportadora portuguesa. Aplicação local no PC servidor, acedida por browser (PC)
e telemóvel (PWA). Interface, mensagens de erro e commits em **português europeu**.

## Arquitetura

- **Backend** (`app/`): FastAPI + SQLite em WAL (`dados/transportes.db`), SQL direto, sem ORM. Ligações sempre com o
  gestor de contexto `database.conexao()` (commit/rollback na mesma transação).
  - `main.py` rotas · `database.py` esquema, migrações, índices, `normalizar_matricula`, `resolver_matricula`, `chave_matricula`
  - `calculos.py` IVA, totais, `parse_data/parse_numero/parse_km`, `produto_combustivel`, `taxa_deduzida`, `sequencia_km`
  - `leitura.py` (leitura única de CSV/XLSX para todas as importações: `ler_tabela`, `descodificar`, `chave`, `sem_acentos`)
  - `extratos.py` Via Verde/cartões/e-Fatura/personalizado · `importacao.py` CSV/XLSX de gasóleo · `saft.py` SAF-T PT
  - `relatorios.py` dashboard, listagens, tesouraria · `fiscal.py` IVA, IUC, IRC · `custos_fixos.py` · `manutencao.py`
  - `odometro.py` conta-quilómetros · `qr_at.py` QR Code AT · `auth.py` perfis e sessões · `auditoria.py`
  - `backup_zip.py` backup/restauro · `zerar.py` limpeza total · `contabilidade.py` ZIP do contabilista · `excel.py`
  - `vigilante.py` watchdog, log e backup diário · `tunel.py`/`rede.py` acesso externo · `arranque.py` autostart
  - `isp.py` mapa trimestral do reembolso de ISP (v6.12) · `periodos.py` meses fechados para contabilidade (v6.12)
  - `empresa.py` denominação/NIF/morada/alvará e cabeçalhos das exportações (v6.13) · `rgpd.py` exportação e
    anonimização de utilizadores (v6.13)
  - `cifra.py` cifra das cópias externas `.enc` (v6.16; só biblioteca padrão: PBKDF2 + SHAKE-256 + HMAC-SHA256)
  - `demo.py` · `config.py`
- **Frontend** (`static/`): PWA mobile-first sem build (Alpine.js 3, Tailwind, Chart.js, jsQR) em `index.html`, `app.js`,
  `static/js/*.js` e `sw.js`. v6.15: `app.js` tem o núcleo (`const base={...}`, estado, separadores, avisos) e os módulos
  `static/js/{api,registos,frota,fiscal,importacao}.js` acrescentam métodos em `window.KAVENTRA_MODULOS` (todos `defer`,
  depois de `app.js` e antes do Alpine). CSS pré-compilado em `static/styles.css`, gerado por `ferramentas/gerar_css.py` (Chrome/Edge sem
  janela + `static/vendor/tailwindcss.js`; voltar a correr sempre que houver classes novas); o `tailwindcss.js` já não é
  carregado pela página nem guardado na cache. Bibliotecas **locais** em `static/vendor/` (`alpine.min.js`,
  `chart.umd.min.js`, `jsQR.js`):
  nenhum pedido externo, funciona offline. Ao mudar ficheiros estáticos subir a cache em `sw.js` (`kaventra-vX-Y`, atual
  **`kaventra-v6-17`**; os testes verificam o valor). `index.html`/`app.js`/navegações em network-first (`no-store`).
- **Cache de frescura (`app.js`):** `seDesatualizado(chave, carregar)` evita repetir pedidos ao trocar de separador
  (dashboard por período, frota, definições, impostos) durante `FRESCO_MS` (30 s). Qualquer pedido não-GET bem-sucedido
  em `api()` incrementa `versaoDados` e invalida tudo; `invalidarDados()` corre em `periodoMudou`, `recarregarTudo` e
  `limparEstado`. Pesquisas com `debounce.250ms`. Expressões repetidas da UI vivem em métodos (`classeEfatura`,
  `podeConfirmar`, `classeConfirmado`, `textoConfirmado`, `kmPontos`, …).

## Separadores e interface

Administrador: **exatamente 5** separadores no Avançado e **4** no Dia a Dia (v6.15: Impostos só no Avançado; a
contabilidade vê sempre os 5; `abas()`), na barra superior no PC e inferior no telemóvel. Seletor Ano/Mês global no
cabeçalho, com o selo **🔒 Mês Fechado** (`#badge-mes-fechado`) quando o mês escolhido está fechado. Separador guardado
em `localStorage` (`kaventra.tab`); id desconhecido abre o primeiro.

- **Modo de interface (v6.14):** seletor «Dia a Dia | Avançado» (`#seletor-modo`, só admin/contabilidade) no cabeçalho;
  preferência por utilizador (`utilizadores.modo_interface`, omissão `simples`; admin do `.env` em `configuracoes`
  `modo_interface_env:<perfil>:<nome>`), lida de `/api/login`/`/api/sessao` e gravada com `mudarModo()`. O `<body>`
  recebe `modo-simples`; CSS: `.so-avancado` escondido no Dia a Dia, `.so-simples` escondido no Avançado,
  `.vista-tabela`/`.vista-cartoes` (Dia a Dia mostra sempre cartões). Pormenores técnicos atrás de «Ver detalhes»
  (`verDetalhes(k)`/`alternarDetalhes(k)`, estado `abertos`, chaves `f<id>`, `d<tabela><id>`, `v<matrícula>`).
  Ícones SVG inline com `icone(nome, classe)`.

1. **Resultados** (`dashboard`): no Dia a Dia, cartão **Saldo Operacional do Mês** (`#saldo-operacional`, S/IVA),
   faixa de alertas (`#faixa-alertas`), 4 atalhos grandes (`#atalhos-rapidos`) e **Últimos Movimentos**
   (`#ultimos-movimentos`, modal `data-dialogo="movimento"`). No Avançado: alertas unificados recolhíveis (prazos legais, manutenção por km, faturas vencidas,
   custos fixos/contratos a terminar), 4 KPIs S/IVA, tesouraria, tabela por matrícula (L/100 km, €/km), gráficos
   (incluindo «Evolução mensal» `#grafico-evolucao`), painel recolhível **Rentabilidade por Cliente & Rota**
   (`#painel-rentabilidade`, v6.16: Por cliente | Por rota, faturado S/IVA, nº de faturas, ticket médio, % do volume,
   20 maiores; `dash.rentabilidade`, `rentabilidadeVista`), Exportar Excel e **📦 Pacote Contabilidade (.zip)**. Cartão
   **Tesouraria real** (`#fluxo-caixa`, `fluxo_caixa` do dashboard, C/IVA): recebido/pago no período, por receber e por
   pagar (A Vencer | Vencido), saldo do período e previsto, lado a lado com o resultado económico S/IVA.
2. **Despesas** (`despesas`): pills Todas | Gasóleo/AdBlue | Oficina | Portagens & Outros | Custos Fixos Mensais |
   Faturas em Falta (e-Fatura); filtro de matrícula, pesquisa, importação de extratos. Junção no frontend de
   `/api/registos/{gasoleo|oficina|outros_gastos}`. Cada linha mostra «Registado por»; gasóleo de pesados de mercadorias
   sem km ou fatura mostra **⚠ Faltam dados ISP**. Oficina e Outros Gastos têm pagamento ao fornecedor (Pago |
   Pendente, vencimento, «Marcar Paga»; «Vencido» é só vista).
3. **Faturação** (`faturacao`): filtros Todas | Recebidas | A Vencer | Vencidas (a API aceita também Pendentes/Pagas); cartões de resumo de `GET /api/faturacao/resumo`
   (com filtro de matrícula, sem recarregar o Dashboard); «Marcar como Paga»; **✔ Confirmar Todos os Pagamentos**;
   **Importar SAF-T (XML)** com pré-visualização (matrícula editável; sem matrícula = GERAL) e «Marcar todas como Pagas».
4. **Frota** (`frota`): no Dia a Dia, resumo com «Quilómetros atuais», próxima revisão (`revisaoViatura`) e
   etiquetas IPO/Seguro/Tacógrafo (`etiquetasViatura`); o resto em «Ver detalhes». Cartão por matrícula com km atual e origem («1.701.000 km · via Gasóleo em 20/11/2026»), botão
   **Atualizar Km** (admin), prazos (Seguro/IPO/IUC/Tacógrafo/Licença-Alvará) com estado Em dia | Expira em X dias
   (≤ 30) | Caducado há X dias (`validades`), IUC do ano (Marcar Pago + comprovativo), barras dos planos de manutenção.
5. **Impostos** (`impostos`): no topo o cartão **Fecho do mês** (`#cartao-fecho`: 🔒 Fechar Mês / 🔓 Reabrir Mês, só
   admin; período = Ano + `mesBaseIva`). Parâmetros fiscais (regime IVA Mensal|Trimestral, Derrama %, Tributação
   Autónoma %, taxa de reembolso ISP €/L, IRC PME/normal em «avançado»; só admin grava). Período do IVA segue o cabeçalho (`mesBaseIva`; sem mês: mês atual no ano
   corrente, dezembro em anos passados); trimestral mostra 4 botões sincronizados (mudar o cabeçalho repõe
   `impostos.trimestre = null`). Cartão **IVA** (banner a pagar/crédito, liquidado, dedutível confirmado, saldo, prazo,
   dedutível por origem, alerta de IVA retido com «Resolver Faturas em Falta →», acordeão de faturas incluídas). Cartão
   **IRC e Tributação Autónoma** sempre acumulado anual (média mensal = reserva ÷ meses decorridos). Cartão **IUC**.
   Cartão **Mapa ISP trimestral** (`#cartao-isp`): litros elegíveis/bloqueados por pesado, valor a recuperar, motivos de
   bloqueio e exportação CSV/XLSX.

- **Definições** (⚙ no cabeçalho, só admin): Utilizadores e perfis (criar, credencial, viaturas permitidas, desativar,
  «Terminar Sessões», v6.16 **Viatura habitual** por utilizador com `viaturasHabitual`/`mudarHabitual`), Registo de
  auditoria, Cópias de segurança (criar ZIP, restaurar `.zip` ou `.zip.enc`, pasta externa; selo «🔐 cifrado» e aviso
  `#aviso-chave-backup`, v6.17 sempre visível, para guardar uma cópia do `.env`/`KAVENTRA_BACKUP_KEY` fora do PC) e no fim a
  **Zona de Perigo — Limpar Dados** (password de limpeza + escrever ZERAR).
- **Contabilidade:** os 5 separadores em consulta, sem Definições. **Motorista:** só o separador `meus` em **Modo
  Motorista** (`#modo-motorista`, v6.12): botões grandes ⛽ Registar Abastecimento (QR/foto), 🔧 Reportar Oficina /
  Anomalia, 🛣️ Atualizar Quilómetros (folha com «Último registo conhecido» e a validação de saltos) e 🧾 Outros Gastos;
  cartões «As minhas viaturas» (`#motorista-viaturas`: documentos e manutenção de `GET /api/motorista/painel`) e «Os
  meus últimos 10 registos» (`/api/meus-registos?limite=10`).
- Modal único **+ Novo Registo** (Gasóleo | Oficina | Outros Gastos | Faturação; motorista sem Faturação) com «Ler QR Code
  da Fatura (AT)» em destaque. v6.14: guiado em 3 passos (1 «Camião e Data», 2 valor e campos essenciais com
  `ajuda`, 3 «Mais opções» com os campos `extra:true` de `TABELAS`, `camposForm(extra)`), botão «← Voltar», resumo
  `#resumo-registo` (`resumoRegisto()`, `x-html` só com texto passado por `escHtml`), «Guardar Registo» e aviso verde
  «Registo guardado com sucesso» (4 s). v6.15: no telemóvel (Dia a Dia e Modo Motorista) o botão grande
  **«Ler QR Code da Fatura (Auto-preencher)»** fica no topo do formulário (`#btn-qr-topo`, `qrTopo()`); depois de
  guardar, o aviso verde mostra **Desfazer** durante 10 s (`#btn-desfazer`, `desfazerRegisto()` →
  `DELETE /api/registos/{tabela}/{id}?desfazer=1`, mesmas regras de mês fechado e 24 h). Botão **Duplicar** em Despesas, Faturação e «meus registos» (mesmos dados, data de hoje,
  sem nº de documento nem comprovativo; faturação volta a Pendente).
- Tabelas com vista de secretária (`hidden md:table`, `<tfoot>` com totais) e cartões no telemóvel (`md:hidden`, botões
  44 px); modais em *bottom-sheet* abaixo de 640 px. `comprimirImagem` reduz fotos a 1600 px/JPEG 0,78 antes de enviar ou
  guardar na fila offline.
- **Acessibilidade (v6.13, WCAG AA):** sem `text-slate-500`/`400` em texto (contraste); cada campo com `<label for>` ou
  `aria-label` (campos dinâmicos com `:id`/`:for`); botões só com ícone com `aria-label`. Todos os modais têm
  `role="dialog" aria-modal="true" data-dialogo="<chave>" tabindex="-1"`; `modalTopo()` diz qual está por cima,
  `fecharTopo()` (Escape global no `<body>`) fecha-o ou sai das Definições para `tabAnterior`; `focarModal` foca o
  primeiro campo editável (ecrã tátil: o diálogo) e devolve o foco ao fechar; `prenderTab` prende Tab/Shift+Tab.
  Novo modal: acrescentar a chave em `modalTopo`/`fecharTopo` e o atributo `data-dialogo`. Sem cookies além da sessão
  e sem rastreio (logo sem *banner* de cookies).
- **Empresa e RGPD (v6.13):** login com denominação/NIF (`#login-empresa`) e nota RGPD (`#nota-rgpd-login`); rodapé
  `#rodape` (`empresaTexto()`); modal «Privacidade & Auditoria (RGPD)» (`rgpdAberto`); cartão `#cartao-empresa` nas
  Definições (`carregarEmpresa`/`guardarEmpresa`; `empresa` em cache em `kaventra.empresa`). Na lista de utilizadores:
  RGPD JSON/CSV e «Anonimizar (RGPD)» (só desativados).
- **Login:** cartão central; escolher utilizador ou alternar Motorista (PIN) / Admin-Contabilidade (password); último
  utilizador em `kaventra.ultimoUtilizador`; «Sair» chama `limparEstado()`. **Fila offline (IndexedDB):** nunca descarta
  em 401/403, faixa com o número em espera, sincroniza após novo login; `client_uuid` (índice único) evita duplicados.
  v6.16: faixa âmbar persistente `#faixa-fila-offline` no cabeçalho (botão Sincronizar) com `textoFilaOffline()`:
  «Tem X registo(s) guardados no telemóvel à espera de ligação — não limpe os dados do navegador até sincronizar.»
- **Viatura habitual e âmbito do IVA (v6.16):** `matricula_habitual` vem do login/sessão (cache em `kaventra.habitual`)
  e `camposIniciais` pré-seleciona-a no passo 1 do registo guiado. Gasóleo, Oficina, Outros Gastos e Faturação têm o
  seletor `ambito_iva` («Nacional (PT)» / «Internacional / UE»; na faturação «Isento intracomunitário»; rótulos de
  `config.rotulos_opcoes`, `rotuloOpcao`); a faturação tem `rota` em «Mais opções».

## API (rotas em `main.py`)

- **Sessão:** `GET /api/health`, `/api/sessao`, `/api/auth/perfis` (**público**: `{auth_ativa, perfis:[{id,nome,perfil}],
  empresa:{nome,nif}}` só de ativos, nunca hashes nem `.env`), `POST /api/login` (`{password, utilizador_id?}`; sem id aceita qualquer
  credencial, p. ex. o admin do `.env`, que não aparece na lista), `POST /api/logout`, `GET /api/acesso`, `GET /api/config` (inclui `empresa`; v6.16 `ambitos_despesa`, `ambitos_faturacao`, `rotulos_opcoes`). `/api/login` e `/api/sessao` incluem
  `modo_interface` e (v6.16) `matricula_habitual`; `PATCH /api/utilizadores/me/interface` `{modo_interface: simples|avancado}` (v6.14; todos os perfis,
  `ROTAS_PROPRIAS` em `auth.py`; inválido → 400; sem sessão → 401; auditoria `MODO_INTERFACE`).
- **Empresa (v6.13):** `GET /api/empresa`, `PUT /api/empresa` `{nome, nif, morada, alvara}` (só admin; nome obrigatório,
  NIF com dígito de controlo, limites 120/9/250/60; auditoria `EDITAR_EMPRESA`).
- **Viaturas:** `GET|POST /api/viaturas`, `PUT|DELETE /api/viaturas/{matricula}`, `GET /api/viaturas/{matricula}/km?data=&tabela=&id=`
  e `PATCH /api/viaturas/{matricula}/km` `{km, forcar_km}` (admin e motorista nas suas viaturas; contabilidade não; GERAL → 400;
  auditoria `EDITAR` com antes/depois). `GET /api/viaturas` só devolve `km_atual/km_atualizado_em/km_origem` ao admin.
  v6.15: POST/PUT aceitam `peso_bruto_kg`, `cartao_frota_ativo`, `custo_aquisicao`, `tipo_motorizacao`
  (`CAMPOS_FISCAIS_VIATURA`).
- **Registos** (`gasoleo|oficina|outros_gastos|faturacao`): `GET|POST /api/registos/{tabela}`, `PUT|DELETE
  /api/registos/{tabela}/{id}` (`?desfazer=1` regista a auditoria `DESFAZER`, v6.15; v6.16 `ambito_iva` validado por
  tabela, inválido → 400, intracomunitário força `taxa_iva` 0; `rota` na faturação), `POST|DELETE
  .../{id}/comprovativo`, `GET /api/comprovativos/{nome}` (v6.15: única forma de ver comprovativos — exige sessão de
  admin ou contabilidade (motorista → 403), `X-Content-Type-Options: nosniff`; `dados/` nunca é servido como estático),
  `POST|DELETE .../{id}/confirmar` (POST admin/contabilidade grava `confirmado_por`; DELETE só admin),
  `POST /api/registos/{oficina|outros_gastos}/{id}/pagar` (`{data_pagamento?}`; v6.12; auditoria).
- **Faturação:** `POST /api/faturacao/{id}/pagar`, `POST /api/faturacao/pagar-todas` (`{ano, mes?, matricula?}`; admin e
  contabilidade; Pendente/Vencida → Paga com `data_recebimento` = hoje; auditoria), `GET /api/faturacao/resumo?ano=&mes=&matricula=`
  (= `relatorios.tesouraria` filtrada), `POST /api/faturacao/saft/analisar|importar` (`marcar_pagas`).
- **Painéis:** `GET /api/dashboard` (inclui `evolucao` de 12 meses, `alertas_contratos` e, v6.16, `rentabilidade`
  `{total_sem_iva, faturas, ticket_medio, clientes, rotas}`), `/api/alertas`, `/api/meus-registos`,
  `/api/anos`, `/api/efatura/pendentes`, `POST /api/qr-at/interpretar`.
- **Impostos:** `GET /api/impostos/iva` (`origens`, `prazo` com `data_limite/dias/estado`, `documentos`),
  `GET /api/impostos/iva/documentos?ano=&mes=|trimestre=` (mesma fonte `_documentos_iva` dos totais),
  `GET /api/impostos/irc` (`periodo: "acumulado_anual"`, `meses_decorridos`, `reserva_mensal_media`, `tributacao_autonoma`
  com `agravamento`, `pagamentos_por_conta` com `retencoes_fonte_anterior` e `coleta_liquida`), IVA com
  `iva_nao_dedutivel_passageiros` e `regime_caixa` (v6.15) e, v6.16, `iva_estrangeiro_ue`,
  `ue {documentos, base, iva, por_origem}` e `intracomunitario {documentos, base}`,
  `GET|PUT /api/impostos/config` (PUT só admin; valida tudo antes de gravar; `regime_iva` `mensal|trimestral`, omissão
  trimestral, linha `regime_iva` em `configuracoes`; v6.15: `primeiros_dois_anos_atividade` e `regime_iva_caixa` 0|1; v6.16: `retencoes_fonte_anterior` € ≥ 0), `GET|PUT /api/configuracoes` (só as 4 taxas numéricas), `GET /api/relatorios/isp-trimestral?ano=&trimestre=&formato=json|csv|xlsx`.
- **Meses fechados (v6.12):** `GET /api/periodos-fechados` (todos os perfis), `POST /api/periodos-fechados`
  `{periodo: "AAAA-MM", nota?}` e `DELETE /api/periodos-fechados/{periodo}` (só admin; auditoria `FECHAR_MES`/`REABRIR_MES`).
- **Motorista:** `GET /api/motorista/painel` (viaturas permitidas, ativas, sem GERAL: `km_atual`, `documentos` com estado,
  `manutencao`, `estado` ok|aviso|alerta).
- **IUC:** `GET|POST /api/iuc`, `POST /api/iuc/gerar`, `PUT|DELETE /api/iuc/{id}`, `POST|DELETE /api/iuc/{id}/comprovativo`.
- **Custos fixos e manutenção:** `GET|POST /api/custos-fixos`, `POST /api/custos-fixos/gerar`, `POST
  /api/custos-fixos/{id}/gerar-em-falta` (só admin), `PUT|DELETE /api/custos-fixos/{id}`, `GET|POST /api/manutencao`,
  `PUT|DELETE /api/manutencao/{id}`.
- **Importação/exportação:** `POST /api/importar/extrato/analisar|confirmar` (`atribuicoes` por linha), `POST
  /api/importar/gasoleo-csv` (CSV **ou XLSX**), `GET /api/exportar/excel`, `GET /api/exportar/contabilidade?ano=&mes=`.
- **Administração (só admin):** `GET|POST /api/utilizadores`, `PUT|DELETE /api/utilizadores/{id}` (DELETE = desativar;
  v6.16 `matricula_habitual`: '' ou viatura da frota, nunca GERAL, dentro das permitidas, senão 400; auditoria
  `ALTERAR_VIATURA_HABITUAL`; renomear a viatura atualiza-a),
  `POST /api/utilizadores/{id}/terminar-sessoes`, `GET /api/utilizadores/{id}/exportar-rgpd?formato=json|csv`
  (auditoria `EXPORTAR_RGPD`), `POST /api/utilizadores/{id}/anonimizar` (só desativados; auditoria `ANONIMIZAR`),
  `GET /api/auditoria`, `/api/demo` (GET/POST/DELETE), `GET /api/backup`,
  `GET /api/backups` (v6.15: `pasta_mensal`, `ultima_copia_externa`), `PUT /api/backups/destino` `{pasta}`, `POST /api/backups/automatico|zip|restaurar|restaurar-ficheiro` (v6.16: aceita `.zip` e `.zip.enc`; lista com `cifrado`),
  `POST /api/sistema/zerar` (`{password, confirmacao: "ZERAR"}`; v6.17: só do PC servidor ou da rede local,
  `auth.pedido_rede_local`; pelo túnel → 403 mesmo para o admin).
- Removidos na limpeza v6.10: a rota `/api/calcular-iva` (sem uso; o cálculo é feito no frontend) e a referência
  legada a `/api/motoristas` em `auth.py` (substituída por `/api/utilizadores` desde a v5).
- **Validações:** negativos, `NaN`/`inf`, IVA fora de 0–100 e anos fora de 2000–2100 → 400; erros do FastAPI em PT (422);
  exceções imprevistas → 500 PT genérico, sem traceback (registado no logger `kaventra`).

## Base de dados (`database.py`)

- **Tabelas:** `viaturas`, `gasoleo`, `oficina`, `outros_gastos`, `faturacao`, `iuc_registos`, `custos_fixos`,
  `manutencao_planos`, `configuracoes`, `utilizadores` (`nome` UNIQUE, `perfil` admin|contabilidade|motorista,
  `credencial_hash` PBKDF2, `viaturas_permitidas` '*' ou lista, `ativo`, `token_version`, `criado_em`; desativar nunca apaga),
  `auditoria_log` (só acrescenta: `data_hora`, `utilizador`, `perfil`, `acao`, `tabela`, `registo_id`, `detalhes` JSON,
  `origem_ip`; nunca credenciais) e `motoristas` (legado; a migração automática copia-a para `utilizadores` — manter).
- **Colunas aditivas:** `COLUNAS_V5` `registado_por` (4 tabelas de registos), `faturacao.import_hash` (índice único
  parcial) e `nif_cliente` · `COLUNAS_V6`/v6.2 `confirmado_por` em `gasoleo`/`oficina`/`outros_gastos` · `COLUNAS_V63`
  `custos_fixos.data_inicio/data_fim` · `COLUNAS_V67` `gasoleo.fornecedor` e categorias `Escritório`, `Comunicações`,
  `Impostos / Taxas` (`_alargar_categorias` reconstrói `outros_gastos`) · `COLUNAS_V68` `viaturas.km_atual`,
  `km_atualizado_em`, `km_origem`, `km_manual`, `km_manual_em`, `km_manual_confirmado` e `km_confirmado` em
  `gasoleo`/`oficina` · `COLUNAS_V612` `data_vencimento`, `estado_pagamento` (Pago|Pendente; NULL = Pago),
  `data_pagamento` em `oficina`/`outros_gastos` e `viaturas.validade_licenca` · `COLUNAS_V613`
  `utilizadores.anonimizado_em` · `COLUNAS_V614` `utilizadores.modo_interface` (TEXT DEFAULT 'simples';
  `MODOS_INTERFACE = ("simples", "avancado")`) · `COLUNAS_V615` em `viaturas`: `peso_bruto_kg` (INTEGER DEFAULT 40000),
  `cartao_frota_ativo` (INTEGER DEFAULT 1), `custo_aquisicao` (REAL DEFAULT 0), `tipo_motorizacao` (TEXT DEFAULT
  'combustao'; `MOTORIZACOES = ("combustao", "hibrido_plug_in", "eletrico")`). Opções fiscais v6.15 em `configuracoes`:
  `primeiros_dois_anos_atividade`, `regime_iva_caixa` (0/1) · `COLUNAS_V616`: `ambito_iva` (TEXT DEFAULT 'nacional')
  em `gasoleo`/`oficina`/`outros_gastos`/`faturacao` (`AMBITOS_IVA`; despesas `AMBITOS_DESPESA` nacional|ue_estrangeiro,
  faturação `AMBITOS_FATURACAO` nacional|isento_intracomunitario), `faturacao.rota` (TEXT DEFAULT '') e
  `utilizadores.matricula_habitual` (TEXT DEFAULT ''). Linha `retencoes_fonte_anterior` em `configuracoes`.
- **Empresa (v6.13):** linhas `empresa_nome` (omissão «Rafael Transportes»), `empresa_nif`, `empresa_morada`,
  `empresa_alvara` em `configuracoes` (`EMPRESA_PADRAO`, `INSERT OR IGNORE` no arranque).
- **`periodos_fechados` (v6.12):** `periodo` TEXT PK (AAAA-MM), `fechado_em`, `fechado_por`, `nota`. Reabrir apaga a linha
  (fica a auditoria).
- **Índices (`INDICES_CONSULTA`, v6.10, `CREATE INDEX IF NOT EXISTS` em `migrar()`):** por tabela de registos `ix_{t}_data`,
  `ix_{t}_dia` (expressão `substr(data,1,10)`, usada pelos filtros de período) e `ix_{t}_registado_por`;
  `ix_{oficina,outros_gastos}_estado_efatura`, `ix_faturacao_estado_pagamento`, `ix_outros_periodo_ref`. A matrícula já
  está coberta pelos `ix_*_mat_data`.
- `migrar()` corre no arranque e no restauro e recalcula o km de todas as viaturas. Mudanças **só aditivas**; nunca apagar
  tabelas nem dados. Filtros de período com `substr(data, 1, 10) BETWEEN` (datas com hora contam no último dia).
- Matrículas normalizadas para `00-AA-00` (`normalizar_matricula`, v6.11): `12rz06`, `12 RZ 06`, `12.rz.06` → `12-RZ-06`
  (3 pares só de letras ou só de algarismos, com os dois tipos); GERAL, reboques e estrangeiras só em maiúsculas.
  Registos e CSV de gasóleo usam `resolver_matricula` (se não existir tal e qual, procura a viatura pela chave);
  comparação solta com `chave_matricula` (só A-Z0-9). `migrar()` corrige viaturas sem hífenes (`_corrigir_matriculas`,
  ON UPDATE CASCADE; se a canónica já existir, os registos passam para ela e a variante fica inativa, nunca apagada).
  `GERAL` = custos/faturas sem viatura: só em Outros Gastos e Faturação; conta nos totais, IVA e IRC, sem €/km.

## Regras de negócio e fiscais

- **Cálculos operacionais sempre S/IVA** (resultado, margem, €/km, L/100 km); o c/IVA serve só tesouraria e IVA.
- **IVA dedutível exclui faturas em falta** (`Pedir 2ª Via`, `Sem Fatura`): IVA retido até confirmação no e-Fatura.
- **Gasóleo:** 100 % do IVA dedutível em viaturas de mercadorias (pesado, ligeiro, reboque); **50 %** em ligeiros de
  passageiros (`tipo_viatura`).
- **Oficina e Outros Gastos de Ligeiros de Passageiros (v6.15):** IVA **0 %** dedutível (art. 21.º CIVA;
  `passageiros: true` no documento, total em `iva_nao_dedutivel_passageiros`).
- **IVA de caixa (v6.15, opção `regime_iva_caixa`):** entram só as faturas recebidas (`data_recebimento`) e as despesas
  pagas (`data_pagamento`; gasóleo no ato) dentro do período.
- **IVA estrangeiro UE (v6.16, `ambito_iva = ue_estrangeiro`):** despesa paga noutro Estado-membro; o IVA fica fora
  do dedutível português (`ue: true`, `iva_ue`) e soma em `iva_estrangeiro_ue` (cartão «IVA Estrangeiro a Recuperar
  (UE)» `#cartao-iva-ue`; pedido no Portal das Finanças até 30/09 do ano seguinte). **Faturação intracomunitária**
  (`isento_intracomunitario`, art. 6.º CIVA): taxa 0, sem IVA liquidado, em `intracomunitario` (Declaração
  Recapitulativa, até ao dia 20 do mês seguinte). v6.17: nota `#nota-minimos-iva-ue` (mínimos 400 € trimestral /
  50 € anual, até 30/09). Registos antigos (NULL) contam como nacionais.
- **Prazo do IVA:** dia 20 do 2.º mês após o fim do período (`DIA_PRAZO_IVA`); sem prazo para o ano completo.
- **IRC** (estimativa): PME 15 % até 50 000 €, 19 % acima, mais derrama, mais **tributação autónoma** sobre as despesas
  S/IVA de Ligeiros de Passageiros (devida mesmo sem lucro). v6.15: taxa por viatura (`taxa_ta_viatura`, `TA_ESCALOES`)
  pelo `custo_aquisicao` e `tipo_motorizacao`; v6.16 (escalões de 2025): combustão < 37 500 € 8 %, 37 500 € a 45 000 €
  (inclusive) 25 %, acima 32 %; híbrido plug-in com os mesmos limites 2,5/7,5/15 %; elétrico ≤ 62 500 € 0 %, acima 10 %; sem custo → taxa manual (10 % por omissão). **+10 pp**
  (`TA_AGRAVAMENTO`) com prejuízo fiscal, exceto nos dois primeiros anos de atividade. **Pagamentos por conta**
  (`pagamentos_por_conta`): coleta do ano anterior × 80 % (VN ≤ 500 000 €) ou 95 %, em 3 prestações (31/07, 30/09,
  15/12); v6.16: base = coleta − `retencoes_fonte_anterior` (`coleta_liquida`, nunca negativa); base < 200 €
  dispensa. Tudo estimativa de gestão.
- **Auditoria ISP** (`relatorios.motivos_isp`): só Pesados de Mercadorias; gasóleo sem `km` ou sem fatura
  (`comprovativo_path` e `documento_ref` vazios) fica `isp_em_falta`/`isp_incompleto`. Só sinaliza.
- **Custos fixos:** lançados em Outros Gastos uma vez por mês (`custo_fixo_id` + `periodo_ref`, único); IVA Isento 0 % ou
  Sujeito 23 %. Vigência `data_inicio` (obrigatória) a `data_fim` (NULL = contínuo; nunca anterior → 400). «Gerar» ignora
  custos fora de vigência e devolve `criados/existentes/fora_vigencia`; `gerar-em-falta` lança os meses em falta sem
  duplicar; listagem com `estado_vigencia` e `meses_em_falta`. Contratos a ≤ 30 dias do fim ou terminados há ≤ 15 dias
  aparecem nos alertas. **IUC** Pago gera despesa isenta e remove-a se voltar a Agendado.
- **Meses fechados (`periodos.py`):** registo com data num mês fechado → 403 `{detail, periodo, periodo_fechado: true}`
  «O mês AAAA-MM está fechado para contabilidade. Reabra o período na aba Impostos se precisar de efetuar alterações.» ao
  criar, editar (data antiga ou nova), apagar, importar (CSV de gasóleo, extratos, e-Fatura, SAF-T: rollback do ficheiro
  inteiro) e no IUC Pago. `PeriodoFechado` não é `ValueError` (as importações apanham `ValueError` por linha). Custos fixos
  de um mês fechado não são lançados. Comprovativos, confirmar, pagar, zerar, demo e restauro não são verificados. A fila
  offline mantém o item com o motivo (403 com sessão válida).
- **Reembolso ISP (`isp.py`):** só Pesados de Mercadorias e produto `Gasóleo`; elegível com litros, km, fatura (anexo ou
  nº), NIF do emitente válido (se preenchido; módulo 11) e confirmação e-Fatura (`confirmado_por` ou importado); valor =
  litros elegíveis × `taxa_reembolso_isp` (0,15 €/L por omissão, 0–1). v6.15: só com `peso_bruto_kg` ≥ 35 000
  (`MOTIVO_PESO`); **teto anual de 35 000 L por viatura** (`TETO_ANUAL_LITROS`, conta desde 1 de janeiro; o
  abastecimento que passa o teto é dividido e o excedente fica `MOTIVO_TETO`, `litros_excedente_teto`,
  `teto_restante`); `cartao_frota_ativo = 0` → aviso `AVISO_CARTAO_FROTA` (não bloqueia). v6.17: gasóleo
  `ue_estrangeiro` → `MOTIVO_UE` (sem ISP português pago; também fora de `relatorios.motivos_isp`).
- **Tesouraria real (`relatorios.fluxo_caixa`, C/IVA):** recebido = faturas Pagas por `data_recebimento`; pago = gasóleo
  (na data) + despesas Pagas por `data_pagamento`; em aberto separa A Vencer/Vencido (vencimento das despesas = data do
  documento + 30 dias se Pendente sem data).
- **Validades documentais:** `estado_validade` → `em_dia`, `a_expirar` (≤ 30 dias) ou `caducado`.
- **Manutenção:** km restantes = (última revisão + intervalo) − km atual; alerta com ≤ 2 500 km ou em atraso. `listar`
  usa `odometro.maior_por_viatura` (uma consulta para a frota toda) e uma janela `MAX(...) OVER (PARTITION BY matricula)`.

## Conta-quilómetros (`odometro.py`)

- Leitura válida: km > 0 e (≤ `KM_MAXIMO` 3.500.000 ou `km_confirmado`). `km_atual` = maior leitura válida entre
  gasóleo, oficina e manual; recalculado na mesma transação ao criar/editar/apagar/sincronizar gasóleo ou oficina, nas
  importações e no exemplo. Para cálculos usar o valor em direto (`maior_por_viatura`/`km_atual()`), não a coluna.
- **Validação** (registo e edição) contra a maior leitura válida com data ≤ à do registo (o próprio não conta): inferior
  → 400; salto > `SALTO_MAXIMO` 25.000 → 400 «Salto suspeito…»; > 3.500.000 → 400 «Quilometragem irrealista…». Resposta com
  `km_suspeito: true`, `km`, `anterior`; `forcar_km=true` grava com `km_confirmado = 1`. UI: «Último registo conhecido»,
  diferença em direto e caixa «Confirmar mesmo esta quilometragem» (`KM_SALTO_MAXIMO` em `app.js`).
- **Km formatados** (`calculos.parse_km`, `lerKm` em `app.js`; v6.11): `"1.712.450"`, `"1 712 450 km"`, `"1,712,450"` e
  `"150.000"` → inteiro (grupos de 3 algarismos são sempre milhares). Usado nos registos, PATCH km, extratos e CSV.
- **Km da descrição** (`km_do_texto`): sem km no registo, lê «Km: 1.704.500», «Odómetro 1704500», «1704500 kms»,
  «Quilómetros: …» (1.000–3.500.000) de `descricao`/`documento_ref`/`fornecedor`; aplica se for superior à anterior
  (v6.11: mesmo com salto > 25.000), sem validação de salto e sem bloquear. Gasóleo aceita `fornecedor` na API.
- **Importações** (`FiltroImportacao`): só km > 3.500.000 (números corruptos: NIF, nº de cartão) → km vazio, linha
  importada com `aviso_km`; v6.11: salto grande já não apaga os km de faturas reais
  (`km_ignorados`/`avisos_km`). `confirmar_extrato` e o CSV de gasóleo devolvem `odometros_atualizados` e «N odómetro(s)
  atualizado(s)»; a UI chama `recarregarTudo()`.
- **Km percorridos / L/100 km** (`calculos.sequencia_km`): maior cadeia cronológica de leituras sem recuos nem saltos
  > 25.000 km; o dashboard obtém os abastecimentos de todas as viaturas numa só consulta.

## Importações

- **Leitura comum (`leitura.ler_tabela`):** CSV `;`/`,`/tab (o mais frequente), UTF-8 (BOM), UTF-16 BOM, cp1252,
  latin-1; XLSX primeira folha. Cabeçalhos comparados sem acentos/maiúsculas (`chave`); só as colunas necessárias
  (`CAMPOS`, `_sugerir`), em qualquer ordem.
- **Tipos:** Via Verde, cartão de combustível (IVA em %, ou €), e-Fatura e personalizado (`destino=auto`). `detetar`
  deduz o destino pelo texto: combustível/AdBlue → gasóleo; oficina/pneus/marcas → oficina; portagens → Outros Gastos
  `Portagens / Via Verde`; seguros → `Seguro`; telecomunicações → `Comunicações`; escritório/software/eletricidade/
  contabilidade → `Escritório`; impostos → `Impostos / Taxas`. `faturacao` não é destino de importação.
- **Matrícula:** Gasóleo e Oficina exigem viatura da frota (senão `pendente_matricula`, não gravada, «⚠ Escolher
  viatura»); Outros Gastos sem matrícula → GERAL. Correções por linha em `atribuicoes` (`destino`, `categoria`,
  `matricula`, `data`, `fornecedor`, `documento`, `valor_sem_iva`, `valor_iva`, `incluir`; inválidos → 400 antes de gravar).
- **Dados em falta:** `calcular_valores` deriva valores (final+taxa assume 23 %); fornecedor/descrição com fallback
  `ORIGEM_PADRAO`; `_estado_efatura` automático (e-Fatura/Via Verde/cartão/com documento → `Confirmada e-Fatura`; taxa 0
  em Outros → `Isento IVA`; resto → `Pedir 2ª Via`).
- **e-Fatura:** combustível exige matrícula (nunca GERAL); portagens ficam `sobreposto` (forçável); notas de crédito
  ignoradas. **Deduplicação:** `import_hash` por linha (`tipo|chave_matricula|data|valor|ref`), conteúdo
  (`_conteudo_importado`) e, na e-Fatura, data + total contra todos os registos (`_conteudo_global`, contagem consumível).
- **SAF-T (`saft.py`):** `SalesInvoices`; ignora anuladas (`A`) e `NC`; recusa DOCTYPE/ENTITY; `import_hash` =
  sha256(`saft|nº|data|total`); sem matrícula da frota → GERAL (`sem_viatura`); deteção genérica exige hífen.

## Autenticação (`auth.py`)

- **admin** (tudo); **contabilidade** (consulta os 5 separadores, exporta, importa extratos e SAF-T, altera Estado
  e-Fatura, marca Paga, confirma registos; sem Definições, utilizadores, restauro, apagar nem alterar valores —
  `ESCRITA_CONTABILIDADE`, `GET_BLOQUEADO_CONTABILIDADE`); **motorista** (`GET_MOTORISTA`: config, viaturas,
  meus-registos; só Gasóleo, Oficina e Outros Gastos nas `viaturas_permitidas` ('*' = todas exceto GERAL); edita/apaga os
  seus registos nas primeiras 24 h (`JANELA_CORRECAO_H`) se não confirmados).
- Cookie HttpOnly `kaventra_sessao` (`u:<id>:<versão>`); cada pedido valida `ativo` e `token_version` (revogação
  instantânea ao mudar credencial, desativar ou terminar sessões). Utilizadores do `.env` não são revogáveis.
  Credenciais únicas. Bloqueio após `MAX_FALHAS` (8) em 15 min por origem → 429 `{detail, segundos}` + `Retry-After`.
- PINs de motorista: `KAVENTRA_DRIVER_PIN`, `KAVENTRA_DRIVER_PINS` (`PIN:Nome,…`) e a tabela `utilizadores`. O nome grava-se
  em `registado_por` (admin = "Admin"). Middleware regista POST/PUT/PATCH/DELETE bem-sucedidos em `auditoria_log`.

## Cópias de segurança e limpeza

- **Backup/restauro (`backup_zip.py`):** base copiada com `sqlite3.Connection.backup()` (nunca `-wal`/`-shm`); ZIP com a
  base, `comprovativos/` e `segredo.key`. Restaurar cria `dados/backups/pre_restore_AAAA-MM-DD_HHMMSS.db`, valida, restaura
  com `backup()`, preserva `utilizadores`/`auditoria_log` em uso e **não substitui** o `segredo.key`. v6.15: logo a
  seguir corre `migrar()` (via `db.inicializar()`), antes de repor os acessos; a resposta traz `migrado: true`.
- **Cópia externa da BD (v6.12):** `copiar_bd_externa` grava `KAVENTRA_db_AAAA-MM-DD.db` (manual: `_HHMMSS`) via
  `Connection.backup()` e ficheiro `.part` em `KAVENTRA_BACKUP_DIR`; pasta ausente (disco desligado) → `erro`, nunca a
  cria; retenção de 30 dias só em `KAVENTRA_db_*`. Corre no backup diário, em `POST /api/backup`, `/api/backups/zip` e
  no menu do ícone.
- **Automático diário:** o vigilante corre `backup_automatico_se_necessario()` no arranque e de 30 em 30 min; cria
  `dados/backups/auto_AAAA-MM-DD.zip` se faltar. `KAVENTRA_BACKUP_DIR` recebe uma cópia extra (falha → `externa: false` +
  `erro`, a local mantém-se). Retenção: apaga só `auto_*.zip` com mais de 30 dias; nunca `KAVENTRA_backup_*`,
  `pre_restore_*`, `pre_zerar_*` nem os mensais.
- **Cifra das cópias externas (v6.16, `cifra.py`):** tudo o que vai para `KAVENTRA_BACKUP_DIR` (ZIP diário, manual,
  mensal e a BD solta) é gravado só cifrado (`.zip.enc`/`.db.enc`, nunca em claro fora do PC); as cópias em
  `dados/backups/` ficam em `.zip`. Chave `KAVENTRA_BACKUP_KEY` no `.env`, criada na primeira cópia
  (`cifra.segredo()`); formato `KAVENC1` + sal + nonce + cifrado + HMAC (verificado antes de desencriptar). Restaurar
  deteta a cifra pela assinatura; chave errada ou ficheiro alterado → 400 sem tocar nos dados. Manual:
  `python -m app.cifra desencriptar <ficheiro.enc> [destino]`.
- **Cópia mensal (v6.15):** `garantir_mensal` cria uma vez por mês `dados/backups/mensal/kaventra_AAAA-MM.zip` (a
  partir do ZIP diário); **nunca é apagada**. Aparece na lista de backups com origem `mensal`.
- **Última cópia externa (v6.15):** `registar_copia_externa` grava `dados/backups/ultima_copia_externa.json`
  (`data`, `estado` OK|Erro, `ficheiro`, `erro`); painel de backups `#estado-copia-externa`.
- **Zerar (`zerar.py`):** só admin, exige `KAVENTRA_RESET_PASSWORD` no `.env` (vazia → 403; `hmac.compare_digest`) e
  `ZERAR`; v6.17: só a partir de 127.0.0.1/::1, da rede local 192.168.*/10.* ou do próprio PC por um endereço seu (IP
  Tailscale 100.x: origem = endereço local da ligação, `auth._do_proprio_pc`); cabeçalhos do túnel Cloudflare/Tailscale
  ou `X-Forwarded-For` externo → 403 e `ACESSO_NEGADO`. Cria `pre_zerar_*.db`, apaga registos, IUC, custos fixos, planos, viaturas e `comprovativos/`; preserva
  `utilizadores`, `configuracoes` e `auditoria_log`; repõe `GERAL`. Auditoria `ZERAR_SISTEMA`/`ACESSO_NEGADO`.
- **RGPD (`rgpd.py`, v6.13):** exportação JSON/CSV (perfil sem credenciais, registos lançados/confirmados, auditoria).
  Anonimizar só desativados: nome `Utilizador Anonimizado #ID` (prefixo reservado), credencial aleatória,
  `token_version + 1`, `anonimizado_em`; não volta a ser ativado nem recebe credencial. **Nunca** altera `registado_por`,
  `confirmado_por` nem `auditoria_log` (conservação fiscal de 10 anos; art. 17.º, n.º 3, al. b) do RGPD).
- **Pacote do contabilista:** `EMPRESA.txt` (identificação da empresa), `KAVENTRA_AAAA-MM.xlsx` + `Comprovativos/{Gasoleo|Oficina|Outros_Gastos|IUC}/AAAA-MM-DD_MATRICULA_Categoria_ValorSemIVA_EUR.ext`.

## Servidor e arranque

- `servidor_tray.py`: ícone junto ao relógio (pystray + uvicorn, porta 8000); `INICIAR_KAVENTRA.vbs` lança sem janela
  (pythonw). Fechar o browser não para o servidor. Menu «Impedir suspensão do PC» (`SetThreadExecutionState`, estado em
  `KAVENTRA_IMPEDIR_SUSPENSAO=1|0` no `.env`).
- Vigilante (v6.12): verifica de 30 em 30 s; 2 falhas seguidas da API local → reinicia o servidor FastAPI; log em
  `dados/servidor.log` com rotação.
- Acesso externo: Tailscale Funnel ou Cloudflare Tunnel (`KAVENTRA_TUNEL` = `auto|tailscale|cloudflare|temporario|nenhum`);
  o vigilante reinicia o túnel após 2 falhas.
- Arranque com o Windows: tarefa agendada **`KAVENTRA_Servidor`** (`app/arranque.py`; início de sessão, atraso `PT10S`,
  `pythonw.exe` do venv + `servidor_tray.py`, pasta = raiz). Criar/remover com `ATIVAR_ARRANQUE_WINDOWS.bat`
  (`... desativar`) ou no menu do ícone. Verificar: `schtasks /query /tn "KAVENTRA_Servidor"`.

## Segurança (inegociável)

- **Nunca versionar** `dados/`, `.env`, `bin/`, `.venv/`, `venv/` nem `Admin/` (confirmar com `git status` antes de cada
  commit). O repositório GitHub continua **privado**.
- Antes de reiniciar o servidor real após mudanças ao esquema ou índices, copiar `dados/transportes.db` (ex.: `pre_vXX_`)
  e voltar a contar os registos depois.
- Testes usam base temporária; `tests/conftest.py` isola também o `.env`, `config.ENV_PATH` e `KAVENTRA_BACKUP_DIR`.
- Passwords nunca em ficheiros versionados (`.env.example` tem as chaves vazias).

## Comandos

```powershell
.\venv\Scripts\python.exe run.py --abrir        # servidor em consola (http://localhost:8000)
.\venv\Scripts\pythonw.exe servidor_tray.py     # servidor em segundo plano (ou INICIAR_KAVENTRA.vbs)
.\venv\Scripts\python.exe -m pytest -q          # testes
.\venv\Scripts\python.exe -m app.arranque ativar|desativar|estado
node --check static/app.js                      # obrigatório antes de commits que mexam em JS (e static/js/*.js)
.\venv\Scripts\python.exe ferramentas\gerar_css.py   # regenerar static/styles.css após classes novas
.\venv\Scripts\python.exe ferramentas\gerar_css.py --check   # v6.16: exit 1 se faltar CSS para alguma classe
```

Instalação: `INSTALAR.bat`. Configuração: `.env` (modelo `.env.example`). Testes em `tests/` (`test_api`,
`test_base_dados`, `test_calculos`, `test_fiscal`, `test_v2`, `test_v4`, `test_v42`, `test_v5`, `test_v6`, `test_v61` …
`test_v69`, `test_v611`, `test_v612`, `test_v613`, `test_v614`, `test_v615`, `test_v616`, `test_v617`), a bancada de um ano fiscal completo
`test_bancada_completa` (v6.17: 2025 jan–dez ao cêntimo — IVA trimestral/mensal/caixa, IRC/PPC/TA, ISP, €/km, IUC,
Desfazer, mês fechado, backup cifrado; só em `tmp_path`) e fluxos de ponta a ponta em
`test_e2e_fluxos` (v6.16: motorista + Desfazer, IVA UE, fechar/reabrir mês, backup cifrado + restauro com migração).
**CI (v6.15):** `.github/workflows/ci.yml` corre `pytest`, `gerar_css.py --check` (v6.16) e `node --check` em todo o
JS de `static/` a cada push e pull request
(Windows, Python 3.13). Nunca escrever `\n` dentro de heredocs do shell para `app.js`; usar o editor. Estado, histórico e
correções em `DIAGNOSTICO_E_AUDITORIA_KAVENTRA.md`.

## Convenções

- Português europeu na interface, erros e commits. Mudanças aditivas à BD. Sem `except` silenciosos: capturar a exceção
  específica ou registar no log. Commits terminam com a linha de co-autoria da sessão.

> **LEMBRETE FINAL (ATUALIZAR CLAUDE.md):** antes de cada `git commit`, atualizar este ficheiro se o commit tocar na base
> de dados, nos separadores/rotas, nas regras fiscais ou nos scripts de arranque.
