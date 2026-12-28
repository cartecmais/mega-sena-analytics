"""Camada de extração (Extract) das fontes oficiais da Caixa Econômica Federal.

Diferenças em relação ao projeto anterior (`mega-sena-scraper`):
- Em vez de raspar HTML de terceiros com `requests.get()` sem proteção, este
  módulo consome os dados oficiais publicados pela própria Caixa.
- Em vez de disparar centenas de requisições em rajada (que causam erro 429),
  fazemos apenas 1 download da planilha oficial completa (`MEGA_SENA.xlsx`) e
  1 consulta leve à API JSON do último concurso para obter metadados do próximo
  sorteio (como a estimativa de prêmio e o valor acumulado da Mega da Virada).
- Caso a Caixa migre de servidor novamente (`servicebus2` -> `servicebus3`), a
  URL base é descoberta automaticamente em `params.txt`.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from src.config import (
    CAIXA_API_MEGASENA_PATH,
    CAIXA_DEFAULT_API_BASE,
    CAIXA_DOWNLOAD_PATH,
    CAIXA_PARAMS_URL,
    CAIXA_REFERER,
    RAW_XLSX_PATH,
)

logger = logging.getLogger(__name__)

# Assinatura binária (magic bytes) de arquivos ZIP/XLSX válidos.
# Verificar esses 4 primeiros bytes impede salvar uma página HTML de erro como
# se fosse uma planilha Excel válida.
XLSX_MAGIC_BYTES = b"PK\x03\x04"


@dataclass
class ExtractionResult:
    """Resultado consolidado da etapa de extração oficial da Caixa."""

    xlsx_bytes: bytes
    base_url: str
    url_descoberta_dinamicamente: bool
    api_latest: dict[str, Any] | None = None
    concursos_incrementais: list[dict[str, Any]] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def criar_sessao_http() -> requests.Session:
    """Cria uma sessão HTTP com cabeçalhos realistas e política de retry.

    Por que usar `Session` com `Retry`?
    1. Reaproveita conexões TCP/TLS entre requisições.
    2. Trata instabilidades temporárias e limite de taxa (`429 Too Many Requests`)
       com backoff exponencial e respeito ao cabeçalho `Retry-After`.
    """
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json, application/xlsx, text/plain, */*",
            "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
            "Referer": CAIXA_REFERER,
        }
    )

    retry_strategy = Retry(
        total=3,
        backoff_factor=2.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def _url_pertence_caixa(url: str) -> bool:
    """Valida que a URL usa HTTPS e pertence estritamente ao domínio oficial caixa.gov.br."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https":
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    return host == "caixa.gov.br" or host.endswith(".caixa.gov.br")


def descobrir_url_base_caixa(
    session: requests.Session,
    timeout: int = 15,
) -> tuple[str, bool]:
    """Descobre a URL ativa da API de loterias no próprio portal da Caixa.

    O arquivo `params.txt` é publicado pela Caixa em UTF-8 com BOM, motivo pelo
    qual usamos `utf-8-sig` na decodificação. Se o portal estiver instável no
    momento da execução, retornamos o endereço padrão conhecido como fallback.
    """
    try:
        response = session.get(CAIXA_PARAMS_URL, timeout=timeout)
        response.raise_for_status()
        conteudo = response.content.decode("utf-8-sig", errors="replace")
        dados = json.loads(conteudo)
        url_base = str(dados.get("urlapiloterias", "")).strip().rstrip("/")
        if _url_pertence_caixa(url_base):
            logger.info("URL base oficial descoberta via params.txt: %s", url_base)
            return url_base, True
        logger.warning(
            "URL retornada por params.txt rejeitada por não pertencer a caixa.gov.br: %s. "
            "Usando fallback seguro: %s",
            url_base,
            CAIXA_DEFAULT_API_BASE,
        )
    except (requests.RequestException, ValueError, KeyError) as exc:
        logger.warning(
            "Falha ao ler params.txt da Caixa (%s). Usando fallback: %s",
            exc,
            CAIXA_DEFAULT_API_BASE,
        )

    return CAIXA_DEFAULT_API_BASE, False


def baixar_planilha_oficial(
    session: requests.Session,
    base_url: str,
    destino_xlsx: Path | None = RAW_XLSX_PATH,
    timeout: int = 45,
) -> bytes:
    """Baixa a planilha oficial `MEGA_SENA.xlsx` com toda a série histórica.

    Uma única requisição traz todos os concursos desde março de 1996, incluindo
    arrecadação, ganhadores, cidades/UF, rateios e acumulado da Mega da Virada.
    """
    url = f"{base_url}{CAIXA_DOWNLOAD_PATH}"
    logger.info("Baixando planilha oficial da Caixa: %s", url)

    response = session.get(url, timeout=timeout)
    response.raise_for_status()
    conteudo = response.content

    if not conteudo.startswith(XLSX_MAGIC_BYTES):
        raise ValueError(
            "O arquivo retornado pela Caixa não possui assinatura XLSX/ZIP válida. "
            f"Content-Type recebido: {response.headers.get('Content-Type')}"
        )

    if destino_xlsx is not None:
        destino_xlsx.parent.mkdir(parents=True, exist_ok=True)
        temp_path = destino_xlsx.with_suffix(".xlsx.tmp")
        temp_path.write_bytes(conteudo)
        temp_path.replace(destino_xlsx)
        logger.info("Planilha bruta salva em %s (%d bytes)", destino_xlsx, len(conteudo))

    return conteudo


def consultar_concurso_api(
    session: requests.Session,
    base_url: str,
    numero_concurso: int | None = None,
    timeout: int = 20,
) -> dict[str, Any] | None:
    """Consulta metadados de um concurso (ou do mais recente) via API JSON oficial.

    A API JSON é complementar à planilha: ela fornece dados do próximo sorteio
    (data e prêmio estimado) e permite capturar concursos recém-sorteados caso
    a planilha demore algumas horas a ser atualizada. Falhas aqui viram aviso
    em vez de derrubar o pipeline inteiro.
    """
    sufixo = f"/{numero_concurso}" if numero_concurso is not None else ""
    url = f"{base_url}{CAIXA_API_MEGASENA_PATH}{sufixo}"

    try:
        response = session.get(url, timeout=timeout)
        if response.status_code != 200:
            logger.warning(
                "API JSON da Caixa retornou HTTP %s para %s",
                response.status_code,
                url,
            )
            return None
        payload = response.json()
        if isinstance(payload, dict) and "numero" in payload:
            return payload
    except (requests.RequestException, ValueError) as exc:
        logger.warning("Não foi possível consultar %s: %s", url, exc)

    return None


def obter_ultimo_concurso_xlsx(xlsx_bytes: bytes) -> int:
    """Retorna rapidamente o maior número de concurso presente na planilha."""
    # Importação local evita dependência circular entre extração e processamento.
    from src.processing import ler_planilha_caixa

    df_bruto = ler_planilha_caixa(xlsx_bytes)
    concursos = df_bruto["Concurso"].dropna().astype(int)
    return int(concursos.max())


def extrair_dados_oficiais(
    salvar_bruto: bool = True,
    pausa_api_segundos: float = 1.5,
    limite_incremental: int = 10,
) -> ExtractionResult:
    """Executa a coleta oficial completa respeitando o limite de taxa da Caixa.

    Fluxo:
    1. Descobre a URL ativa via `params.txt`.
    2. Baixa a planilha `MEGA_SENA.xlsx` em uma única requisição.
    3. Aguarda uma pausa curta para evitar `HTTP 429`.
    4. Consulta `/api/megasena` para obter metadados do próximo sorteio.
    5. Se a API já tiver concursos mais novos que a planilha, busca apenas o delta
       (limitado por `limite_incremental` para proteger o serviço da Caixa).
    """
    avisos: list[str] = []
    session = criar_sessao_http()

    try:
        base_url, dinamica = descobrir_url_base_caixa(session)
        if not dinamica:
            avisos.append(
                "Não foi possível consultar params.txt; utilizado fallback padrão servicebus3."
            )

        destino = RAW_XLSX_PATH if salvar_bruto else None
        xlsx_bytes = baixar_planilha_oficial(session, base_url, destino_xlsx=destino)
        ultimo_xlsx = obter_ultimo_concurso_xlsx(xlsx_bytes)

        # Pausa educada para reduzir chance de HTTP 429 no WAF da Caixa.
        time.sleep(pausa_api_segundos)
        api_latest = consultar_concurso_api(session, base_url)
        concursos_incrementais: list[dict[str, Any]] = []

        if api_latest is None:
            avisos.append(
                "API JSON complementar indisponível no momento; pipeline concluído "
                "apenas com a planilha oficial MEGA_SENA.xlsx."
            )
        else:
            ultimo_api = int(api_latest["numero"])
            if ultimo_api > ultimo_xlsx:
                gap = ultimo_api - ultimo_xlsx
                logger.info(
                    "Detectados %d concurso(s) mais recente(s) na API (%d -> %d).",
                    gap,
                    ultimo_xlsx,
                    ultimo_api,
                )
                if gap <= limite_incremental:
                    for num in range(ultimo_xlsx + 1, ultimo_api):
                        time.sleep(1.0)
                        item = consultar_concurso_api(session, base_url, numero_concurso=num)
                        if item is not None:
                            concursos_incrementais.append(item)
                        else:
                            avisos.append(f"Falha ao buscar concurso incremental {num}.")
                    concursos_incrementais.append(api_latest)
                else:
                    avisos.append(
                        f"Diferença de {gap} concursos entre XLSX e API acima do limite "
                        f"de segurança ({limite_incremental}); mantida apenas a planilha."
                    )

        return ExtractionResult(
            xlsx_bytes=xlsx_bytes,
            base_url=base_url,
            url_descoberta_dinamicamente=dinamica,
            api_latest=api_latest,
            concursos_incrementais=concursos_incrementais,
            avisos=avisos,
        )
    finally:
        session.close()
