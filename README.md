# KAVENTRA · Rafael Transportes

Gestão financeira e de frota para uma pequena transportadora: gasóleo/AdBlue, oficina, faturação e outros gastos, com resultados, margem e custo por km por matrícula, sempre calculados **sem IVA**.

Funciona como aplicação web (PWA) servida a partir de um PC da empresa, que fica a correr em segundo plano com um ícone junto ao relógio. Os telemóveis dos motoristas abrem-na no browser, pelo Wi-Fi ou pela Internet (4G/5G), e podem instalá-la no ecrã principal.

## Funcionalidades

- **Painel**: escolha de mês ou "Ano Completo", indicadores (Faturação, Gastos, Resultado, Margem e **Custo por km**), tabela por matrícula com Resultado e Margem a verde ou vermelho, km percorridos, €/km, consumo médio (L/100 km) e gráfico de barras.
- **Alertas de prazos** no painel: Seguro, Inspeção (IPO), IUC e Tacógrafo de cada viatura, a amarelo nos 30 dias antes e a vermelho depois de expirar.
- **Novo registo** (botão laranja): botões de matrícula, cálculo do IVA nos dois sentidos (a partir do valor sem IVA ou do valor final), taxas de 23 %, 0 % ou manual, e fotografia da fatura tirada com a câmara (reduzida automaticamente para poupar dados).
- **Funciona sem rede**: se o telemóvel perder a ligação, o registo e a foto ficam guardados no telemóvel ("Pendente de sincronização com o PC") e são enviados sozinhos quando a ligação voltar, sem nunca criar duplicados.
- **Dois níveis de acesso**: administrador (tudo) e motorista (só lança gastos e vê os últimos lançamentos).
- **Separadores** Gasóleo, Oficina, Faturação e Outros Gastos, com filtros, pesquisa, edição, eliminação e visualizador de comprovativos.
- **Faturas em Falta / Pedir 2ª Via**: despesas ainda por confirmar no e-Fatura, com lista pronta a copiar para pedir as faturas.
- **IUC** (só administrador): calendário anual gerado a partir do mês da matrícula e do valor anual de cada viatura, cartões de Previsto / Pago / Pendente, cores (verde pago, amarelo a vencer em 30 dias, vermelho em atraso, cinzento agendado) e comprovativo de pagamento. Um IUC pago é lançado automaticamente em Outros Gastos ("IUC / Inspeção", isento de IVA); se voltar a Agendado ou for apagado, o lançamento é removido.
- **Impostos** (só administrador): apuramento de IVA mensal ou trimestral (liquidado, dedutível confirmado, IVA retido por falta de fatura e saldo a entregar ou a recuperar) e estimativa de IRC do ano com taxas configuráveis.
- **Exportação para Excel**: 7 folhas (Resultados, GASOLEO, OFICINA, FATURACAO, OUTROS_GASTOS, IUC, IMPOSTOS) com fórmulas dinâmicas (SUMIFS).
- **Importação de CSV** do cartão de frota, com cabeçalho `Matrícula;DATA;Produto;Km;Quantidade;Valor S/IVA;Valor Final;Iva;Pr. Base;Pr. Acordado`. Os duplicados são ignorados e as viaturas novas são criadas automaticamente.
- **Backups**: diário automático em `dados/backups/` e backup manual completo (base de dados + fotografias) num ZIP, para uma pasta à escolha (ex.: OneDrive).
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
| Iniciar com o Windows | Liga/desliga o arranque automático (atalho em `shell:startup`) |
| Backup Manual Agora | Cria um ZIP com a base de dados e as fotografias |
| Escolher Pasta de Backup… | Escolhe onde ficam os ZIP (ex.: pasta do OneDrive ou Google Drive) |
| Sair / Parar Servidor | Para o servidor e o acesso pela Internet |

Fechar o browser **não** para o servidor. Enquanto o KAVENTRA corre, o Windows não entra em suspensão (o ecrã pode desligar-se normalmente). O registo de erros fica em `dados/kaventra.log`.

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
| Motorista | `KAVENTRA_DRIVER_PIN` | Lançar Gasóleo, Oficina e Outros Gastos (com foto) e ver os últimos lançamentos. Não vê faturação, lucros nem margens, nem edita ou apaga |

- A sessão é um cookie `HttpOnly` assinado, válido 180 dias; mudar a password ou o PIN termina as sessões desse perfil.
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
| `dados/kaventra.log` | Registo do servidor em segundo plano |

A pasta `dados/`, o `.env` e `bin/` estão no `.gitignore`. Os dados financeiros e as fotografias das faturas **nunca são enviados para o GitHub**. Mantenha o repositório **privado**.

Para restaurar: pare o servidor (ícone → Sair), extraia o ZIP do backup para a pasta do KAVENTRA (substitui `dados/transportes.db` e `dados/comprovativos/`) ou copie um ficheiro de `dados/backups/` para `dados/transportes.db`, e arranque de novo.

## Regras de cálculo

- Resultado = Faturação − (Gasóleo/AdBlue + Oficina + Outros), sempre com valores **sem IVA**.
- Margem % = Resultado ÷ Faturação × 100.
- IVA = arredondamento a 2 casas de (sem IVA × taxa). No cálculo inverso, sem IVA = Final ÷ (1 + taxa).
- **Custo por km (€/km)** = Total de Gastos S/IVA ÷ km percorridos no período. Os km são a maior menos a menor leitura do conta-quilómetros nos abastecimentos de gasóleo (precisa de pelo menos 2). O total do painel usa só as viaturas com km.
- Consumo médio (L/100 km), de atesto a atesto: somam-se os litros depois do primeiro abastecimento com km e dividem-se pelos km percorridos.
- **Alertas**: datas de validade (Seguro, IPO, IUC, Tacógrafo) das viaturas ativas, expiradas ou a vencer nos próximos 30 dias. Edite-as em Definições → Viaturas → Editar.
- **Tipo de viatura** (Definições → Viaturas → Editar): Pesado de Mercadorias, Ligeiro de Mercadorias e Reboque deduzem 100 % do IVA do gasóleo; Ligeiro de Passageiros deduz 50 %.
- **IVA a entregar** = IVA liquidado na faturação − IVA dedutível confirmado. O IVA de despesas em "Pedir 2ª Via" ou "Sem Fatura" fica retido (não dedutível) até a fatura ser confirmada no e-Fatura. Saldo negativo = crédito de IVA a recuperar.
- **IRC estimado**: Lucro = Faturação S/IVA − todos os gastos S/IVA (incluindo o IUC pago). Taxa PME (15 %) sobre os primeiros 50 000 € e taxa normal (19 %) sobre o excedente, mais derrama municipal (0 a 1,5 %) sobre o lucro; lucro ≤ 0 não tem IRC. É uma estimativa de gestão: amortizações, salários, tributações autónomas e outros ajustamentos ficam para o contabilista.
- A matrícula **GERAL** serve para despesas da empresa sem viatura (contabilidade, etc.) e só pode ser usada em Outros Gastos.

## Testes

```powershell
.\venv\Scripts\python.exe -m pytest -q
```

Os testes usam uma base de dados temporária e nunca tocam na pasta `dados/` nem no `.env`. Cobrem cálculos de IVA, permissões por perfil, idempotência (`client_uuid`), €/km, alertas de prazos, o backup ZIP e o módulo fiscal: exclusão do IVA retido, dedução de 50 % nos ligeiros de passageiros, crédito de IVA, IRC abaixo e acima de 50 000 € com derrama, sincronização do IUC pago com Outros Gastos, geração do calendário, estados em atraso, comprovativos, folhas IUC/IMPOSTOS do Excel e migração de bases de dados antigas.

## Estrutura

```
app/                  Backend FastAPI (API, autenticação, cálculos, base de dados, túnel, backups, Excel)
static/               Frontend PWA (HTML + Tailwind + Alpine.js + Chart.js, sem build)
tests/                Testes pytest
servidor_tray.py      Servidor em segundo plano com ícone junto ao relógio
INICIAR_KAVENTRA.vbs  Arranque sem janela (usa pythonw.exe)
INSTALAR.bat          Prepara o ambiente Python
run.py                Arranque em modo consola (0.0.0.0:8000 + código QR)
INICIAR_SERVIDOR.bat  Arranque em modo consola
.env.example          Modelo da configuração local
```
