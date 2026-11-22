# KAVENTRA · Rafael Transportes

Gestão financeira e de frota para uma pequena transportadora: gasóleo/AdBlue, oficina, faturação e outros gastos, com resultados, margem e custo por km por matrícula, sempre calculados **sem IVA**.

Funciona como aplicação web (PWA) servida a partir de um PC da empresa, que fica a correr em segundo plano com um ícone junto ao relógio. Os telemóveis dos motoristas abrem-na no browser, pelo Wi-Fi ou pela Internet (4G/5G), e podem instalá-la no ecrã principal.

## Funcionalidades

- **Painel**: escolha de mês ou "Ano Completo", indicadores (Faturação, Gastos, Resultado, Margem e **Custo por km**), tabela por matrícula com Resultado e Margem a verde ou vermelho, km percorridos, €/km, consumo médio (L/100 km) e gráfico de barras.
- **Alertas de prazos** no painel: Seguro, Inspeção (IPO), IUC e Tacógrafo de cada viatura, a amarelo nos 30 dias antes e a vermelho depois de expirar.
- **Novo registo** (botão laranja): botões de matrícula, cálculo do IVA nos dois sentidos (a partir do valor sem IVA ou do valor final), taxas de 23 %, 0 % ou manual, e fotografia da fatura tirada com a câmara (reduzida automaticamente para poupar dados).
- **Funciona sem rede**: se o telemóvel perder a ligação, o registo e a foto ficam guardados no telemóvel ("Pendente de sincronização com o PC") e são enviados sozinhos quando a ligação voltar, sem nunca criar duplicados.
- **Três perfis de acesso**: administrador (tudo), contabilidade (consulta, exporta, importa extratos/SAF-T, confirma e-Fatura e marca faturas pagas; sem Definições nem apagar) e motorista (só lança gastos, nas viaturas permitidas, e corrige os seus registos nas primeiras 24 h). Os utilizadores gerem-se em Definições, com revogação imediata de sessões e registo de auditoria.
- **Cinco separadores (administrador)**: **Resultados** (alertas unificados recolhíveis, KPIs S/IVA, tesouraria, tabela por matrícula), **Despesas** (Todas | Gasóleo / AdBlue | Oficina | Portagens & Outros | Custos Fixos Mensais | Faturas em Falta, com importação de extratos), **Faturação**, **Frota** (cartão por matrícula com prazos, km, IUC e planos de manutenção) e **Impostos**. As Definições ficam no botão ⚙ do cabeçalho. O motorista só vê o formulário rápido e os seus últimos registos. Um único botão **+ Novo Registo** (Gasóleo | Oficina | Outros Gastos | Faturação) serve todos os separadores.
- **Faturas em Falta / Pedir 2ª Via**: despesas ainda por confirmar no e-Fatura, com lista pronta a copiar para pedir as faturas.
- **IUC** (só administrador): calendário anual gerado a partir do mês da matrícula e do valor anual de cada viatura, cartões de Previsto / Pago / Pendente, cores (verde pago, amarelo a vencer em 30 dias, vermelho em atraso, cinzento agendado) e comprovativo de pagamento. Um IUC pago é lançado automaticamente em Outros Gastos ("IUC / Inspeção", isento de IVA); se voltar a Agendado ou for apagado, o lançamento é removido.
- **Impostos** (só administrador): apuramento de IVA mensal ou trimestral (liquidado, dedutível confirmado, IVA retido por falta de fatura e saldo a entregar ou a recuperar) e estimativa de IRC do ano com taxas configuráveis.
- **Custos Fixos** (só administrador): salários, TSU, leasing/ALD, crédito, seguros, rendas, contabilidade… com valor mensal, dia do mês e mês de início. O formulário adapta-se à categoria: muda o exemplo da descrição, sugere **GERAL** para salários, TSU e instalações, destaca a matrícula no leasing, crédito e seguro (para associar ao camião) e escolhe o **Regime de IVA** habitual (**Isento 0 %** ou **Sujeito a IVA 23 %**), que pode ser mudado. Há um só campo **Valor Mensal (€)**: nos isentos é o total; nos sujeitos a IVA pode ser indicado S/ IVA ou C/ IVA e aparece o resumo "Custo para Resultados (S/ IVA) • IVA Dedutível • Total a Pagar". Cada mês é lançado **uma única vez** em Outros Gastos (automaticamente ao abrir o Painel, ou com o botão **"Gerar Custos Fixos do Mês"**). O lançamento fica editável nesse mês e conta para o resultado, €/km, IVA e IRC.
- **Cobranças**: cada fatura emitida tem prazo de pagamento (30 dias por omissão), data de vencimento automática, estado **Pendente / Paga** e data de recebimento. As faturas em atraso mostram o selo vermelho **"Vencida · N d"**, há o botão **"Marcar como Paga"** e o filtro **Todas / Pendentes / Vencidas / Pagas**. O Painel mostra a barra de **Tesouraria** (S/IVA): Recebido em Caixa, Por Receber Dentro do Prazo e Faturas Vencidas em Atraso, com alerta quando há faturas vencidas.
- **QR Code das faturas (AT)**: o botão **"📷 Ler QR Code da Fatura (AT)"** nos formulários de Gasóleo, Oficina e Outros Gastos lê o código com a câmara (BarcodeDetector, ou jsQR nos browsers sem suporte) ou a partir de uma fotografia. Preenche data, NIF do emitente, nº do documento/ATCUD, valor sem IVA (I2+I3+I5+I7…), IVA (N), total (O) e marca a despesa como **Confirmada e-Fatura**. O servidor volta a validar o QR.
- **Importar Extratos (CSV / Excel)**: Via Verde / Portagens, Cartão Frota / Gasóleo ou CSV Personalizado (para qualquer separador). As colunas são reconhecidas automaticamente e confirmadas numa pré-visualização antes de gravar. As linhas repetidas são bloqueadas por uma impressão digital (`import_hash`) e o resultado indica "X registos importados com sucesso, Y duplicados ignorados, Z matrículas desconhecidas".
- **Manutenção preventiva**: planos por viatura (ex.: óleo a cada 30 000 km) com os **km restantes** calculados a partir da última leitura de km. Alerta amarelo a 2 500 km ou menos e vermelho quando passa o limite, nos Resultados e nos cartões da Frota. Ao gravar uma fatura de oficina com km pode marcar **"Atualizar plano de manutenção com esta quilometragem"**.
- **Exportação para Excel**: 9 folhas (Resultados, GASOLEO, OFICINA, FATURACAO com estado do pagamento e vencimento, OUTROS_GASTOS, IUC, IMPOSTOS, MANUTENCAO, CUSTOS_FIXOS) com fórmulas dinâmicas (SUMIFS).
- **Importação de CSV** do cartão de frota em Definições, com cabeçalho `Matrícula;DATA;Produto;Km;Quantidade;Valor S/IVA;Valor Final;Iva;Pr. Base;Pr. Acordado`. Os duplicados são ignorados e as viaturas novas são criadas automaticamente.
- **Backups**: diário automático em `dados/backups/` e backup manual completo (base de dados + fotografias + chave de sessões) num ZIP, para uma pasta à escolha (ex.: OneDrive). A cópia usa a API de backup do SQLite, por isso é consistente mesmo com o servidor a trabalhar (modo WAL).
- **Restauro seguro** em Definições → Cópias de segurança: escolhe um backup da lista ou carrega um ZIP. Antes de substituir os dados cria sempre `dados/backups/pre_restore_*.db`, para poder voltar atrás.
- **Importar SAF-T (XML)** em Faturação: lê as faturas emitidas do ficheiro SAF-T (PT), ignora anuladas e notas de crédito, deteta a matrícula na descrição (editável na pré-visualização) e não duplica ao reimportar. As faturas sem viatura identificada (por exemplo, serviço a vários camiões do mesmo cliente) são importadas em **GERAL**.
- **Pacote Contabilidade (.zip)** em Resultados: o Excel do período e os comprovativos organizados em `Comprovativos/<Categoria>/AAAA-MM-DD_MATRICULA_Categoria_ValorSemIVA_EUR.ext`, pronto para enviar ao contabilista.
- **Auditoria ISP** em Despesas: etiqueta "Faltam dados ISP" nos gasóleos de pesados de mercadorias sem km ou sem fatura/comprovativo.
- **Rastreabilidade**: cada registo guarda quem o criou ("Registado por"). Cada motorista pode ter o seu PIN (Definições → Utilizadores, ou `KAVENTRA_DRIVER_PINS=PIN:Nome,PIN:Nome` no `.env`).
- **Tributação autónoma** em Impostos: estimativa (10 % por omissão, editável) sobre as despesas dos ligeiros de passageiros, somada à reserva de IRC.
- **Funciona offline e sem serviços externos**: as bibliotecas (Alpine, Tailwind, Chart.js, jsQR) estão em `static/vendor/`.
- **Dados de exemplo** que se carregam e limpam com um botão, sem mexer nos dados reais.

## Instalação (PC servidor, Windows)

1. Instale o [Python 3.11 ou superior](https://www.python.org/downloads/) e marque **"Add Python to PATH"**.
2. Copie ou clone esta pasta para o PC.
3. Faça duplo clique em **`INICIAR_KAVENTRA.vbs`**.
   - Da primeira vez abre uma janela que cria o ambiente virtual (`venv`) e instala as dependências (`INSTALAR.bat`). Demora 1 a 2 minutos.
   - Na primeira execução é criado o ficheiro **`.env`** com uma **password de administrador** e um **PIN de motorista** aleatórios. São mostrados numa janela; guarde-os num local seguro. Pode alterá-los no `.env` e reiniciar.
   - O servidor arranca **sem janela** e aparece um ícone **K** junto ao relógio. O browser abre em `http://localhost:8000`.

### Ícone junto ao relógio

Clique com o botão direito no ícone **K**:

| Opção | O que faz |
| --- | --- |
| Abrir Painel no Browser | Abre `http://localhost:8000` (também com duplo clique) |
| Copiar Link de Acesso (Telemóvel) | Copia o endereço para enviar aos motoristas |
| Mostrar QR Code de Acesso | Abre o código QR para ler com o telemóvel |
| Iniciar com o Windows | Liga/desliga a tarefa agendada `KAVENTRA_Servidor` (Agendador de Tarefas); o visto reflete o estado real |
| Backup Manual Agora | Cria um ZIP com a base de dados e as fotografias |
| Escolher Pasta de Backup… | Escolhe onde ficam os ZIP (ex.: pasta do OneDrive ou Google Drive) |
| Abrir Log do Servidor | Abre `dados/servidor.log` no Bloco de Notas |
| Sair / Parar Servidor | Para o servidor e o acesso pela Internet |

**Arranque com o Windows**: faz duplo clique em `ATIVAR_ARRANQUE_WINDOWS.bat` (ou usa a opção do ícone). Cria a tarefa `KAVENTRA_Servidor` (ao iniciar sessão, 10 s de atraso, sem janela, `pythonw.exe` do `venv`) e remove o atalho antigo de `shell:startup`. Para remover: `ATIVAR_ARRANQUE_WINDOWS.bat desativar`. Verificar: `schtasks /query /tn "KAVENTRA_Servidor"`.

Fechar o browser **não** para o servidor. Enquanto o KAVENTRA corre, o Windows não entra em suspensão (o ecrã pode desligar-se normalmente).

**Registo e vigilante (watchdog)**: arranques, erros, backups e falhas ficam em `dados/servidor.log`, com rotação automática (5 MB, 3 cópias antigas). A cada 60 segundos o vigilante confirma que `/api/health` responde no PC e no endereço público; depois de 2 falhas seguidas do endereço público reinicia o túnel sozinho e regista o ocorrido.

### Modo consola (alternativa)

`INICIAR_SERVIDOR.bat` ou, manualmente:

```powershell
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
python run.py --abrir           # só rede local
python run.py --abrir --tunel   # também pela Internet
```

## Acesso pelo telemóvel

No painel do administrador, carregue em **📱 Ligar Telemóvel**: aparece o endereço e o código QR. O motorista lê o código, entra com o **PIN** e escolhe **"Adicionar ao ecrã principal"**. A sessão fica guardada no telemóvel (cookie seguro, 180 dias).

### Na mesma rede Wi-Fi

O endereço é do tipo `http://192.168.1.57:8000`. Se não abrir, permita o Python na Firewall do Windows em **redes privadas**. Para o endereço não mudar, reserve um IP fixo para o PC no router (reserva DHCP).

### Pela Internet (4G/5G), com endereço HTTPS fixo

O KAVENTRA liga sozinho um túnel seguro, sem abrir portas no router. Escolha uma opção (variável `KAVENTRA_TUNEL` no `.env`, por omissão `auto`):

**Opção A · Tailscale Funnel (gratuito, recomendado)**

```powershell
winget install --id Tailscale.Tailscale
```

1. Entre no Tailscale com a sua conta.
2. Na consola [login.tailscale.com/admin](https://login.tailscale.com/admin) ative **HTTPS** e **Funnel**.
3. Reinicie o KAVENTRA. O endereço fica `https://<nome-do-pc>.<tailnet>.ts.net` e nunca muda.

**Opção B · Cloudflare Named Tunnel (precisa de um domínio na Cloudflare)**

```powershell
winget install --id Cloudflare.cloudflared
```

1. Em [one.dash.cloudflare.com](https://one.dash.cloudflare.com) → Networks → Tunnels crie um túnel e copie o **token**.
2. Em *Public Hostname* aponte, por exemplo, `frota.seudominio.pt` para `http://localhost:8000`.
3. No `.env`: `CLOUDFLARE_TUNNEL_TOKEN=<token>` e `KAVENTRA_PUBLIC_URL=https://frota.seudominio.pt`.
4. Reinicie o KAVENTRA.

**Recurso: túnel temporário (trycloudflare)**

Se só o `cloudflared` estiver instalado, sem token, o KAVENTRA abre um endereço `https://….trycloudflare.com`. Funciona, mas **muda sempre que o PC reinicia**; a janela "Ligar Telemóvel" mostra um aviso e os passos para fixar o endereço.

Com `KAVENTRA_TUNEL=nenhum` o acesso fica só na rede local. O túnel só arranca se houver password de administrador definida.

## Acessos

| Perfil | Credencial (`.env`) | Pode |
| --- | --- | --- |
| Administrador | `KAVENTRA_ADMIN_PASSWORD` | Tudo: painel, faturação, lucros e margens, edição, Excel, definições |
| Contabilidade | Definições → Utilizadores | Ver os 5 separadores, exportar Excel e ZIP, importar extratos e SAF-T, mudar Estado e-Fatura, marcar Paga. Não vê Definições nem apaga ou altera valores |
| Motorista | `KAVENTRA_DRIVER_PIN` / Definições → Utilizadores | Lançar Gasóleo, Oficina e Outros Gastos (com foto) e ver os últimos lançamentos. Não vê faturação, lucros nem margens. Corrige/apaga só os seus registos nas primeiras 24 h |

- A sessão é um cookie `HttpOnly` assinado, válido 180 dias; mudar a credencial, desativar o utilizador ou «Terminar Sessões» desliga os telemóveis dele no pedido seguinte (utilizadores do `.env`: mudar a password/PIN termina as sessões do perfil).
- Depois de 8 tentativas erradas em 15 minutos, esse endereço fica bloqueado 15 minutos.
- Sem `KAVENTRA_ADMIN_PASSWORD` a autenticação fica desligada (só para uso numa rede privada; o acesso pela Internet não arranca).

## Onde ficam os dados

Tudo fica **apenas no PC servidor**, na pasta `dados/`:

| Caminho | Conteúdo |
| --- | --- |
| `dados/transportes.db` | Base de dados SQLite |
| `dados/backups/` | Cópias diárias (`transportes_AAAA-MM-DD.db`) e ZIP manuais (se não escolher outra pasta) |
| `dados/comprovativos/` | Fotografias e PDFs das faturas |
| `dados/segredo.key` | Chave que assina as sessões |
| `dados/servidor.log` | Registo do servidor e do vigilante (rotação 5 MB × 3) |

A pasta `dados/`, o `.env` e `bin/` estão no `.gitignore`. Os dados financeiros e as fotografias das faturas **nunca são enviados para o GitHub**. Mantenha o repositório **privado**.

Para restaurar, o caminho recomendado é Definições → Cópias de segurança (com o servidor a funcionar; fica uma salvaguarda `pre_restore_*.db`). Em alternativa, com o servidor parado (ícone → Sair), extraia o ZIP para a pasta do KAVENTRA e apague `dados/transportes.db-wal` e `dados/transportes.db-shm` se existirem, ou copie um ficheiro de `dados/backups/` para `dados/transportes.db`, e arranque de novo.

## Regras de cálculo

- Resultado = Faturação − (Gasóleo/AdBlue + Oficina + Outros), sempre com valores **sem IVA**.
- Margem % = Resultado ÷ Faturação × 100.
- IVA = arredondamento a 2 casas de (sem IVA × taxa). No cálculo inverso, sem IVA = Final ÷ (1 + taxa).
- **Custo por km (€/km)** = Total de Gastos S/IVA ÷ km percorridos no período. Os km são a maior menos a menor leitura do conta-quilómetros nos abastecimentos de gasóleo (precisa de pelo menos 2). O total do painel usa só as viaturas com km.
- Consumo médio (L/100 km), de atesto a atesto: somam-se os litros depois do primeiro abastecimento com km e dividem-se pelos km percorridos.
- **Alertas**: datas de validade (Seguro, IPO, IUC, Tacógrafo) das viaturas ativas, expiradas ou a vencer nos próximos 30 dias. Edite-as em Definições → Viaturas → Editar.
- **Tipo de viatura** (Definições → Viaturas → Editar): Pesado de Mercadorias, Ligeiro de Mercadorias e Reboque deduzem 100 % do IVA do gasóleo; Ligeiro de Passageiros deduz 50 %.
- **IVA a entregar** = IVA liquidado na faturação − IVA dedutível confirmado. O IVA de despesas em "Pedir 2ª Via" ou "Sem Fatura" fica retido (não dedutível) até a fatura ser confirmada no e-Fatura. Saldo negativo = crédito de IVA a recuperar.
- **IRC estimado**: Lucro = Faturação S/IVA − todos os gastos S/IVA (incluindo o IUC pago). Taxa PME (15 %) sobre os primeiros 50 000 € e taxa normal (19 %) sobre o excedente, mais derrama municipal (0 a 1,5 %) sobre o lucro; lucro ≤ 0 não tem IRC. É uma estimativa de gestão: a tributação autónoma dos ligeiros de passageiros é estimada à parte e somada à reserva; amortizações, salários e outros ajustamentos ficam para o contabilista.
- A matrícula **GERAL** serve para despesas da empresa sem viatura (contabilidade, etc.) e para faturas sem viatura específica. Só pode ser usada em Outros Gastos e Faturação (nunca em Gasóleo ou Oficina). A faturação em GERAL conta no resultado, IVA e IRC, mas não no €/km de um camião.
- **Regime de IVA dos custos fixos** (por omissão, alterável): isentos/não sujeitos (0 %) — Salários / Ordenados, Segurança Social (TSU), Crédito / Financiamento Viatura e Seguro Frota; sujeitos a 23 % — Leasing / ALD Viatura, Instalações / Escritório e Outros Fixos. Nos isentos grava-se valor S/ IVA = valor final. A antiga categoria "Leasing / Crédito Viatura" continua válida nos registos existentes (aparece como "antiga"), mas os custos novos usam as duas categorias separadas.
- **Custos fixos**: entram em Outros Gastos no dia escolhido de cada mês (1 a 28), desde o mês de início e nunca em meses futuros. Cada mês fica ligado ao custo fixo (`custo_fixo_id` + `periodo_ref`), por isso abrir o Painel várias vezes não cria duplicados. Alterar o valor de um custo fixo só afeta os meses ainda não lançados. Os custos da matrícula GERAL entram no **€/km global** do Painel ("Incl. custos gerais"), mas não no €/km de cada viatura.
- **Vencimento** = data da fatura + prazo (dias), a não ser que indique outra data. Uma fatura está **vencida** quando continua Pendente depois da data de vencimento. Na Tesouraria, "Recebido em Caixa" conta as faturas recebidas no período (pela data de recebimento) e as outras duas barras mostram tudo o que está por receber hoje, seja qual for a data da fatura.
- **Manutenção**: km restantes = (km da última revisão + intervalo) − km atual, sendo o km atual a maior leitura registada em Gasóleo, Oficina ou no próprio plano.

## Testes

```powershell
.\venv\Scripts\python.exe -m pytest -q
```

Da v6: `tests/test_v6.py` (perfis, contabilidade, viaturas permitidas, janela de 24 h, revogação instantânea, auditoria, restauro a preservar utilizadores).

Da v5: `tests/test_v5.py` (backup e restauro com WAL, SAF-T, pacote do contabilista, auditoria ISP, vários PINs e "Registado por", tributação autónoma, ficheiros em `vendor/`).

Os testes usam uma base de dados temporária e nunca tocam na pasta `dados/` nem no `.env`. Cobrem cálculos de IVA, permissões por perfil, idempotência (`client_uuid`), €/km, alertas de prazos, o backup ZIP e o módulo fiscal: exclusão do IVA retido, dedução de 50 % nos ligeiros de passageiros, crédito de IVA, IRC abaixo e acima de 50 000 € com derrama, sincronização do IUC pago com Outros Gastos, geração do calendário, estados em atraso, comprovativos, folhas IUC/IMPOSTOS do Excel e migração de bases de dados antigas.

Da v4: geração idempotente dos custos fixos e o seu efeito no resultado e no €/km, vencimento automático, "Marcar como Paga", filtros Vencidas/Pendentes/Pagas e tesouraria, leitura do QR Code AT (taxa única e mista) e confirmação e-Fatura, importação de extratos Via Verde, cartão frota (.xlsx) e personalizados com bloqueio de duplicados, km restantes e alertas de manutenção, atualização do plano a partir da oficina, rotas novas vedadas ao motorista, migração de uma base v2/v3 sem perda de dados, vigilante que reinicia o túnel após 2 falhas e as folhas novas do Excel.

## Estrutura

```
app/                  Backend FastAPI (API, autenticação, cálculos, base de dados, túnel, backups, Excel,
                      custos fixos, extratos, QR Code AT, manutenção e vigilante)
static/               Frontend PWA (HTML + Tailwind + Alpine.js + Chart.js, sem build)
tests/                Testes pytest
servidor_tray.py      Servidor em segundo plano com ícone junto ao relógio
INICIAR_KAVENTRA.vbs  Arranque sem janela (usa pythonw.exe)
ATIVAR_ARRANQUE_WINDOWS.bat  Regista/remove a tarefa agendada de arranque (app/arranque.py)
CLAUDE.md             Contexto do projeto e regras para o Claude Code (manter atualizado)
INSTALAR.bat          Prepara o ambiente Python
run.py                Arranque em modo consola (0.0.0.0:8000 + código QR)
INICIAR_SERVIDOR.bat  Arranque em modo consola
.env.example          Modelo da configuração local
```
