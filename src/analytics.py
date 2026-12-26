"""Camada analítica e estatística do Mega-Sena Analytics.

Todas as funções aqui são puras (recebem DataFrames e retornam resultados
estruturados, sem depender de interface web). Isso facilita testar cada cálculo
com `pytest` e reaproveitar a lógica em notebooks ou relatórios futuros.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from src.config import (
    ANO_INICIO_ARRECADACAO_CONTINUA,
    MAX_DEZENA,
    MIN_DEZENA,
    NOMES_ESTADOS_BR,
    QTD_DEZENAS,
    UFS_VALIDAS,
)

COLUNAS_BOLAS: list[str] = ["bola_1", "bola_2", "bola_3", "bola_4", "bola_5", "bola_6"]

# Soma média teórica de 6 dezenas sorteadas sem reposição de 1 a 60:
# 6 * ((1 + 60) / 2) = 183.0
SOMA_MEDIA_TEORICA: float = QTD_DEZENAS * ((MIN_DEZENA + MAX_DEZENA) / 2.0)


def filtrar_concursos(
    df: pd.DataFrame,
    ano_inicio: int,
    ano_fim: int,
    meses: Sequence[int] | None = None,
    apenas_mega_virada: bool = False,
    status_sena: str = "Todos",
) -> pd.DataFrame:
    """Aplica os filtros selecionados pelo usuário no aplicativo."""
    mascara = (df["ano"] >= ano_inicio) & (df["ano"] <= ano_fim)

    if apenas_mega_virada:
        # Quando o usuário ativa "Apenas Mega da Virada", filtramos também pela
        # edição correta para não excluir o concurso 2955 (01/01/2026 -> edição 2025).
        edicao = df["ano_edicao_virada"].fillna(-1)
        mascara = df["is_mega_virada"] & (edicao >= ano_inicio) & (edicao <= ano_fim)

    if meses:
        mascara = mascara & df["mes"].isin(list(meses))

    if status_sena == "Apenas com ganhador":
        mascara = mascara & (~df["acumulou"])
    elif status_sena == "Apenas acumulados":
        mascara = mascara & df["acumulou"]

    return df.loc[mascara].sort_values("concurso").reset_index(drop=True)


def _calcular_atraso_por_dezena(df_base: pd.DataFrame) -> dict[int, dict[str, Any]]:
    """Calcula há quantos concursos cada dezena não é sorteada dentro de `df_base`."""
    if df_base.empty:
        return {
            d: {"atraso": None, "ultimo_concurso": None, "ultima_data": None}
            for d in range(MIN_DEZENA, MAX_DEZENA + 1)
        }

    ordenado = df_base.sort_values("concurso").reset_index(drop=True)
    ultimo_idx = len(ordenado) - 1
    matriz = ordenado[COLUNAS_BOLAS].to_numpy(dtype=np.int64)
    concursos = ordenado["concurso"].to_numpy(dtype=np.int64)
    datas = ordenado["data_sorteio"].dt.strftime("%d/%m/%Y").to_numpy()

    ultimo_pos: dict[int, int] = {}
    # Percorre do sorteio mais recente para o mais antigo e para assim que encontrar as 60.
    for idx in range(ultimo_idx, -1, -1):
        for dezena in matriz[idx]:
            d = int(dezena)
            if d not in ultimo_pos:
                ultimo_pos[d] = idx
        if len(ultimo_pos) == MAX_DEZENA:
            break

    resultado: dict[int, dict[str, Any]] = {}
    for d in range(MIN_DEZENA, MAX_DEZENA + 1):
        if d in ultimo_pos:
            pos = ultimo_pos[d]
            resultado[d] = {
                "atraso": int(ultimo_idx - pos),
                "ultimo_concurso": int(concursos[pos]),
                "ultima_data": str(datas[pos]),
            }
        else:
            # Dezena nunca apareceu neste recorte (comum em filtros curtos).
            resultado[d] = {
                "atraso": int(len(ordenado)),
                "ultimo_concurso": None,
                "ultima_data": None,
            }
    return resultado


def calcular_frequencia_e_atraso(
    df_filtrado: pd.DataFrame,
    df_completo: pd.DataFrame,
) -> pd.DataFrame:
    """Calcula frequência no recorte selecionado e atraso (recorte e geral).

    Por que garantir todas as 60 dezenas mesmo com frequência zero?
    Em recortes pequenos (ex.: 1 único mês ou apenas Mega da Virada), várias
    dezenas não aparecem. Se usássemos apenas `Counter` ou `value_counts`,
    essas dezenas sumiriam do gráfico e enviesariam o Teste Qui-Quadrado.
    """
    n_sorteios = len(df_filtrado)
    esperado = (n_sorteios * QTD_DEZENAS) / MAX_DEZENA if n_sorteios > 0 else 0.0

    # Conta ocorrências de forma vetorizada com np.bincount (mais rápido que loops Python).
    if n_sorteios > 0:
        todas_dezenas = df_filtrado[COLUNAS_BOLAS].to_numpy(dtype=np.int64).ravel()
        contagens = np.bincount(todas_dezenas, minlength=MAX_DEZENA + 1)[1 : MAX_DEZENA + 1]
    else:
        contagens = np.zeros(MAX_DEZENA, dtype=np.int64)

    atraso_recorte = _calcular_atraso_por_dezena(df_filtrado)
    atraso_geral = _calcular_atraso_por_dezena(df_completo)

    linhas: list[dict[str, Any]] = []
    for d in range(MIN_DEZENA, MAX_DEZENA + 1):
        freq = int(contagens[d - 1])
        perc_sorteios = (freq / n_sorteios * 100.0) if n_sorteios > 0 else 0.0
        linhas.append(
            {
                "dezena": d,
                "dezena_fmt": f"{d:02d}",
                "frequencia": freq,
                "frequencia_esperada": round(esperado, 2),
                "desvio_da_media": round(freq - esperado, 2),
                "percentual_sorteios": round(perc_sorteios, 2),
                "atraso_recorte": atraso_recorte[d]["atraso"],
                "atraso_geral": atraso_geral[d]["atraso"],
                "ultimo_concurso": atraso_geral[d]["ultimo_concurso"],
                "ultima_data": atraso_geral[d]["ultima_data"],
            }
        )

    return pd.DataFrame(linhas)


def executar_teste_qui_quadrado(
    df_filtrado: pd.DataFrame,
    alfa: float = 0.05,
    eh_historico_completo: bool = False,
) -> dict[str, Any]:
    """Aplica o Teste Qui-Quadrado de aderência à distribuição uniforme.

    Hipótese nula (H0):
        Todas as 60 dezenas têm a mesma probabilidade de sorteio (1/60 por bola).

    Dois cuidados estatísticos aplicados aqui:
        1. Amostra mínima: o Qui-Quadrado requer frequência esperada >= 5 por
           categoria. Com 6 bolas por sorteio e 60 categorias, são necessários
           pelo menos 50 concursos (6 * 50 / 60 = 5).
        2. Amostragem sem reposição: cada concurso retira k = 6 bolas de M = 60
           sem reposição, o que reduz ligeiramente a variância. Por isso, além
           da estatística clássica, calculamos a versão corrigida pelo fator de
           população finita (M - 1) / (M - k) = 59 / 54.
    """
    n_sorteios = len(df_filtrado)
    graus_liberdade = MAX_DEZENA - 1
    if n_sorteios == 0:
        return {
            "n_sorteios": 0,
            "total_dezenas": 0,
            "esperado_por_dezena": 0.0,
            "qui_quadrado": 0.0,
            "p_valor": 1.0,
            "qui_quadrado_corrigido": 0.0,
            "p_valor_corrigido": 1.0,
            "graus_liberdade": graus_liberdade,
            "alfa": alfa,
            "amostra_adequada": False,
            "uniforme_nao_rejeitada": True,
            "interpretacao_leiga": "Não há concursos no recorte selecionado.",
            "interpretacao_tecnica": "Sem dados para executar o teste.",
        }

    todas_dezenas = df_filtrado[COLUNAS_BOLAS].to_numpy(dtype=np.int64).ravel()
    observado = np.bincount(todas_dezenas, minlength=MAX_DEZENA + 1)[1 : MAX_DEZENA + 1]
    total_dezenas = int(observado.sum())
    esperado_val = total_dezenas / MAX_DEZENA
    esperado = np.full(MAX_DEZENA, esperado_val, dtype=np.float64)

    qui2, p_valor = stats.chisquare(f_obs=observado, f_exp=esperado)
    qui2 = float(qui2)
    p_valor = float(p_valor)

    # Fator de correção para amostragem sem reposição (M = 60, k = 6).
    fator_sem_reposicao = (MAX_DEZENA - 1.0) / (MAX_DEZENA - QTD_DEZENAS)
    qui2_corrigido = float(fator_sem_reposicao * qui2)
    p_valor_corrigido = float(1.0 - stats.chi2.cdf(qui2_corrigido, df=graus_liberdade))

    amostra_adequada = esperado_val >= 5.0
    uniforme_nao_rejeitada = p_valor >= alfa

    if not amostra_adequada:
        interpretacao_leiga = (
            f"Este recorte tem apenas {n_sorteios} concurso(s). Em amostras pequenas, "
            "variações grandes são normais e não servem para tirar conclusões sobre equilíbrio."
        )
        interpretacao_tecnica = (
            f"Frequência esperada por dezena = {esperado_val:.2f} (< 5). "
            "A aproximação do p-valor pelo Qui-Quadrado perde validade abaixo de 50 concursos."
        )
    elif uniforme_nao_rejeitada:
        interpretacao_leiga = (
            "As diferenças entre os números mais e menos sorteados são totalmente compatíveis "
            "com o acaso. Nenhuma dezena tem vantagem estatística sobre as outras."
        )
        interpretacao_tecnica = (
            f"Com p-valor clássico = {p_valor:.4f} e p-valor corrigido sem reposição = "
            f"{p_valor_corrigido:.4f} (fator 59/54, >= {alfa:.2f}), não há evidência estatística "
            "para rejeitar a hipótese nula (H0) de distribuição uniforme."
        )
    elif eh_historico_completo:
        interpretacao_leiga = (
            "Na soma acumulada de quase 30 anos, extremos como as dezenas mais e menos sorteadas "
            "geram um desvio estatisticamente detectável (p < 0,05). Mas isso não transforma o "
            "histórico em previsão: nos blocos recentes o comportamento é uniforme e a validação "
            "fora da amostra (incluindo a simulação Walk-Forward) confirma que o passado não gera "
            "vantagem preditiva real."
        )
        interpretacao_tecnica = (
            f"Em amostra grande (N = {n_sorteios}), o p-valor clássico ({p_valor:.4f}) e o corrigido "
            f"sem reposição ({p_valor_corrigido:.4f}, fator 59/54) rejeitam H0 (< {alfa:.2f}). "
            "Contudo, significância estatística acumulada não equivale a poder preditivo fora da amostra; "
            "verifique os cortes cronológicos, a simulação Walk-Forward e os blocos históricos abaixo."
        )
    else:
        interpretacao_leiga = (
            "Neste recorte específico houve um desvio incomum do padrão esperado. "
            "Quando testamos vários recortes diferentes, desvios raros podem surgir por acaso "
            "(vale comparar com os blocos históricos e a validação fora da amostra abaixo)."
        )
        interpretacao_tecnica = (
            f"Com p-valor clássico = {p_valor:.4f} e corrigido sem reposição = {p_valor_corrigido:.4f} "
            f"(< {alfa:.2f}), H0 foi rejeitada neste recorte (N = {n_sorteios}). "
            "Avaliar efeito de múltiplas comparações e testar consistência fora da amostra."
        )

    return {
        "n_sorteios": n_sorteios,
        "total_dezenas": total_dezenas,
        "esperado_por_dezena": float(esperado_val),
        "qui_quadrado": qui2,
        "p_valor": p_valor,
        "qui_quadrado_corrigido": qui2_corrigido,
        "p_valor_corrigido": p_valor_corrigido,
        "graus_liberdade": graus_liberdade,
        "alfa": alfa,
        "amostra_adequada": amostra_adequada,
        "uniforme_nao_rejeitada": uniforme_nao_rejeitada,
        "interpretacao_leiga": interpretacao_leiga,
        "interpretacao_tecnica": interpretacao_tecnica,
    }


def calcular_validacao_fora_da_amostra(
    df_completo: pd.DataFrame,
    proporcao_treino: float = 0.5,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Avalia se as dezenas mais sorteadas no passado continuam saindo mais no futuro.

    Divide o histórico em ordem cronológica conforme `proporcao_treino` (ex.:
    0.5 = 50/50 split-half, 0.7 = 70/30, 0.8 = 80/20) e calcula as correlações
    de Spearman e Pearson entre as frequências das 60 dezenas nas duas partes.
    """
    if not (0.1 <= proporcao_treino <= 0.9):
        raise ValueError("proporcao_treino deve estar entre 0.1 e 0.9.")

    ordenado = df_completo.sort_values("concurso").reset_index(drop=True)
    if np.isclose(proporcao_treino, 0.5):
        # Em séries ímpares, inclui o concurso central na 1ª metade (ex.: 1..1550 vs 1551..3099).
        corte = (len(ordenado) + 1) // 2
    else:
        corte = int(round(len(ordenado) * proporcao_treino))
    df_1 = ordenado.iloc[:corte]
    df_2 = ordenado.iloc[corte:]

    freq_1 = np.bincount(df_1[COLUNAS_BOLAS].to_numpy(dtype=np.int64).ravel(), minlength=MAX_DEZENA + 1)[1 : MAX_DEZENA + 1]
    freq_2 = np.bincount(df_2[COLUNAS_BOLAS].to_numpy(dtype=np.int64).ravel(), minlength=MAX_DEZENA + 1)[1 : MAX_DEZENA + 1]

    spearman_res = stats.spearmanr(freq_1, freq_2)
    pearson_res = stats.pearsonr(freq_1, freq_2)
    pearson_r = float(pearson_res.statistic) if not np.isnan(pearson_res.statistic) else 0.0

    df_comparacao = pd.DataFrame(
        {
            "dezena": np.arange(MIN_DEZENA, MAX_DEZENA + 1, dtype=int),
            "dezena_fmt": [f"{d:02d}" for d in range(MIN_DEZENA, MAX_DEZENA + 1)],
            "freq_primeira_metade": freq_1.astype(int),
            "freq_segunda_metade": freq_2.astype(int),
        }
    )

    resumo = {
        "proporcao_treino": float(proporcao_treino),
        "concurso_corte": int(df_1["concurso"].max()) if not df_1.empty else 0,
        "inicio_primeira": int(df_1["concurso"].min()) if not df_1.empty else 0,
        "fim_primeira": int(df_1["concurso"].max()) if not df_1.empty else 0,
        "inicio_segunda": int(df_2["concurso"].min()) if not df_2.empty else 0,
        "fim_segunda": int(df_2["concurso"].max()) if not df_2.empty else 0,
        "spearman_rho": float(spearman_res.statistic) if not np.isnan(spearman_res.statistic) else 0.0,
        "spearman_p": float(spearman_res.pvalue) if not np.isnan(spearman_res.pvalue) else 1.0,
        "pearson_r": pearson_r,
        "pearson_p": float(pearson_res.pvalue) if not np.isnan(pearson_res.pvalue) else 1.0,
        "r_quadrado": float(pearson_r ** 2),
    }
    return resumo, df_comparacao


def executar_simulacao_walk_forward(
    df_completo: pd.DataFrame,
    concurso_inicial_teste: int = 101,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Simula apostas passo a passo (janela expansiva) sem olhar o futuro.

    Por que este método é mais rigoroso que um corte fixo (50/50 ou 80/20)?
    Um corte único depende de onde a tesoura passou. No Walk-Forward, para cada
    concurso `t` (a partir de `concurso_inicial_teste`), olhamos apenas os dados
    de `1` até `t - 1`, montamos os jogos de 6 dezenas e conferimos quantos
    acertos ocorreriam no sorteio `t`.

    Para uma aposta aleatória de 6 bolas em 60, o número de acertos segue
    Hipergeométrica(N=60, K=6, n=6): média = 0,6000 e variância = 0,494237.
    """
    ordenado = df_completo.sort_values("concurso").reset_index(drop=True)
    matriz = ordenado[COLUNAS_BOLAS].to_numpy(dtype=np.int64)
    concursos = ordenado["concurso"].to_numpy(dtype=np.int64)

    media_teorica = QTD_DEZENAS * (QTD_DEZENAS / MAX_DEZENA)  # 0.6000
    var_teorica = (
        QTD_DEZENAS
        * (QTD_DEZENAS / MAX_DEZENA)
        * ((MAX_DEZENA - QTD_DEZENAS) / MAX_DEZENA)
        * ((MAX_DEZENA - QTD_DEZENAS) / (MAX_DEZENA - 1.0))
    )  # 0.494237...

    counts = np.zeros(MAX_DEZENA + 1, dtype=np.int64)
    last_seen = np.full(MAX_DEZENA + 1, -1, dtype=np.int64)

    hits_top6: list[int] = []
    hits_delayed6: list[int] = []
    hits_bot6: list[int] = []
    concursos_avaliados: list[int] = []

    for idx in range(len(ordenado)):
        draw = matriz[idx]
        num_conc = int(concursos[idx])
        if num_conc >= concurso_inicial_teste:
            freq_order = np.argsort(-counts[1 : MAX_DEZENA + 1], kind="stable") + 1
            top6 = freq_order[:QTD_DEZENAS]
            bot6 = freq_order[-QTD_DEZENAS:]
            del_order = np.argsort(last_seen[1 : MAX_DEZENA + 1], kind="stable") + 1
            delayed6 = del_order[:QTD_DEZENAS]

            hits_top6.append(int(np.isin(draw, top6).sum()))
            hits_delayed6.append(int(np.isin(draw, delayed6).sum()))
            hits_bot6.append(int(np.isin(draw, bot6).sum()))
            concursos_avaliados.append(num_conc)

        for bola in draw:
            counts[bola] += 1
            last_seen[bola] = idx

    n_eval = len(concursos_avaliados)
    se_eval = float(np.sqrt(var_teorica / n_eval)) if n_eval > 0 else 0.0

    def montar_linha(nome: str, hits: list[int]) -> dict[str, Any]:
        arr = np.asarray(hits, dtype=np.float64)
        media = float(arr.mean()) if len(arr) > 0 else 0.0
        z = float((media - media_teorica) / se_eval) if se_eval > 0 else 0.0
        p_val = float(2.0 * (1.0 - stats.norm.cdf(abs(z))))
        premios_4_mais = int(np.sum(arr >= 4))
        return {
            "estrategia": nome,
            "media_acertos": round(media, 4),
            "esperado_teorico": round(media_teorica, 4),
            "erro_padrao": round(se_eval, 4),
            "ic95_margem": round(1.96 * se_eval, 4),
            "z_score": round(z, 2),
            "p_valor": round(p_val, 4),
            "premios_4_ou_mais": premios_4_mais,
        }

    df_estrategias = pd.DataFrame(
        [
            montar_linha("Top 6 mais frequentes", hits_top6),
            montar_linha("Top 6 mais atrasadas", hits_delayed6),
            montar_linha("Bottom 6 menos frequentes", hits_bot6),
        ]
    )

    # Desempenho da Top 6 apenas nos últimos 20% dos concursos (comparável ao corte 80/20: 2480..3099 = 620 sorteios).
    cut_80 = int(round(len(ordenado) * 0.80))
    concurso_80 = int(concursos[cut_80]) if cut_80 < len(concursos) else 0
    hits_top6_20 = [h for c, h in zip(concursos_avaliados, hits_top6) if c >= concurso_80]
    if hits_top6_20:
        se_20 = float(np.sqrt(var_teorica / len(hits_top6_20)))
        m_20 = float(np.mean(hits_top6_20))
        z_20 = (m_20 - media_teorica) / se_20
        p_20 = float(2.0 * (1.0 - stats.norm.cdf(abs(z_20))))
    else:
        m_20, p_20 = 0.0, 1.0

    resumo_meta = {
        "n_sorteios_avaliados": n_eval,
        "concurso_inicio": concursos_avaliados[0] if concursos_avaliados else 0,
        "concurso_fim": concursos_avaliados[-1] if concursos_avaliados else 0,
        "esperado_teorico": round(media_teorica, 4),
        "n_ultimos_20pct": len(hits_top6_20),
        "concurso_inicio_ultimos_20pct": concurso_80,
        "media_top6_ultimos_20pct": round(m_20, 4),
        "p_valor_top6_ultimos_20pct": round(p_20, 4),
    }
    return df_estrategias, resumo_meta


def calcular_qui_quadrado_por_periodos(df_completo: pd.DataFrame) -> pd.DataFrame:
    """Executa o Teste Qui-Quadrado em 7 blocos históricos para checar consistência."""
    blocos = [
        (1996, 2000),
        (2001, 2005),
        (2006, 2010),
        (2011, 2015),
        (2016, 2019),
        (2020, 2023),
        (2024, 2026),
    ]
    linhas: list[dict[str, Any]] = []
    for ano_ini, ano_fim in blocos:
        sub = df_completo[(df_completo["ano"] >= ano_ini) & (df_completo["ano"] <= ano_fim)]
        res = executar_teste_qui_quadrado(sub)
        linhas.append(
            {
                "periodo": f"{ano_ini}-{ano_fim}",
                "concursos": int(res["n_sorteios"]),
                "qui_quadrado": round(float(res["qui_quadrado"]), 2),
                "p_valor": round(float(res["p_valor"]), 4),
                "p_valor_corrigido": round(float(res["p_valor_corrigido"]), 4),
                "status": "Uniforme (p >= 0,05)" if res["uniforme_nao_rejeitada"] else "Desvio (p < 0,05)",
            }
        )
    return pd.DataFrame(linhas)


def conferir_palpite(
    dezenas_usuario: Sequence[int],
    df_base: pd.DataFrame,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Verifica quantos acertos um jogo de 6 dezenas teria feito na história."""
    dezenas_limpas = sorted(set(int(d) for d in dezenas_usuario))
    if len(dezenas_limpas) != QTD_DEZENAS or any(
        d < MIN_DEZENA or d > MAX_DEZENA for d in dezenas_limpas
    ):
        raise ValueError("Informe exatamente 6 dezenas distintas entre 1 e 60.")

    if df_base.empty:
        resumo_vazio = {"sena": 0, "quina": 0, "quadra": 0, "premio_nominal_simulado": 0.0}
        return resumo_vazio, pd.DataFrame()

    # Comparação vetorizada via np.isin (instantânea mesmo para > 3.000 sorteios).
    matriz = df_base[COLUNAS_BOLAS].to_numpy(dtype=np.int64)
    acertos = np.sum(np.isin(matriz, dezenas_limpas), axis=1)

    mascara_premio = acertos >= 4
    premiados = df_base.loc[mascara_premio].copy()
    premiados["acertos"] = acertos[mascara_premio].astype(int)

    if not premiados.empty:
        premiados["faixa"] = premiados["acertos"].map({6: "Sena", 5: "Quina", 4: "Quadra"})
        premiados["premio_epoca"] = np.select(
            [premiados["acertos"] == 6, premiados["acertos"] == 5, premiados["acertos"] == 4],
            [premiados["rateio_sena"], premiados["rateio_quina"], premiados["rateio_quadra"]],
            default=0.0,
        )
        premiados = premiados.sort_values(
            ["acertos", "concurso"], ascending=[False, False]
        ).reset_index(drop=True)

    resumo = {
        "sena": int(np.sum(acertos == 6)),
        "quina": int(np.sum(acertos == 5)),
        "quadra": int(np.sum(acertos == 4)),
        "premio_nominal_simulado": float(premiados["premio_epoca"].sum())
        if not premiados.empty
        else 0.0,
    }
    return resumo, premiados


def gerar_surpresinha(rng: np.random.Generator | None = None) -> list[int]:
    """Gera um jogo aleatório válido de 6 dezenas distintas (1 a 60)."""
    gerador = rng if rng is not None else np.random.default_rng()
    sorteadas = gerador.choice(np.arange(MIN_DEZENA, MAX_DEZENA + 1), size=QTD_DEZENAS, replace=False)
    return sorted(int(x) for x in sorteadas)


def calcular_distribuicao_pares_impares(df_filtrado: pd.DataFrame) -> pd.DataFrame:
    """Compara a distribuição observada de pares com a probabilidade hipergeométrica exata.

    Em uma urna com 60 bolas (30 pares e 30 ímpares), sortear 6 sem reposição
    segue exatamente a distribuição Hipergeométrica(N=60, K=30, n=6).
    """
    n_sorteios = len(df_filtrado)
    linhas: list[dict[str, Any]] = []

    for k in range(QTD_DEZENAS + 1):
        qtd_obs = int((df_filtrado["qtd_pares"] == k).sum()) if n_sorteios > 0 else 0
        perc_obs = (qtd_obs / n_sorteios * 100.0) if n_sorteios > 0 else 0.0
        perc_teorico = float(stats.hypergeom.pmf(k, MAX_DEZENA, MAX_DEZENA // 2, QTD_DEZENAS)) * 100.0
        linhas.append(
            {
                "qtd_pares": k,
                "configuracao": f"{k}P / {QTD_DEZENAS - k}I",
                "concursos_observados": qtd_obs,
                "percentual_observado": round(perc_obs, 2),
                "percentual_teorico": round(perc_teorico, 2),
            }
        )

    return pd.DataFrame(linhas)


def calcular_estatisticas_soma(df_filtrado: pd.DataFrame) -> dict[str, float]:
    """Resume a distribuição da soma das 6 dezenas comparada à média teórica (183)."""
    if df_filtrado.empty:
        return {
            "media_observada": 0.0,
            "media_teorica": SOMA_MEDIA_TEORICA,
            "mediana": 0.0,
            "desvio_padrao": 0.0,
            "minimo": 0.0,
            "maximo": 0.0,
            "p25": 0.0,
            "p75": 0.0,
        }

    somas = df_filtrado["soma_dezenas"].astype(float)
    return {
        "media_observada": float(somas.mean()),
        "media_teorica": SOMA_MEDIA_TEORICA,
        "mediana": float(somas.median()),
        "desvio_padrao": float(somas.std(ddof=1)) if len(somas) > 1 else 0.0,
        "minimo": float(somas.min()),
        "maximo": float(somas.max()),
        "p25": float(somas.quantile(0.25)),
        "p75": float(somas.quantile(0.75)),
    }


def resumo_mega_virada(df_completo: pd.DataFrame) -> pd.DataFrame:
    """Retorna a tabela cronológica das edições oficiais da Mega da Virada."""
    viradas = df_completo[df_completo["is_mega_virada"]].copy()
    viradas = viradas.sort_values("ano_edicao_virada").reset_index(drop=True)
    colunas = [
        "ano_edicao_virada",
        "concurso",
        "data_sorteio",
        "dezenas_fmt",
        "arrecadacao_total",
        "ganhadores_sena",
        "rateio_sena",
        "premio_total_sena",
        "cidade_uf_bruto",
    ]
    return viradas[colunas]


def resumo_financeiro_anual(df_filtrado: pd.DataFrame) -> pd.DataFrame:
    """Agrega indicadores financeiros e de premiação por ano de competência.

    Regra de competência: a Mega da Virada 2025 (concurso 2955) consta com data
    oficial 01/01/2026 na planilha da Caixa. Ao agrupar por `ano_edicao_virada`
    quando disponível, ela é contabilizada em 2025, evitando distorcer tanto 2025
    (queda artificial) quanto 2026 (alta artificial antes da Virada 2026).
    """
    if df_filtrado.empty:
        return pd.DataFrame()

    base = df_filtrado.copy()
    if "ano_edicao_virada" in base.columns:
        base["ano_competencia"] = base["ano_edicao_virada"].fillna(base["ano"]).astype("int64")
    else:
        base["ano_competencia"] = base["ano"].astype("int64")

    anual = (
        base.groupby("ano_competencia", as_index=False)
        .agg(
            concursos=("concurso", "count"),
            arrecadacao_total=("arrecadacao_total", "sum"),
            concursos_com_arrecadacao=("arrecadacao_total", lambda s: int((s > 0).sum())),
            concursos_acumulados=("acumulou", "sum"),
            total_ganhadores_sena=("ganhadores_sena", "sum"),
            premio_total_sena=("premio_total_sena", "sum"),
            maior_rateio_sena=("rateio_sena", "max"),
        )
        .rename(columns={"ano_competencia": "ano"})
        .sort_values("ano")
        .reset_index(drop=True)
    )
    anual["taxa_acumulacao_pct"] = (anual["concursos_acumulados"] / anual["concursos"] * 100.0).round(1)
    anual["serie_continua"] = (
        (anual["ano"] >= ANO_INICIO_ARRECADACAO_CONTINUA) & (anual["arrecadacao_total"] > 0)
    )
    return anual


def resumo_uf_ganhadores(
    df_uf: pd.DataFrame,
    concursos_validos: Sequence[int] | None = None,
) -> pd.DataFrame:
    """Conta ocorrências de localidades/UFs premiadas na Sena no recorte ativo."""
    if df_uf.empty:
        return pd.DataFrame(columns=["uf", "ocorrencias", "percentual"])

    base = df_uf
    if concursos_validos is not None:
        base = base[base["concurso"].isin(list(concursos_validos))]

    if base.empty:
        return pd.DataFrame(columns=["uf", "ocorrencias", "percentual"])

    contagem = (
        base.groupby("uf", as_index=False)
        .size()
        .rename(columns={"size": "ocorrencias"})
        .sort_values("ocorrencias", ascending=False)
        .reset_index(drop=True)
    )
    total = float(contagem["ocorrencias"].sum())
    contagem["percentual"] = (contagem["ocorrencias"] / total * 100.0).round(2) if total > 0 else 0.0
    return contagem


def resumo_estados_ganhadores(
    df_uf: pd.DataFrame,
    concursos_validos: Sequence[int] | None = None,
) -> pd.DataFrame:
    """Ranking padronizado apenas dos 27 estados brasileiros (exclui canal eletrônico/vazios)."""
    colunas = ["uf", "estado_label", "ocorrencias", "percentual"]
    if df_uf.empty:
        return pd.DataFrame(columns=colunas)

    base = df_uf[df_uf["uf"].isin(UFS_VALIDAS)]
    if concursos_validos is not None:
        base = base[base["concurso"].isin(list(concursos_validos))]

    if base.empty:
        return pd.DataFrame(columns=colunas)

    contagem = (
        base.groupby("uf", as_index=False)
        .size()
        .rename(columns={"size": "ocorrencias"})
        .sort_values(["ocorrencias", "uf"], ascending=[False, True])
        .reset_index(drop=True)
    )
    contagem["estado_label"] = contagem["uf"].map(
        lambda sigla: f"{sigla} - {NOMES_ESTADOS_BR.get(sigla, sigla)}"
    )
    total = float(contagem["ocorrencias"].sum())
    contagem["percentual"] = (contagem["ocorrencias"] / total * 100.0).round(2) if total > 0 else 0.0
    return contagem[colunas]


def resumo_canal_aposta(
    df_uf: pd.DataFrame,
    concursos_validos: Sequence[int] | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Compara ocorrências premiadas da Sena entre apostas físicas e Canal Eletrônico."""
    colunas = ["canal", "ocorrencias", "percentual"]
    if df_uf.empty:
        return pd.DataFrame(columns=colunas), {
            "ano_inicio_eletronico": None,
            "fisica_pos_2019": 0,
            "eletronica_pos_2019": 0,
            "pct_eletronica_pos_2019": 0.0,
        }

    base = df_uf.copy()
    if concursos_validos is not None:
        base = base[base["concurso"].isin(list(concursos_validos))]

    if base.empty:
        return pd.DataFrame(columns=colunas), {
            "ano_inicio_eletronico": None,
            "fisica_pos_2019": 0,
            "eletronica_pos_2019": 0,
            "pct_eletronica_pos_2019": 0.0,
        }

    def classificar(origem: str) -> str:
        if origem in {"cidade_uf", "apenas_uf"}:
            return "Aposta Física (Lotérica / Presencial)"
        if origem == "canal_eletronico":
            return "Canal Eletrônico (Online)"
        return "Sem registro de origem na fonte"

    base["canal"] = base["origem_registro"].astype(str).map(classificar)
    contagem = (
        base.groupby("canal", as_index=False)
        .size()
        .rename(columns={"size": "ocorrencias"})
        .sort_values("ocorrencias", ascending=False)
        .reset_index(drop=True)
    )
    total = float(contagem["ocorrencias"].sum())
    contagem["percentual"] = (contagem["ocorrencias"] / total * 100.0).round(2) if total > 0 else 0.0

    # Contexto a partir de 2019 (quando o Canal Eletrônico passou a aparecer nos dados da Sena).
    eletronicos_todos = df_uf[df_uf["origem_registro"] == "canal_eletronico"]
    ano_ini_elet = int(eletronicos_todos["ano"].min()) if not eletronicos_todos.empty else None
    pos_2019 = base[base["ano"] >= 2019] if ano_ini_elet is not None else pd.DataFrame()
    fisica_pos = int((pos_2019["canal"] == "Aposta Física (Lotérica / Presencial)").sum()) if not pos_2019.empty else 0
    elet_pos = int((pos_2019["canal"] == "Canal Eletrônico (Online)").sum()) if not pos_2019.empty else 0
    denom = fisica_pos + elet_pos
    resumo_pos = {
        "ano_inicio_eletronico": ano_ini_elet,
        "fisica_pos_2019": fisica_pos,
        "eletronica_pos_2019": elet_pos,
        "pct_eletronica_pos_2019": round((elet_pos / denom * 100.0), 1) if denom > 0 else 0.0,
    }
    return contagem[colunas], resumo_pos
