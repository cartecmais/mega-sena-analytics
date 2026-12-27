"""Aplicativo web interativo Mega-Sena Analytics (Streamlit + Plotly).

Por que este app não faz scraping nem chama a API da Caixa em tempo real?
Em produção, consultar o site de terceiros a cada abertura de página deixaria
o app lento e vulnerável a bloqueios (HTTP 429) ou quedas da fonte. Aqui, o
aplicativo lê exclusivamente arquivos Parquet já validados em `data/processed/`,
armazenados em cache com `@st.cache_data`. A atualização fica desacoplada no
pipeline (`src/pipeline.py`), executado de forma agendada pelo GitHub Actions.
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.analytics import (
    SOMA_MEDIA_TEORICA,
    calcular_distribuicao_pares_impares,
    calcular_estatisticas_soma,
    calcular_frequencia_e_atraso,
    calcular_qui_quadrado_por_periodos,
    calcular_validacao_fora_da_amostra,
    conferir_palpite,
    executar_simulacao_walk_forward,
    executar_teste_qui_quadrado,
    filtrar_concursos,
    gerar_surpresinha,
    resumo_canal_aposta,
    resumo_estados_ganhadores,
    resumo_financeiro_anual,
    resumo_mega_virada,
)
from src.config import (
    MANUAL_TECNICO_PATH,
    MAX_DEZENA,
    MESES_PT,
    METADATA_PATH,
    MIN_DEZENA,
    PARQUET_PATH,
    QTD_DEZENAS,
    UF_PARQUET_PATH,
)

# Paleta visual sóbria inspirada nas cores institucionais da Mega-Sena.
COR_PRIMARIA = "#00875F"
COR_SECUNDARIA = "#0F766E"
COR_DESTAQUE = "#D97706"
COR_ALERTA = "#B91C1C"
COR_NEUTRA = "#64748B"
COR_TEXTO_GRAFICO = "#6E7F96"
COR_GRADE_GRAFICO = "rgba(148, 163, 184, 0.28)"


st.set_page_config(
    page_title="Mega-Sena Analytics",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# CSS enxuto para melhorar leitura em celular (público principal do LinkedIn)
# e renderizar as bolinhas sorteadas na aba de consulta por concurso.
st.markdown(
    """
    <style>
        .main-banner {
            background: linear-gradient(135deg, #065F46 0%, #00875F 60%, #0F766E 100%);
            color: #FFFFFF;
            padding: 1.15rem 1.4rem;
            border-radius: 12px;
            margin-bottom: 1rem;
        }
        .main-banner h1 {
            margin: 0 0 0.25rem 0;
            font-size: 1.75rem;
            line-height: 1.2;
            color: #FFFFFF;
        }
        .main-banner p {
            margin: 0;
            font-size: 0.95rem;
            color: #E2F8F0;
        }
        .banner-meta {
            margin-top: 0.55rem;
            font-size: 0.8rem;
            color: #D1FAE5;
            opacity: 0.92;
        }
        .banner-meta a {
            color: #FFFFFF;
            text-decoration: underline;
            text-underline-offset: 2px;
            font-weight: 500;
        }
        .next-draw-box {
            background: #FFFFFF;
            border: 1px solid #CBD5E1;
            border-left: 5px solid #D97706;
            border-radius: 8px;
            padding: 0.75rem 1rem;
            margin-bottom: 1rem;
            font-size: 0.92rem;
            color: #0F172A;
        }
        .balls-row {
            display: flex;
            flex-wrap: wrap;
            gap: 0.6rem;
            margin: 0.75rem 0 1rem 0;
        }
        .mega-ball {
            width: 48px;
            height: 48px;
            border-radius: 50%;
            background: #00875F;
            color: #FFFFFF;
            font-weight: 700;
            font-size: 1.15rem;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            box-shadow: 0 2px 6px rgba(0, 0, 0, 0.14);
        }
        .mega-ball.virada {
            background: #B45309;
        }
        .top-balls-container {
            container-type: inline-size;
            width: 100%;
        }
        .top-balls-wrap {
            display: grid;
            grid-template-columns: repeat(12, minmax(0, 1fr));
            gap: 0.25rem;
            align-items: start;
            margin: 0.35rem 0 0.45rem 0;
            width: 100%;
        }
        .top-ball-item {
            display: flex;
            flex-direction: column;
            align-items: center;
            gap: 0.18rem;
            min-width: 0;
        }
        .top-ball-circle {
            width: clamp(28px, 7.2cqi, 44px);
            height: clamp(28px, 7.2cqi, 44px);
            border-radius: 50%;
            background: #00875F;
            color: #FFFFFF;
            font-weight: 700;
            font-size: clamp(0.8rem, 2.4cqi, 1.02rem);
            display: inline-flex;
            align-items: center;
            justify-content: center;
            box-shadow: 0 2px 5px rgba(0, 0, 0, 0.14);
        }
        .top-ball-circle.virada {
            background: #B45309;
        }
        .top-ball-circle.menos {
            background: #475569;
        }
        .top-ball-count {
            font-size: clamp(0.66rem, 1.65cqi, 0.75rem);
            color: #475569;
            font-weight: 600;
            line-height: 1.1;
            white-space: nowrap;
        }
        @container (max-width: 390px) {
            .top-balls-wrap {
                grid-template-columns: repeat(6, minmax(0, 1fr));
                gap: 0.45rem 0.3rem;
            }
            .top-ball-circle {
                width: 40px;
                height: 40px;
                font-size: 0.95rem;
            }
            .top-ball-count {
                font-size: 0.74rem;
            }
        }
        .soft-note {
            background: #F1F5F9;
            border-left: 4px solid #64748B;
            padding: 0.65rem 0.9rem;
            border-radius: 6px;
            font-size: 0.88rem;
            color: #334155;
        }
        .warn-callout {
            background: #FFFBEB;
            border: 1px solid #FCD34D;
            border-left: 5px solid #D97706;
            padding: 0.85rem 1.05rem;
            border-radius: 8px;
            font-size: 0.93rem;
            color: #78350F;
            margin: 0.6rem 0 1rem 0;
        }
        .author-card {
            background: #FFFFFF;
            border: 1px solid #CBD5E1;
            border-radius: 10px;
            padding: 1rem 1.2rem;
            margin-bottom: 0.75rem;
        }
        .author-links a {
            display: inline-block;
            margin-right: 0.75rem;
            margin-top: 0.45rem;
            padding: 0.32rem 0.75rem;
            border-radius: 6px;
            font-size: 0.86rem;
            font-weight: 600;
            text-decoration: none;
            background: #00875F;
            color: #FFFFFF;
        }
        .author-links a.secondary {
            background: #0F172A;
            color: #FFFFFF;
        }
        .guide-box {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-left: 4px solid #00875F;
            border-radius: 8px;
            padding: 0.95rem 1.1rem;
            font-size: 0.9rem;
            color: #1E293B;
            line-height: 1.5;
            margin-top: 2.2rem;
        }
        /* Estilo preenchido para o seletor de corte cronologico (Streamlit 1.69: stButtonGroup) */
        div[data-testid="stButtonGroup"] button {
            background-color: #E2E8F0 !important;
            color: #0F172A !important;
            border: 1px solid #CBD5E1 !important;
            font-weight: 500 !important;
            transition: background-color 0.15s ease, color 0.15s ease !important;
        }
        div[data-testid="stButtonGroup"] button:hover {
            background-color: #CBD5E1 !important;
        }
        div[data-testid="stButtonGroup"] button[aria-checked="true"] {
            background-color: #00875F !important;
            color: #FFFFFF !important;
            border-color: #00875F !important;
            font-weight: 600 !important;
        }
        div[data-testid="stButtonGroup"] button[aria-checked="true"] * {
            color: #FFFFFF !important;
        }
        /* No celular, o Streamlit empilha as colunas verticalmente automaticamente;
           ajustamos apenas espacamentos e fontes para manter leitura confortavel. */
        @media (max-width: 768px) {
            .main-banner {
                padding: 0.9rem 1rem;
            }
            .main-banner h1 {
                font-size: 1.35rem;
            }
            .main-banner p {
                font-size: 0.86rem;
            }
            .guide-box {
                margin-top: 0.5rem;
            }
        }
    </style>
    """,
    unsafe_allow_html=True,
)


def formatar_brl(valor: float | None, compacto: bool = False) -> str:
    """Formata valores monetários no padrão brasileiro sem depender do locale do SO."""
    if valor is None or pd.isna(valor):
        return "N/D"
    num = float(valor)
    if compacto:
        if num >= 1_000_000_000:
            return f"R$ {num / 1_000_000_000:,.2f} bi".replace(",", "X").replace(".", ",").replace("X", ".")
        if num >= 1_000_000:
            return f"R$ {num / 1_000_000:,.2f} mi".replace(",", "X").replace(".", ",").replace("X", ".")
        if num >= 1_000:
            return f"R$ {num / 1_000:,.1f} mil".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {num:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def formatar_inteiro(valor: int | float) -> str:
    """Formata inteiros com ponto como separador de milhar."""
    return f"{int(valor):,}".replace(",", ".")


@st.cache_data(show_spinner=False)
def carregar_dados() -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Carrega os arquivos processados em cache de memória para abertura instantânea."""
    if not PARQUET_PATH.exists() or not METADATA_PATH.exists():
        st.error(
            "Base de dados não encontrada em `data/processed/`. "
            "Execute `python -m src.pipeline` antes de abrir o aplicativo."
        )
        st.stop()

    df_sorteios = pd.read_parquet(PARQUET_PATH)
    df_sorteios["data_sorteio"] = pd.to_datetime(df_sorteios["data_sorteio"])

    if UF_PARQUET_PATH.exists():
        df_uf = pd.read_parquet(UF_PARQUET_PATH)
        df_uf["data_sorteio"] = pd.to_datetime(df_uf["data_sorteio"])
    else:
        df_uf = pd.DataFrame(columns=["concurso", "uf", "cidade", "origem_registro"])

    metadata = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    return df_sorteios, df_uf, metadata


@st.cache_data(show_spinner=False)
def carregar_manual_tecnico() -> dict[str, Any]:
    """Lê `MANUAL_TECNICO.md` como fonte única de verdade para modal e aba.

    Separamos seções principais (`##`) e termos individuais (`###`) para permitir
    navegação organizada e busca instantânea sem duplicar texto dentro do código.
    """
    if not MANUAL_TECNICO_PATH.exists():
        return {"raw": "", "secoes": [], "termos": []}

    texto = MANUAL_TECNICO_PATH.read_text(encoding="utf-8")
    secoes: list[tuple[str, str]] = []
    termos: list[tuple[str, str, str]] = []

    secao_atual = ""
    linhas_secao: list[str] = []
    termo_atual = ""
    linhas_termo: list[str] = []

    def fechar_termo() -> None:
        nonlocal termo_atual, linhas_termo
        if termo_atual:
            termos.append((secao_atual, termo_atual, "\n".join(linhas_termo).strip()))
            termo_atual = ""
            linhas_termo = []

    def fechar_secao() -> None:
        nonlocal secao_atual, linhas_secao
        fechar_termo()
        if secao_atual:
            secoes.append((secao_atual, "\n".join(linhas_secao).strip()))
            secao_atual = ""
            linhas_secao = []

    for linha in texto.splitlines():
        if linha.startswith("## "):
            fechar_secao()
            secao_atual = linha[3:].strip()
        elif secao_atual:
            linhas_secao.append(linha)
            if linha.startswith("### "):
                fechar_termo()
                termo_atual = linha[4:].strip()
            elif termo_atual:
                linhas_termo.append(linha)

    fechar_secao()
    return {"raw": texto, "secoes": secoes, "termos": termos}


def _filtrar_termos_manual(
    termos: list[tuple[str, str, str]],
    consulta: str,
) -> list[tuple[str, str, str]]:
    """Busca simples (sem diferenciar maiúsculas/minúsculas) em títulos e definições."""
    alvo = consulta.strip().lower()
    if not alvo:
        return termos
    return [
        (secao, titulo, corpo)
        for secao, titulo, corpo in termos
        if alvo in titulo.lower() or alvo in corpo.lower() or alvo in secao.lower()
    ]


@st.dialog("Manual Técnico e Glossário Rápido", width="large")
def abrir_modal_manual(manual: dict[str, Any]) -> None:
    """Modal de consulta rápida aberto pela barra lateral sem perder os filtros."""
    st.caption(
        "Consulte o significado de qualquer métrica, coluna ou filtro sem sair da aba atual. "
        "Para ver a tabela completa e baixar o arquivo, acesse a aba **Manual Técnico & Glossário**."
    )
    busca = st.text_input(
        "Buscar termo (ex.: p-valor, atraso, Spearman, UF, 2955)",
        key="modal_manual_busca",
        placeholder="Digite uma palavra-chave...",
    )

    termos = manual.get("termos", [])
    if busca.strip():
        encontrados = _filtrar_termos_manual(termos, busca)
        if not encontrados:
            st.info("Nenhum termo encontrado com essa busca. Tente outra palavra-chave.")
        else:
            st.caption(f"{len(encontrados)} resultado(s) encontrado(s):")
            for secao, titulo, corpo in encontrados:
                with st.expander(f"{titulo}  ({secao})", expanded=True):
                    st.markdown(corpo)
    else:
        categoria = st.radio(
            "Escolha o que consultar:",
            options=[
                "Glossário estatístico",
                "Dicionário de campos",
                "Guia de uso",
            ],
            horizontal=True,
            key="modal_manual_cat",
        )
        prefixo_mapa = {
            "Glossário estatístico": "3.",
            "Dicionário de campos": "2.",
            "Guia de uso": "1.",
        }
        prefixo = prefixo_mapa[categoria]
        selecionados = [t for t in termos if t[0].startswith(prefixo)]
        for idx, (_, titulo, corpo) in enumerate(selecionados):
            with st.expander(titulo, expanded=(idx < 2)):
                st.markdown(corpo)


def _tabela_referencia_rapida() -> pd.DataFrame:
    """Resumo direto dos 10 termos mais consultados por quem não é de estatística."""
    return pd.DataFrame(
        [
            ("Atraso no recorte", "Concursos sem sair dentro do filtro ativo", "0 = saiu no último concurso do filtro."),
            ("Atraso geral", "Concursos sem sair em toda a história (1996+)", "Não aumenta a chance no próximo sorteio."),
            ("Desvio da média", "Diferença entre vezes sorteadas e média esperada", "Positivo = acima da média; negativo = abaixo."),
            ("Qui-Quadrado (χ²)", "Afastamento total das 60 dezenas do equilíbrio", "Quanto menor, mais próximo do esperado."),
            ("p-valor clássico", "Chance de ver esse desvio só por acaso", "p >= 0,05 = acaso; p < 0,05 = desvio na amostra."),
            ("p-valor corrigido", "Versão mais rigorosa (sorteio sem reposição)", "Multiplica χ² por 59/54 antes do cálculo."),
            ("Status (blocos)", "Etiqueta rápida do bloco histórico", "Usa o corte p = 0,05 do teste clássico (Uniforme ou Desvio)."),
            ("Correlação Spearman", "Compara o ranking entre passado e futuro no corte escolhido", "Perto de 0 = passado não previu o futuro."),
            ("Walk-Forward", "Simula apostas passo a passo usando só o histórico anterior", "Média próxima de 0,60 = mesmo desempenho do acaso."),
            ("Hipergeométrica", "Chance teórica exata de pares e ímpares", "3P/3I lidera naturalmente (32,93%)."),
            ("Valores nominais", "Reais sem correção por inflação (IPCA)", "Reflete o valor pago na data do sorteio."),
        ],
        columns=["Métrica / Campo", "Tradução simples", "Como ler na prática"],
    )


def limpar_filtros(ano_min: int, ano_max: int) -> None:
    """Restaura os filtros da barra lateral para o histórico completo."""
    st.session_state["filtro_virada"] = False
    st.session_state["filtro_anos"] = (ano_min, ano_max)
    st.session_state["filtro_meses"] = []
    st.session_state["filtro_status"] = "Todos"


def renderizar_bolinhas(dezenas: list[int], eh_virada: bool = False) -> None:
    """Exibe as 6 dezenas sorteadas em estilo visual de volante."""
    classe = "mega-ball virada" if eh_virada else "mega-ball"
    itens = "".join(f'<span class="{classe}">{int(n):02d}</span>' for n in dezenas)
    st.markdown(f'<div class="balls-row">{itens}</div>', unsafe_allow_html=True)


def renderizar_top_bolinhas(
    df_top: pd.DataFrame,
    eh_virada: bool = False,
    variante: str = "mais",
) -> None:
    """Exibe as dezenas mais ou menos sorteadas em bolinhas ordenadas com contagem abaixo."""
    if variante == "menos":
        classe = "top-ball-circle menos"
    elif eh_virada:
        classe = "top-ball-circle virada"
    else:
        classe = "top-ball-circle"
    itens = "".join(
        (
            '<div class="top-ball-item">'
            f'<span class="{classe}">{row.dezena_fmt}</span>'
            f'<span class="top-ball-count">{int(row.frequencia)}x</span>'
            '</div>'
        )
        for row in df_top.itertuples(index=False)
    )
    st.markdown(
        f'<div class="top-balls-container"><div class="top-balls-wrap">{itens}</div></div>',
        unsafe_allow_html=True,
    )


def _aplicar_estilo_grafico(fig: go.Figure) -> go.Figure:
    """Padroniza contraste dos gráficos Plotly para leitura em modo claro e modo escuro móvel.

    Navegadores móveis com modo escuro forçado invertem o fundo HTML mas não recoloram
    textos internos de SVGs. Usar cinza-ardósia equilibrado (#6E7F96), texto branco dentro
    das barras coloridas e fundo transparente garante legibilidade nos dois modos.
    """
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=COR_TEXTO_GRAFICO, size=12),
        legend=dict(font=dict(color=COR_TEXTO_GRAFICO)),
        hoverlabel=dict(
            bgcolor="#0F172A",
            bordercolor="#334155",
            font=dict(color="#F8FAFC"),
        ),
    )
    fig.update_xaxes(
        automargin=True,
        tickfont=dict(color=COR_TEXTO_GRAFICO),
        title_font=dict(color=COR_TEXTO_GRAFICO),
        title_standoff=10,
        gridcolor=COR_GRADE_GRAFICO,
        zerolinecolor="rgba(148, 163, 184, 0.45)",
    )
    fig.update_yaxes(
        automargin=True,
        tickfont=dict(color=COR_TEXTO_GRAFICO),
        title_font=dict(color=COR_TEXTO_GRAFICO),
        title_standoff=10,
        gridcolor=COR_GRADE_GRAFICO,
        zerolinecolor="rgba(148, 163, 184, 0.45)",
    )
    for trace in fig.data:
        if getattr(trace, "type", None) == "bar":
            trace.update(
                insidetextfont=dict(color="#FFFFFF"),
                outsidetextfont=dict(color=COR_TEXTO_GRAFICO),
            )
    if fig.layout.annotations:
        for ann in fig.layout.annotations:
            if not (ann.font and ann.font.color):
                ann.font = dict(color=COR_TEXTO_GRAFICO, size=12)
    return fig


def main() -> None:
    df_completo, df_uf, metadata = carregar_dados()
    manual = carregar_manual_tecnico()

    ano_min = int(df_completo["ano"].min())
    ano_max = int(df_completo["ano"].max())
    ultimo_concurso = int(df_completo["concurso"].max())
    data_ultimo = df_completo.loc[df_completo["concurso"] == ultimo_concurso, "data_sorteio"].iloc[0]

    # Inicializa chaves do session_state apenas na primeira carga.
    st.session_state.setdefault("filtro_virada", False)
    st.session_state.setdefault("filtro_anos", (ano_min, ano_max))
    st.session_state.setdefault("filtro_meses", [])
    st.session_state.setdefault("filtro_status", "Todos")
    st.session_state.setdefault("palpite_usuario", [4, 10, 23, 33, 42, 53])

    # ------------------------------------------------------------------
    # Barra lateral: filtros globais aplicados às abas analíticas.
    # ------------------------------------------------------------------
    with st.sidebar:
        st.header("Filtros da Análise")

        apenas_virada = st.toggle(
            "Apenas Mega da Virada",
            key="filtro_virada",
            help=(
                "Seleciona apenas as edições especiais desde 2009, "
                "incluindo o concurso 2955 (edição 2025, registrado em 01/01/2026)."
            ),
        )

        # Ajusta o limite mínimo quando o filtro de Mega da Virada está ligado.
        ano_inicio_sel, ano_fim_sel = st.slider(
            "Intervalo de anos (ou ano único)",
            min_value=ano_min,
            max_value=ano_max,
            key="filtro_anos",
            help="Arraste os dois controles para o mesmo ano se quiser analisar um único ano.",
        )

        opcoes_meses = list(MESES_PT.keys())
        meses_sel = st.multiselect(
            "Meses específicos",
            options=opcoes_meses,
            format_func=lambda m: MESES_PT[m],
            key="filtro_meses",
            placeholder="Todos os meses",
            help="Deixe vazio para considerar os 12 meses.",
        )

        status_sel = st.selectbox(
            "Situação da Sena",
            options=["Todos", "Apenas com ganhador", "Apenas acumulados"],
            key="filtro_status",
        )

        st.button(
            "Limpar filtros",
            on_click=limpar_filtros,
            args=(ano_min, ano_max),
            use_container_width=True,
        )

        st.divider()
        st.caption(
            f"**Fonte:** {metadata.get('fonte_oficial', 'Caixa Econômica Federal')}\n\n"
            f"**Base:** concursos 1 a {formatar_inteiro(ultimo_concurso)} "
            f"(até {data_ultimo.strftime('%d/%m/%Y')})\n\n"
            f"**Última execução do pipeline (UTC):** {metadata.get('atualizado_em_utc', 'N/D')}\n\n"
            f"**Qualidade de dados:** "
            f"{'Aprovada' if metadata.get('quality_report', {}).get('aprovado') else 'Revisar'}"
        )

        if st.button(
            "Abrir Manual e Glossário",
            use_container_width=True,
            help="Traduz métricas, siglas e colunas em linguagem simples sem sair da aba atual.",
        ):
            abrir_modal_manual(manual)

    # ------------------------------------------------------------------
    # Cabeçalho principal e destaque do próximo concurso.
    # ------------------------------------------------------------------
    st.markdown(
        f"""
        <div class="main-banner">
            <h1>Mega-Sena Analytics</h1>
            <p>
                Dados oficiais da Caixa Econômica Federal ({formatar_inteiro(len(df_completo))} concursos
                de 1996 a {data_ultimo.strftime('%Y')}), com foco na Mega da Virada, qualidade de dados
                automatizada e teste estatístico para separar curiosidade de falácia do apostador.
            </p>
            <div class="banner-meta">
                Por Carlos Rodrigues de Melo
                (<a href="https://www.linkedin.com/in/rcarlosmelo/" target="_blank">LinkedIn</a> ·
                <a href="https://github.com/cartecmais/mega-sena-analytics" target="_blank">GitHub</a>)
                · Projeto educacional e analítico. Não constitui recomendação de apostas.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    prox_concurso = metadata.get("proximo_concurso")
    prox_data = metadata.get("data_proximo_concurso")
    prox_estimativa = metadata.get("estimativa_proximo_premio")
    if prox_concurso and prox_estimativa:
        st.markdown(
            f"""
            <div class="next-draw-box">
                <strong>Próximo concurso oficial (API Caixa):</strong>
                Concurso <strong>{formatar_inteiro(prox_concurso)}</strong>
                {f' previsto para <strong>{prox_data}</strong>' if prox_data else ''}
                | Estimativa de prêmio: <strong>{formatar_brl(prox_estimativa)}</strong>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Aplica os filtros ativos.
    df_filtrado = filtrar_concursos(
        df=df_completo,
        ano_inicio=ano_inicio_sel,
        ano_fim=ano_fim_sel,
        meses=meses_sel,
        apenas_mega_virada=apenas_virada,
        status_sena=status_sel,
    )

    # Descreve claramente o recorte ativo logo acima das abas.
    partes_recorte = [f"Anos: {ano_inicio_sel} a {ano_fim_sel}" if ano_inicio_sel != ano_fim_sel else f"Ano: {ano_inicio_sel}"]
    if apenas_virada:
        partes_recorte.append("Somente Mega da Virada")
    if meses_sel:
        partes_recorte.append("Meses: " + ", ".join(MESES_PT[m][:3] for m in sorted(meses_sel)))
    if status_sel != "Todos":
        partes_recorte.append(status_sel)

    st.caption(
        f"Recorte ativo: **{' | '.join(partes_recorte)}** "
        f"({formatar_inteiro(len(df_filtrado))} concurso(s) encontrado(s))"
    )

    # ------------------------------------------------------------------
    # Abas principais do dashboard.
    # ------------------------------------------------------------------
    tab_freq, tab_conf, tab_virada, tab_math, tab_busca, tab_sobre, tab_manual = st.tabs(
        [
            "Frequência e Atraso",
            "Consulte seu Palpite",
            "Mega da Virada & Financeiro",
            "A Matemática por Trás",
            "Consultar Concurso",
            "Sobre o Projeto",
            "Manual Técnico & Glossário",
        ]
    )

    # ==================================================================
    # ABA 1: Sobre o Projeto
    # ==================================================================
    with tab_sobre:
        st.markdown(
            """
            <div class="author-card">
                <div style="font-size: 1.2rem; font-weight: 700; color: #0F172A;">
                    Carlos Rodrigues de Melo
                </div>
                <div style="font-size: 0.93rem; color: #334155; margin-top: 0.25rem;">
                    Formação em Ciência de Dados. Este projeto integra meu portfólio prático em Análise de Dados,
                    Engenharia de Dados, Python e Estatística aplicada.
                </div>
                <div class="author-links">
                    <a href="https://www.linkedin.com/in/rcarlosmelo/" target="_blank">LinkedIn</a>
                    <a href="https://github.com/cartecmais/mega-sena-analytics" target="_blank" class="secondary">GitHub do Projeto</a>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown(
            """
            <div class="warn-callout">
                <strong>Aviso importante:</strong> esta é uma ferramenta exclusivamente <strong>educacional e de estudo analítico</strong>.
                Nenhum número, ranking, gráfico ou teste estatístico aqui exibido representa recomendação de aposta
                ou promessa de previsão de resultados futuros.
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.subheader("Por que este projeto existe")
        st.write(
            "Este projeto nasceu inspirado no meu experimento anterior de web scraping "
            "([mega-sena-scraper](https://github.com/cartecmais/mega-sena-scraper), criado em dezembro de 2025 "
            "no Google Colab para extrair dados de `asloterias.com.br`). Com o tempo, a ideia cresceu além da "
            "coleta web e virou um projeto independente de Análise e Engenharia de Dados, conectado às fontes "
            "oficiais da Caixa Econômica Federal, com validação automática, testes em pytest, CI no GitHub Actions e sincronização oficial desacoplada."
        )
        st.write(
            "A ideia central é equilibrar curiosidade e rigor técnico: o aplicativo permite explorar rankings, atrasos, "
            "palpites e a evolução financeira da Mega da Virada, mas também testa estatisticamente se o histórico ajuda "
            "de verdade a prever sorteios futuros (mostrando com dados por que a falácia do apostador engana)."
        )

        st.markdown("#### O que você encontra em cada aba")
        col_ov1, col_ov2 = st.columns(2)
        with col_ov1:
            st.markdown(
                "- **Frequência e Atraso:** quantas vezes cada dezena saiu no filtro escolhido e há quantos concursos não aparece.\n"
                "- **Consulte seu Palpite:** verifica se um jogo de 6 dezenas já fez Quadra, Quina ou Sena desde 1996.\n"
                "- **Mega da Virada & Financeiro:** arrecadação, prêmios das edições especiais, ranking de estados e canal de aposta."
            )
        with col_ov2:
            st.markdown(
                "- **A Matemática por Trás:** Teste Qui-Quadrado, validação com cortes variáveis, simulação Walk-Forward, pares/ímpares e soma das dezenas.\n"
                "- **Consultar Concurso:** busca direta por número do concurso, tabela dos últimos 100 concursos do recorte e download CSV.\n"
                "- **Manual Técnico & Glossário:** guia para leigos, dicionário de campos e explicação de cada métrica."
            )

        st.divider()
        st.subheader("Transparência técnica")
        st.markdown(
            "- **Descoberta dinâmica da fonte oficial:** o coletor consulta `params.txt` no portal da Caixa para localizar o servidor ativo (`servicebus3`) antes de baixar `MEGA_SENA.xlsx`.\n"
            "- **Qualidade antes da publicação:** os arquivos Parquet em `data/processed/` só são atualizados após aprovação automática em `src/quality.py` (sequência contígua, 6 dezenas únicas de 1 a 60 e consistência da Mega da Virada).\n"
            "- **Execução desacoplada:** o aplicativo lê apenas dados locais em cache, atualizados de forma desacoplada a partir da fonte oficial (IP nacional, devido ao bloqueio HTTP 403 da Caixa em datacenters estrangeiros) e validados por CI no GitHub Actions."
        )

    # ==================================================================
    # ABA 2: Frequência e Atraso
    # ==================================================================
    with tab_freq:
        if df_filtrado.empty:
            st.warning("Nenhum concurso corresponde aos filtros selecionados. Ajuste a barra lateral.")
        else:
            df_freq = calcular_frequencia_e_atraso(df_filtrado, df_completo)
            n_recorte = len(df_filtrado)
            esperado = (n_recorte * QTD_DEZENAS) / MAX_DEZENA

            mais_freq = df_freq.sort_values(["frequencia", "dezena"], ascending=[False, True]).iloc[0]
            menos_freq = df_freq.sort_values(["frequencia", "dezena"], ascending=[True, True]).iloc[0]
            mais_atrasada = df_freq.sort_values(["atraso_geral", "dezena"], ascending=[False, True]).iloc[0]

            c1, c2, c3, c4 = st.columns(4)
            c1.metric(
                "Concursos analisados",
                formatar_inteiro(n_recorte),
                help="Quantidade total de sorteios incluídos conforme os filtros selecionados na barra lateral.",
            )
            c2.metric(
                "Dezena que mais saiu",
                f"Dezena {mais_freq['dezena_fmt']}",
                f"{int(mais_freq['frequencia'])} vezes (média: {esperado:.1f})",
                delta_color="off",
                help="Número com mais aparições dentro do período filtrado. A média esperada se tudo fosse igual é 6 * N / 60.",
            )
            c3.metric(
                "Dezena que menos saiu",
                f"Dezena {menos_freq['dezena_fmt']}",
                f"{int(menos_freq['frequencia'])} vezes (média: {esperado:.1f})",
                delta_color="off",
                help="Número com menos aparições dentro do período filtrado. Variações para cima e para baixo são normais no acaso.",
            )
            c4.metric(
                "Maior tempo sem sair",
                f"Dezena {mais_atrasada['dezena_fmt']}",
                f"{int(mais_atrasada['atraso_geral'])} concursos seguidos",
                delta_color="off",
                help="Número que acumula mais concursos consecutivos sem ser sorteado em todo o histórico oficial (desde 1996).",
            )

            col_top_mais, col_top_menos = st.columns(2, gap="medium")
            with col_top_mais:
                st.markdown("##### Top 12 mais sorteadas (da 1ª para a 12ª)")
                top12_mais = df_freq.sort_values(["frequencia", "dezena"], ascending=[False, True]).head(12)
                renderizar_top_bolinhas(top12_mais, eh_virada=apenas_virada, variante="mais")
            with col_top_menos:
                st.markdown("##### 12 menos sorteadas (da menos sorteada à 12ª)")
                top12_menos = df_freq.sort_values(["frequencia", "dezena"], ascending=[True, True]).head(12)
                renderizar_top_bolinhas(top12_menos, eh_virada=apenas_virada, variante="menos")

            st.caption(
                "Ordenadas por frequência nos concursos filtrados (em caso de empate, menor dezena primeiro). "
                "A diferença entre os extremos é testada estatisticamente na aba A Matemática por Trás."
            )

            st.subheader("Frequência das 60 dezenas nos concursos analisados")
            st.caption(
                "Mostra quantas vezes cada número de 01 a 60 foi sorteado no filtro selecionado. "
                "A linha tracejada laranja indica a média esperada caso todas as bolas saíssem igualmente; "
                "barras mais escuras ficaram acima dessa referência."
            )
            fig_freq = px.bar(
                df_freq,
                x="dezena_fmt",
                y="frequencia",
                color="desvio_da_media",
                color_continuous_scale=["#94A3B8", "#00875F", "#064E3B"],
                labels={
                    "dezena_fmt": "Dezena",
                    "frequencia": "Vezes sorteada",
                    "desvio_da_media": "Desvio da média",
                },
                hover_data={
                    "dezena_fmt": True,
                    "frequencia": True,
                    "percentual_sorteios": True,
                    "desvio_da_media": True,
                    "atraso_geral": True,
                },
            )
            fig_freq.add_hline(
                y=esperado,
                line_dash="dash",
                line_color=COR_DESTAQUE,
                annotation_text=f"Média esperada ({esperado:.1f})",
                annotation_position="top right",
                annotation_font_color=COR_DESTAQUE,
            )
            fig_freq.update_layout(
                xaxis_title="Dezena (01 a 60)",
                yaxis_title="Quantidade de aparições",
                coloraxis_showscale=False,
                height=390,
                margin=dict(l=10, r=10, t=30, b=10),
            )
            st.plotly_chart(_aplicar_estilo_grafico(fig_freq), use_container_width=True, theme=None)

            col_top, col_atraso = st.columns(2)
            with col_top:
                st.subheader("Top 10 dezenas que mais saíram")
                st.caption("As 10 dezenas com maior número de aparições nos concursos filtrados.")
                top10 = df_freq.sort_values(["frequencia", "dezena"], ascending=[False, True]).head(10)
                fig_top = px.bar(
                    top10.sort_values("frequencia"),
                    x="frequencia",
                    y="dezena_fmt",
                    orientation="h",
                    text="frequencia",
                    color_discrete_sequence=[COR_PRIMARIA],
                    labels={"frequencia": "Aparições", "dezena_fmt": "Dezena"},
                )
                fig_top.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10))
                st.plotly_chart(_aplicar_estilo_grafico(fig_top), use_container_width=True, theme=None)

            with col_atraso:
                st.subheader("Top 10 dezenas há mais tempo sem sair")
                st.caption("Quantidade de concursos consecutivos sem aparecer em todo o histórico desde 1996.")
                atraso10 = df_freq.sort_values(["atraso_geral", "dezena"], ascending=[False, True]).head(10)
                fig_atr = px.bar(
                    atraso10.sort_values("atraso_geral"),
                    x="atraso_geral",
                    y="dezena_fmt",
                    orientation="h",
                    text="atraso_geral",
                    color_discrete_sequence=[COR_DESTAQUE],
                    labels={"atraso_geral": "Concursos sem sair", "dezena_fmt": "Dezena"},
                    hover_data={"ultimo_concurso": True, "ultima_data": True},
                )
                fig_atr.update_layout(height=320, margin=dict(l=10, r=10, t=10, b=10))
                st.plotly_chart(_aplicar_estilo_grafico(fig_atr), use_container_width=True, theme=None)

            with st.expander("Ver tabela completa das 60 dezenas"):
                tabela = df_freq[
                    [
                        "dezena_fmt",
                        "frequencia",
                        "percentual_sorteios",
                        "desvio_da_media",
                        "atraso_recorte",
                        "atraso_geral",
                        "ultimo_concurso",
                        "ultima_data",
                    ]
                ].rename(
                    columns={
                        "dezena_fmt": "Dezena",
                        "frequencia": "Frequência",
                        "percentual_sorteios": "% dos sorteios",
                        "desvio_da_media": "Desvio da média",
                        "atraso_recorte": "Atraso no recorte",
                        "atraso_geral": "Atraso geral",
                        "ultimo_concurso": "Último concurso",
                        "ultima_data": "Última data",
                    }
                )
                st.dataframe(tabela, use_container_width=True, hide_index=True)

    # ==================================================================
    # ABA 2: Consulte seu Palpite
    # ==================================================================
    with tab_conf:
        st.subheader("Consulte seu palpite ou gere uma surpresinha")
        st.write(
            "Escolha 6 dezenas distintas (ou clique em Gerar Surpresinha) para descobrir se essa combinação "
            "já fez Quadra, Quina ou Sena em qualquer concurso oficial desde 1996, independentemente dos filtros laterais."
        )

        col_sel, col_btn = st.columns([4, 1])
        with col_btn:
            st.write("")
            st.write("")
            if st.button("Gerar Surpresinha", use_container_width=True):
                st.session_state["palpite_usuario"] = gerar_surpresinha()

        with col_sel:
            escolhidas = st.multiselect(
                "Selecione exatamente 6 dezenas (01 a 60)",
                options=list(range(MIN_DEZENA, MAX_DEZENA + 1)),
                format_func=lambda n: f"{n:02d}",
                max_selections=QTD_DEZENAS,
                key="palpite_usuario",
            )

        if len(escolhidas) != QTD_DEZENAS:
            st.info(f"Selecione mais {QTD_DEZENAS - len(escolhidas)} dezena(s) para consultar o histórico.")
        else:
            renderizar_bolinhas(sorted(escolhidas), eh_virada=False)
            resumo_palpite, df_premiados = conferir_palpite(escolhidas, df_completo)

            k1, k2, k3, k4 = st.columns(4)
            k1.metric("Sena (6 acertos)", formatar_inteiro(resumo_palpite["sena"]))
            k2.metric("Quina (5 acertos)", formatar_inteiro(resumo_palpite["quina"]))
            k3.metric("Quadra (4 acertos)", formatar_inteiro(resumo_palpite["quadra"]))
            k4.metric(
                "Soma nominal dos rateios*",
                formatar_brl(resumo_palpite["premio_nominal_simulado"]),
                help="Soma simples dos valores pagos na data de cada concurso premiado, sem correção por inflação.",
            )
            st.caption(
                "*Soma simples dos rateios efetivamente pagos na data de cada concurso "
                "(concursos sem ganhador na Sena acumularam e não tiveram rateio individual pago; valores sem correção por inflação)."
            )

            if df_premiados.empty:
                st.success(
                    "Esta combinação nunca fez Quadra, Quina ou Sena em toda a série histórica oficial. "
                    "Mesmo assim, ela continua com a mesma chance matemática de qualquer outro jogo (1 em 50.063.860)."
                )
            else:
                st.write(f"Foram encontrados **{len(df_premiados)}** concurso(s) com 4 ou mais acertos:")
                visao = df_premiados[
                    [
                        "concurso",
                        "data_sorteio",
                        "faixa",
                        "acertos",
                        "dezenas_fmt",
                        "premio_epoca",
                        "acumulou",
                        "acumulado_sena",
                        "is_mega_virada",
                    ]
                ].copy()
                visao["data_sorteio"] = visao["data_sorteio"].dt.strftime("%d/%m/%Y")
                visao["premio_epoca"] = visao.apply(
                    lambda r: (
                        f"Acumulou (prêmio acum.: {formatar_brl(r['acumulado_sena'])})"
                        if int(r["acertos"]) == 6 and bool(r["acumulou"])
                        else formatar_brl(r["premio_epoca"])
                    ),
                    axis=1,
                )
                visao["is_mega_virada"] = visao["is_mega_virada"].map({True: "Sim", False: "Não"})
                visao = visao.drop(columns=["acumulou", "acumulado_sena"]).rename(
                    columns={
                        "concurso": "Concurso",
                        "data_sorteio": "Data",
                        "faixa": "Faixa",
                        "acertos": "Acertos",
                        "dezenas_fmt": "Dezenas sorteadas",
                        "premio_epoca": "Rateio na época",
                        "is_mega_virada": "Mega da Virada",
                    }
                )
                st.dataframe(visao, use_container_width=True, hide_index=True)

    # ==================================================================
    # ABA 3: Mega da Virada & Financeiro
    # ==================================================================
    with tab_virada:
        st.subheader("Histórico oficial da Mega da Virada (desde 2009)")
        df_virada = resumo_mega_virada(df_completo)

        if not df_virada.empty:
            maior_arrec = df_virada.loc[df_virada["arrecadacao_total"].idxmax()]
            maior_rateio = df_virada.loc[df_virada["rateio_sena"].idxmax()]

            v1, v2, v3 = st.columns(3)
            v1.metric("Edições registradas", formatar_inteiro(len(df_virada)))
            v2.metric(
                "Maior arrecadação (edição)",
                formatar_brl(maior_arrec["arrecadacao_total"], compacto=True),
                f"Edição {int(maior_arrec['ano_edicao_virada'])}",
                delta_color="off",
                help="Maior volume financeiro total arrecadado em uma edição da Mega da Virada (valor nominal).",
            )
            v3.metric(
                "Maior prêmio por aposta",
                formatar_brl(maior_rateio["rateio_sena"], compacto=True),
                f"Edição {int(maior_rateio['ano_edicao_virada'])}",
                delta_color="off",
                help="Maior valor individual pago por aposta vencedora da Sena na Mega da Virada (valor nominal).",
            )

            min_virada = int(df_virada["ano_edicao_virada"].min())
            max_virada = int(df_virada["ano_edicao_virada"].max())
            col_v1, col_v2 = st.columns(2)
            with col_v1:
                st.markdown("##### Arrecadação total por edição")
                st.caption(
                    f"Total arrecadado em apostas por edição da Mega da Virada ({min_virada} a {max_virada}, valores nominais)."
                )
                fig_v_arrec = px.bar(
                    df_virada,
                    x="ano_edicao_virada",
                    y="arrecadacao_total",
                    color_discrete_sequence=[COR_PRIMARIA],
                    labels={
                        "ano_edicao_virada": "Edição",
                        "arrecadacao_total": "Arrecadação (R$)",
                    },
                )
                fig_v_arrec.update_layout(
                    height=340,
                    margin=dict(l=10, r=10, t=12, b=10),
                    xaxis=dict(range=[min_virada - 0.6, max_virada + 0.6], dtick=2),
                )
                st.plotly_chart(_aplicar_estilo_grafico(fig_v_arrec), use_container_width=True, theme=None)

            with col_v2:
                st.markdown("##### Prêmio total distribuído na Sena por edição")
                st.caption(
                    f"Valor total dividido entre os ganhadores da Sena em cada edição ({min_virada} a {max_virada})."
                )
                fig_v_prem = px.line(
                    df_virada,
                    x="ano_edicao_virada",
                    y="premio_total_sena",
                    markers=True,
                    color_discrete_sequence=[COR_DESTAQUE],
                    labels={
                        "ano_edicao_virada": "Edição",
                        "premio_total_sena": "Prêmio total Sena (R$)",
                    },
                )
                fig_v_prem.update_layout(
                    height=340,
                    margin=dict(l=10, r=10, t=12, b=10),
                    xaxis=dict(range=[min_virada - 0.3, max_virada + 0.3], dtick=2),
                )
                st.plotly_chart(_aplicar_estilo_grafico(fig_v_prem), use_container_width=True, theme=None)

            st.caption(
                "Nota de qualidade de dados: na planilha oficial da Caixa, a edição 2025 "
                "(concurso 2955) está registrada com data `01/01/2026`. "
                "O pipeline normaliza essa edição corretamente como `2025` e exclui sorteios "
                "de `31/12` anteriores a 2009."
            )

            with st.expander("Ver tabela completa das edições da Mega da Virada"):
                tab_v = df_virada.copy()
                tab_v["data_sorteio"] = tab_v["data_sorteio"].dt.strftime("%d/%m/%Y")
                tab_v["arrecadacao_total"] = tab_v["arrecadacao_total"].apply(formatar_brl)
                tab_v["rateio_sena"] = tab_v["rateio_sena"].apply(formatar_brl)
                tab_v["premio_total_sena"] = tab_v["premio_total_sena"].apply(formatar_brl)
                tab_v = tab_v.rename(
                    columns={
                        "ano_edicao_virada": "Edição",
                        "concurso": "Concurso",
                        "data_sorteio": "Data oficial",
                        "dezenas_fmt": "Dezenas",
                        "arrecadacao_total": "Arrecadação",
                        "ganhadores_sena": "Ganhadores Sena",
                        "rateio_sena": "Rateio individual",
                        "premio_total_sena": "Prêmio total Sena",
                        "cidade_uf_bruto": "Localidades (bruto)",
                    }
                )
                st.dataframe(tab_v, use_container_width=True, hide_index=True)

        st.divider()
        st.subheader("Série anual contínua oficial (desde 2009)")

        df_anual = resumo_financeiro_anual(df_filtrado)
        df_anual_serie = df_anual[df_anual["serie_continua"]] if not df_anual.empty else pd.DataFrame()
        if df_anual_serie.empty:
            st.info(
                "A série contínua oficial de arrecadação da Caixa começa em 2009. "
                "Amplie o filtro de anos para visualizar a evolução anual."
            )
        else:
            min_ano_arr = int(df_anual_serie["ano"].min())
            max_ano_arr = int(df_anual_serie["ano"].max())
            passo_ano = 1 if (max_ano_arr - min_ano_arr) <= 8 else 2

            col_s1, col_s2 = st.columns(2)
            with col_s1:
                st.markdown("##### Arrecadação anual (série contínua)")
                st.caption(
                    f"Total arrecadado em apostas por ano de competência ({min_ano_arr} a {max_ano_arr}, valores nominais)."
                )
                fig_anual = px.bar(
                    df_anual_serie,
                    x="ano",
                    y="arrecadacao_total",
                    color_discrete_sequence=[COR_SECUNDARIA],
                    labels={"ano": "Ano de competência", "arrecadacao_total": "Arrecadação anual (R$)"},
                )
                fig_anual.update_layout(
                    height=340,
                    margin=dict(l=10, r=10, t=12, b=10),
                    xaxis=dict(range=[min_ano_arr - 0.6, max_ano_arr + 0.6], dtick=passo_ano),
                )
                st.plotly_chart(_aplicar_estilo_grafico(fig_anual), use_container_width=True, theme=None)

            with col_s2:
                st.markdown("##### Prêmio total distribuído na Sena por ano")
                st.caption(
                    f"Soma dos prêmios pagos na faixa principal de 6 acertos em cada ano ({min_ano_arr} a {max_ano_arr})."
                )
                fig_anual_prem = px.line(
                    df_anual_serie,
                    x="ano",
                    y="premio_total_sena",
                    markers=True,
                    color_discrete_sequence=[COR_DESTAQUE],
                    labels={"ano": "Ano de competência", "premio_total_sena": "Prêmio total Sena (R$)"},
                )
                fig_anual_prem.update_layout(
                    height=340,
                    margin=dict(l=10, r=10, t=12, b=10),
                    xaxis=dict(range=[min_ano_arr - 0.3, max_ano_arr + 0.3], dtick=passo_ano),
                )
                st.plotly_chart(_aplicar_estilo_grafico(fig_anual_prem), use_container_width=True, theme=None)

            st.caption(
                "Nota de competência e fonte: a Mega da Virada 2025 (concurso 2955, registrado em 01/01/2026) está "
                "alocada no ano de competência 2025 para espelhar o bloco acima. Em 2009 há arrecadação parcial "
                f"(67 de 105 concursos) e os dados oficiais vão até {data_ultimo.strftime('%d/%m/%Y')} "
                f"(concurso {formatar_inteiro(ultimo_concurso)}). Os 4 registros isolados "
                "anteriores a 2009 (1998, 2007 e R$ 0,01 em 2008) foram omitidos para preservar a escala real."
            )

        st.divider()
        st.subheader("Localidades premiadas e canal de aposta (Sena)")
        concursos_ativos = df_filtrado["concurso"].tolist()
        col_est, col_canal = st.columns(2)

        with col_est:
            st.markdown("##### Top 15 estados com mais concursos premiados")
            st.caption(
                "Considera exclusivamente apostas presenciais com estado (UF) informado pela Caixa no recorte ativo."
            )
            df_estados = resumo_estados_ganhadores(df_uf, concursos_validos=concursos_ativos)
            if df_estados.empty:
                st.info("Não há concursos com ganhadores estaduais da Sena no recorte selecionado.")
            else:
                top_est = df_estados.head(15).sort_values("ocorrencias")
                fig_est = px.bar(
                    top_est,
                    x="ocorrencias",
                    y="estado_label",
                    orientation="h",
                    text="ocorrencias",
                    color_discrete_sequence=[COR_PRIMARIA],
                    labels={"ocorrencias": "Ocorrências premiadas", "estado_label": "Estado"},
                    hover_data={"percentual": True},
                )
                fig_est.update_layout(height=400, margin=dict(l=10, r=10, t=10, b=10))
                st.plotly_chart(_aplicar_estilo_grafico(fig_est), use_container_width=True, theme=None)

        with col_canal:
            st.markdown("##### Aposta física vs. Canal Eletrônico")
            st.caption(
                "Compara ocorrências de ganhadores da Sena registradas em lotéricas físicas contra apostas feitas pelo canal online."
            )
            df_canais, info_canal = resumo_canal_aposta(df_uf, concursos_validos=concursos_ativos)
            if df_canais.empty:
                st.info("Sem dados de origem de apostas para os filtros selecionados.")
            else:
                df_canais_plot = df_canais.copy()
                df_canais_plot["rotulo"] = df_canais_plot.apply(
                    lambda r: f"{int(r['ocorrencias'])} ({r['percentual']:.1f}%)", axis=1
                )
                cores_canal = {
                    "Aposta Física (Lotérica / Presencial)": COR_PRIMARIA,
                    "Canal Eletrônico (Online)": COR_DESTAQUE,
                    "Sem registro de origem na fonte": "#94A3B8",
                }
                fig_canal = px.bar(
                    df_canais_plot.sort_values("ocorrencias"),
                    x="ocorrencias",
                    y="canal",
                    orientation="h",
                    text="rotulo",
                    color="canal",
                    color_discrete_map=cores_canal,
                    labels={"ocorrencias": "Ocorrências premiadas", "canal": "Canal de aposta"},
                )
                fig_canal.update_traces(textposition="outside")
                max_x = float(df_canais_plot["ocorrencias"].max()) if not df_canais_plot.empty else 1.0
                fig_canal.update_layout(
                    height=300,
                    showlegend=False,
                    margin=dict(l=10, r=20, t=10, b=10),
                    xaxis=dict(range=[0, max_x * 1.28]),
                )
                st.plotly_chart(_aplicar_estilo_grafico(fig_canal), use_container_width=True, theme=None)
                if info_canal["ano_inicio_eletronico"]:
                    st.caption(
                        f"O registro de **Canal Eletrônico** aparece nos dados de ganhadores da Sena a partir de "
                        f"**{info_canal['ano_inicio_eletronico']}**. De 2019 em diante, no recorte ativo, "
                        f"foram **{info_canal['eletronica_pos_2019']}** ocorrências online contra "
                        f"**{info_canal['fisica_pos_2019']}** presenciais "
                        f"(**{info_canal['pct_eletronica_pos_2019']:.1f}%** online)."
                    )

    # ==================================================================
    # ABA 4: A Matemática por Trás
    # ==================================================================
    with tab_math:
        st.subheader("Os números mais sorteados têm mesmo mais chance de sair?")
        st.markdown(
            """
            <div class="soft-note">
                Acreditar que uma dezena "deve sair" porque está atrasada ou que "é melhor" porque já saiu mais vezes
                é um erro clássico chamado <strong>falácia do apostador</strong>. Em sorteios independentes, o globo
                não tem memória: a cada concurso, cada uma das 60 bolas começa com a mesma chance (1 em 60).
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.write("")

        eh_completo = len(df_filtrado) == len(df_completo)
        resultado_recorte = executar_teste_qui_quadrado(
            df_filtrado,
            eh_historico_completo=eh_completo,
        )
        resultado_geral = executar_teste_qui_quadrado(
            df_completo,
            eh_historico_completo=True,
        )

        m1, m2, m3, m4 = st.columns(4)
        m1.metric(
            "Estatística χ² (recorte)",
            f"{resultado_recorte['qui_quadrado']:.2f}",
            f"Corrigida: {resultado_recorte['qui_quadrado_corrigido']:.2f}",
            delta_color="off",
            help="Mede o quanto as 60 dezenas se afastaram do equilíbrio perfeito. Perto de 54 no clássico (ou 59 no corrigido sem reposição) indica aderência ao acaso.",
        )
        m2.metric(
            "p-valor clássico (recorte)",
            f"{resultado_recorte['p_valor']:.4f}",
            f"Corrigido: {resultado_recorte['p_valor_corrigido']:.4f}",
            delta_color="off",
            help="Chance de ver um desvio igual ou maior só por acaso. Acima de 0,05 sugere equilíbrio; o corrigido ajusta para sorteio sem reposição (59/54).",
        )
        m3.metric(
            "Graus de liberdade",
            str(resultado_recorte["graus_liberdade"]),
            help=(
                "Imagine distribuir um total fixo entre 60 dezenas: você escolhe livremente as 59 primeiras, "
                "e a 60ª fecha a conta automaticamente (60 - 1 = 59). "
                "No Teste Qui-Quadrado corrigido sem reposição, 59 é a régua de equilíbrio esperada "
                "(no cálculo clássico sem correção, a referência teórica é 54): quanto mais perto disso estiver o χ², "
                "mais o sorteio se comporta como acaso puro."
            ),
        )
        m4.metric(
            "Frequência esperada / bola",
            f"{resultado_recorte['esperado_por_dezena']:.1f}",
            help="Quantas vezes cada bola sairia em equilíbrio perfeito no recorte (6 * N / 60). O teste precisa de valor >= 5 (mín. 50 concursos).",
        )

        if not resultado_recorte["amostra_adequada"]:
            st.warning(
                f"**Atenção (amostra pequena):** {resultado_recorte['interpretacao_leiga']} "
                f"({resultado_recorte['interpretacao_tecnica']})"
            )
            st.info(
                f"**Referência no histórico completo ({formatar_inteiro(resultado_geral['n_sorteios'])} concursos):** "
                f"χ² = {resultado_geral['qui_quadrado']:.2f} | p-valor clássico = {resultado_geral['p_valor']:.4f} | "
                f"p-valor corrigido = {resultado_geral['p_valor_corrigido']:.4f}. "
                f"{resultado_geral['interpretacao_leiga']}"
            )
        elif resultado_recorte["uniforme_nao_rejeitada"]:
            st.success(
                f"**Conclusão (recorte):** {resultado_recorte['interpretacao_leiga']}\n\n"
                f"*Visão técnica:* {resultado_recorte['interpretacao_tecnica']}"
            )
        else:
            st.warning(
                f"**Conclusão (recorte):** {resultado_recorte['interpretacao_leiga']}\n\n"
                f"*Visão técnica:* {resultado_recorte['interpretacao_tecnica']}"
            )

        st.divider()
        st.subheader("Significância estatística não é previsão (Validação Fora da Amostra)")
        st.caption(
            "Comparamos o passado com o futuro em ordem cronológica. Você pode alternar o ponto de corte "
            "para verificar por que um corte fixo único pode oscilar conforme o trecho selecionado."
        )

        opcoes_corte = {
            "50/50 (metades iguais)": 0.5,
            "70/30": 0.7,
            "80/20 (clássico ML)": 0.8,
        }
        rotulo_corte = st.segmented_control(
            "Escolha o corte cronológico (passado vs. futuro):",
            options=list(opcoes_corte.keys()),
            default="50/50 (metades iguais)",
            selection_mode="single",
            required=True,
            key="corte_validacao_oos",
        )
        if not rotulo_corte:
            rotulo_corte = "50/50 (metades iguais)"
        st.caption(
            "Escopo deste seletor: ele altera **somente** o gráfico e os indicadores desta seção, "
            "usando sempre toda a série histórica oficial (1996 até o último concurso), sem relação "
            "com os filtros da barra lateral. Serve para testar como o ponto de divisão entre passado "
            "e futuro influencia a correlação."
        )
        prop_treino = opcoes_corte[rotulo_corte]
        res_oos, df_oos = calcular_validacao_fora_da_amostra(df_completo, proporcao_treino=prop_treino)
        df_wf, meta_wf = executar_simulacao_walk_forward(df_completo, concurso_inicial_teste=101)
        df_blocos = calcular_qui_quadrado_por_periodos(df_completo)

        k_oos1, k_oos2, k_oos3 = st.columns(3)
        k_oos1.metric(
            "Correlação de Ranking (Spearman)",
            f"{res_oos['spearman_rho']:+.3f}",
            f"p-valor: {res_oos['spearman_p']:.4f}",
            delta_color="off",
            help="Compara a ordem das 60 dezenas entre o bloco de treino (passado) e o bloco de teste (futuro). Perto de 0 indica ausência de repetição útil.",
        )
        k_oos2.metric(
            "Correlação Linear (Pearson)",
            f"{res_oos['pearson_r']:+.3f}",
            f"p-valor: {res_oos['pearson_p']:.4f} | R²: {res_oos['r_quadrado']:.1%}",
            delta_color="off",
            help="Mede se as frequências absolutas sobem juntas entre os dois blocos. R² mostra quanto da variação do futuro é explicada linearmente pelo passado.",
        )
        qtd_treino = res_oos["fim_primeira"] - res_oos["inicio_primeira"] + 1
        qtd_teste = res_oos["fim_segunda"] - res_oos["inicio_segunda"] + 1
        k_oos3.metric(
            "Corte cronológico testado",
            f"{formatar_inteiro(qtd_treino)} vs. {formatar_inteiro(qtd_teste)}",
            f"Concursos {res_oos['inicio_primeira']}..{res_oos['fim_primeira']} x {res_oos['inicio_segunda']}..{res_oos['fim_segunda']}",
            delta_color="off",
            help="Quantidade de concursos em cada bloco (passado vs. futuro) conforme o corte selecionado acima.",
        )

        col_scat, col_guia = st.columns([2, 1])
        with col_scat:
            st.markdown(f"##### Passado vs. futuro das 60 dezenas (corte {rotulo_corte.split()[0]})")
            fig_oos = px.scatter(
                df_oos,
                x="freq_primeira_metade",
                y="freq_segunda_metade",
                hover_data={"dezena_fmt": True, "freq_primeira_metade": True, "freq_segunda_metade": True},
                color_discrete_sequence=[COR_PRIMARIA],
                labels={
                    "freq_primeira_metade": f"Aparições ({res_oos['inicio_primeira']} a {res_oos['fim_primeira']})",
                    "freq_segunda_metade": f"Aparições ({res_oos['inicio_segunda']} a {res_oos['fim_segunda']})",
                },
            )
            fig_oos.update_traces(marker=dict(size=10, opacity=0.85))
            min_axis = int(min(df_oos["freq_primeira_metade"].min(), df_oos["freq_segunda_metade"].min())) - 5
            max_axis = int(max(df_oos["freq_primeira_metade"].max(), df_oos["freq_segunda_metade"].max())) + 5
            fig_oos.add_shape(
                type="line",
                x0=min_axis,
                y0=min_axis,
                x1=max_axis,
                y1=max_axis,
                line=dict(color=COR_DESTAQUE, dash="dash", width=2),
            )
            fig_oos.update_layout(height=360, margin=dict(l=10, r=10, t=12, b=10))
            st.plotly_chart(_aplicar_estilo_grafico(fig_oos), use_container_width=True, theme=None)

        with col_guia:
            st.markdown(
                f"""
                <div class="guide-box">
                    <strong>Como ler este gráfico</strong><br><br>
                    Cada ponto verde representa uma das 60 dezenas.<br><br>
                    • No corte <strong>{rotulo_corte.split()[0]}</strong>, Spearman = <strong>{res_oos['spearman_rho']:+.3f}</strong> (p = {res_oos['spearman_p']:.4f}).<br><br>
                    • Repare que alternar entre 50/50 e 80/20 muda a correlação por causa de poucas dezenas extremas (como 10 e 26).<br><br>
                    Por isso, o teste decisivo está logo abaixo: a <strong>simulação Walk-Forward</strong>, que elimina o corte arbitrário.
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.markdown("#### Teste decisivo: Simulação Walk-Forward (passo a passo no tempo)")
        st.caption(
            f"A cada concurso (do {meta_wf['concurso_inicio']} ao {meta_wf['concurso_fim']}, total de "
            f"{formatar_inteiro(meta_wf['n_sorteios_avaliados'])} sorteios), o teste usa apenas o histórico até a véspera "
            "para montar 6 dezenas e conferir os acertos reais. A média teórica de qualquer jogo aleatório é 0,6000 acerto por concurso."
        )
        col_wf_g, col_wf_t = st.columns([1.15, 1])
        with col_wf_g:
            fig_wf = go.Figure()
            fig_wf.add_trace(
                go.Bar(
                    x=df_wf["estrategia"],
                    y=df_wf["media_acertos"],
                    error_y=dict(type="data", array=df_wf["ic95_margem"], visible=True, color="#94A3B8"),
                    marker_color=[COR_PRIMARIA, COR_SECUNDARIA, "#94A3B8"],
                    text=[f"{v:.4f}" for v in df_wf["media_acertos"]],
                    textposition="inside",
                    insidetextanchor="start",
                    textfont=dict(color="#FFFFFF", size=12),
                )
            )
            fig_wf.add_hline(
                y=meta_wf["esperado_teorico"],
                line_dash="dash",
                line_color=COR_DESTAQUE,
                annotation_text=f"Aleatório teórico ({meta_wf['esperado_teorico']:.4f})",
                annotation_position="top right",
                annotation_font_color=COR_DESTAQUE,
            )
            fig_wf.update_layout(
                yaxis=dict(title="Média de acertos / concurso", range=[0.48, 0.72]),
                height=315,
                margin=dict(l=10, r=10, t=25, b=10),
            )
            st.plotly_chart(_aplicar_estilo_grafico(fig_wf), use_container_width=True, theme=None)

        with col_wf_t:
            tab_wf = df_wf[["estrategia", "media_acertos", "p_valor", "premios_4_ou_mais"]].rename(
                columns={
                    "estrategia": "Estratégia",
                    "media_acertos": "Média",
                    "p_valor": "p-valor",
                    "premios_4_ou_mais": "Prêmios 4+",
                }
            )
            st.dataframe(tab_wf, use_container_width=True, hide_index=True)
            st.markdown(
                f"""
                <div class="soft-note">
                    <strong>E nos últimos 20% ({meta_wf['n_ultimos_20pct']} sorteios)?</strong><br>
                    Mesmo no trecho em que o corte 80/20 apresentou correlação positiva, apostar sempre nas
                    <em>Top 6 mais frequentes</em> teve média de <strong>{meta_wf['media_top6_ultimos_20pct']:.4f}</strong>
                    acertos (vs. 0,6000 aleatório, <strong>p = {meta_wf['p_valor_top6_ultimos_20pct']:.4f}</strong>):
                    nenhuma vantagem estatística real.
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.markdown("#### Estabilidade ao longo do tempo (7 blocos históricos)")
        st.caption(
            "Repetimos o Teste Qui-Quadrado separadamente em 7 períodos. A linha vermelha tracejada marca o corte "
            "clássico de 0,05: barras acima dela indicam comportamento compatível com o acaso naquele período."
        )
        col_bl_g, col_bl_t = st.columns([1.05, 1])
        with col_bl_g:
            fig_blocos = px.bar(
                df_blocos,
                x="periodo",
                y="p_valor",
                text="p_valor",
                color_discrete_sequence=[COR_SECUNDARIA],
                labels={"periodo": "Período histórico", "p_valor": "p-valor clássico"},
                hover_data={"concursos": True, "qui_quadrado": True, "p_valor_corrigido": True},
            )
            fig_blocos.add_hline(
                y=0.05,
                line_dash="dash",
                line_color=COR_ALERTA,
                annotation_text="Corte alfa = 0,05",
                annotation_position="top right",
                annotation_font_color="#EF4444",
            )
            fig_blocos.update_traces(texttemplate="%{text:.2f}", textposition="outside")
            fig_blocos.update_layout(
                yaxis=dict(range=[0, 1.08]),
                height=305,
                margin=dict(l=10, r=10, t=20, b=10),
            )
            st.plotly_chart(_aplicar_estilo_grafico(fig_blocos), use_container_width=True, theme=None)

        with col_bl_t:
            df_blocos_compacto = df_blocos.copy()
            df_blocos_compacto["status"] = df_blocos_compacto["status"].replace(
                {"Uniforme (p >= 0,05)": "Uniforme", "Desvio (p < 0,05)": "Desvio"}
            )
            st.dataframe(
                df_blocos_compacto.rename(
                    columns={
                        "periodo": "Período",
                        "concursos": "N",
                        "qui_quadrado": "χ²",
                        "p_valor": "p-valor",
                        "p_valor_corrigido": "p corr.",
                        "status": "Status",
                    }
                ),
                use_container_width=True,
                hide_index=True,
                height=282,
            )

        st.divider()

        if not df_filtrado.empty:
            st.markdown("#### Outros sinais de equilíbrio no recorte ativo")
            col_pi, col_soma = st.columns(2)
            with col_pi:
                st.markdown("##### Pares vs. ímpares (observado vs. teórico)")
                st.caption(
                    "Compara a divisão real entre pares e ímpares nos sorteios com a chance matemática exata (hipergeométrica)."
                )
                df_pi = calcular_distribuicao_pares_impares(df_filtrado)
                fig_pi = go.Figure()
                fig_pi.add_trace(
                    go.Bar(
                        x=df_pi["configuracao"],
                        y=df_pi["percentual_observado"],
                        name="Observado (%)",
                        marker_color=COR_PRIMARIA,
                    )
                )
                fig_pi.add_trace(
                    go.Scatter(
                        x=df_pi["configuracao"],
                        y=df_pi["percentual_teorico"],
                        name="Teórico (hipergeométrica)",
                        mode="lines+markers",
                        line=dict(color=COR_DESTAQUE, width=3),
                    )
                )
                fig_pi.update_layout(
                    yaxis_title="Percentual de concursos (%)",
                    xaxis_title="Configuração (Pares / Ímpares)",
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                    height=350,
                    margin=dict(l=10, r=10, t=30, b=10),
                )
                st.plotly_chart(_aplicar_estilo_grafico(fig_pi), use_container_width=True, theme=None)

            with col_soma:
                st.markdown("##### Distribuição da soma das 6 dezenas")
                st.caption(
                    "Mostra em qual faixa se concentra a soma das 6 bolas sorteadas em cada concurso (média teórica esperada: 183)."
                )
                est_soma = calcular_estatisticas_soma(df_filtrado)
                fig_soma = px.histogram(
                    df_filtrado,
                    x="soma_dezenas",
                    nbins=28,
                    color_discrete_sequence=[COR_SECUNDARIA],
                    labels={"soma_dezenas": "Soma das 6 dezenas"},
                )
                fig_soma.add_vline(
                    x=SOMA_MEDIA_TEORICA,
                    line_dash="dash",
                    line_color=COR_DESTAQUE,
                    annotation_text=f"Média teórica ({SOMA_MEDIA_TEORICA:.0f})",
                    annotation_position="top left",
                    annotation_font_color=COR_DESTAQUE,
                )
                fig_soma.update_layout(
                    yaxis_title="Quantidade de concursos",
                    height=350,
                    margin=dict(l=10, r=10, t=30, b=10),
                )
                st.plotly_chart(_aplicar_estilo_grafico(fig_soma), use_container_width=True, theme=None)
                st.caption(
                    f"Soma observada no recorte: média **{est_soma['media_observada']:.1f}**, "
                    f"mediana **{est_soma['mediana']:.0f}**, desvio padrão **{est_soma['desvio_padrao']:.1f}**."
                )

    # ==================================================================
    # ABA 6: Consultar Concurso
    # ==================================================================
    with tab_busca:
        st.subheader("Consultar um concurso específico")
        st.write(
            "Digite o número de qualquer concurso oficial da Mega-Sena (de 1 até o mais recente) "
            "para ver as dezenas sorteadas, data, arrecadação e rateios de premiação."
        )
        num_busca = st.number_input(
            "Digite o número do concurso",
            min_value=int(df_completo["concurso"].min()),
            max_value=ultimo_concurso,
            value=ultimo_concurso,
            step=1,
        )
        linha_busca = df_completo[df_completo["concurso"] == int(num_busca)]
        if not linha_busca.empty:
            row = linha_busca.iloc[0]
            etiqueta = (
                f"Mega da Virada {int(row['ano_edicao_virada'])}"
                if bool(row["is_mega_virada"])
                else "Concurso regular"
            )
            st.markdown(
                f"**Concurso {int(row['concurso'])}** | {row['data_sorteio'].strftime('%d/%m/%Y')} "
                f"({row['dia_semana']}) | **{etiqueta}**"
            )
            dezenas_row = [int(row[f"bola_{i}"]) for i in range(1, 7)]
            renderizar_bolinhas(dezenas_row, eh_virada=bool(row["is_mega_virada"]))

            b1, b2, b3, b4 = st.columns(4)
            b1.metric(
                "Arrecadação total",
                formatar_brl(row["arrecadacao_total"], compacto=True),
                help="Valor arrecadado em apostas neste concurso (valor nominal da época).",
            )
            b2.metric(
                "Sena (6 acertos)",
                f"{formatar_inteiro(row['ganhadores_sena'])} apost.",
                formatar_brl(row["rateio_sena"]) if row["ganhadores_sena"] > 0 else "Acumulou",
                delta_color="off",
                help="Quantidade de apostas vencedoras com 6 acertos e prêmio pago a cada uma.",
            )
            b3.metric(
                "Quina (5 acertos)",
                f"{formatar_inteiro(row['ganhadores_quina'])} apost.",
                formatar_brl(row["rateio_quina"]),
                delta_color="off",
                help="Quantidade de apostas vencedoras com 5 acertos e rateio individual.",
            )
            b4.metric(
                "Quadra (4 acertos)",
                f"{formatar_inteiro(row['ganhadores_quadra'])} apost.",
                formatar_brl(row["rateio_quadra"]),
                delta_color="off",
                help="Quantidade de apostas vencedoras com 4 acertos e rateio individual.",
            )
            if row["cidade_uf_bruto"]:
                st.caption(f"**Localidades registradas pela Caixa:** {row['cidade_uf_bruto']}")
            if row["observacao"]:
                st.caption(f"**Observação oficial:** {row['observacao']}")

        st.divider()
        st.subheader("Últimos concursos do recorte ativo (ordem decrescente)")
        st.caption(
            "Exibe até os 100 concursos mais recentes incluídos pelos filtros da barra lateral "
            "(dezenas sorteadas, premiação da Sena, arrecadação nominal e indicadores estatísticos). "
            "Use o botão abaixo para baixar todo o recorte em formato CSV."
        )
        if not df_filtrado.empty:
            cols_export = [
                "concurso",
                "data_sorteio",
                "dezenas_fmt",
                "ganhadores_sena",
                "rateio_sena",
                "arrecadacao_total",
                "is_mega_virada",
                "ano_edicao_virada",
                "soma_dezenas",
                "qtd_pares",
            ]
            df_visao = df_filtrado[cols_export].sort_values("concurso", ascending=False).copy()
            df_visao["data_sorteio"] = df_visao["data_sorteio"].dt.strftime("%d/%m/%Y")

            csv_bytes = df_visao.to_csv(index=False, encoding="utf-8").encode("utf-8")
            st.download_button(
                label="Baixar recorte completo em CSV",
                data=csv_bytes,
                file_name=f"megasena_{ano_inicio_sel}_{ano_fim_sel}.csv",
                mime="text/csv",
            )
            st.dataframe(df_visao.head(100), use_container_width=True, hide_index=True)
        else:
            st.info("Nenhum concurso corresponde aos filtros selecionados na barra lateral.")

    # ==================================================================
    # ABA 7: Manual Técnico & Glossário (fonte única: MANUAL_TECNICO.md)
    # ==================================================================
    with tab_manual:
        st.subheader("Manual Técnico e Glossário para Leigos")
        st.write(
            "Guia em linguagem simples explicando filtros, colunas das tabelas e métricas estatísticas. "
            "Todo o conteúdo abaixo é lido diretamente do arquivo `MANUAL_TECNICO.md` do repositório."
        )

        st.markdown("#### Referência rápida dos termos mais consultados")
        st.dataframe(_tabela_referencia_rapida(), use_container_width=True, hide_index=True)

        col_m_busca, col_m_dl = st.columns([3, 1])
        with col_m_busca:
            busca_aba = st.text_input(
                "Filtrar seção ou termo no manual",
                key="aba_manual_busca",
                placeholder="Ex.: p-valor, atraso, Spearman, UF, Mega da Virada...",
            )
        with col_m_dl:
            st.write("")
            st.write("")
            if manual.get("raw"):
                st.download_button(
                    label="Baixar MANUAL_TECNICO.md",
                    data=manual["raw"].encode("utf-8"),
                    file_name="MANUAL_TECNICO.md",
                    mime="text/markdown",
                    use_container_width=True,
                )

        if busca_aba.strip():
            encontrados = _filtrar_termos_manual(manual.get("termos", []), busca_aba)
            if not encontrados:
                st.info("Nenhum item corresponde à busca. Limpe o campo para ver o manual completo.")
            else:
                st.caption(f"{len(encontrados)} resultado(s) encontrado(s):")
                for secao, titulo, corpo in encontrados:
                    with st.expander(f"{titulo}  ({secao})", expanded=True):
                        st.markdown(corpo)
        else:
            for titulo_secao, corpo_secao in manual.get("secoes", []):
                expandir_padrao = titulo_secao.startswith("3.")
                with st.expander(titulo_secao, expanded=expandir_padrao):
                    st.markdown(corpo_secao)


if __name__ == "__main__":
    main()
