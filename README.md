# Mega-Sena Analytics

![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-App%20Web-FF4B4B?logo=streamlit&logoColor=white)
![Pytest](https://img.shields.io/badge/Testes-Pytest-0A9EDC?logo=pytest&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/Pipeline-GitHub%20Actions-2088FF?logo=githubactions&logoColor=white)

> **App interativo:** [mega-sena-analytics.streamlit.app](https://mega-sena-analytics.streamlit.app/)
>
> **Dados oficiais:** Caixa Econômica Federal (`3.099` concursos de 11/03/1996 a 15/12/2026, incluindo as `17` edições da Mega da Virada).
>
> **Manual para leigos e dicionário de campos:** [MANUAL_TECNICO.md](MANUAL_TECNICO.md) (também acessível no botão da barra lateral e na aba **Manual Técnico & Glossário** do app).

![Demonstração do Mega-Sena Analytics](assets/demo.gif)

Este projeto nasceu inspirado no meu experimento anterior de web scraping ([cartecmais/mega-sena-scraper](https://github.com/cartecmais/mega-sena-scraper), feito em dezembro de 2025 no Google Colab sobre `asloterias.com.br`). Como o objetivo deixou de ser apenas raspar uma página despadronizada e passou a investigar a fundo os dados históricos da Mega-Sena (correlação, acaso, qualidade de dados e séries financeiras), criei este repositório independente conectado às fontes oficiais da **Caixa Econômica Federal**, com pipeline desacoplado, validação automática, testes unitários, CI de testes e qualidade no GitHub Actions, sincronização oficial agendada e aplicativo web em Streamlit.

---

## O que este projeto resolve (e por que foge do "ranking mágico")

Todo fim de ano, com a chegada da Mega da Virada, circulam listas com "os números que mais saem". Para quem analisa dados, tratar frequência histórica como previsão é um erro clássico: a **falácia do apostador**.

O aplicativo atende à curiosidade popular (ranking, atraso, filtros por ano/mês, consulta de palpite e histórico da Mega da Virada), mas coloca a estatística no centro: aplica o **Teste Qui-Quadrado de aderência** sobre as frequências, realiza **validação fora da amostra com cortes cronológicos e simulação Walk-Forward**, compara pares e ímpares com a **distribuição hipergeométrica teórica** e alerta automaticamente quando o recorte selecionado é pequeno demais para concluir qualquer coisa (`N < 50`).

---

## Origem e evolução: `mega-sena-scraper` (12/2025) vs. `mega-sena-analytics` (12/2026)

| Dimensão | Projeto anterior (`mega-sena-scraper`) | Mega-Sena Analytics (este repositório) |
| :--- | :--- | :--- |
| Fonte de dados | HTML de terceiros (`asloterias.com.br`) | **Fontes oficiais da Caixa** (`MEGA_SENA.xlsx` + API JSON complementar) |
| Coleta (`Extract`) | `requests.get()` direto, sem timeout ou retry | Descoberta dinâmica de endpoint (`params.txt`), `Session` com backoff para `HTTP 429` e delta incremental |
| Armazenamento (`Transform`) | Lista de inteiros em memória | Tabela estruturada em **Parquet** (`megasena.parquet` e `megasena_uf_ganhadores.parquet`) + `metadata.json` |
| Qualidade de dados | Nenhuma validação | Contrato automatizado em `src/quality.py` antes da gravação atômica |
| Testes | Nenhum | Suíte `pytest` cobrindo processamento, qualidade de dados e estatística |
| Automação e CI | Execução manual no notebook | **GitHub Actions (CI de testes e qualidade)** + sincronização oficial agendada em IP nacional |
| Entrega | `print()` no terminal | App web responsivo em **Streamlit + Plotly** com **7 abas + modal de glossário** |

---

## Decisões técnicas e achados reais na base da Caixa

Durante a auditoria dos dados oficiais da Caixa em dezembro de 2026, surgiram seis achados práticos que moldaram o código:

1. **Descoberta dinâmica do host ativo (`servicebus2` -> `servicebus3`):** o endereço antigo `servicebus2.caixa.gov.br/.../download` já retorna `404`. Em vez de fixar uma URL que pode quebrar novamente, o extrator consulta `params.txt` no portal `loterias.caixa.gov.br` (lido com `utf-8-sig` por conter BOM) para descobrir o servidor ativo, com fallback seguro.
2. **Controle de limite de taxa (`HTTP 429`):** requisições em rajada acionam bloqueio na Caixa. A coleta baixa a planilha completa em uma única requisição (~231 KB), faz pausa antes de consultar `/api/megasena` e usa escrita atômica para nunca corromper os arquivos em `data/processed/`.
3. **Regra real da Mega da Virada (concurso `2955`):** filtrar apenas por `31/12` geraria dois erros silenciosos: incluir sorteios regulares de `31/12` entre 1998 e 2008 (antes da criação da Mega da Virada em 2009) e excluir a **edição 2025 (concurso 2955)**, que consta na base oficial da Caixa com data `01/01/2026`. O pipeline combina data e `indicadorConcursoEspecial == 2`, preservando também a coluna `ano_edicao_virada`.
4. **Significância acumulada não é previsão (e Walk-Forward decisivo):** no Teste Qui-Quadrado sobre os 3.099 concursos, o p-valor clássico deu `0,0132` (`0,0028` corrigido sem reposição, fator 59/54). Como cortes fixos isolados podem oscilar (`50/50`: Spearman `+0,019`; `80/20`: `+0,310` puxado por apenas duas bolas extremas, `10` e `26`), o app inclui seletor de cortes e a **simulação Walk-Forward** passo a passo em `2.999` sorteios: apostar sempre nas Top 6 mais frequentes teve média de `0,6029` acertos/concurso contra `0,6000` aleatório (`p = 0,8232`, `0` prêmios de 4+ acertos).
5. **Série contínua de arrecadação (`2009+`):** antes de 2009 existem apenas 4 registros isolados de arrecadação na planilha oficial (`2` em `1998`, `1` em `2007` e `1` de `R$ 0,01` em `2008`). O gráfico anual recorta o eixo exatamente onde há série contínua (`2009` até o ano mais recente), e separa o ranking estadual (27 UFs) do comparativo Aposta Física vs. Canal Eletrônico.
6. **Geo-bloqueio da Caixa em datacenters estrangeiros (`HTTP 403`):** os runners hospedados do GitHub Actions operam em datacenters nos EUA (Azure), onde o firewall da Caixa retorna `403 Forbidden` para `params.txt` e para o download da planilha. Em vez de recorrer a espelhos de terceiros sem garantia, a coleta permanece 100% direta na fonte oficial via script agendado em IP nacional (`scripts/sync_caixa.ps1`), enquanto o GitHub Actions atua como CI contínuo de testes e contrato de qualidade (`.github/workflows/ci.yml`).

---

## Arquitetura do Projeto

```mermaid
flowchart LR
    A["Portal Loterias CAIXA\n(params.txt + MEGA_SENA.xlsx + API JSON)"] --> B["src/extractor.py\n(Session + Retry 429)"]
    B --> C["src/processing.py\n(Limpeza, Features, UF, Virada)"]
    C --> D["src/quality.py\n(Contrato de Dados)"]
    D -->|Aprovado| E["data/processed/\nParquet + metadata.json"]
    E --> F["app.py\n(Streamlit + Plotly com cache)"]
    G["Sincronização agendada\n(IP nacional / Caixa)"] --> B
    E --> H["GitHub Actions CI\n(pytest + contrato de dados)"]
```

### Estrutura de pastas

```text
mega-sena-analytics/
├── .github/workflows/ci.yml            # CI: testes pytest e contrato de qualidade
├── .streamlit/config.toml              # Tema visual do aplicativo
├── app.py                              # Interface web Streamlit + Plotly (7 abas + modal)
├── assets/                             # Prints reais e demo.gif para o README
├── MANUAL_TECNICO.md                   # Guia de uso, dicionário de campos e glossário para leigos
├── scripts/sync_caixa.ps1              # Sincronização oficial agendada (IP nacional)
├── data/
│   ├── raw/                            # Planilha bruta local (ignorada no Git)
│   └── processed/                      # Base validada em Parquet e metadata.json
├── src/
│   ├── config.py                       # Caminhos, URLs e regras de domínio
│   ├── extractor.py                    # Coleta oficial com retry e descoberta de host
│   ├── processing.py                   # Padronização, Mega da Virada e tabela de UFs
│   ├── quality.py                      # Portão de qualidade de dados
│   ├── analytics.py                    # Frequência, atraso, Qui-Quadrado e conferidor
│   └── pipeline.py                     # Orquestrador ETL com escrita atômica
├── tests/                              # Testes automatizados com pytest
├── requirements.txt                    # Dependências de execução (Streamlit Cloud)
└── requirements-dev.txt                # Dependências de desenvolvimento e testes
```

---

## Funcionalidades do Aplicativo

1. **Frequência e Atraso:** faixas lado a lado em bolinhas com as 12 dezenas mais sorteadas e as 12 menos sorteadas no recorte, barras interativas das 60 dezenas com linha da média teórica esperada, Top 10 que mais saíram, Top 10 há mais tempo sem sair e tabela completa.
2. **Consulte seu Palpite:** escolha 6 dezenas ou gere uma surpresinha para checar Sena, Quina e Quadra em toda a história oficial (sinalizando corretamente concursos acumulados).
3. **Mega da Virada & Financeiro:** evolução da arrecadação e do prêmio total por edição desde 2009, série anual contínua pareada (arrecadação e prêmio distribuído na Sena por ano de competência, 2009+), ranking padronizado dos estados (UF) e comparativo Aposta Física vs. Canal Eletrônico.
4. **A Matemática por Trás:** Teste Qui-Quadrado dinâmico (clássico e corrigido sem reposição `59/54`) com alerta automático para amostras pequenas (`N < 50`), validação fora da amostra com seletor (`50/50`, `70/30`, `80/20`), **simulação Walk-Forward** em `2.999` sorteios, estabilidade em 7 blocos históricos, pares/ímpares contra a distribuição hipergeométrica e histograma da soma das dezenas.
5. **Consultar Concurso:** busca direta por número do concurso com as 6 bolinhas sorteadas, rateios oficiais, tabela regressiva dos últimos 100 concursos do recorte ativo e exportação CSV.
6. **Sobre o Projeto:** identificação do autor (LinkedIn e GitHub), aviso proeminente de estudo educacional, origem inspirada em `mega-sena-scraper` e transparência técnica.
7. **Manual Técnico & Glossário:** tabela de referência rápida, busca por termo, download de `MANUAL_TECNICO.md` e botão de consulta rápida na barra lateral (além de tooltips `?` nos KPIs técnicos).

---

## Como executar localmente

```bash
# 1. Crie e ative o ambiente virtual
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# Linux/macOS:
source .venv/bin/activate

# 2. Instale as dependências
pip install -r requirements-dev.txt

# 3. Atualize os dados oficiais (opcional, já há uma base validada em data/processed/)
python -m src.pipeline

# 4. Execute os testes automatizados
pytest -v

# 5. Suba o aplicativo web
streamlit run app.py
```

---

## Aviso

Projeto desenvolvido por **Carlos Rodrigues de Melo** ([LinkedIn](https://www.linkedin.com/in/rcarlosmelo/) · [GitHub](https://github.com/cartecmais)) com finalidade exclusivamente educacional e de portfólio em Ciência de Dados e Engenharia de Dados. Os dados pertencem à Caixa Econômica Federal e nenhuma análise apresentada recomenda apostas ou sugere previsão de resultados futuros.
