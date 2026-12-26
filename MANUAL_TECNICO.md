# Manual Técnico e Glossário para Leigos: Mega-Sena Analytics

Este documento traduz os filtros, as tabelas e as métricas estatísticas do **Mega-Sena Analytics** em linguagem clara e direta. Ele foi escrito tanto para leitores sem formação em estatística quanto para quem deseja auditar as regras de negócio e o método adotado sobre os dados oficiais da **Caixa Econômica Federal**.

> **Aviso de transparência:** este projeto tem finalidade exclusivamente educacional e de portfólio em Ciência de Dados e Engenharia de Dados. Nenhuma métrica ou gráfico aqui apresentado recomenda apostas nem sugere previsão de sorteios futuros.

---

## 1. Como usar os filtros e navegar pelas abas

### Controles da barra lateral (filtros globais)

- **Apenas Mega da Virada:** ativa o recorte das edições especiais realizadas desde 2009. O aplicativo usa o ano da edição (e não apenas o ano da data oficial), para incluir corretamente o concurso `2955` (edição `2025`, registrado pela Caixa em `01/01/2026`) e excluir sorteios comuns de `31/12` anteriores a 2009.
- **Intervalo de anos (ou ano único):** permite escolher qualquer faixa entre o primeiro ano da base (`1996`) e o ano mais recente. Para analisar um único ano específico, arraste os dois marcadores até o mesmo ano.
- **Meses específicos:** filtra os concursos realizados apenas nos meses marcados (por exemplo, somente dezembro). Se ficar vazio, todos os 12 meses entram no cálculo.
- **Situação da Sena:** separa concursos em que alguém acertou as 6 dezenas (`Apenas com ganhador`), concursos que acumularam (`Apenas acumulados`) ou ambos (`Todos`).
- **Limpar filtros:** restaura o histórico completo com um clique.
- **Abrir Manual e Glossário:** abre uma consulta rápida sobre a tela atual, permitindo pesquisar qualquer termo sem sair da aba ativa nem perder os filtros selecionados.

### O que cada aba responde

- **Frequência e Atraso:** mostra as faixas lado a lado em bolinhas com as 12 dezenas mais sorteadas e as 12 menos sorteadas, além de quantas vezes cada dezena saiu nos concursos analisados em comparação com a média esperada. O *atraso geral* permanece calculado sobre toda a história para servir de referência.
- **Consulte seu Palpite:** verifica se um jogo de 6 dezenas já fez Quadra, Quina ou Sena em algum concurso desde `1996`. Esta aba **sempre consulta todo o histórico oficial**, independentemente dos filtros da barra lateral.
- **Mega da Virada & Financeiro:** reúne o histórico financeiro das edições especiais desde `2009` (fixo), a série anual contínua a partir de `2009` (arrecadação e prêmio total distribuído na Sena por ano de competência), o ranking padronizado dos estados (UF) e a comparação entre aposta física e Canal Eletrônico.
- **A Matemática por Trás:** responde se os números mais sorteados têm alguma vantagem real. O Teste Qui-Quadrado acompanha o recorte ativo; na série completa, oferece seletor local em botões (`50/50`, `70/30`, `80/20`, independente dos filtros da barra lateral), a simulação **Walk-Forward** passo a passo e a comparação em 7 blocos históricos.
- **Consultar Concurso:** busca direta por número do concurso (com as 6 bolinhas sorteadas, data, arrecadação e rateios oficiais), além da tabela regressiva dos últimos 100 concursos do recorte ativo com download CSV.
- **Sobre o Projeto:** apresenta a autoria (com links para LinkedIn e GitHub), o aviso de finalidade educacional, a origem inspirada no projeto `mega-sena-scraper`, o resumo das demais abas e a transparência técnica.
- **Manual Técnico & Glossário:** espelha este arquivo `MANUAL_TECNICO.md` dentro do aplicativo, com tabela de referência rápida, busca por termo e botão de download.

---

## 2. Dicionário de campos e tabelas

### Tabela completa das 60 dezenas

Localizada na aba **Frequência e Atraso** (dentro de *Ver tabela completa das 60 dezenas*):

| Coluna | O que representa |
| :--- | :--- |
| **Dezena** | Número do volante, formatado com dois dígitos (`01` a `60`). |
| **Frequência** | Total de vezes que a dezena foi sorteada dentro do recorte filtrado. |
| **% dos sorteios** | Em qual percentual dos concursos do recorte aquela dezena apareceu (`Frequência / Total de concursos do recorte * 100`). |
| **Desvio da média** | Diferença entre a `Frequência` observada e a média esperada no recorte (`Frequência - 0,1 * N`). Valor positivo significa acima da média; negativo significa abaixo. |
| **Atraso no recorte** | Quantos concursos se passaram, **dentro do filtro escolhido**, desde a última aparição da dezena. Se for `0`, ela saiu no último concurso daquele recorte. Se nunca saiu no filtro, o atraso será igual ao tamanho do recorte. |
| **Atraso geral** | Quantos concursos consecutivos se passaram, **considerando todo o histórico oficial desde 1996**, desde a última vez que a dezena foi sorteada. |
| **Último concurso** | Número do concurso mais recente da base completa em que a dezena apareceu. |
| **Última data** | Data oficial daquele último concurso na planilha da Caixa. |

### Tabela das edições da Mega da Virada

Localizada na aba **Mega da Virada & Financeiro** (dentro de *Ver tabela completa das edições da Mega da Virada*):

| Coluna | O que representa |
| :--- | :--- |
| **Edição** | Ano a que pertence a Mega da Virada (desde `2009`). O concurso `2955` aparece como edição `2025`, mesmo constando com data oficial `01/01/2026`. |
| **Concurso** | Número identificador oficial do sorteio na Caixa. |
| **Data oficial** | Data registrada na planilha da Caixa para apuração do concurso. |
| **Dezenas** | As 6 bolas sorteadas em ordem crescente. |
| **Arrecadação** | Valor total arrecadado em apostas naquela edição (valor nominal da época). |
| **Ganhadores Sena** | Quantidade de apostas premiadas com 6 acertos. |
| **Rateio individual** | Quanto cada aposta vencedora da Sena recebeu individualmente naquela edição. |
| **Prêmio total Sena** | Soma paga na faixa principal (`Ganhadores Sena * Rateio individual`). |
| **Localidades (bruto)** | Texto original da Caixa listando cidades/UFs ou `CANAL ELETRONICO` quando houve aposta online. |

### Tabela de blocos históricos (Qui-Quadrado)

Localizada na aba **A Matemática por Trás**, ao lado do gráfico de barras por período (ou abaixo dele no celular):

| Coluna | O que representa |
| :--- | :--- |
| **Período** | Faixa de anos agrupada para avaliar se o equilíbrio muda ao longo do tempo (de `1996-2000` até `2024-2026`). |
| **N** | Quantidade de sorteios oficiais dentro daquele bloco. |
| **χ²** | Estatística Qui-Quadrado calculada para o bloco (mede o afastamento total das 60 dezenas em relação à média esperada). |
| **p-valor** | Resultado do teste clássico no bloco (compara o desvio observado com o esperado pelo acaso). |
| **p corr.** | Versão mais rigorosa do p-valor ajustada para sorteio sem reposição (fator `59/54`). |
| **Status** | Rótulo resumido com base no corte `0,05` do teste clássico: `Uniforme` (`p >= 0,05`) ou `Desvio` (`p < 0,05`). |

### Exportação CSV e indicadores financeiros / UF

- **Valores nominais (sem correção por IPCA):** todos os valores em reais (`R$`) na base refletem exatamente o valor da data de cada sorteio. Por isso, comparar `R$ 1 milhão` de `1996` com `R$ 1 milhão` de `2026` exige lembrar da inflação acumulada no período.
- **Série anual contínua (`2009+` por ano de competência):** antes de `2009`, a planilha histórica da Caixa contém apenas `4` registros isolados (`2` em `1998`, `1` em `2007` e `1` de `R$ 0,01` em `2008`), ficando zerada entre `1999` e `2006`. Para manter o eixo exato e legível, os dois gráficos anuais pareados (arrecadação e prêmio total distribuído na Sena) iniciam em `2009`. Além disso, a Mega da Virada 2025 (concurso `2955`, registrado em `01/01/2026`) é alocada no ano de competência `2025` para evitar distorcer tanto `2025` quanto `2026`. Em `2009` há arrecadação parcial (`67` de `105` concursos).
- **Ranking de estados (27 UFs) vs. Canal de aposta:** os dois gráficos ficam separados para evitar misturar categorias diferentes. O ranking estadual exibe apenas apostas presenciais com UF informada (no padrão `SP - São Paulo`, `MG - Minas Gerais` etc.). O gráfico de canal compara **Aposta Física (Lotérica / Presencial)** contra **Canal Eletrônico (Online)** (que passou a aparecer nos registros da Sena a partir de `2019`) e sinaliza eventuais registros sem origem informada pela fonte.
- **Colunas adicionais do CSV:** `soma_dezenas` (soma das 6 bolas do sorteio), `qtd_pares` (quantas das 6 bolas são pares), `is_mega_virada` (`True`/`False`) e `ano_edicao_virada` (ano da edição quando for Mega da Virada).

---

## 3. Glossário estatístico para leigos (como ler cada métrica)

### Frequência esperada (média teórica)

**O que é:** o número de vezes que cada dezena sairia se todas as 60 bolas tivessem exatamente o mesmo desempenho no recorte analisado. Como cada sorteio retira 6 bolas entre 60, a conta é `6 * N / 60` (ou `10%` do total de concursos `N`).

**Como ler na tela:** serve como linha de referência (linha tracejada laranja no gráfico de barras). Se o recorte tem `1.000` concursos, cada dezena teria média esperada de `100` aparições. No acaso, quase nenhuma bola crava exatamente `100`; umas ficam um pouco acima e outras um pouco abaixo.

### Desvio da média

**O que é:** a diferença simples entre a quantidade real de vezes que uma dezena saiu e a média esperada naquele recorte.

**Como ler na tela:** `+12` indica 12 aparições acima da média esperada; `-8` indica 8 aparições abaixo. Olhando um único número isolado, esse desvio pode parecer grande, mas é necessário usar o Teste Qui-Quadrado para avaliar se o conjunto todo foge ou não do esperado pelo acaso.

### Atraso no recorte vs. Atraso geral

**O que é:** a contagem de concursos consecutivos desde a última aparição de cada dezena.

**Como ler na tela:**
- **Atraso geral** olha a sequência oficial inteira (é útil para saber há quantos concursos a bola não sai hoje).
- **Atraso no recorte** olha apenas dentro do filtro que você escolheu (por exemplo, só edições da Mega da Virada ou só um único ano).
- Em ambos os casos, um atraso alto **não aumenta** a chance de a dezena sair no próximo sorteio.

### Falácia do apostador

**O que é:** a crença intuitiva de que um evento aleatório precisa "compensar" o passado, como achar que uma moeda deve dar cara depois de cinco coroas seguidas.

**Como ler na tela:** em sorteios independentes, o globo não tem memória. Cada uma das 60 bolas começa cada novo concurso com a mesma probabilidade (`1 em 60`), esteja ela muito atrasada ou muito frequente.

### Teste Qui-Quadrado (χ²) de aderência

**O que é:** uma medida estatística que soma os desvios de todas as 60 dezenas ao mesmo tempo para responder se o conjunto todo se parece com uma distribuição equilibrada (uniforme).

**Como ler na tela:** quanto **menor** o valor de `χ²` (perto de `59` no cálculo corrigido sem reposição, ou `54` no clássico), mais o comportamento observado se aproxima do equilíbrio esperado. Quanto **maior** o `χ²`, maior a distância acumulada em relação ao equilíbrio perfeito.

### Graus de liberdade (59)

**O que é:** imagine que você precisa distribuir um total fixo de pontos entre `60` dezenas. Você tem liberdade para escolher o valor das primeiras `59` dezenas, mas a `60ª` fica automaticamente determinada para fechar a conta final (`60 - 1 = 59`). Em estatística, esse número é chamado de graus de liberdade.

**Como ler na tela:** para as 60 dezenas da Mega-Sena, o valor é sempre `59` e funciona como uma **régua de equilíbrio** no Teste Qui-Quadrado corrigido sem reposição (no cálculo clássico sem correção, a média esperada sob acaso puro é `54`): quanto mais próximo dessa referência estiver o `χ²`, mais parecido com um sorteio equilibrado é o comportamento observado.

### p-valor clássico (corte 0,05)

**O que é:** a probabilidade de observar um desvio igual ou maior do que o encontrado na tela **apenas por sorte**, assumindo que todas as 60 bolas têm exatamente a mesma chance.

**Como ler na tela (regra geral para qualquer filtro):**
- **`p >= 0,05`:** as diferenças vistas são compatíveis com variação normal do acaso.
- **`p < 0,05`:** existe um desvio estatisticamente incomum naquela amostra. Isso **não prova** que há vantagem para apostar: em amostras muito grandes ou quando testamos vários recortes diferentes, desvios raros podem aparecer. Por isso, sempre conferimos a validação fora da amostra e os blocos históricos.
- **Amostra pequena (`N < 50` concursos):** o teste perde confiabilidade porque a frequência esperada por bola cai abaixo de `5`. Sempre que isso ocorrer (como no filtro `Apenas Mega da Virada`), o aplicativo exibe um alerta amarelo e mostra o histórico completo como referência.

### p-valor corrigido sem reposição (fator 59/54)

**O que é:** o Teste Qui-Quadrado clássico pressupõe sorteio *com reposição* (como devolver a bola ao globo antes de sortear a próxima). Na Mega-Sena, são retiradas 6 bolas **sem devolver**. Esse detalhe reduz levemente a variância esperada, então aplicamos o fator de população finita `(60 - 1) / (60 - 6) = 59 / 54` sobre `χ²` antes de calcular o p-valor.

**Como ler na tela:** é uma versão mais rigorosa do teste clássico. Por aumentar ligeiramente o valor de `χ²`, o **p-valor corrigido é sempre menor ou igual ao p-valor clássico**.

### Status (Uniforme vs. Desvio)

**O que é:** uma etiqueta curta exibida na tabela de blocos históricos para facilitar a leitura rápida.

**Como ler na tela:**
- **`Uniforme` (`p >= 0,05`):** naquele período, as diferenças entre as dezenas ficaram dentro do esperado pelo acaso no teste clássico.
- **`Desvio` (`p < 0,05`):** naquele período houve um afastamento mais forte do equilíbrio perfeito no teste clássico, o que pede verificação complementar nos demais blocos e fora da amostra.

### Validação fora da amostra (Split-Half)

**O que é:** uma técnica de Ciência de Dados que divide o histórico em duas partes em ordem cronológica (passado e futuro) para testar se o comportamento antigo ajuda a prever o novo. Na aba **A Matemática por Trás**, o seletor em botões permite alternar entre `50/50`, `70/30` e `80/20` (sempre sobre toda a série histórica, independente dos filtros da barra lateral).

**Como ler na tela:** no gráfico de dispersão (pontos) da aba **A Matemática por Trás**, cada ponto representa uma das 60 dezenas. Como um corte fixo único pode oscilar conforme onde a tesoura passa (por exemplo, duas dezenas extremas puxando o `80/20`), use este gráfico junto com a simulação **Walk-Forward** logo abaixo.

### Simulação Walk-Forward (janela expansiva)

**O que é:** um teste passo a passo no tempo em que, para cada concurso `t` (do `101` ao mais recente), olhamos **apenas** os sorteios anteriores (`1` até `t - 1`), montamos um jogo de 6 dezenas (como as *Top 6 mais frequentes* ou *Top 6 mais atrasadas*) e conferimos quantos acertos ocorreram em `t`.

**Como ler na tela:** em qualquer jogo aleatório de 6 dezenas em 60, a média teórica é **`0,6000` acerto por concurso** (linha tracejada laranja). Se a barra e sua haste de margem de erro (IC 95%) cruzarem essa linha, a estratégia não entregou vantagem estatística real. É o teste mais rigoroso porque elimina o efeito de escolher um corte fixo único.

### Correlação de Spearman (rho) e Pearson (r)

**O que é:** dois indicadores que medem o grau de ligação entre duas listas de números, variando sempre de `-1` a `+1`.
- **Spearman (rho):** compara a **ordem no ranking** entre o bloco passado (treino) e o bloco futuro (teste) no corte selecionado (`50/50`, `70/30` ou `80/20`).
- **Pearson (r):** compara a **relação linear dos valores exatos** de frequência entre o bloco passado e o bloco futuro.

**Como ler na tela:**
- **Perto de `+1`:** forte repetição (quem ficou no topo antes continuou no topo depois).
- **Perto de `-1`:** forte inversão (quem ficou no topo antes foi para o fundo depois).
- **Perto de `0`:** praticamente nenhuma relação útil entre passado e futuro (é o caso de valores próximos de `0,01` ou `0,02`). O `p-valor` logo abaixo indica se essa correlação tem relevância estatística, e o `R²` no card de Pearson mostra qual percentual da variação do futuro é explicado linearmente pelo passado.

### Distribuição Hipergeométrica (Pares vs. Ímpares)

**O que é:** a fórmula matemática exata que calcula a chance de sair cada quantidade de números pares e ímpares quando sorteamos 6 bolas sem reposição de uma urna com 30 pares e 30 ímpares.

**Como ler na tela:** no gráfico da aba **A Matemática por Trás**, a linha laranja mostra a chance teórica exata (onde `3P / 3I` aparece mais vezes, com `32,93%`, seguida de `2P / 4I` e `4P / 2I`, cada uma com `23,81%`), enquanto as barras verdes mostram o que realmente aconteceu no recorte escolhido. Quanto mais próximas as barras da linha laranja, mais o histórico segue a teoria.

### Soma das 6 dezenas (média teórica 183)

**O que é:** a soma simples dos 6 números sorteados em cada concurso. A média teórica é `6 * ((1 + 60) / 2) = 183`.

**Como ler na tela:** o histograma costuma formar um sino em torno de `183`. Isso ocorre apenas porque existem muito mais combinações diferentes de 6 números que somam valores centrais (como `170` a `200`) do que combinações que somam extremos (como `30` ou `340`).

### Contrato de Qualidade de Dados e Parquet

**O que é:** antes de qualquer dado ir para o aplicativo, um conjunto automático de checagens (`src/quality.py`) confere se não há concursos duplicados, pulos na sequência, datas inválidas, valores negativos ou dezenas fora de `1` a `60`. Só depois da aprovação o arquivo é salvo em formato **Parquet** (compacto e rápido para análise).

**Como ler na tela:** quando a barra lateral exibe **`Qualidade de dados: Aprovada`**, significa que a base carregada passou por todas as verificações automáticas da última execução do pipeline.

---

## 4. Transparência sobre a fonte oficial e limitações

- **Fonte oficial:** os dados vêm da planilha `MEGA_SENA.xlsx` e da API JSON complementar da **Caixa Econômica Federal**. O coletor descobre o servidor ativo dinamicamente pelo arquivo `params.txt` do portal `loterias.caixa.gov.br` (atualmente `servicebus3`).
- **Atualização desacoplada:** o aplicativo não consulta o site da Caixa enquanto você navega. A coleta oficial roda de forma desacoplada a partir de IP nacional (pois o firewall da Caixa retorna `HTTP 403` para runners em datacenters estrangeiros), e cada atualização passa pelo contrato de qualidade e pelo CI automatizado no GitHub Actions.
- **Limitações conhecidas:** valores monetários são nominais (sem correção por inflação), a série contínua oficial de arrecadação inicia em `2009` (antes disso existem apenas 4 registros isolados em `1998`, `2007` e `R$ 0,01` em `2008`), e `Cidade / UF` reflete a forma histórica de registro da Caixa.
- **Reprodutibilidade:** toda a lógica de coleta, limpeza, validação, estatística e testes (`pytest`) está aberta no repositório para consulta e estudo.
