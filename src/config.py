"""Configurações centrais do projeto Mega-Sena Analytics.

Por que separar configurações em um módulo próprio?
Em vez de repetir caminhos de arquivos, URLs e regras de domínio em vários
scripts, centralizamos tudo aqui. Se a Caixa alterar um endereço ou se a
estrutura de pastas mudar, a alteração ocorre em um único lugar.
"""

from __future__ import annotations

from pathlib import Path

# Resolve a raiz do projeto a partir da localização deste arquivo (`src/config.py`).
# Isso garante que o código funcione tanto no Windows quanto no Linux (GitHub Actions
# e Streamlit Community Cloud), independentemente do diretório atual do terminal.
ROOT_DIR: Path = Path(__file__).resolve().parent.parent

# Pastas de dados seguindo separação clássica:
# - data/raw/: arquivo bruto baixado da fonte oficial (ignorado no Git).
# - data/processed/: dados limpos, validados e prontos para o app (versionados no Git).
DATA_DIR: Path = ROOT_DIR / "data"
DATA_RAW_DIR: Path = DATA_DIR / "raw"
DATA_PROCESSED_DIR: Path = DATA_DIR / "processed"

RAW_XLSX_PATH: Path = DATA_RAW_DIR / "MEGA_SENA.xlsx"
PARQUET_PATH: Path = DATA_PROCESSED_DIR / "megasena.parquet"
UF_PARQUET_PATH: Path = DATA_PROCESSED_DIR / "megasena_uf_ganhadores.parquet"
METADATA_PATH: Path = DATA_PROCESSED_DIR / "metadata.json"
MANUAL_TECNICO_PATH: Path = ROOT_DIR / "MANUAL_TECNICO.md"

# Fontes oficiais da Caixa Econômica Federal.
# O portal loterias.caixa.gov.br lê este arquivo JSON para descobrir qual host
# `servicebus*` está ativo. Em dezembro de 2026 o endpoint antigo servicebus2 já
# retornava 404 para downloads, enquanto params.txt apontava para servicebus3.
CAIXA_PARAMS_URL: str = "https://loterias.caixa.gov.br/Style%20Library/json/params.txt"
CAIXA_DEFAULT_API_BASE: str = "https://servicebus3.caixa.gov.br/portaldeloterias"
CAIXA_REFERER: str = "https://loterias.caixa.gov.br/"
CAIXA_DOWNLOAD_PATH: str = "/api/resultados/download?modalidade=Mega-Sena"
CAIXA_API_MEGASENA_PATH: str = "/api/megasena"

# Regras oficiais do jogo e da série histórica da Mega-Sena.
MIN_DEZENA: int = 1
MAX_DEZENA: int = 60
QTD_DEZENAS: int = 6
DATA_PRIMEIRO_SORTEIO_STR: str = "1996-03-11"

# A primeira edição da Mega da Virada ocorreu em 31/12/2009 (concurso 1140).
# Sorteios de 31/12 anteriores a 2009 eram concursos regulares e não devem
# entrar no filtro especial de Mega da Virada.
MEGA_VIRADA_ANO_INICIO: int = 2009

# As 27 unidades federativas do Brasil usadas para padronizar `Cidade / UF`.
NOMES_ESTADOS_BR: dict[str, str] = {
    "AC": "Acre",
    "AL": "Alagoas",
    "AP": "Amapá",
    "AM": "Amazonas",
    "BA": "Bahia",
    "CE": "Ceará",
    "DF": "Distrito Federal",
    "ES": "Espírito Santo",
    "GO": "Goiás",
    "MA": "Maranhão",
    "MT": "Mato Grosso",
    "MS": "Mato Grosso do Sul",
    "MG": "Minas Gerais",
    "PA": "Pará",
    "PB": "Paraíba",
    "PR": "Paraná",
    "PE": "Pernambuco",
    "PI": "Piauí",
    "RJ": "Rio de Janeiro",
    "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul",
    "RO": "Rondônia",
    "RR": "Roraima",
    "SC": "Santa Catarina",
    "SP": "São Paulo",
    "SE": "Sergipe",
    "TO": "Tocantins",
}
UFS_VALIDAS: frozenset[str] = frozenset(NOMES_ESTADOS_BR.keys())

# Auditoria da série oficial da Caixa: antes de 2009 existem apenas 4 registros
# isolados de arrecadação (2 em 1998, 1 em 2007 e 1 registro de R$ 0,01 em 2008),
# enquanto 1999 a 2006 são totalmente zerados. A publicação contínua inicia em 2009.
ANO_INICIO_ARRECADACAO_CONTINUA: int = 2009

# Mapas em português para filtros e gráficos sem depender do locale do sistema.
MESES_PT: dict[int, str] = {
    1: "Janeiro",
    2: "Fevereiro",
    3: "Março",
    4: "Abril",
    5: "Maio",
    6: "Junho",
    7: "Julho",
    8: "Agosto",
    9: "Setembro",
    10: "Outubro",
    11: "Novembro",
    12: "Dezembro",
}

DIAS_SEMANA_PT: dict[int, str] = {
    0: "Segunda-feira",
    1: "Terça-feira",
    2: "Quarta-feira",
    3: "Quinta-feira",
    4: "Sexta-feira",
    5: "Sábado",
    6: "Domingo",
}

# Colunas oficiais esperadas na planilha MEGA_SENA.xlsx baixada da Caixa.
COLUNAS_PLANILHA_OFICIAL: list[str] = [
    "Concurso",
    "Data do Sorteio",
    "Bola1",
    "Bola2",
    "Bola3",
    "Bola4",
    "Bola5",
    "Bola6",
    "Ganhadores 6 acertos",
    "Cidade / UF",
    "Rateio 6 acertos",
    "Ganhadores 5 acertos",
    "Rateio 5 acertos",
    "Ganhadores 4 acertos",
    "Rateio 4 acertos",
    "Acumulado 6 acertos",
    "Arrecadação Total",
    "Estimativa prêmio",
    "Acumulado Sorteio Especial Mega da Virada",
    "Observação",
]
