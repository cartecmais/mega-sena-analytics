"""Testes da camada de Qualidade de Dados (`src/quality.py`)."""

from __future__ import annotations

import pandas as pd
import pytest

from src.config import MANUAL_TECNICO_PATH, PARQUET_PATH
from src.quality import DataQualityError, validar_dataset_megasena


def _criar_df_valido() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "concurso": [1, 2],
            "data_sorteio": pd.to_datetime(["1996-03-11", "1996-03-18"]),
            "bola_1": [4, 9],
            "bola_2": [5, 37],
            "bola_3": [30, 39],
            "bola_4": [33, 41],
            "bola_5": [41, 43],
            "bola_6": [52, 49],
            "ganhadores_sena": [0, 1],
            "rateio_sena": [0.0, 2307162.23],
            "ganhadores_quina": [17, 65],
            "rateio_quina": [39158.92, 14424.02],
            "ganhadores_quadra": [2016, 4488],
            "rateio_quadra": [330.21, 208.91],
            "arrecadacao_total": [0.0, 0.0],
            "acumulado_sena": [1714650.23, 0.0],
            "acumulado_mega_virada": [0.0, 0.0],
            "is_mega_virada": [False, False],
            "ano_edicao_virada": pd.Series([pd.NA, pd.NA], dtype="Int64"),
        }
    )


def test_validar_dataset_valido_passa() -> None:
    relatorio = validar_dataset_megasena(_criar_df_valido(), min_concursos=2)
    assert relatorio.aprovado is True
    assert relatorio.total_linhas == 2


def test_rejeita_dezena_duplicada_no_mesmo_concurso() -> None:
    df = _criar_df_valido()
    df.loc[0, "bola_2"] = 4
    with pytest.raises(DataQualityError):
        validar_dataset_megasena(df, min_concursos=2)


def test_rejeita_dezena_fora_do_dominio() -> None:
    df = _criar_df_valido()
    df.loc[0, "bola_6"] = 61
    with pytest.raises(DataQualityError):
        validar_dataset_megasena(df, min_concursos=2)


def test_rejeita_concurso_duplicado() -> None:
    df = _criar_df_valido()
    df.loc[1, "concurso"] = 1
    with pytest.raises(DataQualityError):
        validar_dataset_megasena(df, min_concursos=2)


def test_rejeita_buraco_na_sequencia() -> None:
    df = _criar_df_valido()
    df.loc[1, "concurso"] = 3
    with pytest.raises(DataQualityError):
        validar_dataset_megasena(df, min_concursos=2, exigir_sequencia_contigua=True)


def test_rejeita_valor_financeiro_negativo() -> None:
    df = _criar_df_valido()
    df.loc[1, "rateio_sena"] = -10.0
    with pytest.raises(DataQualityError):
        validar_dataset_megasena(df, min_concursos=2)


def test_rejeita_mega_virada_antes_de_2009() -> None:
    df = _criar_df_valido()
    df.loc[0, "is_mega_virada"] = True
    with pytest.raises(DataQualityError):
        validar_dataset_megasena(df, min_concursos=2)


def test_dataset_real_processado_passa_no_contrato() -> None:
    if not PARQUET_PATH.exists():
        pytest.skip("Parquet real ainda não gerado.")
    df_real = pd.read_parquet(PARQUET_PATH)
    relatorio = validar_dataset_megasena(df_real, min_concursos=3000, exigir_sequencia_contigua=True)
    assert relatorio.aprovado is True
    assert int(df_real["is_mega_virada"].sum()) >= 17


def test_manual_tecnico_existe_e_tem_estrutura_esperada() -> None:
    assert MANUAL_TECNICO_PATH.exists(), "MANUAL_TECNICO.md deve existir na raiz."
    raw = MANUAL_TECNICO_PATH.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), "MANUAL_TECNICO.md deve estar em UTF-8 sem BOM."
    texto = raw.decode("utf-8")

    # Garante as 4 seções principais e termos essenciais usados pelo app.py.
    for secao in (
        "## 1. Como usar os filtros e navegar pelas abas",
        "## 2. Dicionário de campos e tabelas",
        "## 3. Glossário estatístico para leigos",
        "## 4. Transparência sobre a fonte oficial e limitações",
    ):
        assert secao in texto, f"Seção ausente no manual: {secao}"

    for termo in ("p-valor", "Qui-Quadrado", "Spearman", "Atraso no recorte", "Falácia do apostador", "Walk-Forward"):
        assert termo in texto, f"Termo ausente no manual: {termo}"

    assert "v2.0" not in texto, "Manual não deve manter referência antiga a v2.0."
    assert "a partir de `1998`" not in texto, "Manual deve informar série contínua a partir de 2009."
    assert "\u2014" not in texto and "\u2013" not in texto, "Manual não deve conter travessões."
