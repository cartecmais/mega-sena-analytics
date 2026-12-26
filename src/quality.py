"""Camada de Qualidade de Dados (Data Quality) da Mega-Sena.

Por que validar os dados antes de salvar?
Um erro silencioso na fonte (como concurso duplicado, buraco na sequência,
dezena fora de 1..60 ou data inválida) distorce todos os gráficos e o teste
estatístico sem avisar o usuário. Este módulo funciona como um portão de
qualidade: se alguma regra crítica falhar, o pipeline interrompe a gravação e
preserva o arquivo Parquet anterior íntegro.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd

from src.config import (
    DATA_PRIMEIRO_SORTEIO_STR,
    MAX_DEZENA,
    MEGA_VIRADA_ANO_INICIO,
    MIN_DEZENA,
)

COLUNAS_OBRIGATORIAS: tuple[str, ...] = (
    "concurso",
    "data_sorteio",
    "bola_1",
    "bola_2",
    "bola_3",
    "bola_4",
    "bola_5",
    "bola_6",
    "ganhadores_sena",
    "rateio_sena",
    "ganhadores_quina",
    "rateio_quina",
    "ganhadores_quadra",
    "rateio_quadra",
    "arrecadacao_total",
    "acumulado_sena",
    "acumulado_mega_virada",
    "is_mega_virada",
    "ano_edicao_virada",
)


class DataQualityError(ValueError):
    """Exceção disparada quando uma ou mais verificações críticas falham."""


@dataclass
class QualityCheckResult:
    """Resultado individual de uma regra de qualidade."""

    regra: str
    aprovado: bool
    detalhe: str


@dataclass
class QualityReport:
    """Relatório consolidado exportável para `metadata.json`."""

    aprovado: bool
    total_linhas: int
    verificacoes: list[QualityCheckResult]

    def to_dict(self) -> dict[str, Any]:
        return {
            "aprovado": self.aprovado,
            "total_linhas": self.total_linhas,
            "verificacoes": [asdict(v) for v in self.verificacoes],
        }


def validar_dataset_megasena(
    df: pd.DataFrame,
    min_concursos: int = 1,
    exigir_sequencia_contigua: bool = True,
) -> QualityReport:
    """Executa o contrato de qualidade sobre o DataFrame tratado de sorteios.

    Parâmetros:
        df: DataFrame processado por `src.processing.processar_base_completa`.
        min_concursos: quantidade mínima esperada de registros.
        exigir_sequencia_contigua: quando True, garante que não faltam concursos
            entre `1` e `max(concurso)` (útil para validar a base completa).
    """
    verificacoes: list[QualityCheckResult] = []

    # 1. Schema obrigatório e volume mínimo.
    faltantes = [col for col in COLUNAS_OBRIGATORIAS if col not in df.columns]
    verificacoes.append(
        QualityCheckResult(
            regra="colunas_obrigatorias",
            aprovado=len(faltantes) == 0,
            detalhe="Todas as colunas presentes." if not faltantes else f"Ausentes: {faltantes}",
        )
    )
    if faltantes:
        relatorio = QualityReport(False, len(df), verificacoes)
        raise DataQualityError(f"Falha no schema: colunas ausentes {faltantes}")

    qtd_linhas = len(df)
    verificacoes.append(
        QualityCheckResult(
            regra="volume_minimo",
            aprovado=qtd_linhas >= min_concursos,
            detalhe=f"{qtd_linhas} concurso(s) encontrado(s) (mínimo exigido: {min_concursos}).",
        )
    )
    if qtd_linhas < min_concursos:
        raise DataQualityError(
            f"Volume abaixo do esperado: {qtd_linhas} < {min_concursos}."
        )

    # 2. Integridade do identificador `concurso` (nulos, duplicatas e contiguidade).
    concurso_nulo = int(df["concurso"].isna().sum())
    concurso_dup = int(df["concurso"].duplicated().sum())
    concurso_invalido = int((df["concurso"] < 1).sum())
    verificacoes.append(
        QualityCheckResult(
            regra="concurso_unico_e_valido",
            aprovado=(concurso_nulo == 0 and concurso_dup == 0 and concurso_invalido == 0),
            detalhe=(
                f"nulos={concurso_nulo}, duplicados={concurso_dup}, menores_que_1={concurso_invalido}"
            ),
        )
    )

    if exigir_sequencia_contigua:
        concursos_ord = sorted(df["concurso"].astype(int).tolist())
        esperado = list(range(1, max(concursos_ord) + 1))
        faltando_seq = sorted(set(esperado) - set(concursos_ord))
        verificacoes.append(
            QualityCheckResult(
                regra="sequencia_concursos_contigua",
                aprovado=len(faltando_seq) == 0,
                detalhe=(
                    f"Sequência completa de 1 até {max(concursos_ord)}."
                    if not faltando_seq
                    else f"Concursos ausentes: {faltando_seq[:10]}"
                ),
            )
        )

    # 3. Intervalo válido de datas dos sorteios.
    datas = pd.to_datetime(df["data_sorteio"], errors="coerce")
    data_min_permitida = pd.Timestamp(DATA_PRIMEIRO_SORTEIO_STR)
    data_max_permitida = pd.Timestamp(datetime.now().date() + timedelta(days=1))
    datas_invalidas = int(
        (datas.isna() | (datas < data_min_permitida) | (datas > data_max_permitida)).sum()
    )
    verificacoes.append(
        QualityCheckResult(
            regra="datas_validas",
            aprovado=datas_invalidas == 0,
            detalhe=(
                f"Todas as datas entre {data_min_permitida.date()} e {data_max_permitida.date()}."
                if datas_invalidas == 0
                else f"{datas_invalidas} data(s) inválida(s) ou fora do intervalo."
            ),
        )
    )

    # 4. Domínio, unicidade e ordenação das 6 dezenas em cada concurso.
    col_bolas = ["bola_1", "bola_2", "bola_3", "bola_4", "bola_5", "bola_6"]
    bolas_df = df[col_bolas]
    bolas_nulas = int(bolas_df.isna().sum().sum())
    matriz = bolas_df.to_numpy(dtype=np.float64)
    fora_dominio = int(((matriz < MIN_DEZENA) | (matriz > MAX_DEZENA)).sum())
    # Em um sorteio sem reposição, 6 dezenas ordenadas têm diferenças estritamente > 0.
    nao_unicas_ou_desordenadas = int(np.sum(np.any(np.diff(matriz, axis=1) <= 0, axis=1)))
    verificacoes.append(
        QualityCheckResult(
            regra="dezenas_unicas_ordenadas_1_a_60",
            aprovado=(
                bolas_nulas == 0 and fora_dominio == 0 and nao_unicas_ou_desordenadas == 0
            ),
            detalhe=(
                f"nulas={bolas_nulas}, fora_1_60={fora_dominio}, "
                f"duplicadas_ou_desordenadas={nao_unicas_ou_desordenadas}"
            ),
        )
    )

    # 5. Não negatividade de contagens e valores financeiros.
    col_nao_negativas = [
        "ganhadores_sena",
        "rateio_sena",
        "ganhadores_quina",
        "rateio_quina",
        "ganhadores_quadra",
        "rateio_quadra",
        "arrecadacao_total",
        "acumulado_sena",
        "acumulado_mega_virada",
    ]
    negativos: dict[str, int] = {}
    for col in col_nao_negativas:
        qtd_neg = int((pd.to_numeric(df[col], errors="coerce").fillna(-1) < 0).sum())
        if qtd_neg > 0:
            negativos[col] = qtd_neg
    verificacoes.append(
        QualityCheckResult(
            regra="metricas_financeiras_nao_negativas",
            aprovado=len(negativos) == 0,
            detalhe="Nenhum valor negativo detectado." if not negativos else f"Negativos: {negativos}",
        )
    )

    # 6. Consistência histórica da flag Mega da Virada.
    virada_antes_2009 = int(
        (df["is_mega_virada"] & (datas.dt.year < MEGA_VIRADA_ANO_INICIO)).sum()
    )
    caso_2955_ok = True
    detalhe_2955 = ""
    linha_2955 = df[df["concurso"] == 2955]
    if not linha_2955.empty:
        row = linha_2955.iloc[0]
        caso_2955_ok = bool(row["is_mega_virada"]) and int(row["ano_edicao_virada"]) == 2025
        detalhe_2955 = (
            " | Concurso 2955 (01/01/2026) classificado como edição 2025."
            if caso_2955_ok
            else " | ERRO: Concurso 2955 não está classificado como Mega da Virada 2025."
        )

    verificacoes.append(
        QualityCheckResult(
            regra="consistencia_mega_virada",
            aprovado=(virada_antes_2009 == 0 and caso_2955_ok),
            detalhe=(
                f"{int(df['is_mega_virada'].sum())} edições marcadas; "
                f"anteriores_a_2009={virada_antes_2009}{detalhe_2955}"
            ),
        )
    )

    reprovadas = [v for v in verificacoes if not v.aprovado]
    relatorio = QualityReport(
        aprovado=len(reprovadas) == 0,
        total_linhas=qtd_linhas,
        verificacoes=verificacoes,
    )

    if reprovadas:
        resumo = "; ".join(f"{r.regra}: {r.detalhe}" for r in reprovadas)
        raise DataQualityError(f"Qualidade de dados reprovada -> {resumo}")

    return relatorio
