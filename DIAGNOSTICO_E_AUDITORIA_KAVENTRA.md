# Diagnóstico e Auditoria · KAVENTRA (Rafael Transportes)

Data da auditoria: 24/11/2026 · Versão auditada: 6.8 → **6.9** · Regra: nenhum dado existente foi alterado ou apagado.

---

## 1. Estado atual do sistema

| Componente | Estado | Notas |
|---|---|---|
| Servidor | FastAPI + uvicorn na porta 8000, lançado por `servidor_tray.py` (ícone junto ao relógio) | Sem janela (`INICIAR_KAVENTRA.vbs` → `pythonw`). Fechar o browser não para o servidor. |
| Base de dados | SQLite `dados/transportes.db`, `journal_mode = wal` (confirmado) | 4 viaturas, 43 gasóleos, 1 oficina, 344 outros gastos, 5 faturas, 1 custo fixo, 1 plano de manutenção, 2 utilizadores, 535 linhas de auditoria. |
| PWA offline | `static/sw.js` com cache `kaventra-v6-17`; `index.html`/`app.js` em *network-first* | Bibliotecas locais em `static/vendor/` (sem pedidos externos). Fila offline em IndexedDB com `client_uuid` (sem duplicados). |
| Acesso externo | `tunel.py`, modo escolhido por `KAVENTRA_TUNEL` no `.env` (definido) | Tailscale Funnel ou Cloudflare Tunnel; o vigilante reinicia o túnel após 2 falhas. |
| Arranque com o Windows | Tarefa agendada `KAVENTRA_Servidor` no estado **Ready** | Início de sessão, atraso de 10 s, `pythonw.exe` do `venv`. |
| Backups | Diários automáticos (`auto_AAAA-MM-DD.zip`, retenção de 30 dias) + cópia externa opcional (ZIP e, desde a v6.12, `KAVENTRA_db_AAAA-MM-DD.db`) | Backup de hoje presente (`auto_2026-11-24.zip`). Também existe `pre_v68_…db` da última migração. |
| Testes | 451 testes `pytest` (base temporária, `.env` isolado) | 100 % a passar após a v6.17 (inclui a bancada de um ano fiscal completo); também no GitHub Actions (`.github/workflows/ci.yml`, com `gerar_css.py --check`). `node --check` sem erros em todo o JS de `static/`. |

---

## 2. Inventário funcional

### 2.1 Separadores (administrador)

1. **Resultados**: alertas unificados (prazos legais, manutenção por km, faturas vencidas, contratos a terminar), 4 KPIs S/IVA, tesouraria, tabela por matrícula (km percorridos, L/100 km, €/km), gráfico «Evolução mensal», exportação Excel e Pacote Contabilidade (.zip).
2. **Despesas**: pills Todas | Gasóleo/AdBlue | Oficina | Portagens & Outros | Custos Fixos Mensais | Faturas em Falta. Tem filtro de matrícula, pesquisa, importação de extratos, etiqueta «⚠ Faltam dados ISP» e botão Duplicar.
3. **Faturação**: Pendentes/Vencidas/Pagas, «Marcar como Paga», «✔ Confirmar Todos os Pagamentos» e importação SAF-T com pré-visualização. Os cartões «a receber/vencidas/recebido» seguem o filtro de matrícula (v6.9).
4. **Frota**: cartão por viatura com o km atual e a sua origem, «Atualizar Km», prazos (Seguro/IPO/IUC/Tacógrafo), IUC do ano e planos de manutenção.
5. **Impostos**: parâmetros fiscais, IVA mensal/trimestral, IRC + Tributação Autónoma (acumulado anual) e IUC.

Definições (⚙): utilizadores e perfis, registo de auditoria, cópias de segurança e Zona de Perigo (Zerar).

### 2.2 Perfis

| Perfil | Pode |
|---|---|
| **admin** | Tudo. |
| **contabilidade** | Consultar os 5 separadores, exportar Excel e ZIP, importar extratos e SAF-T, mudar Estado e-Fatura, marcar Paga e confirmar registos. Sem Definições nem apagar. |
| **motorista** | Só «Os meus registos» (Gasóleo, Oficina, Outros Gastos) nas viaturas permitidas. Edita durante 24 h se o registo não estiver confirmado. Atualiza o km das suas viaturas. |

Revogação instantânea por `token_version`. Bloqueio após 8 falhas em 15 min. Middleware de auditoria em todas as escritas.

### 2.3 Regras fiscais

- **IVA**:
  - Liquidado − dedutível confirmado.
  - Faturas `Pedir 2ª Via`/`Sem Fatura` ficam com o IVA retido.
  - Gasóleo deduz 100 % (mercadorias) ou 50 % (ligeiros de passageiros).
  - Regime mensal ou trimestral, com prazo legal no dia 20 do 2.º mês seguinte.
- **ISP (reembolso do gasóleo profissional)**: auditoria só nos Pesados de Mercadorias. Assinala gasóleo sem km ou sem fatura.
- **IRC**: estimativa de gestão.
  - 15 % até 50 000 € (PME), 19 % acima, mais derrama.
  - Reserva mensal média = reserva ÷ meses decorridos.
- **Tributação Autónoma**: taxa (10 % por omissão) × despesas S/IVA dos ligeiros de passageiros. É devida mesmo sem lucro.
- **IUC**: registo anual por viatura. Pago gera uma despesa isenta, que é removida se voltar a Agendado.

### 2.4 Importadores

| Origem | Módulo | Notas |
|---|---|---|
| SAF-T PT (XML) | `saft.py` | Lê `SalesInvoices`, ignora anuladas e NC e recusa DOCTYPE/ENTITY. Usa `import_hash`; sem matrícula vai para GERAL. |
| e-Fatura (CSV/XLSX) | `extratos.py` | Classificação por texto. Deduplicação global por data + total contra tudo o que já existe (v6.8). |
| Via Verde | `extratos.py` | Colunas por sinónimo, portagens em Outros Gastos. |
| Cartões de combustível | `extratos.py` | Gasóleo com km. Leituras suspeitas descartadas (`FiltroImportacao`); km lidos da descrição (v6.9). |
| CSV/XLSX genérico | `extratos.py`, `importacao.py` | Destino, categoria e matrícula por linha, valores derivados e várias codificações. |

### 2.5 Backup e segurança

- Backups com `sqlite3.Connection.backup()`, que é consistente com WAL. O ZIP leva a base, os comprovativos e `segredo.key`.
- O restauro cria antes `pre_restore_…db` e preserva os utilizadores e a auditoria em uso.
- Zerar exige a password do `.env` e a palavra `ZERAR`, e cria antes `pre_zerar_…db`.
- `.gitignore` exclui `dados/`, `.env`, `bin/`, `venv/` e `.venv/`. O repositório GitHub é privado.

---

## 3. Histórico de versões

| Data | Versão | Conteúdo |
|---|---|---|
| 20/11/2026 | 1.0 | Gestão financeira e de frota: viaturas, gasóleo, oficina, faturação, outros gastos e dashboard. |
| 21/11/2026 | 2.0 | Servidor em segundo plano (tray), acesso seguro pela Internet, modo offline (PWA). |
| 21/11/2026 | 2.1 | Módulo fiscal: IUC, apuramento de IVA, estimativa de IRC. |
| 21/11/2026 | 4.0 | Custos fixos, cobranças, leitor de QR Code AT, extratos, manutenção por km e vigilante. |
| 21/11/2026 | 4.1 | Regime de IVA por categoria nos custos fixos. |
| 21/11/2026 | 4.2 | Os 5 separadores, arranque pelo Agendador de Tarefas e `CLAUDE.md`. |
| 22/11/2026 | 5.0 | Blindagem técnica, pacote do contabilista, backup/restauro ZIP, SAF-T e tributação autónoma. |
| 22/11/2026 | 5.1 | Faturas SAF-T sem viatura ficam em GERAL. |
| 22/11/2026 | 6.0 | Utilizadores na BD, três perfis, revogação de sessões e registo de auditoria. |
| 22/11/2026 | 6.1 / 6.1.1 | Extração seletiva de colunas, e-Fatura, confirmar todos os pagamentos e zerar o sistema (mantém GERAL). |
| 22/11/2026 | 6.2 | Novo login, fila offline segura, validações PT e confirmação pela contabilidade. |
| 23/11/2026 | 6.3 | Vigência dos custos fixos, tabelas redesenhadas, interface móvel e correção da câmara do QR. |
| 23/11/2026 | 6.4 | Backups automáticos diários, evolução mensal, alertas de contratos, Duplicar e compressão de fotos. |
| 23/11/2026 | 6.5 | Separador Impostos reformulado (mensal/trimestral, prazos, origens do IVA). |
| 23/11/2026 | 6.7 | Importação CSV/XLSX completa com destino, categoria e matrícula por linha. |
| 23–24/11/2026 | 6.8 | e-Fatura sem duplicados, conta-quilómetros blindado, km percorridos e L/100 km por cadeia coerente. |
| 24/11/2026 | 6.9 | Auditoria: km atual automático, km lidos da descrição, resumo da Faturação filtrado e correções de datas. |
| 24/11/2026 | 6.10 | Limpeza técnica sem alterar funcionalidades nem dados: leitura CSV/XLSX unificada (`leitura.py`), índices SQL, consultas N+1 removidas, cache de frescura no frontend (ver secção 6). |
| 25/11/2026 | **6.11** | Km atual sempre sincronizado: matrículas sem hífenes, km com separadores de milhares, km no fornecedor e sem falsos bloqueios de salto nas importações (ver secção 7). |
| 25/11/2026 | **6.12** | Resiliência do servidor, validades documentais, mapa ISP trimestral, tesouraria real, meses fechados para contabilidade e Modo Motorista (ver secção 8). |
| 25/11/2026 | **6.13** | Acessibilidade (WCAG AA), dados oficiais da empresa nos ecrãs e exportações, e RGPD: nota no login, exportação e anonimização de utilizadores (ver secção 9). |
| 25/11/2026 | **6.14** | Interface simplificada para uso diário: modo «Dia a Dia» / «Avançado» por utilizador, Saldo Operacional do Mês, atalhos rápidos, Últimos Movimentos, registo guiado em 3 passos com resumo e listas com «Ver detalhes» (ver secção 10). |
| 26/11/2026 | **6.15** | Regras fiscais (ISP ≥ 35 t e teto de 35 000 L, tributação autónoma por escalões e +10 pp, IVA 0 % em despesas de ligeiros de passageiros, IVA de caixa, pagamentos por conta), CSS pré-compilado e JS em módulos, 4 separadores no Dia a Dia, Desfazer, QR no topo, cópia mensal permanente e CI (ver secção 11). |
| 26/11/2026 | **6.16** | Escalões da TA de 2025, IVA estrangeiro (UE) e faturação intracomunitária, retenções na fonte nos pagamentos por conta, cópias externas cifradas (`.zip.enc`), faixa da fila offline, viatura habitual, rentabilidade por cliente e rota, `gerar_css --check` no CI e testes de ponta a ponta (ver secção 12). |
| 26/11/2026 | **6.17** | Versão estável de produção: limpeza total só na rede local, ISP bloqueado para abastecimentos na UE, notas legais (mínimos do IVA UE e prazo da Declaração Recapitulativa), aviso para guardar o `.env` fora do PC e bancada de testes de um ano fiscal completo (ver secção 13). |

---

## 4. Registo da auditoria v6.9

Cada entrada indica a causa, o local e a correção. Todas as correções têm testes em `tests/test_v69.py` ou nos testes atualizados.

### 4.1 Erros corrigidos

| # | Problema | Causa | Local | Correção |
|---|---|---|---|---|
| 1 | Faturas com data e hora (`2026-11-30T10:00`) ficavam fora do último dia do período no «Confirmar Todos os Pagamentos». | `data BETWEEN ? AND ?` compara texto: `'2026-11-30T10:00' > '2026-11-30'`. | `main.py` (pagar-todas) | `substr(data, 1, 10) BETWEEN`. |
| 2 | O mesmo erro de fronteira afetava a tesouraria, as somas do dashboard, os abastecimentos por viatura e a evolução mensal. | Mesma causa. | `relatorios.py`: `tesouraria`, `_somas`, `_abastecimentos`, `evolucao_mensal` | `substr(…, 1, 10)` em todas, como já fazia `fiscal.py`. |
| 3 | Os cartões «A receber / Vencidas / Recebido» da Faturação ignoravam o filtro de matrícula. | Usavam a tesouraria global do Dashboard. | `index.html`, `app.js` | Nova rota `GET /api/faturacao/resumo?ano=&mes=&matricula=`, carregada em paralelo com a lista (`fatResumo`). |
| 4 | Abrir a Faturação, marcar Paga ou confirmar todos recarregava também o Dashboard inteiro. | O Dashboard era recarregado sem necessidade. | `app.js` (`abrirTab`, `marcarPaga`, `pagarTodas`) | Só recarrega a lista e o resumo filtrado. |
| 5 | Depois de importar um extrato, a Frota, a Manutenção e os totais mostravam valores antigos até mudar de separador. | `confirmarExtrato` só recarregava os anos. | `app.js` | Chama `recarregarTudo()`. |
| 6 | A contagem de «Faturas em Falta» não acompanhava o filtro de matrícula nas outras pills. | Só era recalculada na pill «falta». | `app.js` (`carregarDespesas`) | `carregarPendentes()` em paralelo com as listas. |
| 7 | Os km apareciam sem separador de milhares na descrição do gasóleo (Despesas). | Concatenação direta. | `app.js` (`descDespesa`) | `kmPontos()`. |
| 8 | A versão da API dizia 4.0.0. | Nunca foi atualizada. | `main.py` | `6.9.0`. |

### 4.2 Melhorias: km atual automático

| # | Melhoria | Local |
|---|---|---|
| 9 | Criar, editar, apagar ou sincronizar (fila offline) gasóleo/oficina recalcula `viaturas.km_atual` **na mesma transação** (`conexao()` faz um só commit). Coberto por testes. | `main.py`, `odometro.recalcular` |
| 10 | **Km lidos da descrição.** Lê «Km: 1.704.500», «Odómetro 1704500», «1704500 kms», «KM 1 704 500» e «conta-quilómetros=812.300». Ignora distâncias («Portagem 12 km», abaixo de 1.000), valores em euros («1.704,50 km») e valores acima de 3.500.000. Só entra se o km vier vazio, se for maior do que a leitura anterior e se não for suspeito; nunca bloqueia o registo. | `odometro.km_do_texto`, `main._validar_km`, `extratos.processar` (`so_superior=True`) |
| 11 | **Resumo das importações.** Extratos e CSV de gasóleo devolvem `odometros_atualizados` com mensagens «12-RZ-06: odómetro atualizado automaticamente para 1.704.500 km». A interface mostra-as com 🚛, e a mensagem final acrescenta «N odómetro(s) atualizado(s)». | `odometro.recalcular_todas`, `main._com_odometros`, `index.html` |
| 12 | **Limite de salto passa de 15.000 para 25.000 km** no registo manual, igual ao das importações. Acima disso, ou acima de 3.500.000 km, pede «Confirmar mesmo esta quilometragem» (`forcar_km`). | `odometro.SALTO_MAXIMO`, `app.js` `KM_SALTO_MAXIMO` |
| 13 | Cache da PWA `kaventra-v6-8` → `kaventra-v6-9`. | `static/sw.js` |

### 4.3 Verificações sem alterações

- **Totais (`<tfoot>`) e KPIs com filtros**: Despesas e Faturação somam as linhas já filtradas no servidor (período, matrícula, pesquisa, pill). Os totais acompanham sempre o que está visível.
- **Isolamento dos testes**: o `conftest.py` usa uma base temporária e não lê o `.env` real. O ficheiro `dados/backups/transportes_2026-11-24.db` foi criado às 07:26 pelo servidor real, não pelos testes.
- **Fiscal**: `fiscal.py` já usava `substr(data,1,10)` e a mesma fonte para os totais e os documentos (v6.5).

### 4.4 Anomalias nos dados reais (só assinaladas, **não alteradas**)

Os dados existentes ficaram intactos. Estas leituras devem ser revistas à mão em Despesas → Gasóleo:

- **12-RZ-06**: os abastecimentos 35, 18, 53, 54 e 46 têm km incoerentes com a sequência da viatura. Os km percorridos e o L/100 km já os ignoram (cadeia coerente da v6.8).
- **AA-35-PB**: os abastecimentos 17 e 19 parecem ter os km do 12-RZ-06 (matrícula ou km trocados). Por isso o km atual do AA-35-PB aparece como **1.710.600 km**, o que é provavelmente errado. Corrigir a matrícula ou os km desses dois registos repõe o valor certo de imediato (o recálculo é automático).

---

## 5. Recomendações

1. Corrigir os registos indicados em 4.4 (editar no próprio KAVENTRA; a auditoria regista o antes e o depois).
2. Configurar `KAVENTRA_BACKUP_DIR` numa pasta externa (disco USB ou OneDrive) para haver uma cópia fora do PC servidor.
3. Antes de cada atualização que mexa na base de dados, manter a prática de copiar `dados/transportes.db` (`pre_vXX_…`).

---

## 6. Limpeza técnica v6.10 (24/11/2026)

Regra: 100 % das funcionalidades e dos dados mantidos. Cópia prévia em `dados/backups/pre_limpeza.db`.
Equivalência confirmada numa cópia da base real: dashboard (2025/2026, ano e meses 10/11), IVA, IRC, tributação
autónoma e manutenção devolvem JSON **idêntico** antes e depois.

| Área | Alteração |
|---|---|
| Duplicados | `leitura.py` passa a ser a única leitura de CSV/XLSX (antes repetida em `extratos.py` e `importacao.py`). `produto_combustivel` e `taxa_deduzida` vivem em `calculos.py`. `database.chave_matricula` substitui três cópias (`_mat_chave`, `_chave` do SAF-T). O CSV de gasóleo aceita também XLSX. |
| Código morto | Rota `/api/calcular-iva` sem uso; referência a `/api/motoristas` em `auth.py`; `consumo_viatura`; `TAB_LEGADO` e as funções órfãs `ehMotorista`, `descDespesa`, `proximoPrazo`, `classeManut` no `app.js`; imports sem uso nos testes. A migração `motoristas` → `utilizadores` mantém-se. |
| Exceções | O erro 500 genérico regista no logger `kaventra` com traceback (em vez de `print` + `except` silencioso); `arranque.tarefa_existe` captura só `OSError`/`SubprocessError`. |
| Índices SQL | `INDICES_CONSULTA`: `data`, `substr(data,1,10)` e `registado_por` nas 4 tabelas de registos; `estado_efatura` (oficina, outros gastos); `estado_pagamento` (faturação); `periodo_ref` (outros gastos). Confirmado com `EXPLAIN QUERY PLAN`. |
| N+1 | Dashboard: abastecimentos de todas as viaturas numa consulta. Frota/Manutenção: km de todas as viaturas numa consulta (`odometro.maior_por_viatura`) e janela `MAX() OVER`. Impostos: tributação autónoma numa consulta agregada. |
| Frontend | Cache de frescura de 30 s por separador, invalidada por qualquer gravação; pesquisa com debounce de 250 ms; expressões repetidas passadas para métodos; cache da PWA `kaventra-v6-10`. |

---

## 7. Km atual da Frota e matrículas sem hífenes v6.11 (25/11/2026)

**Diagnóstico (base real, só leitura):** a 12-RZ-06 tinha `km_atual` 1.730.000 (Oficina, 23/11/2026, registo «3 pneus»),
igual na BD, na API e no cartão da Frota; todas as matrículas já tinham hífenes. As falhas encontradas numa base de
teste foram de entrada de dados:

| Falha | Antes | v6.11 |
|---|---|---|
| Matrícula `12rz06` / `12 RZ 06` num registo | 400 «A matrícula … não existe» | Gravada como `12-RZ-06` (`normalizar_matricula` + `resolver_matricula`) |
| Viatura antiga gravada sem hífenes | Ficava como estava | `migrar()` corrige no arranque; os registos seguem por ON UPDATE CASCADE |
| Km `"1.712.450"` / `"1 712 450 km"` | 400 «Número inválido»; `"150.000"` era lido como 150 | `parse_km` → 1712450 (servidor) e `lerKm` (aviso em direto) |
| Km escrito no fornecedor | Ignorado | Lido como a descrição e o nº do documento |
| Importação com salto > 25.000 km | Km apagado (`aviso_km`), km atual não subia | Aceite; só > 3.500.000 é ignorado |
| Km da descrição com salto > 25.000 | Ignorado em silêncio | Aceite se for superior à leitura anterior |
| Sincronização offline com o formulário aberto | Frota ficava com o km antigo | Recarrega as viaturas |

Mantém-se a confirmação «Confirmar mesmo esta quilometragem» quando o km é **escrito à mão** com salto > 25.000
(não impede a gravação). Migração testada numa cópia da base real: nenhuma matrícula nem contagem alterada.
Anomalias já assinaladas na secção 4.4 (leituras da 12-RZ-06 na AA-35-PB, leitura 7.014.061) continuam por rever pelo
utilizador. Cache da PWA `kaventra-v6-11`.

---

## 8. Resiliência, controlo fiscal e Modo Motorista v6.12 (25/11/2026)

Todas as alterações à base de dados são **aditivas** (`periodos_fechados`, `COLUNAS_V612`): nenhum dado existente é
alterado nem apagado. Registos antigos de Oficina e Outros Gastos ficam como **Pago** (`estado_pagamento` NULL = Pago).
Testes em `tests/test_v612.py` (22 casos).

| Área | v6.12 |
|---|---|
| Resiliência | Vigilante de 30 em 30 s; 2 falhas seguidas da API local reiniciam o servidor FastAPI; log com rotação. Cópia diária da BD (`KAVENTRA_db_AAAA-MM-DD.db`) para `KAVENTRA_BACKUP_DIR` com retenção de 30 dias; pasta ausente não é criada (aviso). Menu do ícone «Impedir suspensão do PC». |
| Validades documentais | Seguro, IPO, IUC, Tacógrafo e **Licença / Alvará** (`viaturas.validade_licenca`) com estado Em dia / Expira em X dias (≤ 30) / Caducado há X dias; entram nos alertas. |
| Mapa ISP trimestral | `isp.py` + `GET /api/relatorios/isp-trimestral` (JSON, CSV, XLSX): litros elegíveis e bloqueados por pesado de mercadorias, motivos (sem litros, sem km, sem fatura, NIF inválido, e-Fatura por confirmar) e valor estimado (taxa €/L configurável, 0,15 por omissão). |
| Tesouraria real | Dashboard com `fluxo_caixa` C/IVA: recebido, pago, por receber/pagar (A Vencer/Vencido) e saldo previsto. Despesas de Oficina/Outros com estado de pagamento, vencimento e «Marcar Paga». Faturação com filtros Recebidas / A Vencer / Vencidas. |
| Meses fechados | `periodos.py` + `/api/periodos-fechados`: o admin fecha/reabre um mês na aba Impostos (auditoria `FECHAR_MES`/`REABRIR_MES`). Criar, editar, apagar e importar registos nesse mês → 403 com a mensagem «O mês AAAA-MM está fechado para contabilidade…»; importações fazem rollback do ficheiro inteiro. Selo «🔒 Mês Fechado» no cabeçalho. |
| Modo Motorista | Ecrã próprio com botões grandes (abastecimento, oficina/anomalia, atualizar km, outros gastos), «As minhas viaturas» (documentos e manutenção via `GET /api/motorista/painel`) e os últimos 10 registos. Mantém as permissões por viatura e a validação de saltos de km. |
| Telemóvel | Modal «+ Novo Registo» corrigido em ecrãs estreitos (bottom-sheet com a largura do ecrã). |

Cache da PWA `kaventra-v6-12`. Versão da API `6.12.0`.

---

## 9. Acessibilidade, dados da empresa e RGPD v6.13 (25/11/2026)

Sistema continua leve: sem *banners* de cookies, sem rastreio e sem pedidos externos (o único cookie é o de sessão,
estritamente necessário). Alterações à base de dados **aditivas**: linhas `empresa_*` em `configuracoes`
(`INSERT OR IGNORE`) e a coluna `utilizadores.anonimizado_em` (`COLUNAS_V613`). Testes em `tests/test_v613.py` (10 casos).

| Área | v6.13 |
|---|---|
| Contraste (WCAG AA) | Texto cinzento `slate-500` → `slate-600` (≥ 6,7:1 sobre o fundo); botões laranja/verde/vermelho escurecidos (`orange-700`, `emerald-700`, `green-700`, `red-600`); âmbar com texto `amber-950`. |
| Rótulos | Todos os `input`/`select`/`textarea` com `<label for>` ou `aria-label` (incluindo campos gerados por modelo, filtros e ficheiros); botões só com ícone com `aria-label`; imagens com `alt`; grupo de matrículas com `aria-pressed`. |
| Teclado | Modais com `role="dialog" aria-modal="true" data-dialogo`; **Escape** fecha o modal de cima (`fecharTopo`, também volta das Definições ao separador anterior); foco automático no primeiro campo editável (em ecrã tátil foca o diálogo para não abrir o teclado); Tab/Shift+Tab presos no modal (`prenderTab`); o foco volta ao botão que abriu o modal; indicador `:focus-visible` visível. |
| Dados da empresa | `empresa.py` + `GET/PUT /api/empresa` (só o admin grava; NIF validado com o dígito de controlo; auditoria `EDITAR_EMPRESA`). Cartão «Dados da empresa» nas Definições. Denominação e NIF no ecrã de login e no rodapé; identificação completa (denominação, NIF, morada, alvará) no Excel, no mapa ISP (CSV/XLSX) e no pacote do contabilista (`EMPRESA.txt`). |
| RGPD | Nota curta no ecrã de login e modal «Privacidade & Auditoria (RGPD)» (dados tratados, finalidade e conservação, direitos). `GET /api/utilizadores/{id}/exportar-rgpd?formato=json|csv` (perfil sem credenciais, registos lançados/confirmados, auditoria). `POST /api/utilizadores/{id}/anonimizar`: só utilizadores desativados; nome «Utilizador Anonimizado #ID», credencial aleatória, sessões revogadas, sem reativação. Os registos (`registado_por`, `confirmado_por`) e o `auditoria_log` ficam intactos por obrigação fiscal (10 anos). |

Cache da PWA `kaventra-v6-13`. Versão da API `6.13.0`.

---

## 10. Interface simplificada «Dia a Dia» v6.14 (25/11/2026)

Objetivo: uso diário por pessoas com pouca experiência digital, sem perder nenhuma função fiscal (inspiração: Nubank, Wise e Apple HIG — um número principal, ações grandes, linguagem simples, pormenores técnicos só a pedido). Alteração à base de dados **aditiva**: coluna `utilizadores.modo_interface TEXT DEFAULT 'simples'` (`COLUNAS_V614`); o admin do `.env` (sem linha em `utilizadores`) guarda a preferência em `configuracoes` (`modo_interface_env:<perfil>:<nome>`). Testes em `tests/test_v614.py` (5 casos).

| Área | v6.14 |
|---|---|
| Modo de interface | Seletor «Dia a Dia \| Avançado» no cabeçalho (`#seletor-modo`). Preferência por utilizador em `PATCH /api/utilizadores/me/interface` `{modo_interface: simples\|avancado}` (todos os perfis; inválido → 400; sem sessão → 401; auditoria `MODO_INTERFACE` com antes/depois); devolvida em `/api/login` e `/api/sessao`. A mudança é imediata, por CSS (`.modo-simples`, `.so-simples`, `.so-avancado`), sem recarregar dados. |
| Resultados | Cartão principal «Saldo Operacional do Mês» (`#saldo-operacional`, S/IVA: faturado − despesas, com a legenda «Valores sem IVA referentes a …»), faixa de alertas resumida (`#faixa-alertas`), 4 atalhos grandes (`#atalhos-rapidos`: Gasóleo, Oficina, Outros Gastos, Faturação) e «Últimos Movimentos» (`#ultimos-movimentos`, modal de detalhe `data-dialogo="movimento"`). KPIs, gráficos e tabelas ficam no modo Avançado. |
| Novo registo | Modal guiado em 3 passos: 1 «Camião e Data» (botões de matrícula, quilómetros atuais), 2 valor e campos essenciais com texto de ajuda, 3 «Mais opções» recolhível (nº de documento, fornecedor, pagamento, anexo). Botão «← Voltar», resumo em linguagem natural antes de guardar (`#resumo-registo`, texto escapado com `escHtml`), botão «Guardar Registo» e mensagem verde «Registo guardado com sucesso» durante 4 s. Erros explicam o que falta e em que passo. Nenhum campo ou validação foi removido (km, IVA, mês fechado, QR AT). |
| Despesas e Faturação | No modo Dia a Dia mostram sempre cartões, também no PC (`vista-cartoes`); IVA, registado/confirmado por e ações (comprovativo, confirmar, editar, duplicar, apagar) ficam em «Ver detalhes». |
| Frota | Resumo por camião: «Quilómetros atuais», estado da próxima revisão e etiquetas IPO/Seguro/Tacógrafo; prazos, IUC e manutenção completos em «Ver detalhes». Geração de IUC só no modo Avançado. |
| Acessibilidade | Mantém-se a v6.13: novo modal com `role="dialog"`, Escape, foco e Tab presos; botões de detalhe com `aria-expanded`; alvos tácteis ≥ 44 px. |

Cache da PWA `kaventra-v6-14`. Versão da API `6.14.0`.

---

## 11. Regras fiscais, desempenho e resiliência v6.15 (26/11/2026)

Alteração à base de dados **aditiva**: `COLUNAS_V615` em `viaturas` (`peso_bruto_kg` 40000, `cartao_frota_ativo` 1, `custo_aquisicao` 0, `tipo_motorizacao` 'combustao') e duas opções em `configuracoes` (`primeiros_dois_anos_atividade`, `regime_iva_caixa`). Sem 2FA nem alterações ao login. Testes em `tests/test_v615.py` (21 casos).

| Área | v6.15 |
|---|---|
| Reembolso ISP | Só pesados com peso bruto ≥ 35 t; teto anual de 35 000 L por viatura (o abastecimento que passa o teto é dividido; o excedente fica bloqueado com motivo próprio); aviso quando a viatura não tem cartão frota. |
| Tributação autónoma | Taxa por viatura pelo custo de aquisição e motorização (combustão 8/25/32 %, híbrido plug-in 2,5/7,5/15 %, elétrico 0/10 %); +10 pp com prejuízo fiscal, exceto nos dois primeiros anos de atividade. |
| IVA | Oficina e Outros Gastos de ligeiros de passageiros sem IVA dedutível (art. 21.º CIVA; o gasóleo mantém 50 %); opção de IVA de caixa (recebido/pago no período). |
| IRC | Pagamentos por conta estimados (coleta do ano anterior × 80 % ou 95 %, em 3 prestações). |
| Desempenho | `static/styles.css` pré-compilado (`ferramentas/gerar_css.py`) em vez do Tailwind em tempo de execução; `app.js` dividido em módulos em `static/js/`. |
| Interface | Dia a Dia com 4 separadores (Impostos só no Avançado); «Desfazer» durante 10 s após guardar (auditoria `DESFAZER`); botão grande de QR Code no topo do formulário no telemóvel. |
| Cópias de segurança | Cópia mensal permanente `dados/backups/mensal/kaventra_AAAA-MM.zip`; estado da última cópia externa (data e OK/Erro) no painel; `migrar()` logo a seguir ao restauro (`migrado: true`). |
| Segurança | Comprovativos só pela rota autenticada, com `X-Content-Type-Options: nosniff`. |
| Qualidade | GitHub Actions: `pytest` e `node --check` em cada push e pull request. |

Notas: os escalões da tributação autónoma e os pagamentos por conta são estimativas de gestão; confirmar os valores em vigor com o contabilista. Cache da PWA `kaventra-v6-15`. Versão da API `6.15.0`.

## 12. IVA UE, backups cifrados e rentabilidade v6.16 (26/11/2026)

Alteração à base de dados **aditiva**: `COLUNAS_V616` (`ambito_iva` TEXT DEFAULT 'nacional' em `gasoleo`, `oficina`, `outros_gastos` e `faturacao`; `faturacao.rota` TEXT DEFAULT ''; `utilizadores.matricula_habitual` TEXT DEFAULT '') e a linha `retencoes_fonte_anterior` em `configuracoes`. Registos antigos ficam como nacionais; nenhum dado existente é alterado. Sem 2FA nem alterações ao login. Testes em `tests/test_v616.py` (24 casos) e fluxos de ponta a ponta em `tests/test_e2e_fluxos.py` (4 fluxos).

| Área | v6.16 |
|---|---|
| Tributação autónoma | Escalões de 2025: combustão < 37 500 € 8 %, 37 500 € a 45 000 € 25 %, acima 32 %; híbrido plug-in com os mesmos limites (2,5/7,5/15 %); elétrico mantém 0/10 % (limite 62 500 €). |
| IVA estrangeiro (UE) | Seletor «Nacional (PT)» / «Internacional / UE» em Gasóleo, Oficina e Outros Gastos: o IVA pago noutro Estado-membro sai do dedutível português e aparece no cartão «IVA Estrangeiro a Recuperar (UE)» (pedido no Portal das Finanças até 30/09 do ano seguinte). |
| Faturação intracomunitária | Opção «Isento intracomunitário» (art. 6.º CIVA): taxa 0 forçada, sem IVA liquidado, resumo para a Declaração Recapitulativa. |
| IRC | Retenções na fonte do ano anterior abatidas à base dos pagamentos por conta (`coleta_liquida`, nunca negativa; base < 200 € dispensa). |
| Cópias de segurança | Tudo o que vai para a pasta externa (ZIP diário, manual, mensal e BD solta) é gravado só cifrado (`.zip.enc` / `.db.enc`, `app/cifra.py`: PBKDF2 + SHAKE-256 + HMAC-SHA256, só biblioteca padrão). Chave `KAVENTRA_BACKUP_KEY` criada no `.env` na primeira cópia. O restauro aceita `.zip` e `.zip.enc`; chave errada ou ficheiro alterado → recusado sem tocar nos dados. Desencriptar à mão: `python -m app.cifra desencriptar <ficheiro.enc>`. |
| Fila offline | Faixa âmbar persistente no cabeçalho com o número de registos à espera de ligação e o aviso para não limpar os dados do navegador. |
| Viatura habitual | Por utilizador (Definições); pré-selecionada no passo 1 do registo guiado; validada contra as viaturas permitidas (nunca GERAL); auditoria `ALTERAR_VIATURA_HABITUAL`. |
| Rentabilidade | Campo «Rota» na faturação e painel «Rentabilidade por Cliente & Rota» no Avançado (faturado S/IVA, nº de faturas, ticket médio, % do volume, 20 maiores). |
| Qualidade | `ferramentas/gerar_css.py --check` no CI (falha se faltar CSS para alguma classe); testes de ponta a ponta (motorista + Desfazer, IVA UE, fechar/reabrir mês, backup cifrado + restauro com migração). |

Notas: **guardar o `KAVENTRA_BACKUP_KEY` fora do PC** (gestor de passwords) — sem ele as cópias externas não se restauram. Os escalões da tributação autónoma (incluindo a aplicação dos mesmos limites aos híbridos plug-in) são estimativas de gestão; confirmar com o contabilista. Cache da PWA `kaventra-v6-16`. Versão da API `6.16.0`. 398 testes a passar.

## 13. Versão estável de produção v6.17 (26/11/2026)

Sem alterações à base de dados nem ecrãs novos. Todos os testes correm numa base SQLite temporária (`tmp_path`); a base real `dados/transportes.db`, os backups e os comprovativos reais não foram tocados.

| Área | v6.17 |
|---|---|
| Limpeza total | `POST /api/sistema/zerar` só aceita pedidos do PC servidor (127.0.0.1/::1) ou da rede local (192.168.*, 10.*). Pedidos pelo túnel (cabeçalhos Cloudflare/Tailscale Funnel ou `X-Forwarded-For` externo) → 403, mesmo para o admin, com auditoria `ACESSO_NEGADO` (`auth.pedido_rede_local`). |
| Reembolso ISP | Gasóleo com `ambito_iva = ue_estrangeiro` fica bloqueado (`MOTIVO_UE`): não pagou ISP português. A auditoria ISP das listagens também o ignora. |
| IVA | Nota dos mínimos do pedido de reembolso do IVA estrangeiro (400 € trimestral / 50 € anual, até 30 de setembro) e prazo da Declaração Recapitulativa (dia 20 do mês seguinte). |
| Cópias de segurança | Aviso destacado e sempre visível para guardar uma cópia do `.env` (ou da `KAVENTRA_BACKUP_KEY`) fora do PC. |
| Bancada de testes | `tests/test_bancada_completa.py` (34 casos): ano de 2025 completo com 4 viaturas e GERAL; IVA trimestral, mensal, anual e de caixa ao cêntimo; IVA UE e intracomunitário; IRC 2024/2025 com derrama, escalões da TA de 2025, agravamento e pagamentos por conta com retenções; mapa ISP T1–T4 (UE, km, NIF, teto de 35 000 L, cartão frota, peso); dashboard (€/km, L/100 km, km formatados), rentabilidade e tesouraria; custos fixos com vigência; IUC revertido; Desfazer; mês fechado; backup cifrado adulterado, chave errada e restauro. `tests/test_v617.py` (21 casos). |
| Qualidade | `gerar_css.py --check` e `node --check` sem erros. Playwright não está instalado neste PC (não corrido). |

Notas: cache da PWA `kaventra-v6-17`. Versão da API `6.17.0`. 451 testes a passar.
