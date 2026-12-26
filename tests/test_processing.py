"""Testes unitários da camada de processamento (`src/processing.py`)."""

from __future__ import annotations

import pandas as pd

from src.processing import (
    _classificar_localidade,
    classificar_mega_virada,
    construir_tabela_uf_ganhadores,
    converter_valor_brl,
    enriquecer_features_estatisticas,
)


def test_converter_valor_brl_formatos_variados() -> None:
    assert converter_valor_brl("R$1.714.650,23") == 1714650.23
    assert converter_valor_brl("R$ 0,00") == 0.0
    assert converter_valor_brl(None) == 0.0
    assert converter_valor_brl("") == 0.0
    assert converter_valor_brl(42.5) == 42.5


def test_classificar_localidade_formatos_caixa() -> None:
    assert _classificar_localidade("CAMPO GRANDE/MS") == ("MS", "Campo Grande", "cidade_uf")
    assert _classificar_localidade("PR") == ("PR", "", "apenas_uf")
    assert _classificar_localidade("CANAL ELETRONICO") == (
        "CANAL_ELETRONICO",
        "Canal Eletrônico",
        "canal_eletronico",
    )
    assert _classificar_localidade("") == ("NAO_INFORMADA", "", "vazio")
    assert _classificar_localidade("LOCAL DESCONHECIDO") == (
        "INDEFINIDA",
        "LOCAL DESCONHECIDO",
        "nao_padronizado",
    )


def test_classificar_mega_virada_regras_historicas() -> None:
    df = pd.DataFrame(
        {
            "concurso": [1035, 1140, 2810, 2955, 3001],
            "data_sorteio": pd.to_datetime(
                ["2008-12-31", "2009-12-31", "2024-12-31", "2026-01-01", "2026-05-10"]
            ),
            "indicador_concurso_especial": [1, 1, 2, 2, 0],
        }
    )

    out = classificar_mega_virada(df)

    # 31/12/2008 era concurso regular (Mega da Virada começou em 2009).
    assert not bool(out.loc[out["concurso"] == 1035, "is_mega_virada"].iloc[0])
    assert pd.isna(out.loc[out["concurso"] == 1035, "ano_edicao_virada"].iloc[0])

    # 31/12/2009 é a primeira edição oficial.
    assert bool(out.loc[out["concurso"] == 1140, "is_mega_virada"].iloc[0])
    assert int(out.loc[out["concurso"] == 1140, "ano_edicao_virada"].iloc[0]) == 2009

    # 31/12/2024 é edição 2024.
    assert bool(out.loc[out["concurso"] == 2810, "is_mega_virada"].iloc[0])
    assert int(out.loc[out["concurso"] == 2810, "ano_edicao_virada"].iloc[0]) == 2024

    # Caso real da Caixa: concurso 2955 consta em 01/01/2026, mas é a edição 2025.
    assert bool(out.loc[out["concurso"] == 2955, "is_mega_virada"].iloc[0])
    assert int(out.loc[out["concurso"] == 2955, "ano_edicao_virada"].iloc[0]) == 2025

    # Concurso comum não deve ser marcado.
    assert not bool(out.loc[out["concurso"] == 3001, "is_mega_virada"].iloc[0])


def test_enriquecer_features_ordena_dezenas_e_calcula_metricas() -> None:
    df = pd.DataFrame(
        {
            "concurso": [1],
            "data_sorteio": pd.to_datetime(["2026-01-10"]),
            "bola_1": [50],
            "bola_2": [1],
            "bola_3": [15],
            "bola_4": [14],
            "bola_5": [30],
            "bola_6": [2],
            "ganhadores_sena": [2],
            "rateio_sena": [1_000_000.0],
            "cidade_uf_bruto": ["SÃO PAULO/SP; CURITIBA/PR"],
            "indicador_concurso_especial": [0],
        }
    )

    out = enriquecer_features_estatisticas(df)
    assert [int(out[f"bola_{i}"].iloc[0]) for i in range(1, 7)] == [1, 2, 14, 15, 30, 50]
    assert int(out["qtd_pares"].iloc[0]) == 4
    assert int(out["qtd_impares"].iloc[0]) == 2
    assert int(out["soma_dezenas"].iloc[0]) == 112
    assert int(out["qtd_consecutivas"].iloc[0]) == 2  # (1,2) e (14,15)
    assert float(out["premio_total_sena"].iloc[0]) == 2_000_000.0

    df_uf = construir_tabela_uf_ganhadores(out)
    assert list(df_uf["uf"]) == ["SP", "PR"]
