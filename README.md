# KAVENTRA · Rafael Transportes

Gestão financeira e de frota para uma pequena transportadora: gasóleo/AdBlue, oficina, faturação e outros gastos, com resultados e margem por matrícula, sempre calculados **sem IVA**.

Funciona como aplicação web (PWA) servida a partir de um PC da empresa. Os telemóveis na mesma rede Wi-Fi abrem-na no browser e podem instalá-la no ecrã principal.

## Funcionalidades

- **Painel**: escolha de mês ou "Ano Completo", 4 indicadores (Faturação, Gastos, Resultado, Margem), tabela por matrícula com Resultado e Margem a verde ou vermelho, consumo médio (L/100 km) e gráfico de barras.
- **Novo registo** (botão laranja): botões de matrícula, cálculo do IVA nos dois sentidos (a partir do valor sem IVA ou do valor final), taxas de 23 %, 0 % ou manual, e fotografia da fatura tirada com a câmara.
- **Separadores** Gasóleo, Oficina, Faturação e Outros Gastos, com filtros, pesquisa, edição, eliminação e visualizador de comprovativos.
- **Faturas em Falta / Pedir 2ª Via**: despesas ainda por confirmar no e-Fatura, com lista pronta a copiar para pedir as faturas.
- **Exportação para Excel**: 5 folhas (Resultados, GASOLEO, OFICINA, FATURACAO, OUTROS_GASTOS). As fórmulas são dinâmicas (SUMIFS), por isso corrigir um valor nas folhas de dados atualiza os resultados.
- **Importação de CSV** do cartão de frota, com cabeçalho `Matrícula;DATA;Produto;Km;Quantidade;Valor S/IVA;Valor Final;Iva;Pr. Base;Pr. Acordado`. Os duplicados são ignorados e as viaturas novas são criadas automaticamente.
- **Dados de exemplo** que se carregam e limpam com um botão, sem mexer nos dados reais.
- **Backup diário automático** em `dados/backups/`. Ficam os últimos 30.

## Instalação (PC servidor, Windows)

1. Instale o [Python 3.11 ou superior](https://www.python.org/downloads/) e marque **"Add Python to PATH"**.
2. Copie ou clone esta pasta para o PC.
3. Faça duplo clique em **`INICIAR_SERVIDOR.bat`**.
   - Da primeira vez, cria o ambiente virtual (`venv`) e instala as dependências. Demora 1 a 2 minutos.
   - Depois, arranca o servidor e abre o browser em `http://localhost:8000`.
4. Mantenha a janela preta aberta enquanto usa a aplicação. Para parar, use `Ctrl+C` ou feche a janela.

Instalação manual, em alternativa:

```powershell
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
python run.py --abrir
```

## Acesso pelo telemóvel

### Na mesma rede Wi-Fi

Ao arrancar, a janela do servidor mostra o endereço da rede (por exemplo `http://192.168.1.57:8000`) e um **código QR**:

1. Ligue o telemóvel ao mesmo Wi-Fi do PC.
2. Aponte a câmara ao código QR ou escreva o endereço no browser.
3. No menu do browser escolha **"Adicionar ao ecrã principal"** para a usar como uma aplicação.

Se não abrir, permita o Python na Firewall do Windows em **redes privadas**. O Windows pergunta-o da primeira vez que o servidor arranca.

Para o endereço não mudar, reserve um IP fixo para o PC nas definições do router (reserva DHCP).

### Fora de casa ou do escritório, com Tailscale

O [Tailscale](https://tailscale.com) cria uma rede privada e cifrada entre os seus dispositivos, sem abrir portas no router:

1. Instale o Tailscale no PC servidor e no telemóvel e entre com a mesma conta.
2. Veja o IP Tailscale do PC (`100.x.y.z`) na aplicação Tailscale.
3. No telemóvel, com o Tailscale ligado, abra `http://100.x.y.z:8000`.

> Não exponha a porta 8000 diretamente à Internet: a aplicação não tem autenticação e foi pensada para uma rede privada.

## Onde ficam os dados

Tudo fica **apenas no PC servidor**, na pasta `dados/`:

| Caminho | Conteúdo |
| --- | --- |
| `dados/transportes.db` | Base de dados SQLite |
| `dados/backups/` | Cópias diárias (`transportes_AAAA-MM-DD.db`) |
| `dados/comprovativos/` | Fotografias e PDFs das faturas |

A pasta `dados/` está no `.gitignore`. Os dados financeiros e as fotografias das faturas **nunca são enviados para o GitHub**. Para ter uma cópia fora do PC, guarde a pasta `dados/backups/` num disco externo.

Para restaurar um backup: pare o servidor, copie o ficheiro de `dados/backups/` para `dados/transportes.db` e arranque de novo.

## Regras de cálculo

- Resultado = Faturação − (Gasóleo/AdBlue + Oficina + Outros), sempre com valores **sem IVA**.
- Margem % = Resultado ÷ Faturação × 100.
- IVA = arredondamento a 2 casas de (sem IVA × taxa). No cálculo inverso, sem IVA = Final ÷ (1 + taxa).
- Consumo médio (L/100 km), calculado de atesto a atesto: só entram abastecimentos de gasóleo com km e são precisos pelo menos 2. Somam-se os litros depois do primeiro abastecimento e dividem-se pelos km percorridos.
- A matrícula **GERAL** serve para despesas da empresa sem viatura (contabilidade, etc.) e só pode ser usada em Outros Gastos.

## Testes

```powershell
.\venv\Scripts\python.exe -m pytest -q
```

Os testes usam uma base de dados temporária e nunca tocam na pasta `dados/`.

## Estrutura

```
app/            Backend FastAPI (API, cálculos, base de dados, Excel, importação)
static/         Frontend PWA (HTML + Tailwind + Alpine.js + Chart.js, sem build)
tests/          Testes pytest
run.py          Arranque do servidor (0.0.0.0:8000 + código QR)
INICIAR_SERVIDOR.bat
```
