# CLAUDE.md · KAVENTRA (Rafael Transportes)

> **REGRA OBRIGATÓRIA (ATUALIZAR CLAUDE.md):** em todas as sessões futuras, ANTES de cada `git commit`, atualizar
> este ficheiro sempre que o commit altere a **base de dados** (tabelas/colunas/migrações), a **estrutura de
> separadores ou rotas** (UI e API), as **regras fiscais** ou os **scripts de arranque** (tray, `.bat`, `.vbs`,
> tarefa agendada). Um commit com essas alterações e sem este ficheiro atualizado está incompleto.

Gestão financeira e de frota de uma transportadora portuguesa. Aplicação local no PC servidor, acedida por
browser (PC) e telemóvel (PWA). Interface e mensagens em português europeu.

## Arquitetura e stack

- **Backend:** FastAPI + SQLite em WAL (`dados/transportes.db`), pasta `app/`. Sem ORM, SQL direto.
  - `main.py` rotas · `database.py` esquema, migrações e normalização de matrículas · `calculos.py` IVA e totais
  - `relatorios.py` dashboard, listagens e tesouraria · `fiscal.py` IVA, IUC e IRC · `custos_fixos.py`
  - `manutencao.py` planos por km · `extratos.py` importação Via Verde/cartões · `qr_at.py` QR Code AT
  - `auth.py` três perfis (admin, contabilidade, motorista) · `tunel.py` acesso pela Internet · `vigilante.py` watchdog e log
  - `backup_zip.py` (backup/restauro seguro) · `saft.py` (importação SAF-T PT) · `contabilidade.py` (ZIP do contabilista)
  - `excel.py` · `demo.py` · `importacao.py` · `config.py` · `arranque.py` (autostart)
  - `zerar.py` (v6.1: limpeza total dos dados operacionais, com cópia automática prévia)
  - `odometro.py` (v6.8: conta-quilómetros — km atual por viatura, validação anti-erro e filtro das importações)
- **Frontend:** `static/` PWA mobile-first sem build (Alpine.js 3, Tailwind, Chart.js, jsQR). `index.html`,
  `app.js`, `sw.js`. **Bibliotecas locais em `static/vendor/`** (`alpine.min.js`, `tailwindcss.js`,
  `chart.umd.min.js`, `jsQR.js`): a app não faz nenhum pedido externo e funciona offline. Ao mudar ficheiros
  estáticos subir a versão da cache em `sw.js` (`kaventra-vX-Y`, atual `kaventra-v6-9`); o `sw.js` guarda também `vendor/` e serve `index.html`/`app.js`/navegações em
  **network-first** (`no-store`) com cache só como recurso offline.
- **Separadores (administrador), exatamente 5** (barra superior no PC, barra inferior no telemóvel):
  1. **Resultados** (`dashboard`): alertas unificados recolhíveis (prazos legais, manutenção por km, faturas
     vencidas), 4 KPIs S/IVA, tesouraria, tabela por matrícula (L/100 km, €/km), gráfico, exportar Excel.
  2. **Despesas** (`despesas`): pills Todas | Gasóleo/AdBlue | Oficina | Portagens & Outros | Custos Fixos
     Mensais | Faturas em Falta (e-Fatura); filtro de matrícula, pesquisa e importação de extratos. Junção só
     no frontend dos endpoints `/api/registos/{gasoleo|oficina|outros_gastos}`. Cada linha mostra "Registado
     por" e, nos gasóleos de pesados de mercadorias, a etiqueta amarela **⚠ Faltam dados ISP** (auditoria do
     reembolso de gasóleo profissional: km e fatura/comprovativo).
  3. **Faturação** (`faturacao`): filtros Pendentes/Vencidas/Pagas, resumo a receber, "Marcar como Paga" (1 clique),
     botão **✔ Confirmar Todos os Pagamentos** (marca como Paga todas as Pendentes/Vencidas do período, com
     confirmação e auditoria), botão **Importar SAF-T (XML)** com pré-visualização (matrícula detetada e editável por
     fatura; sem matrícula = GERAL) e opção «Marcar todas as faturas importadas como Pagas».
  4. **Frota** (`frota`): cartão por matrícula com dados, km atual com origem («1.701.000 km · via Gasóleo em
     20/11/2026») e botão **Atualizar Km** (admin), prazos (Seguro/IPO/IUC/Tacógrafo), IUC do
     ano (Marcar IUC Pago + comprovativo) e barras de progresso dos planos de manutenção.
  5. **Impostos** (`impostos`, v6.5): barra de **parâmetros fiscais** (regime de IVA Mensal|Trimestral, Derrama %, Tributação
     Autónoma Ligeiros %, IRC PME/normal em «avançado»; só admin grava). O período do IVA **acompanha o seletor Ano/Mês do
     cabeçalho** (`mesBaseIva`: mês escolhido; sem mês, o mês atual no ano corrente ou dezembro em anos passados): mensal usa
     esse mês; trimestral mostra 4 botões (1.º Jan–Mar … 4.º Out–Dez) sincronizados com o trimestre do mês do cabeçalho
     (mudar o cabeçalho repõe `impostos.trimestre = null`). Cartão **IVA**: banner (IVA a Pagar ao Estado / Crédito de IVA a
     Recuperar), (+) Liquidado, (−) Dedutível Confirmado, (=) Saldo, prazo legal, IVA dedutível por origem (Gasóleo 100 %
     Mercadorias, Gasóleo 50 % Passageiros só se existir, Oficina, Portagens & Outros), alerta de **IVA Retido** com
     «Resolver Faturas em Falta →» (`irDespesas('falta')`) e acordeão «Ver faturas incluídas neste apuramento». Cartão **IRC e
     Tributação Autónoma**: sempre **Acumulado Anual** (passos 1–6, média mensal = reserva ÷ meses decorridos). Cartão **IUC**
     (Total Anual, Já Pago, Por Pagar/Em Atraso, «Gerir IUC na Frota →»).
  - Em Resultados, botão **📦 Pacote Contabilidade (.zip)** (Excel do período + comprovativos por categoria).
  - Definições: botão ⚙ no cabeçalho (fora da barra); termina com a **Zona de Perigo — Limpar Dados** (password de limpeza + escrever ZERAR); inclui os cartões **Utilizadores e perfis** (criar, alterar credencial, viaturas permitidas, desativar,
    «Terminar Sessões deste Utilizador»), **Registo de auditoria** e **Cópias de segurança** (criar ZIP, restaurar de lista ou de ficheiro). Contabilidade vê os 5 separadores em consulta (sem Definições). Motorista: só o separador `meus`.
  - Um único modal **+ Novo Registo** (Gasóleo | Oficina | Outros Gastos | Faturação; o motorista não vê
    Faturação) com o botão "Ler QR Code da Fatura (AT)" em destaque.
  - O seletor Ano/Mês do cabeçalho é global e aplica-se a todos os separadores com período.
  - Ids antigos guardados em `localStorage` (`kaventra.tab`) são mapeados por `TAB_LEGADO` em `app.js`.
- **Rotas v6.1:** `POST /api/faturacao/pagar-todas` (corpo `{ano, mes?, matricula?}`; admin e contabilidade; marca
  Pendente/Vencida do período como Paga com `data_recebimento` = hoje; auditoria `EDITAR`) · `POST /api/faturacao/saft/importar`
  aceita `marcar_pagas` · `POST /api/sistema/zerar` (**só admin**, corpo `{password, confirmacao: "ZERAR"}`) ·
  `/api/importar/extrato/analisar|confirmar` aceitam `atribuicoes` (JSON por linha, só e-Fatura).
- **Rotas v6.5 (Impostos, `fiscal.py`):** `GET /api/impostos/iva/documentos?ano=&mes=|trimestre=` (vendas e despesas que compõem
  o apuramento; mesma fonte `_documentos_iva` que os totais, por isso batem sempre) · `GET /api/impostos/config` (taxas + `regime_iva`)
  e `PUT /api/impostos/config` (**só admin**; valida tudo antes de gravar; `regime_iva` `mensal|trimestral`, omissão `trimestral`,
  guardado na linha `regime_iva` de `configuracoes`, sem migração; `GET/PUT /api/configuracoes` continuam só com as 4 taxas numéricas;
  contabilidade só lê). `GET /api/impostos/iva` devolve também `origens` (`gasoleo_100`, `gasoleo_50` com `aplicavel`, `oficina`,
  `outros`), `prazo` (`data_limite`, `dias`, `estado` em_atraso|proximo|no_prazo; dia 20 do 2.º mês seguinte ao fim do período,
  constante `DIA_PRAZO_IVA`; sem prazo para o ano completo) e `documentos`. `GET /api/impostos/irc` devolve `periodo:
  "acumulado_anual"`, `meses_decorridos` e `reserva_mensal_media`. Datas filtradas com `substr(data,1,10) BETWEEN` (1.º e último
  dia incluídos); anos fora de 2000–2100 dão 400; NULL/NaN contam como 0.
- **Rotas v6.2:** `GET /api/auth/perfis` (**público**; devolve `{auth_ativa, perfis:[{id,nome,perfil}]}` só dos
  utilizadores ativos, nunca hashes nem dados do `.env`) · `POST /api/login` aceita `{password, utilizador_id?}`
  (com `utilizador_id` só valida esse utilizador; sem ele aceita qualquer credencial, p. ex. o administrador do
  `.env`, que é só arranque/recurso e não aparece na lista) · `POST|DELETE /api/registos/{gasoleo|oficina|outros_gastos}/{id}/confirmar`
  (POST: admin e contabilidade gravam `confirmado_por`; DELETE: só admin retira). `gasoleo` ganha `confirmado_por`
  (`COLUNAS_V6`, migração aditiva): confirmado, o motorista deixa de editar/apagar mesmo dentro das 24 h.
- **Login (v6.2, `static/app.js`/`index.html`):** cartão central; escolher utilizador ou alternar Motorista (PIN
  numérico) / Admin-Contabilidade (password); último utilizador em `localStorage` (`kaventra.ultimoUtilizador`);
  «Sair» chama `limparEstado()` (limpa o estado Alpine, sem mostrar dados do utilizador anterior). **Fila offline
  (IndexedDB):** em 401/403 nunca descarta itens; faixa no topo com o número em espera; sincroniza após novo login.
- **Validações (v6.2):** valores negativos, `NaN`/`inf`, taxas de IVA fora de 0–100 e anos fora de 2000–2100
  (`calculos.parse_data/parse_numero`, `relatorios.periodo`) devolvem 400; erros de validação do FastAPI saem em
  PT (422) e exceções não previstas em 500 PT genérico, sem traceback.
- **Rotas novas (v5, todas só de administrador):** `GET /api/exportar/contabilidade?ano=&mes=` · `GET|POST
  /api/utilizadores`, `PUT|DELETE /api/utilizadores/{id}` (DELETE = desativar), `POST
  /api/utilizadores/{id}/terminar-sessoes`, `GET /api/auditoria` (substituem `/api/motoristas`) · `POST /api/faturacao/saft/analisar|importar` ·
  `GET /api/backups`, `POST /api/backups/zip|restaurar|restaurar-ficheiro` · `GET /api/impostos/irc` devolve
  também `tributacao_autonoma`.
- **Tabelas SQLite:** `viaturas`, `gasoleo`, `oficina`, `faturacao`, `outros_gastos`, `iuc_registos`,
  `custos_fixos`, `manutencao_planos`, `configuracoes`, `motoristas` (v5, legado: copiada para `utilizadores` na migração),
  `utilizadores` (v6: `id`, `nome` UNIQUE, `perfil` admin|contabilidade|motorista, `credencial_hash` PBKDF2,
  `viaturas_permitidas` '*' ou lista, `ativo`, `token_version`, `criado_em`; desativar nunca apaga) e
  `auditoria_log` (v6: só acrescenta; `data_hora`, `utilizador`, `perfil`, `acao`, `tabela`, `registo_id`,
  `detalhes` JSON, `origem_ip`; nunca grava credenciais). v6 (`COLUNAS_V6`): `confirmado_por` em
  `oficina`/`outros_gastos`. Migrações aditivas em `database.py` (`COLUNAS_V5`): `registado_por` em
  `gasoleo`/`oficina`/`outros_gastos`/`faturacao`; `faturacao` ganha também `import_hash` (índice único parcial)
  e `nif_cliente`. Nunca apagar dados.
- **Servidor em segundo plano:** `servidor_tray.py` (ícone junto ao relógio, pystray + uvicorn, porta 8000).
  Lançamento sem janela com `INICIAR_KAVENTRA.vbs` (pythonw). Fechar o browser não para o servidor.
- **Acesso externo:** Tailscale Funnel (URL HTTPS fixo) ou Cloudflare Tunnel, escolhido por `KAVENTRA_TUNEL`
  no `.env` (`auto|tailscale|cloudflare|temporario|nenhum`). O vigilante reinicia o túnel após 2 falhas.
- **Arranque com o Windows:** tarefa agendada **`KAVENTRA_Servidor`** (Agendador de Tarefas), criada por
  `app/arranque.py`: início de sessão do utilizador atual, atraso `PT10S`, `pythonw.exe` do `venv`/`.venv` +
  caminho absoluto de `servidor_tray.py`, pasta de trabalho = raiz. Duas formas de a criar/remover:
  `ATIVAR_ARRANQUE_WINDOWS.bat` (`... desativar` remove) ou o menu do ícone "Iniciar com o Windows", cujo visto
  reflete o estado real da tarefa. O atalho antigo em `shell:startup` é removido ao ativar.
  Verificar: `schtasks /query /tn "KAVENTRA_Servidor"`.

## Segurança (inegociável)

- **Nunca versionar** `dados/`, `.env`, `bin/`, `.venv/` nem `venv/` (já no `.gitignore`; confirmar com
  `git status` antes de cada commit). A base de dados, as fotografias das faturas, `segredo.key` e os backups
  ficam só no PC servidor.
- O repositório GitHub tem de continuar **privado**.
- Antes de reiniciar o servidor real após alterações ao esquema, fazer cópia de `dados/transportes.db`
  (ex.: `pre_vXX_`) e voltar a contar os registos depois.
- Os testes usam base de dados temporária; nunca apontar testes para `dados/`. `tests/conftest.py` isola também o `.env` e `KAVENTRA_BACKUP_DIR`, para os testes nunca escreverem na pasta externa de backups real.

## Regras de negócio

- **Cálculos operacionais sempre S/IVA** (resultado, margem, €/km, L/100 km). O valor final (c/IVA) só serve
  para tesouraria e IVA.
- **IVA dedutível exclui faturas em falta:** Oficina e Outros Gastos em `Pedir 2ª Via` ou `Sem Fatura` ficam
  com o IVA retido até confirmação no e-Fatura.
- **Gasóleo:** dedução de 100 % do IVA em viaturas de mercadorias (pesado, ligeiro, reboque) e **50 %** em
  ligeiros de passageiros (`tipo_viatura`).
- **Autenticação em três perfis (v6, `auth.py`):** **admin** (tudo), **contabilidade** (consulta os 5
  separadores; exporta Excel/ZIP; importa extratos e SAF-T; altera Estado e-Fatura; marca Paga; sem Definições,
  utilizadores, restauro, apagar nem alterar valores; `ESCRITA_CONTABILIDADE`, `GET_BLOQUEADO_CONTABILIDADE`) e
  **motorista**. Motorista: matrículas limitadas a `viaturas_permitidas` ('*' = todas as ativas exceto GERAL);
  edita/apaga só os seus registos (`registado_por`) nas primeiras 24 h (`JANELA_CORRECAO_H`) e só se não
  confirmados pela contabilidade (`confirmado_por`).
  **Revogação instantânea:** cada pedido valida `ativo` e `token_version` (cookie `u:<id>:<versão>`) na BD;
  mudar credencial, desativar ou «Terminar sessões» incrementa a versão. Utilizadores do `.env` não são
  revogáveis individualmente. Credenciais únicas entre utilizadores. Restaurar backup preserva `utilizadores` e
  `auditoria_log` em uso. Middleware regista POST/PUT/PATCH/DELETE bem-sucedidos em `auditoria_log`.
  O motorista só vê Gasóleo, Oficina e Outros Gastos e os seus últimos registos (sem Faturação, impostos nem
  valores de IUC/km). Cookie HttpOnly de longa duração (`kaventra_sessao`); bloqueio após `MAX_FALHAS` (8) falhas
  em 15 min por origem (resposta 429 `{detail, segundos}` + `Retry-After`). **Vários PINs de motorista:** o PIN do
  `.env` (`KAVENTRA_DRIVER_PIN`), `KAVENTRA_DRIVER_PINS` (`PIN:Nome,PIN:Nome`) e os motoristas da tabela
  `utilizadores` (gerida em Definições). O nome do motorista vai no cookie e grava-se em `registado_por`
  (administrador = "Admin"). Registos feitos offline ficam com o autor autenticado no momento da sincronização.
- **Backups automáticos diários (v6.4, `backup_zip.py` + `vigilante.py`):** o vigilante corre
  `backup_automatico_se_necessario()` no arranque e, no máximo, de 30 em 30 min (`INTERVALO_TAREFA_S`); só cria algo se
  ainda não existir `dados/backups/auto_AAAA-MM-DD.zip` do dia (idempotente, mesmo formato e `Connection.backup()` do
  backup manual). `KAVENTRA_BACKUP_DIR` (`.env`, editável em Definições ⚙ → Cópias de segurança via `PUT /api/backups/destino`
  `{pasta}`; vazio = limpa) recebe uma **cópia extra**; a cópia local em `dados/backups/` mantém-se sempre e uma falha da
  pasta externa nunca a impede (`externa: false` + `erro`). **Retenção:** apaga só `auto_AAAA-MM-DD.zip` com mais de 30
  dias (local e externa); nunca toca em `KAVENTRA_backup_*`, `pre_restore_*`, `pre_zerar_*` nem noutros ficheiros.
  `POST /api/backups/automatico` corre a verificação já; `GET /api/backups` devolve também `pasta_configurada`, `pasta_local`,
  `retencao_auto_dias`; os `auto_*.zip` aparecem na lista e podem ser restaurados. Os testes redirecionam `config.ENV_PATH`.
- **Resultados v6.4:** `dashboard` devolve `evolucao` (`relatorios.evolucao_mensal`: 12 meses do ano com Faturação S/IVA,
  Total Despesas S/IVA = gasóleo + oficina + outros, Resultado Líquido; ignora o filtro de mês) e `alertas_contratos`
  (`relatorios.alertas_contratos`: `custos_fixos` ativos com `data_fim` a ≤ 30 dias de terminar ou terminados há ≤ 15 dias,
  `estado` `a_terminar|terminado`). Gráfico «Evolução mensal» (`#grafico-evolucao`) e bloco «Custos fixos / contratos a
  terminar» no painel de alertas unificado.
- **Telemóvel v6.4 (`static/app.js`):** `comprimirImagem` reduz imagens (não PDFs) para 1600 px no lado maior, JPEG 0,78, antes de
  enviar e antes de guardar na fila IndexedDB (aviso «Foto otimizada: X → Y»). Botão **Duplicar** (`duplicar`/`duplicarMeu`)
  nas linhas e cartões de Despesas e Faturação (admin) e nos «meus registos» do motorista: abre **+ Novo Registo** com
  mesma matrícula, fornecedor/cliente, categoria, descrição, taxa e valores, mas data de hoje, sem nº de fatura/documento
  e sem comprovativo; na Faturação o estado volta ao primeiro (Pendente) e sem vencimento/recebimento.
- **Backup/restauro seguro (`backup_zip.py`):** a base é copiada com `sqlite3.Connection.backup()` (consistente
  com WAL; nunca copiar `-wal`/`-shm`). O ZIP leva a base, `comprovativos/` e `segredo.key`. Restaurar cria antes
  `dados/backups/pre_restore_AAAA-MM-DD_HHMMSS.db`, valida o ZIP/DB, restaura com `backup()` e **não substitui** o `segredo.key`
  em uso (as sessões continuam válidas).
- **SAF-T (`saft.py`):** lê `SalesInvoices`; ignora faturas anuladas (`InvoiceStatus=A`) e notas de crédito
  (`NC`); recusa DOCTYPE/ENTITY; valores de `NetTotal/TaxPayable/GrossTotal`; `import_hash` = sha256(nº+data+total),
  por isso reimportar não duplica. Faturas sem matrícula da frota (não detetada, vazia ou desconhecida) **não
  são ignoradas: ficam em `GERAL`** (serviço a vários camiões ou sem viatura); `gravar()` devolve `sem_viatura`.
  A deteção genérica exige hífen (`00-AA-00`), para não apanhar palavras como "MATRÍCULA 46".
- **Pacote do contabilista (`contabilidade.py`):** ZIP com `KAVENTRA_AAAA-MM.xlsx` e
  `Comprovativos/{Gasoleo|Oficina|Outros_Gastos|IUC}/AAAA-MM-DD_MATRICULA_Categoria_ValorSemIVA_EUR.ext`.
- **Extração seletiva de colunas (`extratos.py`, v6.1):** os importadores localizam **só as colunas necessárias**
  pelo nome/sinónimo do cabeçalho (`CAMPOS`, `_sugerir`) e ignoram em silêncio todas as outras, em qualquer ordem
  (Via Verde: matrícula, data de saída, valor líquido, fatura, ponto de saída; cartão de combustível: matrícula,
  data, valor final, IVA, id da transação, produto, km, quantidade). O IVA do cartão pode vir em valor (€).
  **Deduplicação por conteúdo** (`_conteudo_importado`) além do `import_hash`: reimportar não duplica.
- **Importação e-Fatura (`tipo=efatura`, CSV/XLSX do portal):** combustível (marcas/palavras: Galp, Prio, HIQ, Repsol,
  BP, gasóleo…) → `gasoleo` mas **exige matrícula da frota** (nunca GERAL; litros 0) e fica `pendente_matricula`
  até ser atribuída; restantes → `outros_gastos` em `GERAL`; portagens (Brisa, Via Verde…) ficam `sobreposto` (evita
  duplicar com o extrato Via Verde; o utilizador pode forçar «Incluir»); notas de crédito ignoradas. A pré-visualização
  devolve `previsao` por linha e o utilizador altera Importar/Destino/Matrícula; o frontend envia `atribuicoes`.
- **Importação de CSV/XLSX completa (v6.7, `extratos.py`, `importacao.py`, `database.py`):**
  - **Base de dados (aditivo):** `CATEGORIAS_OUTROS` ganha `Escritório`, `Comunicações` e `Impostos / Taxas` (o `migrar()` reconstrói
    `outros_gastos` com o novo CHECK via `_alargar_categorias`: copiar `dados/transportes.db` antes de reiniciar o servidor real) e
    `gasoleo` ganha `fornecedor` (`COLUNAS_V67`, guarda o posto/emitente que antes se perdia).
  - **Destinos por linha:** `gasoleo` (Gasóleo / AdBlue), `oficina`, `outros_gastos`; `faturacao` já não é destino de importação. Os
    tipos `personalizado` (`destino=auto`, omissão da UI) e `efatura` deduzem o destino pelo texto (`detetar`): combustível/AdBlue →
    gasóleo; oficina/pneus/marcas de camiões → oficina; portagens → Outros Gastos + `Portagens / Via Verde`; seguros → `Seguro`;
    telecomunicações → `Comunicações`; escritório/software/eletricidade/contabilidade → `Escritório`; impostos → `Impostos / Taxas`.
  - **Matrícula:** `GERAL` (rótulo «GERAL — Escritório / Empresa») só em Outros Gastos (por omissão sem matrícula); Gasóleo e Oficina exigem
    viatura da frota: sem ela a linha fica `pendente_matricula` (`precisa_viatura`, não é gravada) e a UI mostra «⚠ Escolher viatura».
    Mudar uma linha sem matrícula para Outros Gastos preenche GERAL.
  - **Correções por linha (`atribuicoes`, todos os tipos):** `destino`, `categoria`, `matricula`, `data`, `fornecedor`, `documento`,
    `valor_sem_iva`, `valor_iva`, `incluir`; destino ou categoria inválidos → 400 (`_validar_atribuicoes`, antes de gravar). A pré-visualização
    é editável (secretária e telemóvel) e tem «Aplicar a todas as linhas visíveis» (matrícula, destino, categoria) e filtro «precisam de atenção».
  - **Dados em falta:** valores derivados (`calcular_valores`: final+sem → IVA e taxa; final+taxa, assume 23 % → sem e IVA; sem+taxa → IVA e total);
    fornecedor/descrição nunca ficam vazios (fallback `ORIGEM_PADRAO`); `estado_efatura` automático (`_estado_efatura`: e-Fatura, Via Verde,
    cartão ou com nº de documento → `Confirmada e-Fatura`; taxa 0 em Outros Gastos → `Isento IVA`; resto → `Pedir 2ª Via`, IVA retido).
    Separadores `;` `,` tab e codificações utf-8-sig/utf-8/cp1252/latin-1/utf-16 (BOM); cabeçalhos sem acentos e sem distinção de maiúsculas.
- **Deduplicação da e-Fatura (v6.8, `extratos._conteudo_global`):** a e-Fatura não traz matrícula, por isso o `import_hash` e a comparação por conteúdo (matrícula+data+total) nunca apanhavam faturas já lançadas pelo extrato do cartão, Via Verde ou à mão. Agora cada linha e-Fatura (exceto notas de crédito e linhas desmarcadas) é comparada por **data + total** com todos os registos de `gasoleo`, `oficina` e `outros_gastos`, seja qual for a matrícula/categoria, e fica `duplicado`. Contagem consumível: se o ficheiro tem 3 faturas iguais e só 1 existe, só 1 é duplicada (também quando o hash já bateu, para o saldo não falhar). Sem alterações à BD.
- **Conta-quilómetros (v6.8, `odometro.py`):**
  - **Base de dados (aditivo, `COLUNAS_V68`):** `viaturas` ganha `km_atual` (INTEGER, 0), `km_atualizado_em` (data da leitura),
    `km_origem` (Gasóleo|Oficina|Manual), `km_manual`, `km_manual_em`, `km_manual_confirmado`; `gasoleo` e `oficina` ganham
    `km_confirmado` (leitura gravada à força). O `migrar()` recalcula todas as viaturas no fim (arranque e restauro).
  - **Leitura válida:** km > 0 e (km ≤ `KM_MAXIMO` 3.500.000 ou `km_confirmado`). `km_atual` = maior leitura válida entre gasóleo,
    oficina e a leitura manual; recalculado depois de criar/editar/apagar gasóleo ou oficina, importações e exemplo.
    `manutencao.km_atual` usa o mesmo cálculo em direto (mais o maior `km_ultima_revisao` dos planos).
  - **Validação anti-erro (registo e edição):** compara com a maior leitura válida com data ≤ à do registo (o próprio registo
    em edição não conta; editar sem mudar km/data/matrícula não valida). Inferior → 400 «Quilometragem (X km) inferior ao último
    registo válido (Y km).»; salto > `SALTO_MAXIMO` 25.000 (v6.9; era 15.000) → 400 «Salto suspeito de quilometragem: de Y km para X km (+D km).
    Confirma se digitaste um zero a mais.»; > 3.500.000 → 400 «Quilometragem irrealista…». A resposta traz `km_suspeito: true`,
    `km` e `anterior`. `forcar_km=true` grava na mesma (`km_confirmado = 1`).
  - **Rotas:** `GET /api/viaturas/{matricula}/km?data=&tabela=&id=` (km atual + leitura `anterior`) e `PATCH /api/viaturas/{matricula}/km`
    `{km, forcar_km}` (leitura manual com a data de hoje, mesma validação, auditoria `EDITAR` em `viaturas` com antes/depois).
    Admin e motorista (só `viaturas_permitidas`); contabilidade não; GERAL dá 400. `GET /api/viaturas` só devolve
    `km_atual/km_atualizado_em/km_origem` ao admin (o motorista usa o GET `/km`).
  - **Importações (`extratos.py`, `importacao.py`, `FiltroImportacao`):** km > 3.500.000 ou salto > `SALTO_MAXIMO_IMPORTACAO`
    25.000 face à maior leitura válida até à data da linha (incluindo linhas já aceites do ficheiro) → km fica vazio, a linha
    importa-se na mesma com `aviso_km`; o extrato devolve `km_ignorados` e o CSV de gasóleo `avisos_km`.
  - **Km percorridos e L/100 km (Resultados, `calculos.sequencia_km`):** em vez de maior − menor leitura, usam a maior
    cadeia cronológica de leituras que nunca recua nem salta mais de `SALTO_MAXIMO_LEITURAS` 25.000 km entre leituras
    seguidas; zeros a mais, km de outro camião e recuos ficam de fora (o €/km também).
  - **Interface:** no modal Gasóleo/Oficina «Último registo conhecido: X km», diferença em direto, alerta vermelho e caixa
    «Confirmar mesmo esta quilometragem» (sem ela não grava); km formatados com pontos (`kmPontos`).
- **Km atual automático (v6.9, `odometro.py`, `main.py`, `extratos.py`):**
  - Criar/editar/apagar/sincronizar gasóleo ou oficina recalcula `viaturas.km_atual` na mesma transação (`conexao()`).
  - **Km da descrição** (`odometro.km_do_texto`): sem km no registo, lê «Km: 1.704.500», «Odómetro 1704500», «1704500 kms»
    (1.000–3.500.000; ignora «12 km» e «1.704,50 km») de `descricao`/`documento_ref`; só aplica se for maior do que a leitura
    anterior e não suspeito, sem nunca bloquear (`_validar_km`). Nas importações o mesmo com `FiltroImportacao.limpar(..., so_superior=True)`.
  - `odometro.recalcular_todas` devolve as viaturas que subiram; `confirmar_extrato` e o CSV de gasóleo devolvem
    `odometros_atualizados` (`[{matricula, km_anterior, km_atual, mensagem}]`, «12-RZ-06: odómetro atualizado automaticamente
    para 1.704.500 km») e acrescentam «N odómetro(s) atualizado(s)» à `mensagem`; a UI mostra-as e chama `recarregarTudo()`.
  - `SALTO_MAXIMO` = 25.000 (igual a `SALTO_MAXIMO_IMPORTACAO`; `KM_SALTO_MAXIMO` em `app.js`).
- **Faturação v6.9:** `GET /api/faturacao/resumo?ano=&mes=&matricula=` (admin e contabilidade) = `relatorios.tesouraria` com
  filtro de matrícula; os cartões da Faturação usam `tesouraria(fatResumo)` e deixam de recarregar o Dashboard. Filtros de
  período em `relatorios.py` e pagar-todas usam `substr(data, 1, 10) BETWEEN` (datas com hora no último dia contam).
- **Auditoria:** `DIAGNOSTICO_E_AUDITORIA_KAVENTRA.md` (raiz) tem o estado, inventário, histórico e registo de correções.
- **Zerar sistema (`zerar.py`):** `POST /api/sistema/zerar` exige perfil admin, `KAVENTRA_RESET_PASSWORD` configurada
  no `.env` (vazia = função desativada → 403; comparação `hmac.compare_digest`) e confirmação `ZERAR`. Antes cria
  `dados/backups/pre_zerar_AAAA-MM-DD_HHMMSS.db` (`Connection.backup()`). Apaga `gasoleo, oficina, outros_gastos,
  faturacao, iuc_registos, custos_fixos, manutencao_planos, viaturas` e os ficheiros de `comprovativos/`; **preserva
  `utilizadores`, `configuracoes` e `auditoria_log`** e **repõe a viatura `GERAL`** no fim (as outras tabelas referem-na;
  sem ela as despesas/faturas sem viatura falham com «matrícula inexistente»). Regista `ZERAR_SISTEMA` (e `ACESSO_NEGADO` se a password falhar).
  A password nunca vai para ficheiros versionados (só o `.env` local; `.env.example` tem a chave vazia).
- **Auditoria ISP (`relatorios.motivos_isp`):** só para viaturas **Pesado de Mercadorias**. Gasóleo sem `km` ou
  sem fatura (`comprovativo_path` e `documento_ref` vazios; o gasóleo não tem `estado_efatura`) fica com
  `isp_em_falta` (lista dos dados em falta) e `isp_incompleto`. Só sinalização; não altera valores.
- **Tributação autónoma:** estimativa = taxa (`taxa_tributacao_autonoma`, 10 % por omissão, editável em
  Impostos) × despesas S/IVA (gasóleo, oficina, outros) das viaturas de **Ligeiro de Passageiros**. É somada à
  reserva de IRC e é devida mesmo sem lucro.
- **Idempotência offline:** cada registo criado no telemóvel leva `client_uuid` (índice único); a fila offline
  pode reenviar sem duplicar. **Idempotência de importação:** extratos usam `import_hash` por linha.
- **Matrículas** normalizadas para `00-AA-00` (`normalizar_matricula`). A matrícula `GERAL` é para custos e
  faturas sem viatura específica: só é aceite em Outros Gastos e Faturação (nunca em Gasóleo/Oficina). A
  faturação em `GERAL` conta nos totais, IVA e IRC e aparece como linha própria em Resultados, sem €/km.
- **Leitor de QR Code da fatura AT** (`qr_at.py`): preenche NIF, documento, data, bases e IVA por taxa.
- **Custos fixos:** lançados em Outros Gastos uma vez por mês (`custo_fixo_id` + `periodo_ref`); regime de IVA
  Isento 0 % ou Sujeito 23 % por categoria. **IUC** Pago gera despesa isenta e remove-a se voltar a Agendado.
  **Vigência (v6.3):** `custos_fixos` ganha `data_inicio` (obrigatória ao criar/editar; migração aditiva `COLUNAS_V63`
  preenche os existentes com o dia 1 do mês de criação) e `data_fim` (NULL = contínuo; nunca anterior a `data_inicio`,
  senão 400). «Gerar Custos Fixos do Mês» ignora custos por iniciar ou terminados e devolve `criados`, `existentes` e
  `fora_vigencia`. `POST /api/custos-fixos/{id}/gerar-em-falta` (só admin) lança os meses de `data_inicio` até
  min(mês atual, `data_fim`) sem duplicar (`custo_fixo_id` + `periodo_ref`). A listagem devolve `estado_vigencia`
  (Ativo/Agendado/Terminado) e `meses_em_falta`.
- **Interface v6.3 (`static/index.html`):** tabelas de Resultados, Despesas, Faturação e Custos Fixos têm vista de
  secretária (`hidden md:table`, cabeçalho discreto, célula a dois níveis fornecedor + matrícula, `<tfoot>` com totais
  S/IVA, IVA e final) e cartões detalhados no telemóvel (`md:hidden`, botões de 44 px). Modais viram *bottom-sheet*
  abaixo de 640 px (`max-h-[88dvh]`, cabeçalho e barra de gravar fixos, `pb-safe`); pills de filtro numa só faixa com
  scroll horizontal.
- **Manutenção:** km restantes = (última revisão + intervalo) − km atual (maior leitura de gasóleo/oficina).
  Alerta com ≤ 2 500 km ou em atraso.
- **IRC** é estimativa de gestão (PME 15 % até 50 000 €, 19 % acima, mais derrama) mais a tributação autónoma.

## Comandos

```powershell
.\venv\Scripts\python.exe run.py --abrir        # servidor em modo consola (http://localhost:8000)
.\venv\Scripts\pythonw.exe servidor_tray.py     # servidor em segundo plano com ícone (ou INICIAR_KAVENTRA.vbs)
.\venv\Scripts\python.exe -m pytest -q          # testes (base de dados temporária)
.\venv\Scripts\python.exe -m app.arranque ativar|desativar|estado   # tarefa de arranque com o Windows
```

Instalação inicial: `INSTALAR.bat`. Configuração local: `.env` (modelo em `.env.example`).
Testes em `tests/` (`test_api`, `test_base_dados`, `test_calculos`, `test_fiscal`, `test_v2`, `test_v4`, `test_v42`,
`test_v5`, `test_v6`, `test_v61`, `test_v62`, `test_v63`, `test_v64`, `test_v65`, `test_v67`, `test_v68` — e-Fatura e conta-quilómetros, `test_v69` — km automático e resumo da Faturação). Antes de commits que mexam em `static/app.js`: `node --check static/app.js` (nunca escrever `\n` dentro
de heredocs do shell; usar o editor de ficheiros).

## Convenções

- Português europeu em texto de interface, mensagens de erro e commits.
- Mudanças aditivas à base de dados; nenhuma remoção de tabelas ou dados.
- Commits terminam com a linha de co-autoria exigida pela sessão.

> **LEMBRETE FINAL (ATUALIZAR CLAUDE.md):** antes de cada `git commit`, atualizar este ficheiro se o commit
> tocar na base de dados, na estrutura de separadores/rotas, nas regras fiscais ou nos scripts de arranque.
