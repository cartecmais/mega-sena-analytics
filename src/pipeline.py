"""Orquestrador do pipeline ETL (Extract -> Transform -> Validate -> Load).

Como executar pela linha de comando:
    python -m src.pipeline
    python -m src.pipeline --from-local-xlsx   (reprocessa arquivo bruto local)

Escrita atômica:
Os arquivos finais em `data/processed/` só são substituídos depois que a camada
de qualidade (`src/quality.py`) aprovar 100% das verificações. Se algo der errado,
a versão anterior permanece intacta.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import (
    DATA_PROCESSED_DIR,
    METADATA_PATH,
    PARQUET_PATH,
    RAW_XLSX_PATH,
    UF_PARQUET_PATH,
)
from src.extractor import extrair_dados_oficiais
from src.processing import processar_base_completa
from src.quality import validar_dataset_megasena

logger = logging.getLogger(__name__)


def _gravar_parquet_atomico(df: pd.DataFrame, destino: Path) -> None:
    """Grava Parquet em arquivo temporário e substitui o destino atomicamente."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    temp_path = destino.with_suffix(".parquet.tmp")
    df.to_parquet(temp_path, index=False, engine="pyarrow")
    os.replace(temp_path, destino)


def _gravar_json_atomico(dados: dict[str, Any], destino: Path) -> None:
    """Grava JSON em UTF-8 sem BOM usando substituição atômica."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    temp_path = destino.with_suffix(".json.tmp")
    conteudo = json.dumps(dados, ensure_ascii=False, indent=2)
    temp_path.write_text(conteudo + "\n", encoding="utf-8")
    os.replace(temp_path, destino)


def _montar_metadata(
    df_sorteios: pd.DataFrame,
    df_uf: pd.DataFrame,
    base_url: str,
    url_dinamica: bool,
    api_latest: dict[str, Any] | None,
    quality_dict: dict[str, Any],
    avisos: list[str],
    qtd_incrementais: int,
) -> dict[str, Any]:
    """Gera resumo auditável para o cabeçalho do app e monitoramento do GitHub Actions."""
    ultimo = df_sorteios.iloc[-1]
    primeiro = df_sorteios.iloc[0]

    # Identifica em qual ano a Caixa passou a registrar a arrecadação na planilha.
    com_arrec = df_sorteios[df_sorteios["arrecadacao_total"] > 0]
    ano_inicio_arrec = int(com_arrec["ano"].min()) if not com_arrec.empty else None

    metadata: dict[str, Any] = {
        "fonte_oficial": "Caixa Econômica Federal (Loterias CAIXA)",
        "url_base_descoberta": base_url,
        "url_descoberta_dinamicamente": url_dinamica,
        "atualizado_em_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "total_concursos": int(len(df_sorteios)),
        "primeiro_concurso": int(primeiro["concurso"]),
        "data_primeiro_concurso": primeiro["data_sorteio"].strftime("%Y-%m-%d"),
        "ultimo_concurso": int(ultimo["concurso"]),
        "data_ultimo_concurso": ultimo["data_sorteio"].strftime("%Y-%m-%d"),
        "concursos_incrementais_api": qtd_incrementais,
        "total_edicoes_virada": int(df_sorteios["is_mega_virada"].sum()),
        "total_registros_uf": int(len(df_uf)),
        "ano_inicio_arrecadacao_oficial": ano_inicio_arrec,
        "proximo_concurso": None,
        "data_proximo_concurso": None,
        "estimativa_proximo_premio": None,
        "acumulado_mega_virada": float(ultimo["acumulado_mega_virada"]),
        "avisos": avisos,
        "quality_report": quality_dict,
    }

    if api_latest:
        metadata["proximo_concurso"] = api_latest.get("numeroConcursoProximo")
        metadata["data_proximo_concurso"] = api_latest.get("dataProximoConcurso")
        metadata["estimativa_proximo_premio"] = float(
            api_latest.get("valorEstimadoProximoConcurso", 0.0) or 0.0
        )
        acum_especial = float(api_latest.get("valorAcumuladoConcursoEspecial", 0.0) or 0.0)
        if acum_especial > 0:
            metadata["acumulado_mega_virada"] = acum_especial

    return metadata


def executar_pipeline(from_local_xlsx: bool = False) -> dict[str, Any]:
    """Executa o fluxo completo e retorna o dicionário de metadados gerado."""
    DATA_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    if from_local_xlsx:
        if not RAW_XLSX_PATH.exists():
            raise FileNotFoundError(
                f"Planilha local não encontrada em {RAW_XLSX_PATH}. "
                "Execute primeiro sem --from-local-xlsx."
            )
        logger.info("Reprocessando planilha local: %s", RAW_XLSX_PATH)
        xlsx_bytes = RAW_XLSX_PATH.read_bytes()
        base_url = "arquivo_local"
        url_dinamica = False
        api_latest = None
        concursos_incrementais: list[dict[str, Any]] = []
        avisos = ["Execução realizada em modo offline usando data/raw/MEGA_SENA.xlsx."]
    else:
        extracao = extrair_dados_oficiais(salvar_bruto=True)
        xlsx_bytes = extracao.xlsx_bytes
        base_url = extracao.base_url
        url_dinamica = extracao.url_descoberta_dinamicamente
        api_latest = extracao.api_latest
        concursos_incrementais = extracao.concursos_incrementais
        avisos = extracao.avisos

    df_sorteios, df_uf = processar_base_completa(
        xlsx_bytes=xlsx_bytes,
        concursos_incrementais=concursos_incrementais,
    )

    relatorio = validar_dataset_megasena(
        df_sorteios,
        min_concursos=1000,
        exigir_sequencia_contigua=True,
    )

    _gravar_parquet_atomico(df_sorteios, PARQUET_PATH)
    _gravar_parquet_atomico(df_uf, UF_PARQUET_PATH)

    metadata = _montar_metadata(
        df_sorteios=df_sorteios,
        df_uf=df_uf,
        base_url=base_url,
        url_dinamica=url_dinamica,
        api_latest=api_latest,
        quality_dict=relatorio.to_dict(),
        avisos=avisos,
        qtd_incrementais=len(concursos_incrementais),
    )
    _gravar_json_atomico(metadata, METADATA_PATH)

    logger.info(
        "Pipeline concluído: %d concursos (1..%d), %d edições da Mega da Virada.",
        metadata["total_concursos"],
        metadata["ultimo_concurso"],
        metadata["total_edicoes_virada"],
    )
    return metadata


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Pipeline oficial de coleta, validação e processamento da Mega-Sena."
    )
    parser.add_argument(
        "--from-local-xlsx",
        action="store_true",
        help="Reprocessa o arquivo local data/raw/MEGA_SENA.xlsx sem acessar a rede.",
    )
    args = parser.parse_args()
    executar_pipeline(from_local_xlsx=args.from_local_xlsx)


if __name__ == "__main__":
    main()
