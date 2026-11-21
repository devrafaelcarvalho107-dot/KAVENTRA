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
  - `auth.py` dois perfis · `tunel.py` acesso pela Internet · `vigilante.py` watchdog e log
  - `backup_zip.py` · `excel.py` · `demo.py` · `importacao.py` · `config.py` · `arranque.py` (autostart)
- **Frontend:** `static/` PWA mobile-first sem build (Alpine.js 3, Tailwind CDN, Chart.js). `index.html`,
  `app.js`, `sw.js`. Ao mudar ficheiros estáticos subir a versão da cache em `sw.js` (`kaventra-vX-Y`).
- **Separadores (administrador), exatamente 5** (barra superior no PC, barra inferior no telemóvel):
  1. **Resultados** (`dashboard`): alertas unificados recolhíveis (prazos legais, manutenção por km, faturas
     vencidas), 4 KPIs S/IVA, tesouraria, tabela por matrícula (L/100 km, €/km), gráfico, exportar Excel.
  2. **Despesas** (`despesas`): pills Todas | Gasóleo/AdBlue | Oficina | Portagens & Outros | Custos Fixos
     Mensais | Faturas em Falta (e-Fatura); filtro de matrícula, pesquisa e importação de extratos. Junção só
     no frontend dos endpoints `/api/registos/{gasoleo|oficina|outros_gastos}`.
  3. **Faturação** (`faturacao`): filtros Pendentes/Vencidas/Pagas, resumo a receber, "Marcar como Paga" (1 clique).
  4. **Frota** (`frota`): cartão por matrícula com dados, km atual, prazos (Seguro/IPO/IUC/Tacógrafo), IUC do
     ano (Marcar IUC Pago + comprovativo) e barras de progresso dos planos de manutenção.
  5. **Impostos** (`impostos`): IVA mensal/trimestral e reserva de IRC.
  - Definições: botão ⚙ no cabeçalho (fora da barra). Motorista: só o separador `meus`.
  - Um único modal **+ Novo Registo** (Gasóleo | Oficina | Outros Gastos | Faturação; o motorista não vê
    Faturação) com o botão "Ler QR Code da Fatura (AT)" em destaque.
  - O seletor Ano/Mês do cabeçalho é global e aplica-se a todos os separadores com período.
  - Ids antigos guardados em `localStorage` (`kaventra.tab`) são mapeados por `TAB_LEGADO` em `app.js`.
- **Tabelas SQLite:** `viaturas`, `gasoleo`, `oficina`, `faturacao`, `outros_gastos`, `iuc_registos`,
  `custos_fixos`, `manutencao_planos`, `configuracoes`. Migrações aditivas em `database.py`; nunca apagar dados.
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
- Os testes usam base de dados temporária; nunca apontar testes para `dados/`.

## Regras de negócio

- **Cálculos operacionais sempre S/IVA** (resultado, margem, €/km, L/100 km). O valor final (c/IVA) só serve
  para tesouraria e IVA.
- **IVA dedutível exclui faturas em falta:** Oficina e Outros Gastos em `Pedir 2ª Via` ou `Sem Fatura` ficam
  com o IVA retido até confirmação no e-Fatura.
- **Gasóleo:** dedução de 100 % do IVA em viaturas de mercadorias (pesado, ligeiro, reboque) e **50 %** em
  ligeiros de passageiros (`tipo_viatura`).
- **Autenticação em dois níveis:** Administrador (password, acesso total) e Motorista (PIN: só Gasóleo,
  Oficina e Outros Gastos e os seus últimos registos; sem Faturação, impostos nem valores de IUC/km).
  Cookie HttpOnly de longa duração e bloqueio após falhas repetidas.
- **Idempotência offline:** cada registo criado no telemóvel leva `client_uuid` (índice único); a fila offline
  pode reenviar sem duplicar. **Idempotência de importação:** extratos usam `import_hash` por linha.
- **Matrículas** normalizadas para `00-AA-00` (`normalizar_matricula`). A matrícula `GERAL` é para custos da
  empresa e só existe em Outros Gastos.
- **Leitor de QR Code da fatura AT** (`qr_at.py`): preenche NIF, documento, data, bases e IVA por taxa.
- **Custos fixos:** lançados em Outros Gastos uma vez por mês (`custo_fixo_id` + `periodo_ref`); regime de IVA
  Isento 0 % ou Sujeito 23 % por categoria. **IUC** Pago gera despesa isenta e remove-a se voltar a Agendado.
- **Manutenção:** km restantes = (última revisão + intervalo) − km atual (maior leitura de gasóleo/oficina).
  Alerta com ≤ 2 500 km ou em atraso.
- **IRC** é estimativa de gestão (PME 15 % até 50 000 €, 19 % acima, mais derrama).

## Comandos

```powershell
.\venv\Scripts\python.exe run.py --abrir        # servidor em modo consola (http://localhost:8000)
.\venv\Scripts\pythonw.exe servidor_tray.py     # servidor em segundo plano com ícone (ou INICIAR_KAVENTRA.vbs)
.\venv\Scripts\python.exe -m pytest -q          # testes (base de dados temporária)
.\venv\Scripts\python.exe -m app.arranque ativar|desativar|estado   # tarefa de arranque com o Windows
```

Instalação inicial: `INSTALAR.bat`. Configuração local: `.env` (modelo em `.env.example`).
Testes em `tests/` (`test_api`, `test_base_dados`, `test_calculos`, `test_fiscal`, `test_v2`, `test_v4`, `test_v42`).

## Convenções

- Português europeu em texto de interface, mensagens de erro e commits.
- Mudanças aditivas à base de dados; nenhuma remoção de tabelas ou dados.
- Commits terminam com a linha de co-autoria exigida pela sessão.

> **LEMBRETE FINAL (ATUALIZAR CLAUDE.md):** antes de cada `git commit`, atualizar este ficheiro se o commit
> tocar na base de dados, na estrutura de separadores/rotas, nas regras fiscais ou nos scripts de arranque.
