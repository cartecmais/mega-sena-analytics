"""Testes unitários da camada estatística e analítica (`src/analytics.py`)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.analytics import (
    SOMA_MEDIA_TEORICA,
    calcular_distribuicao_pares_impares,
    calcular_frequencia_e_atraso,
    calcular_qui_quadrado_por_periodos,
    calcular_validacao_fora_da_amostra,
    conferir_palpite,
    executar_simulacao_walk_forward,
    executar_teste_qui_quadrado,
    gerar_surpresinha,
    resumo_canal_aposta,
    resumo_estados_ganhadores,
    resumo_financeiro_anual,
)
from src.config import PARQUET_PATH


def _df_exemplo() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "concurso": [1, 2, 3],
            "data_sorteio": pd.to_datetime(["2024-01-01", "2024-01-04", "2024-01-07"]),
            "bola_1": [1, 1, 10],
            "bola_2": [2, 2, 20],
            "bola_3": [3, 3, 30],
            "bola_4": [4, 4, 40],
            "bola_5": [5, 5, 50],
            "bola_6": [6, 7, 60],
            "rateio_sena": [1000.0, 2000.0, 3000.0],
            "rateio_quina": [100.0, 200.0, 300.0],
            "rateio_quadra": [10.0, 20.0, 30.0],
            "qtd_pares": [3, 2, 6],
            "is_mega_virada": [False, False, False],
        }
    )


def test_frequencia_e_atraso_mantem_60_dezenas() -> None:
    df = _df_exemplo()
    freq = calcular_frequencia_e_atraso(df, df)
    assert len(freq) == 60
    # Dezena 60 saiu no último concurso -> atraso 0.
    assert int(freq.loc[freq["dezena"] == 60, "atraso_geral"].iloc[0]) == 0
    # Dezena 1 saiu no concurso 2 (penúltimo) -> atraso 1 e frequência 2.
    assert int(freq.loc[freq["dezena"] == 1, "frequencia"].iloc[0]) == 2
    assert int(freq.loc[freq["dezena"] == 1, "atraso_geral"].iloc[0]) == 1
    # Dezena 59 nunca saiu neste exemplo -> frequência 0 e atraso 3.
    assert int(freq.loc[freq["dezena"] == 59, "frequencia"].iloc[0]) == 0
    assert int(freq.loc[freq["dezena"] == 59, "atraso_geral"].iloc[0]) == 3


def test_qui_quadrado_alerta_amostra_pequena() -> None:
    res = executar_teste_qui_quadrado(_df_exemplo())
    assert res["amostra_adequada"] is False
    assert res["graus_liberdade"] == 59


def test_qui_quadrado_rejeita_distribuicao_fortemente_enviesada() -> None:
    # 100 sorteios sempre com as mesmas 6 dezenas -> totalmente não uniforme.
    n = 100
    df = pd.DataFrame(
        {
            "concurso": range(1, n + 1),
            "bola_1": [1] * n,
            "bola_2": [2] * n,
            "bola_3": [3] * n,
            "bola_4": [4] * n,
            "bola_5": [5] * n,
            "bola_6": [6] * n,
        }
    )
    res = executar_teste_qui_quadrado(df)
    assert res["amostra_adequada"] is True
    assert res["uniforme_nao_rejeitada"] is False
    assert res["p_valor"] < 0.001


def test_conferir_palpite_sena_quina_quadra() -> None:
    df = _df_exemplo()
    resumo, premiados = conferir_palpite([1, 2, 3, 4, 5, 6], df)
    assert resumo["sena"] == 1
    assert resumo["quina"] == 1
    assert resumo["quadra"] == 0
    assert resumo["premio_nominal_simulado"] == 1200.0
    assert len(premiados) == 2

    with pytest.raises(ValueError):
        conferir_palpite([1, 1, 2, 3, 4, 5], df)


def test_gerar_surpresinha_retorna_6_dezenas_validas() -> None:
    rng = np.random.default_rng(42)
    jogo = gerar_surpresinha(rng=rng)
    assert len(jogo) == 6
    assert len(set(jogo)) == 6
    assert jogo == sorted(jogo)
    assert all(1 <= n <= 60 for n in jogo)


def test_distribuicao_pares_impares_soma_100() -> None:
    df = _df_exemplo()
    dist = calcular_distribuicao_pares_impares(df)
    assert len(dist) == 7
    assert np.isclose(dist["percentual_teorico"].sum(), 100.0, atol=0.1)
    assert np.isclose(dist["percentual_observado"].sum(), 100.0, atol=0.1)
    assert SOMA_MEDIA_TEORICA == 183.0


def test_qui_quadrado_corrigido_maior_que_classico() -> None:
    n = 100
    df = pd.DataFrame(
        {
            "concurso": range(1, n + 1),
            "bola_1": [1] * n,
            "bola_2": [2] * n,
            "bola_3": [3] * n,
            "bola_4": [4] * n,
            "bola_5": [5] * n,
            "bola_6": [6] * n,
        }
    )
    res = executar_teste_qui_quadrado(df, eh_historico_completo=True)
    assert res["qui_quadrado_corrigido"] > res["qui_quadrado"]
    assert res["p_valor_corrigido"] <= res["p_valor"]
    assert "fora da amostra" in res["interpretacao_leiga"].lower()


def test_validacao_fora_da_amostra_e_blocos_reais() -> None:
    if not PARQUET_PATH.exists():
        pytest.skip("Parquet real ainda não gerado.")
    df_real = pd.read_parquet(PARQUET_PATH)
    resumo, comp = calcular_validacao_fora_da_amostra(df_real)
    assert len(comp) == 60
    assert -1.0 <= resumo["spearman_rho"] <= 1.0
    assert 0.0 <= resumo["spearman_p"] <= 1.0

    blocos = calcular_qui_quadrado_por_periodos(df_real)
    assert len(blocos) == 7
    assert ((blocos["p_valor"] >= 0.0) & (blocos["p_valor"] <= 1.0)).all()


def test_resumo_estados_e_canal_aposta() -> None:
    df_uf = pd.DataFrame(
        {
            "concurso": [1, 2, 3, 4],
            "ano": [2010, 2020, 2021, 2022],
            "uf": ["SP", "MG", "CANAL_ELETRONICO", "NAO_INFORMADA"],
            "origem_registro": ["cidade_uf", "apenas_uf", "canal_eletronico", "vazio"],
        }
    )
    estados = resumo_estados_ganhadores(df_uf)
    assert list(estados["uf"]) == ["MG", "SP"]
    assert "SP - São Paulo" in list(estados["estado_label"])
    assert "MG - Minas Gerais" in list(estados["estado_label"])
    assert np.isclose(estados["percentual"].sum(), 100.0, atol=0.1)

    canais, info_pos = resumo_canal_aposta(df_uf)
    assert set(canais["canal"]) == {
        "Aposta Física (Lotérica / Presencial)",
        "Canal Eletrônico (Online)",
        "Sem registro de origem na fonte",
    }
    assert info_pos["ano_inicio_eletronico"] == 2021
    assert info_pos["fisica_pos_2019"] == 1
    assert info_pos["eletronica_pos_2019"] == 1
    assert info_pos["pct_eletronica_pos_2019"] == 50.0


def test_serie_continua_arrecadacao_inicia_em_2009() -> None:
    if not PARQUET_PATH.exists():
        pytest.skip("Parquet real ainda não gerado.")
    df_real = pd.read_parquet(PARQUET_PATH)
    anual = resumo_financeiro_anual(df_real)
    continua = anual[anual["serie_continua"]]
    assert int(continua["ano"].min()) == 2009


def test_competencia_anual_aloca_concurso_2955_em_2025() -> None:
    if not PARQUET_PATH.exists():
        pytest.skip("Parquet real ainda não gerado.")
    df_real = pd.read_parquet(PARQUET_PATH)
    anual = resumo_financeiro_anual(df_real).set_index("ano")
    # Mega da Virada 2025 (R$ 3,05 bi) registrada em 01/01/2026 deve compor o ano 2025.
    assert float(anual.loc[2025, "arrecadacao_total"]) > 10_000_000_000
    assert float(anual.loc[2026, "arrecadacao_total"]) < 10_000_000_000


def test_split_80_20_e_simulacao_walk_forward() -> None:
    if not PARQUET_PATH.exists():
        pytest.skip("Parquet real ainda não gerado.")
    df_real = pd.read_parquet(PARQUET_PATH)
    res_80, comp_80 = calcular_validacao_fora_da_amostra(df_real, proporcao_treino=0.8)
    assert len(comp_80) == 60
    assert res_80["concurso_corte"] == 2479
    assert 0.0 <= res_80["r_quadrado"] <= 1.0

    df_wf, meta_wf = executar_simulacao_walk_forward(df_real, concurso_inicial_teste=101)
    assert len(df_wf) == 3
    assert meta_wf["n_sorteios_avaliados"] == 2999
    top6_row = df_wf[df_wf["estrategia"] == "Top 6 mais frequentes"].iloc[0]
    assert abs(float(top6_row["media_acertos"]) - 0.6) < 0.05
    assert float(top6_row["p_valor"]) > 0.05
    assert int(top6_row["premios_4_ou_mais"]) == 0
    assert float(meta_wf["p_valor_top6_ultimos_20pct"]) > 0.05
