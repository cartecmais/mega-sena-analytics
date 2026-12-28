"""Testes unitários da validação de segurança do extrator oficial (`src/extractor.py`)."""

from __future__ import annotations

import pytest

from src.extractor import _url_pertence_caixa


@pytest.mark.parametrize(
    "url",
    [
        "https://servicebus3.caixa.gov.br/portaldeloterias",
        "https://loterias.caixa.gov.br/api",
        "https://caixa.gov.br/api",
        "https://SERVICEBUS2.CAIXA.GOV.BR/portaldeloterias",
    ],
)
def test_url_pertence_caixa_aceita_dominios_oficiais(url: str) -> None:
    assert _url_pertence_caixa(url) is True


@pytest.mark.parametrize(
    "url",
    [
        "http://servicebus3.caixa.gov.br/portaldeloterias",
        "https://caixa.gov.br.evil.com/portaldeloterias",
        "https://evil.com/caixa.gov.br",
        "https://evilcaixa.gov.br/api",
        "https://user@servicebus3.caixa.gov.br/portaldeloterias",
        "https://user:pass@servicebus3.caixa.gov.br/portaldeloterias",
        "",
    ],
)
def test_url_pertence_caixa_rejeita_dominios_nao_oficiais(url: str) -> None:
    assert _url_pertence_caixa(url) is False
