"""Camada de transformação (Transform) da base oficial da Mega-Sena.

Principais cuidados reais encontrados na planilha oficial da Caixa:
1. Estrutura XML do XLSX: em parte das linhas de dados, a Caixa gera células
   `<c>` sem o atributo de coordenada (ex.: `r="A2"`), confiando apenas na ordem
   posicional. Por isso, validamos a leitura com `openpyxl` e mantemos um parser
   XML direto (`zipfile` + `xml.etree.ElementTree`) como garantia de leitura fiel.
2. Classificação da Mega da Virada:
   - A Mega da Virada começou em 2009 (concurso 1140). Sorteios em 31/12 antes
     disso (1998 a 2008) eram concursos regulares.
   - Na API da Caixa, `indicadorConcursoEspecial == 2` só aparece a partir de 2017.
   - A Mega da Virada 2025 (concurso 2955) consta com data `01/01/2026`.
   Por isso, combinamos data (2009+ em 31/12 ou 2010+ em 01/01) com o indicador
   oficial da API e guardamos também `ano_edicao_virada` (atribuindo 2025 ao
   concurso 2955).
3. Coluna `Cidade / UF`: mistura formatos históricos (`PR`, `RN; SP`,
   `CAMPO GRANDE/MS`, `CANAL ELETRONICO` e vazios). Explodimos essa coluna em
   uma tabela separada (`df_uf`) sem mascarar os registros sem UF definida.
"""

from __future__ import annotations

import io
import logging
import re
import xml.etree.ElementTree as ET
import zipfile
from typing import Any

import numpy as np
import pandas as pd

from src.config import (
    COLUNAS_PLANILHA_OFICIAL,
    DIAS_SEMANA_PT,
    MEGA_VIRADA_ANO_INICIO,
    MESES_PT,
    UFS_VALIDAS,
)

logger = logging.getLogger(__name__)

# Namespace padrão do formato OpenXML (.xlsx).
_XLSX_NS = {"main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _ler_planilha_via_xml(xlsx_bytes: bytes) -> pd.DataFrame:
    """Lê a primeira aba do arquivo `.xlsx` diretamente pelo XML interno.

    Um arquivo `.xlsx` é um pacote ZIP contendo arquivos XML. Quando uma fonte
    governamental omite atributos `r="B5"` em células `<c>`, algumas bibliotecas
    acabam perdendo ou deslocando dados. Este parser lê `sharedStrings.xml` e a
    primeira planilha preservando a ordem exata das colunas.
    """
    with zipfile.ZipFile(io.BytesIO(xlsx_bytes)) as zf:
        nomes = zf.namelist()

        # Carrega a tabela de textos compartilhados (quando existir).
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in nomes:
            root_ss = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in root_ss.findall("main:si", _XLSX_NS):
                partes = [t.text or "" for t in si.findall(".//main:t", _XLSX_NS)]
                shared_strings.append("".join(partes))

        # Seleciona a primeira aba (`sheet1.xml` ou equivalente).
        candidatas = sorted(n for n in nomes if n.startswith("xl/worksheets/sheet"))
        if not candidatas:
            raise ValueError("Nenhuma aba de planilha encontrada dentro do arquivo XLSX.")

        root_sheet = ET.fromstring(zf.read(candidatas[0]))
        rows = root_sheet.findall(".//main:sheetData/main:row", _XLSX_NS)
        if len(rows) < 2:
            raise ValueError("A planilha XLSX da Caixa não contém linhas de dados suficientes.")

        def extrair_linha(row_el: ET.Element) -> list[str | None]:
            valores: list[str | None] = []
            for cell in row_el.findall("main:c", _XLSX_NS):
                tipo = cell.attrib.get("t")
                val_el = cell.find("main:v", _XLSX_NS)
                if val_el is None:
                    inline_el = cell.find("main:is", _XLSX_NS)
                    if inline_el is not None:
                        texto = "".join(t.text or "" for t in inline_el.findall(".//main:t", _XLSX_NS))
                        valores.append(texto)
                    else:
                        valores.append(None)
                elif tipo == "s":
                    idx = int(val_el.text or 0)
                    valores.append(shared_strings[idx])
                else:
                    valores.append(val_el.text)
            return valores

        cabecalho = [str(c).strip() if c is not None else "" for c in extrair_linha(rows[0])]
        n_cols = len(cabecalho)

        registros: list[list[str | None]] = []
        for r in rows[1:]:
            linha = extrair_linha(r)
            # Ignora linhas totalmente vazias que ocasionalmente aparecem no rodapé.
            if not any(v is not None and str(v).strip() != "" for v in linha):
                continue
            if len(linha) < n_cols:
                linha.extend([None] * (n_cols - len(linha)))
            registros.append(linha[:n_cols])

        return pd.DataFrame(registros, columns=cabecalho)


def ler_planilha_caixa(xlsx_bytes: bytes) -> pd.DataFrame:
    """Lê a planilha oficial `MEGA_SENA.xlsx` garantindo integridade das colunas.

    Estratégia: tenta ler com `openpyxl` (mais familiar para quem estuda Python)
    e verifica se a primeira linha tem concurso e dezenas válidos. Se houver
    qualquer perda de células por omissão de coordenadas XML, aciona o leitor
    XML direto automaticamente.
    """
    try:
        df_openpyxl = pd.read_excel(io.BytesIO(xlsx_bytes), engine="openpyxl", dtype=str)
        primeira_val = df_openpyxl.iloc[0]["Concurso"] if not df_openpyxl.empty else None
        if (
            len(df_openpyxl) > 0
            and primeira_val is not None
            and str(primeira_val).strip().isdigit()
            and df_openpyxl["Bola1"].notna().all()
        ):
            logger.info("Planilha lida com sucesso via openpyxl (%d linhas).", len(df_openpyxl))
            return df_openpyxl
        logger.warning(
            "Leitura via openpyxl apresentou células ausentes; usando parser XML direto."
        )
    except Exception as exc:
        logger.warning("Fallback para parser XML direto após erro no openpyxl: %s", exc)

    df_xml = _ler_planilha_via_xml(xlsx_bytes)
    logger.info("Planilha lida com sucesso via parser XML direto (%d linhas).", len(df_xml))
    return df_xml


def converter_valor_brl(valor: Any) -> float:
    """Converte valores monetários em formato brasileiro para `float`.

    Exemplos:
        "R$1.714.650,23" -> 1714650.23
        "R$0,00"         -> 0.0
        None / ""        -> 0.0
        39158.92         -> 39158.92
    """
    if valor is None or (isinstance(valor, float) and np.isnan(valor)):
        return 0.0
    if isinstance(valor, (int, float)):
        return float(valor)

    texto = str(valor).strip()
    if not texto or texto == "-":
        return 0.0

    # Remove símbolo monetário, espaços e separador de milhar antes de trocar vírgula por ponto.
    limpo = (
        texto.replace("R$", "")
        .replace(" ", "")
        .replace("\xa0", "")
        .replace(".", "")
        .replace(",", ".")
    )
    try:
        return float(limpo)
    except ValueError:
        return 0.0


def _normalizar_texto_opcional(valor: Any) -> str:
    """Converte valores nulos em string vazia e remove espaços excedentes."""
    if valor is None or (isinstance(valor, float) and np.isnan(valor)):
        return ""
    return re.sub(r"\s+", " ", str(valor)).strip()


def _converter_concurso_api_para_linha(payload: dict[str, Any]) -> dict[str, Any]:
    """Converte o JSON da API `/api/megasena/{n}` para o mesmo schema da tabela."""
    dezenas = sorted(int(d) for d in payload["listaDezenas"])

    # Extrai ganhadores e rateios de Sena (6), Quina (5) e Quadra (4).
    rateios: dict[int, tuple[int, float]] = {6: (0, 0.0), 5: (0, 0.0), 4: (0, 0.0)}
    for item in payload.get("listaRateioPremio") or []:
        desc = str(item.get("descricaoFaixa", "")).lower()
        qtd = int(item.get("numeroDeGanhadores", 0) or 0)
        val = float(item.get("valorPremio", 0.0) or 0.0)
        if "6" in desc or item.get("faixa") == 1:
            rateios[6] = (qtd, val)
        elif "5" in desc or item.get("faixa") == 2:
            rateios[5] = (qtd, val)
        elif "4" in desc or item.get("faixa") == 3:
            rateios[4] = (qtd, val)

    # Reconstrói o texto de municípios/UFs no padrão da planilha oficial.
    municipios_fmt: list[str] = []
    for loc in payload.get("listaMunicipioUFGanhadores") or []:
        cidade = _normalizar_texto_opcional(loc.get("municipio"))
        uf = _normalizar_texto_opcional(loc.get("uf")).upper()
        if cidade and uf:
            municipios_fmt.append(f"{cidade}/{uf}")
        elif uf:
            municipios_fmt.append(uf)

    return {
        "concurso": int(payload["numero"]),
        "data_sorteio": pd.to_datetime(payload["dataApuracao"], format="%d/%m/%Y"),
        "bola_1": dezenas[0],
        "bola_2": dezenas[1],
        "bola_3": dezenas[2],
        "bola_4": dezenas[3],
        "bola_5": dezenas[4],
        "bola_6": dezenas[5],
        "ganhadores_sena": rateios[6][0],
        "cidade_uf_bruto": "; ".join(municipios_fmt),
        "rateio_sena": rateios[6][1],
        "ganhadores_quina": rateios[5][0],
        "rateio_quina": rateios[5][1],
        "ganhadores_quadra": rateios[4][0],
        "rateio_quadra": rateios[4][1],
        "acumulado_sena": float(payload.get("valorAcumuladoProximoConcurso", 0.0) or 0.0),
        "arrecadacao_total": float(payload.get("valorArrecadado", 0.0) or 0.0),
        "estimativa_premio": float(payload.get("valorEstimadoProximoConcurso", 0.0) or 0.0),
        "acumulado_mega_virada": float(
            payload.get("valorAcumuladoConcursoEspecial", 0.0) or 0.0
        ),
        "observacao": _normalizar_texto_opcional(payload.get("observacao")),
        "indicador_concurso_especial": int(payload.get("indicadorConcursoEspecial", 0) or 0),
        "fonte_registro": "api_caixa_json",
    }


def _padronizar_dataframe_planilha(df_bruto: pd.DataFrame) -> pd.DataFrame:
    """Renomeia colunas, converte tipos e ordena as 6 dezenas de cada concurso."""
    # Verifica se todas as colunas esperadas da planilha oficial estão presentes.
    faltantes = [c for c in COLUNAS_PLANILHA_OFICIAL if c not in df_bruto.columns]
    if faltantes:
        raise ValueError(
            "A planilha oficial da Caixa mudou de estrutura. Colunas ausentes: "
            + ", ".join(faltantes)
        )

    df = pd.DataFrame(
        {
            "concurso": pd.to_numeric(df_bruto["Concurso"], errors="raise").astype("int64"),
            "data_sorteio": pd.to_datetime(
                df_bruto["Data do Sorteio"].astype(str).str.strip(),
                format="%d/%m/%Y",
                errors="raise",
            ),
            "bola_1": pd.to_numeric(df_bruto["Bola1"], errors="raise").astype("int64"),
            "bola_2": pd.to_numeric(df_bruto["Bola2"], errors="raise").astype("int64"),
            "bola_3": pd.to_numeric(df_bruto["Bola3"], errors="raise").astype("int64"),
            "bola_4": pd.to_numeric(df_bruto["Bola4"], errors="raise").astype("int64"),
            "bola_5": pd.to_numeric(df_bruto["Bola5"], errors="raise").astype("int64"),
            "bola_6": pd.to_numeric(df_bruto["Bola6"], errors="raise").astype("int64"),
            "ganhadores_sena": pd.to_numeric(
                df_bruto["Ganhadores 6 acertos"], errors="coerce"
            )
            .fillna(0)
            .astype("int64"),
            "cidade_uf_bruto": df_bruto["Cidade / UF"].apply(_normalizar_texto_opcional),
            "rateio_sena": df_bruto["Rateio 6 acertos"].apply(converter_valor_brl),
            "ganhadores_quina": pd.to_numeric(
                df_bruto["Ganhadores 5 acertos"], errors="coerce"
            )
            .fillna(0)
            .astype("int64"),
            "rateio_quina": df_bruto["Rateio 5 acertos"].apply(converter_valor_brl),
            "ganhadores_quadra": pd.to_numeric(
                df_bruto["Ganhadores 4 acertos"], errors="coerce"
            )
            .fillna(0)
            .astype("int64"),
            "rateio_quadra": df_bruto["Rateio 4 acertos"].apply(converter_valor_brl),
            "acumulado_sena": df_bruto["Acumulado 6 acertos"].apply(converter_valor_brl),
            "arrecadacao_total": df_bruto["Arrecadação Total"].apply(converter_valor_brl),
            "estimativa_premio": df_bruto["Estimativa prêmio"].apply(converter_valor_brl),
            "acumulado_mega_virada": df_bruto[
                "Acumulado Sorteio Especial Mega da Virada"
            ].apply(converter_valor_brl),
            "observacao": df_bruto["Observação"].apply(_normalizar_texto_opcional),
            # Na planilha histórica não há esta flag; ela vem da API JSON quando aplicável.
            "indicador_concurso_especial": 0,
            "fonte_registro": "planilha_oficial_caixa",
        }
    )
    return df


def integrar_concursos_incrementais(
    df: pd.DataFrame,
    concursos_incrementais: list[dict[str, Any]] | None,
) -> pd.DataFrame:
    """Mescla concursos mais novos vindos da API JSON sem duplicar registros."""
    if not concursos_incrementais:
        return df

    linhas_novas = [_converter_concurso_api_para_linha(item) for item in concursos_incrementais]
    df_novos = pd.DataFrame(linhas_novas)
    combinado = pd.concat([df, df_novos], ignore_index=True)
    # Em caso de sobreposição, priorizamos o registro mais recente da lista.
    combinado = combinado.drop_duplicates(subset=["concurso"], keep="last")
    return combinado


def classificar_mega_virada(df: pd.DataFrame) -> pd.DataFrame:
    """Identifica corretamente todas as edições da Mega da Virada e seu ano.

    Regra auditada com dados reais da Caixa:
    - Sorteios em 31/12 a partir de 2009 (a primeira edição foi o concurso 1140).
    - Sorteios em 01/01 a partir de 2010 (cobre o concurso 2955, edição 2025,
      registrado pela Caixa em 01/01/2026).
    - Ou qualquer registro explicitamente marcado pela API com
      `indicador_concurso_especial == 2`.
    """
    out = df.copy()
    ano = out["data_sorteio"].dt.year
    mes = out["data_sorteio"].dt.month
    dia = out["data_sorteio"].dt.day
    indicador = out.get("indicador_concurso_especial", pd.Series(0, index=out.index)).fillna(0)

    cond_dez31 = (ano >= MEGA_VIRADA_ANO_INICIO) & (mes == 12) & (dia == 31)
    cond_jan01 = (ano >= MEGA_VIRADA_ANO_INICIO + 1) & (mes == 1) & (dia == 1)
    cond_api = indicador == 2

    out["is_mega_virada"] = (cond_dez31 | cond_jan01 | cond_api).astype(bool)

    # Atribui a edição correta (ex.: concurso de 01/01/2026 pertence à edição 2025).
    ano_edicao = np.where(
        out["is_mega_virada"],
        np.where((mes == 1) & (dia == 1), ano - 1, ano),
        np.nan,
    )
    out["ano_edicao_virada"] = pd.Series(ano_edicao, index=out.index).astype("Int64")
    return out


def enriquecer_features_estatisticas(df: pd.DataFrame) -> pd.DataFrame:
    """Ordena dezenas e cria colunas analíticas prontas para o dashboard."""
    out = df.sort_values("concurso").reset_index(drop=True).copy()

    col_bolas = ["bola_1", "bola_2", "bola_3", "bola_4", "bola_5", "bola_6"]
    # Garante ordem crescente das 6 dezenas em cada linha usando NumPy vetorizado.
    matriz_ordenada = np.sort(out[col_bolas].to_numpy(dtype=np.int64), axis=1)
    for idx, col in enumerate(col_bolas):
        out[col] = matriz_ordenada[:, idx]

    # Atributos de calendário em português.
    out["ano"] = out["data_sorteio"].dt.year.astype("int64")
    out["mes"] = out["data_sorteio"].dt.month.astype("int64")
    out["dia"] = out["data_sorteio"].dt.day.astype("int64")
    out["nome_mes"] = out["mes"].map(MESES_PT)
    out["dia_semana"] = out["data_sorteio"].dt.day_of_week.map(DIAS_SEMANA_PT)

    # Métricas financeiras e de resultado.
    out["acumulou"] = out["ganhadores_sena"] == 0
    out["premio_total_sena"] = out["ganhadores_sena"] * out["rateio_sena"]
    out["dezenas_fmt"] = [
        " - ".join(f"{int(n):02d}" for n in linha) for linha in matriz_ordenada
    ]

    # Métricas matemáticas úteis para a aba estatística.
    out["qtd_pares"] = np.sum(matriz_ordenada % 2 == 0, axis=1).astype("int64")
    out["qtd_impares"] = (6 - out["qtd_pares"]).astype("int64")
    out["soma_dezenas"] = np.sum(matriz_ordenada, axis=1).astype("int64")
    out["amplitude"] = (matriz_ordenada[:, -1] - matriz_ordenada[:, 0]).astype("int64")
    # Conta quantos pares de números consecutivos existem no sorteio (ex.: 14 e 15).
    out["qtd_consecutivas"] = np.sum(np.diff(matriz_ordenada, axis=1) == 1, axis=1).astype(
        "int64"
    )

    out = classificar_mega_virada(out)
    return out


def _classificar_localidade(token: str) -> tuple[str, str, str]:
    """Extrai `(uf, cidade, origem_registro)` de um fragmento de `Cidade / UF`.

    Formatos conhecidos na base histórica da Caixa:
    - `"PR"` -> UF isolada (comum em concursos mais antigos)
    - `"CAMPO GRANDE/MS"` -> cidade e UF
    - `"CANAL ELETRONICO"` ou `"CANAL ELETRÔNICO"` -> aposta online sem UF física
    - Texto fora do padrão -> marcado explicitamente como `"INDEFINIDA"`
    """
    limpo = _normalizar_texto_opcional(token)
    if not limpo:
        return "NAO_INFORMADA", "", "vazio"

    upper = limpo.upper()
    if "CANAL" in upper and "ELETR" in upper:
        return "CANAL_ELETRONICO", "Canal Eletrônico", "canal_eletronico"

    if "/" in limpo:
        cidade_parte, uf_parte = limpo.rsplit("/", 1)
        uf_limpa = uf_parte.strip().upper()
        if uf_limpa in UFS_VALIDAS:
            return uf_limpa, cidade_parte.strip().title(), "cidade_uf"
        # Caso raro como "BRASIL/XX" ou formatação irregular com barra.
        if uf_limpa == "XX":
            return "CANAL_ELETRONICO", "Canal Eletrônico", "canal_eletronico"

    if upper in UFS_VALIDAS:
        return upper, "", "apenas_uf"

    return "INDEFINIDA", limpo, "nao_padronizado"


def construir_tabela_uf_ganhadores(df: pd.DataFrame) -> pd.DataFrame:
    """Cria tabela normalizada de ocorrências de localidades/UFs premiadas na Sena.

    Importante para análise honesta:
    A planilha oficial lista localidades que tiveram ganhadores em cada concurso,
    não necessariamente o número exato de bilhetes por cidade em concursos antigos.
    Por isso, cada linha representa uma ocorrência de localidade/UF registrada
    pela Caixa em um concurso com ganhadores na Sena.
    """
    df_com_ganhador = df[df["ganhadores_sena"] > 0]
    linhas: list[dict[str, Any]] = []

    for row in df_com_ganhador.itertuples(index=False):
        bruto = str(row.cidade_uf_bruto or "").strip()
        if not bruto:
            linhas.append(
                {
                    "concurso": int(row.concurso),
                    "data_sorteio": row.data_sorteio,
                    "ano": int(row.ano),
                    "mes": int(row.mes),
                    "is_mega_virada": bool(row.is_mega_virada),
                    "uf": "NAO_INFORMADA",
                    "cidade": "",
                    "origem_registro": "vazio",
                }
            )
            continue

        # Separa múltiplas cidades/UFs delimitadas por ponto e vírgula ou quebra de linha.
        partes = [p.strip() for p in re.split(r"[;\n]+", bruto) if p.strip()]
        for parte in partes:
            uf, cidade, origem = _classificar_localidade(parte)
            linhas.append(
                {
                    "concurso": int(row.concurso),
                    "data_sorteio": row.data_sorteio,
                    "ano": int(row.ano),
                    "mes": int(row.mes),
                    "is_mega_virada": bool(row.is_mega_virada),
                    "uf": uf,
                    "cidade": cidade,
                    "origem_registro": origem,
                }
            )

    colunas = [
        "concurso",
        "data_sorteio",
        "ano",
        "mes",
        "is_mega_virada",
        "uf",
        "cidade",
        "origem_registro",
    ]
    return pd.DataFrame(linhas, columns=colunas)


def processar_base_completa(
    xlsx_bytes: bytes,
    concursos_incrementais: list[dict[str, Any]] | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Orquestra leitura, padronização, enriquecimento e tabela auxiliar de UFs."""
    df_bruto = ler_planilha_caixa(xlsx_bytes)
    df_padrao = _padronizar_dataframe_planilha(df_bruto)
    df_combinado = integrar_concursos_incrementais(df_padrao, concursos_incrementais)
    df_sorteios = enriquecer_features_estatisticas(df_combinado)
    df_uf = construir_tabela_uf_ganhadores(df_sorteios)
    return df_sorteios, df_uf
