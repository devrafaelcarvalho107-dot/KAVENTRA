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
  - `demo.py` · `config.py`
- **Frontend** (`static/`): PWA mobile-first sem build (Alpine.js 3, Tailwind, Chart.js, jsQR) em `index.html`, `app.js`,
  `sw.js`. Bibliotecas **locais** em `static/vendor/` (só `alpine.min.js`, `tailwindcss.js`, `chart.umd.min.js`, `jsQR.js`):
  nenhum pedido externo, funciona offline. Ao mudar ficheiros estáticos subir a cache em `sw.js` (`kaventra-vX-Y`, atual
  **`kaventra-v6-11`**; os testes verificam o valor). `index.html`/`app.js`/navegações em network-first (`no-store`).
- **Cache de frescura (`app.js`):** `seDesatualizado(chave, carregar)` evita repetir pedidos ao trocar de separador
  (dashboard por período, frota, definições, impostos) durante `FRESCO_MS` (30 s). Qualquer pedido não-GET bem-sucedido
  em `api()` incrementa `versaoDados` e invalida tudo; `invalidarDados()` corre em `periodoMudou`, `recarregarTudo` e
  `limparEstado`. Pesquisas com `debounce.250ms`. Expressões repetidas da UI vivem em métodos (`classeEfatura`,
  `podeConfirmar`, `classeConfirmado`, `textoConfirmado`, `kmPontos`, …).

## Separadores e interface

Administrador: **exatamente 5** separadores (barra superior no PC, inferior no telemóvel). Seletor Ano/Mês global no
cabeçalho. Separador guardado em `localStorage` (`kaventra.tab`); id desconhecido abre o primeiro.

1. **Resultados** (`dashboard`): alertas unificados recolhíveis (prazos legais, manutenção por km, faturas vencidas,
   custos fixos/contratos a terminar), 4 KPIs S/IVA, tesouraria, tabela por matrícula (L/100 km, €/km), gráficos
   (incluindo «Evolução mensal» `#grafico-evolucao`), Exportar Excel e **📦 Pacote Contabilidade (.zip)**.
2. **Despesas** (`despesas`): pills Todas | Gasóleo/AdBlue | Oficina | Portagens & Outros | Custos Fixos Mensais |
   Faturas em Falta (e-Fatura); filtro de matrícula, pesquisa, importação de extratos. Junção no frontend de
   `/api/registos/{gasoleo|oficina|outros_gastos}`. Cada linha mostra «Registado por»; gasóleo de pesados de mercadorias
   sem km ou fatura mostra **⚠ Faltam dados ISP**.
3. **Faturação** (`faturacao`): filtros Pendentes/Vencidas/Pagas; cartões de resumo de `GET /api/faturacao/resumo`
   (com filtro de matrícula, sem recarregar o Dashboard); «Marcar como Paga»; **✔ Confirmar Todos os Pagamentos**;
   **Importar SAF-T (XML)** com pré-visualização (matrícula editável; sem matrícula = GERAL) e «Marcar todas como Pagas».
4. **Frota** (`frota`): cartão por matrícula com km atual e origem («1.701.000 km · via Gasóleo em 20/11/2026»), botão
   **Atualizar Km** (admin), prazos (Seguro/IPO/IUC/Tacógrafo), IUC do ano (Marcar Pago + comprovativo), barras dos
   planos de manutenção.
5. **Impostos** (`impostos`): parâmetros fiscais (regime IVA Mensal|Trimestral, Derrama %, Tributação Autónoma %, IRC
   PME/normal em «avançado»; só admin grava). Período do IVA segue o cabeçalho (`mesBaseIva`; sem mês: mês atual no ano
   corrente, dezembro em anos passados); trimestral mostra 4 botões sincronizados (mudar o cabeçalho repõe
   `impostos.trimestre = null`). Cartão **IVA** (banner a pagar/crédito, liquidado, dedutível confirmado, saldo, prazo,
   dedutível por origem, alerta de IVA retido com «Resolver Faturas em Falta →», acordeão de faturas incluídas). Cartão
   **IRC e Tributação Autónoma** sempre acumulado anual (média mensal = reserva ÷ meses decorridos). Cartão **IUC**.

- **Definições** (⚙ no cabeçalho, só admin): Utilizadores e perfis (criar, credencial, viaturas permitidas, desativar,
  «Terminar Sessões»), Registo de auditoria, Cópias de segurança (criar ZIP, restaurar, pasta externa) e no fim a
  **Zona de Perigo — Limpar Dados** (password de limpeza + escrever ZERAR).
- **Contabilidade:** os 5 separadores em consulta, sem Definições. **Motorista:** só o separador `meus`.
- Modal único **+ Novo Registo** (Gasóleo | Oficina | Outros Gastos | Faturação; motorista sem Faturação) com «Ler QR Code
  da Fatura (AT)» em destaque. Botão **Duplicar** em Despesas, Faturação e «meus registos» (mesmos dados, data de hoje,
  sem nº de documento nem comprovativo; faturação volta a Pendente).
- Tabelas com vista de secretária (`hidden md:table`, `<tfoot>` com totais) e cartões no telemóvel (`md:hidden`, botões
  44 px); modais em *bottom-sheet* abaixo de 640 px. `comprimirImagem` reduz fotos a 1600 px/JPEG 0,78 antes de enviar ou
  guardar na fila offline.
- **Login:** cartão central; escolher utilizador ou alternar Motorista (PIN) / Admin-Contabilidade (password); último
  utilizador em `kaventra.ultimoUtilizador`; «Sair» chama `limparEstado()`. **Fila offline (IndexedDB):** nunca descarta
  em 401/403, faixa com o número em espera, sincroniza após novo login; `client_uuid` (índice único) evita duplicados.

## API (rotas em `main.py`)

- **Sessão:** `GET /api/health`, `/api/sessao`, `/api/auth/perfis` (**público**: `{auth_ativa, perfis:[{id,nome,perfil}]}`
  só de ativos, nunca hashes nem `.env`), `POST /api/login` (`{password, utilizador_id?}`; sem id aceita qualquer
  credencial, p. ex. o admin do `.env`, que não aparece na lista), `POST /api/logout`, `GET /api/acesso`, `GET /api/config`.
- **Viaturas:** `GET|POST /api/viaturas`, `PUT|DELETE /api/viaturas/{matricula}`, `GET /api/viaturas/{matricula}/km?data=&tabela=&id=`
  e `PATCH /api/viaturas/{matricula}/km` `{km, forcar_km}` (admin e motorista nas suas viaturas; contabilidade não; GERAL → 400;
  auditoria `EDITAR` com antes/depois). `GET /api/viaturas` só devolve `km_atual/km_atualizado_em/km_origem` ao admin.
- **Registos** (`gasoleo|oficina|outros_gastos|faturacao`): `GET|POST /api/registos/{tabela}`, `PUT|DELETE
  /api/registos/{tabela}/{id}`, `POST|DELETE .../{id}/comprovativo`, `GET /api/comprovativos/{nome}`,
  `POST|DELETE .../{id}/confirmar` (POST admin/contabilidade grava `confirmado_por`; DELETE só admin).
- **Faturação:** `POST /api/faturacao/{id}/pagar`, `POST /api/faturacao/pagar-todas` (`{ano, mes?, matricula?}`; admin e
  contabilidade; Pendente/Vencida → Paga com `data_recebimento` = hoje; auditoria), `GET /api/faturacao/resumo?ano=&mes=&matricula=`
  (= `relatorios.tesouraria` filtrada), `POST /api/faturacao/saft/analisar|importar` (`marcar_pagas`).
- **Painéis:** `GET /api/dashboard` (inclui `evolucao` de 12 meses e `alertas_contratos`), `/api/alertas`, `/api/meus-registos`,
  `/api/anos`, `/api/efatura/pendentes`, `POST /api/qr-at/interpretar`.
- **Impostos:** `GET /api/impostos/iva` (`origens`, `prazo` com `data_limite/dias/estado`, `documentos`),
  `GET /api/impostos/iva/documentos?ano=&mes=|trimestre=` (mesma fonte `_documentos_iva` dos totais),
  `GET /api/impostos/irc` (`periodo: "acumulado_anual"`, `meses_decorridos`, `reserva_mensal_media`, `tributacao_autonoma`),
  `GET|PUT /api/impostos/config` (PUT só admin; valida tudo antes de gravar; `regime_iva` `mensal|trimestral`, omissão
  trimestral, linha `regime_iva` em `configuracoes`), `GET|PUT /api/configuracoes` (só as 4 taxas numéricas).
- **IUC:** `GET|POST /api/iuc`, `POST /api/iuc/gerar`, `PUT|DELETE /api/iuc/{id}`, `POST|DELETE /api/iuc/{id}/comprovativo`.
- **Custos fixos e manutenção:** `GET|POST /api/custos-fixos`, `POST /api/custos-fixos/gerar`, `POST
  /api/custos-fixos/{id}/gerar-em-falta` (só admin), `PUT|DELETE /api/custos-fixos/{id}`, `GET|POST /api/manutencao`,
  `PUT|DELETE /api/manutencao/{id}`.
- **Importação/exportação:** `POST /api/importar/extrato/analisar|confirmar` (`atribuicoes` por linha), `POST
  /api/importar/gasoleo-csv` (CSV **ou XLSX**), `GET /api/exportar/excel`, `GET /api/exportar/contabilidade?ano=&mes=`.
- **Administração (só admin):** `GET|POST /api/utilizadores`, `PUT|DELETE /api/utilizadores/{id}` (DELETE = desativar),
  `POST /api/utilizadores/{id}/terminar-sessoes`, `GET /api/auditoria`, `/api/demo` (GET/POST/DELETE), `GET /api/backup`,
  `GET /api/backups`, `PUT /api/backups/destino` `{pasta}`, `POST /api/backups/automatico|zip|restaurar|restaurar-ficheiro`,
  `POST /api/sistema/zerar` (`{password, confirmacao: "ZERAR"}`).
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
  `gasoleo`/`oficina`.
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
- **Prazo do IVA:** dia 20 do 2.º mês após o fim do período (`DIA_PRAZO_IVA`); sem prazo para o ano completo.
- **IRC** (estimativa): PME 15 % até 50 000 €, 19 % acima, mais derrama, mais **tributação autónoma** = taxa (10 % por
  omissão) × despesas S/IVA de Ligeiros de Passageiros (devida mesmo sem lucro; uma só consulta agregada).
- **Auditoria ISP** (`relatorios.motivos_isp`): só Pesados de Mercadorias; gasóleo sem `km` ou sem fatura
  (`comprovativo_path` e `documento_ref` vazios) fica `isp_em_falta`/`isp_incompleto`. Só sinaliza.
- **Custos fixos:** lançados em Outros Gastos uma vez por mês (`custo_fixo_id` + `periodo_ref`, único); IVA Isento 0 % ou
  Sujeito 23 %. Vigência `data_inicio` (obrigatória) a `data_fim` (NULL = contínuo; nunca anterior → 400). «Gerar» ignora
  custos fora de vigência e devolve `criados/existentes/fora_vigencia`; `gerar-em-falta` lança os meses em falta sem
  duplicar; listagem com `estado_vigencia` e `meses_em_falta`. Contratos a ≤ 30 dias do fim ou terminados há ≤ 15 dias
  aparecem nos alertas. **IUC** Pago gera despesa isenta e remove-a se voltar a Agendado.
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
  com `backup()`, preserva `utilizadores`/`auditoria_log` em uso e **não substitui** o `segredo.key`.
- **Automático diário:** o vigilante corre `backup_automatico_se_necessario()` no arranque e de 30 em 30 min; cria
  `dados/backups/auto_AAAA-MM-DD.zip` se faltar. `KAVENTRA_BACKUP_DIR` recebe uma cópia extra (falha → `externa: false` +
  `erro`, a local mantém-se). Retenção: apaga só `auto_*.zip` com mais de 30 dias; nunca `KAVENTRA_backup_*`,
  `pre_restore_*`, `pre_zerar_*`.
- **Zerar (`zerar.py`):** só admin, exige `KAVENTRA_RESET_PASSWORD` no `.env` (vazia → 403; `hmac.compare_digest`) e
  `ZERAR`. Cria `pre_zerar_*.db`, apaga registos, IUC, custos fixos, planos, viaturas e `comprovativos/`; preserva
  `utilizadores`, `configuracoes` e `auditoria_log`; repõe `GERAL`. Auditoria `ZERAR_SISTEMA`/`ACESSO_NEGADO`.
- **Pacote do contabilista:** `KAVENTRA_AAAA-MM.xlsx` + `Comprovativos/{Gasoleo|Oficina|Outros_Gastos|IUC}/AAAA-MM-DD_MATRICULA_Categoria_ValorSemIVA_EUR.ext`.

## Servidor e arranque

- `servidor_tray.py`: ícone junto ao relógio (pystray + uvicorn, porta 8000); `INICIAR_KAVENTRA.vbs` lança sem janela
  (pythonw). Fechar o browser não para o servidor.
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
node --check static/app.js                      # obrigatório antes de commits que mexam em app.js
```

Instalação: `INSTALAR.bat`. Configuração: `.env` (modelo `.env.example`). Testes em `tests/` (`test_api`,
`test_base_dados`, `test_calculos`, `test_fiscal`, `test_v2`, `test_v4`, `test_v42`, `test_v5`, `test_v6`, `test_v61` …
`test_v69`, `test_v611`). Nunca escrever `\n` dentro de heredocs do shell para `app.js`; usar o editor. Estado, histórico e
correções em `DIAGNOSTICO_E_AUDITORIA_KAVENTRA.md`.

## Convenções

- Português europeu na interface, erros e commits. Mudanças aditivas à BD. Sem `except` silenciosos: capturar a exceção
  específica ou registar no log. Commits terminam com a linha de co-autoria da sessão.

> **LEMBRETE FINAL (ATUALIZAR CLAUDE.md):** antes de cada `git commit`, atualizar este ficheiro se o commit tocar na base
> de dados, nos separadores/rotas, nas regras fiscais ou nos scripts de arranque.
