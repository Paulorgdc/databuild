"""Catálogo versionado de regras de auditoria de medições de obras.

Cada regra possui identificador técnico estável (`id`), versão, categoria, classe e
severidade padrão, nome descritivo em português (`titulo`), o que verifica (`descricao`),
como funciona (`como_funciona`), por que é importante (`por_que_importa`), exemplo prático
(`exemplo_pratico`) e orientação de revisão (`sugestao`).

Princípios:
* nenhuma regra depende de endereço fixo de célula;
* os títulos descrevem a verificação/identificação realizada, sem chamar de "correção"
  o que é apenas detecção ou sinalização de inconsistência.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

CATALOG_VERSION = "3.0.0"

PARAMETROS = {
    "tolerancia_item": 0.011,       # tolerância por resíduo de truncamento em 2 casas decimais
    "tolerancia_grupo": 0.05,       # tolerância acumulada em somatórios de múltiplos itens
    "limiar_dominante": 0.80,       # fração mínima para caracterizar fórmula dominante na coluna
    "limiar_preenchimento": 0.80,   # fração mínima de serviços preenchidos para exigir entrada
    "severidade_por_impacto": {"critica": 0.01, "alta": 0.001, "media": 0.0001},
}


@dataclass(frozen=True)
class Regra:
    id: str
    versao: str
    categoria: str          # estrutura | formula | aritmetica | referencia | controle | entre_medicoes | contrato
    classe: str             # comprovado | suspeita | excecao_legitima | depende_validacao_contratual
    severidade: str         # baixa | media | alta | critica
    titulo: str
    descricao: str
    sugestao: str
    recalculo: bool = False
    como_funciona: str = ""
    por_que_importa: str = ""
    exemplo_pratico: str = ""


def _r(
    id: str,
    categoria: str,
    classe: str,
    sev: str,
    titulo: str,
    descricao: str,
    sugestao: str,
    como_funciona: str,
    por_que_importa: str,
    exemplo_pratico: str,
    recalculo: bool = False,
    versao: str = "2.0.0",
) -> Regra:
    return Regra(
        id=id,
        versao=versao,
        categoria=categoria,
        classe=classe,
        severidade=sev,
        titulo=titulo,
        descricao=descricao,
        sugestao=sugestao,
        recalculo=recalculo,
        como_funciona=como_funciona,
        por_que_importa=por_que_importa,
        exemplo_pratico=exemplo_pratico,
    )


_REGRAS = [
    # --- referências e erros do Excel (6 regras)
    _r(
        "erro_de_fórmula", "referencia", "comprovado", "alta",
        "Identificação de referência ou cálculo inválido no Excel",
        "Verifica se alguma célula de aba visível apresenta erro nativo do Excel (#REF!, #DIV/0!, #N/A, #VALUE! ou equivalente).",
        "Restaurar a referência ou expressão válida em {celula} e recalcular a planilha.",
        "Percorre todas as abas visíveis inspecionando tanto o texto da fórmula quanto o valor armazenado em cache em busca de tokens de erro do Excel.",
        "Um erro nativo interrompe os somatórios dependentes e invalida o fechamento contábil da medição.",
        "Uma exclusão de linha deixa =#REF!*2 na coluna de medição atual e propaga erro até o subtotal da categoria.",
    ),
    _r(
        "erro_em_aba_oculta", "referencia", "suspeita", "baixa",
        "Identificação de erros em aba oculta",
        "Sinaliza abas ocultas que contêm erros nativos do Excel herdados de versões anteriores.",
        "Revisar se nenhuma aba visível depende da aba oculta e remover ou saneá-la.",
        "Inspeciona abas com estado não visível e contabiliza fórmulas e valores com tokens de erro sem contaminar os erros comprovados das abas oficiais.",
        "Evita que abas auxiliares esquecidas mascarem vínculos quebrados ou gerem dúvidas em auditoria externa.",
        "Uma aba rascunho oculta mantém dezenas de células com #REF!, embora nenhuma aba visível a consulte.",
    ),
    _r(
        "dependência_de_aba_oculta", "referencia", "suspeita", "media",
        "Identificação de vínculo com aba oculta",
        "Detecta fórmulas em abas visíveis que buscam valores em abas ocultas da pasta de trabalho.",
        "Transferir o dado de origem para uma aba visível e auditável antes de aprovar a medição.",
        "Analisa as referências entre abas nas fórmulas das planilhas visíveis e cruza com a lista de abas ocultas do arquivo.",
        "Valores lidos de abas ocultas prejudicam a transparência da conferência de engenharia e fiscalização.",
        "O resumo visível referencia ='Memória Oculta'!D12 para compor a quantidade medida de um serviço.",
    ),
    _r(
        "vínculo_externo", "referencia", "suspeita", "media",
        "Identificação de vínculo com arquivo externo",
        "Sinaliza fórmulas que apontam para pastas de trabalho externas fora do arquivo auditado.",
        "Substituir o vínculo externo em {celula} por referência interna ou memória documental explícita.",
        "Identifica referências externas do padrão [n]Planilha!Célula nas fórmulas das abas visíveis.",
        "Vínculos externos congelam valores antigos quando o arquivo é enviado sem a planilha de origem.",
        "Uma célula de quantidade aponta para ='[1]Boletim_Anterior.xlsx'!K45, impossibilitando revalidação isolada.",
    ),
    _r(
        "vínculo_externo_controle", "controle", "comprovado", "alta",
        "Identificação de vínculo externo no controle financeiro",
        "Verifica se o valor da medição na aba de controle financeiro lê outro arquivo em vez do resumo desta própria medição.",
        "Vincular {celula} diretamente à célula de total medido na aba de resumo desta pasta de trabalho.",
        "Inspeciona a coluna de valores medidos por período no controle financeiro e verifica se há referência externa [n].",
        "Faz o quadro financeiro consolidar o faturamento de outro arquivo, descolando o resumo físico do controle de pagamento.",
        "A linha da medição atual no controle financeiro aponta para ='[2]MED_01.xlsx'!N131 em vez do resumo local.",
    ),
    _r(
        "vínculo_para_linha_errada", "controle", "comprovado", "alta",
        "Identificação de vínculo para célula incorreta do resumo",
        "Verifica se o controle financeiro aponta para linha ou coluna diferente do total geral medido na aba de resumo.",
        "Ajustar o vínculo em {celula} para apontar para o total medido do resumo (valor esperado: {esperado}).",
        "Compara o endereço referenciado na coluna de medição do controle financeiro com a coordenada descoberta para o total medido da obra.",
        "Um deslocamento de linhas após inserção de itens faz o controle puxar um subtotal parcial ou linha vazia.",
        "O controle financeiro referencia 'Resumo Medição'!N128 após inclusão de três novos serviços, quando o total passou para N131.",
    ),

    # --- estrutura de somatórios e grupos (5 regras)
    _r(
        "agregação_incompleta", "estrutura", "comprovado", "alta",
        "Verificação de somatório incompleto em categoria ou lote",
        "Verifica se a fórmula de soma de uma categoria, lote ou total cobre exatamente todos os itens subordinados da hierarquia.",
        "Ajustar o intervalo da fórmula em {celula} para abranger todos os itens subordinados (valor esperado: {esperado}).",
        "Reconstrói a árvore hierárquica pelo código dos itens e compara o conjunto de linhas somadas em SUM, SUBTOTAL ou soma explícita com os filhos reais.",
        "Itens fora da faixa de soma deixam serviços efetivamente executados fora do faturamento ou do acumulado contratual.",
        "Uma seção com cinco serviços nas linhas 6 a 10 utiliza =SUM(N6:N9), deixando o quinto serviço de fora do subtotal.",
        recalculo=True,
    ),
    _r(
        "agregação_coluna_trocada", "estrutura", "comprovado", "alta",
        "Identificação de somatório apontando para coluna trocada",
        "Detecta fórmulas agregadoras que somam valores de outra coluna que não a própria coluna calculada.",
        "Ajustar a coluna referenciada na fórmula de {celula} para corresponder à própria grandeza.",
        "Extrai a coluna das células somadas na expressão agregadora e compara com a coluna onde a fórmula está posicionada.",
        "Somar coluna trocada mistura grandezas distintas, como contrato com medição atual ou acumulado anterior com saldo.",
        "Na coluna de acumulado atual (L), o cabeçalho do grupo contém =SUBTOTAL(9,N20:N25), copiando apenas a medição do mês.",
    ),
    _r(
        "faixa_invade_grupo_vizinho", "estrutura", "suspeita", "baixa",
        "Identificação de faixa de subtotal invadindo grupo seguinte",
        "Sinaliza fórmulas SUBTOTAL cuja faixa se estende até o cabeçalho da categoria imediatamente seguinte.",
        "Delimitar a faixa de {celula} exatamente até o último serviço pertencente à categoria.",
        "Compara o limite final da faixa de SUBTOTAL com a última folha da categoria e verifica se alcança linha de outro grupo.",
        "Embora SUBTOTAL ignore outro SUBTOTAL aninhado, a substituição futura do grupo vizinho por constante ou SUM gera dupla contagem imediata.",
        "Uma categoria com itens nas linhas 57 e 58 usa =SUBTOTAL(9,M57:M59), alcançando o cabeçalho da seção seguinte na linha 59.",
    ),
    _r(
        "soma_de_razões", "estrutura", "suspeita", "baixa",
        "Identificação de soma indevida de percentuais em grupos",
        "Sinaliza colunas de proporção ou avanço percentual que somam os percentuais dos itens em vez de dividir o acumulado pelo contrato do grupo.",
        "Substituir a soma simples em {celula} pela razão entre o valor acumulado e o valor contratado do próprio grupo.",
        "Identifica colunas percentuais de avanço e verifica se as linhas de grupo aplicam SUM ou SUBTOTAL sobre percentuais de itens com pesos distintos.",
        "Somar percentuais heterogêneos produz indicadores superiores a 100% sem significado físico ou financeiro.",
        "Cinco itens 100% medidos fazem o cabeçalho da seção exibir 500% de avanço por usar =SUBTOTAL(9,J12:J16).",
    ),
    _r(
        "folha_com_somatório", "formula", "comprovado", "alta",
        "Identificação de serviço calculado por somatório",
        "Verifica se um item de serviço (folha) está sendo calculado por SUM ou SUBTOTAL de outras linhas em vez de quantidade multiplicada pelo preço unitário.",
        "Restaurar em {celula} a fórmula de medição do serviço (quantidade medida multiplicada pelo preço unitário).",
        "Cruza o tipo estrutural da linha (serviço com unidade) com a presença de funções agregadoras SUM ou SUBTOTAL em coluna calculada.",
        "Um serviço com fórmula de soma duplica os valores dos serviços vizinhos assim que houver medição no grupo.",
        "Um serviço na linha 52 contém =SUM(N53:N57) em vez de =TRUNC(K52*G52,2), somando indevidamente os itens seguintes.",
    ),

    # --- fórmulas e preenchimento (4 regras)
    _r(
        "fórmula_ausente_ou_divergente", "formula", "comprovado", "alta",
        "Identificação de fórmula ausente ou divergente do padrão",
        "Detecta células vazias, preenchidas com constante digitada ou com expressão diferente onde a estrutura da coluna exige fórmula padronizada.",
        "Inserir ou restaurar a fórmula esperada em {celula} e conferir o valor recalculado ({esperado}).",
        "Normaliza as fórmulas em deslocamentos relativos R1C1 por tipo de linha e identifica células sem fórmula ou fora do padrão dominante da coluna e da hierarquia.",
        "A omissão de fórmula em item ou subtotal interrompe o transporte do valor medido para o acumulado e distorce o saldo contratual.",
        "Um serviço mede 4.000,00 no mês, mas a célula de acumulado atual está em branco em vez de conter =M91+N91.",
        recalculo=True,
    ),
    _r(
        "entrada_ausente", "formula", "suspeita", "alta",
        "Identificação de parâmetro de entrada em branco",
        "Sinaliza campos primários obrigatórios (quantidade contratada, preço unitário ou acumulado anterior quando exigido) deixados em branco em meio aos demais serviços.",
        "Conferir a documentação da medição e preencher {celula} ou registrar justificativa formal quando aplicável.",
        "Calcula a taxa de preenchimento de cada coluna de entrada entre os serviços e aponta lacunas onde pelo menos 80% das folhas possuem valor.",
        "Entradas primárias em branco impedem ou zeram silenciosamente o cálculo de contrato ou de acumulado em medições isoladas.",
        "Em uma segunda medição analisada isoladamente, 87 serviços trazem acumulado anterior preenchido e um serviço ativo aparece em branco.",
    ),
    _r(
        "constante_embutida_em_fórmula", "formula", "suspeita", "media",
        "Identificação de constante numérica embutida em fórmula",
        "Sinaliza divisores, fatores ou percentuais fixos digitados diretamente dentro da fórmula sem referência a célula de parâmetro.",
        "Parametrizar o fator utilizado em {celula} em célula identificada ou documentar o critério de rateio no boletim.",
        "Remove referências de células e argumentos de arredondamento padrão (como TRUNC de 2 casas) para isolar literais numéricos embutidos.",
        "Literais fixos em fórmulas dificultam rastrear se o rateio corresponde ao prazo contratual vigente ou a ajuste ad hoc.",
        "Itens de administração ou canteiro calculam a quantidade medida como =F18/3 diretamente na célula de medição.",
    ),
    _r(
        "total_sem_fórmula", "formula", "comprovado", "alta",
        "Identificação de linha de total geral sem fórmula",
        "Verifica se a linha de total geral da obra deixou alguma coluna calculada em branco ou sem expressão de totalização.",
        "Inserir a fórmula de totalização dos lotes em {celula} (valor esperado: {esperado}).",
        "Localiza a linha de total geral da obra e verifica se todas as colunas financeiras e percentuais calculadas possuem fórmula ativa.",
        "Quando o total geral fica sem fórmula, o resumo exibe zero ou valor congelado para toda a obra naquela coluna.",
        "A linha 131 soma os sete lotes em contrato, medição e saldo, mas deixa a célula de acumulado atual vazia.",
        recalculo=True,
    ),

    # --- aritmética e recálculo independente (5 regras)
    _r(
        "valor_contrato_incoerente", "aritmetica", "comprovado", "alta",
        "Conferência do valor contratado do serviço",
        "Verifica se o valor contratado armazenado no serviço corresponde a quantidade contratada multiplicada pelo preço unitário (truncado em duas casas).",
        "Revisar {celula} em confronto com a planilha orçamentária contratada (valor recalculado: {esperado}).",
        "Multiplica quantidade contratada por preço unitário com aritmética decimal exata e truncamento em centavos, comparando com o valor armazenado.",
        "Qualquer divergência no valor contratado do item contamina todos os saldos e percentuais de avanço da obra.",
        "Um serviço com quantidade 10,00 e preço 25,00 armazena 260,00 de contrato em vez de 250,00.",
        recalculo=True,
    ),
    _r(
        "identidade_quebrada", "aritmetica", "comprovado", "alta",
        "Conferência das identidades aritméticas do serviço",
        "Verifica em cada serviço se medição atual = quantidade × preço, acumulado atual = anterior + medição atual e saldo = contrato − acumulado atual.",
        "Revisar a fórmula ou valor armazenado em {celula} para restabelecer a identidade contábil (valor esperado: {esperado}).",
        "Aplica as identidades horizontais sobre os operandos da linha e confronta o resultado com o valor gravado na célula.",
        "Quebras de identidade aritmética na linha do serviço originam erros primários que se espalham por toda a planilha.",
        "Um serviço apresenta medição atual digitada manualmente diferente do produto entre quantidade medida e preço unitário.",
        recalculo=True,
    ),
    _r(
        "divergência_financeira_agregada", "aritmetica", "comprovado", "alta",
        "Conferência de subtotal de categoria ou lote",
        "Verifica se o valor armazenado em uma categoria, lote ou total obedece à sua identidade válida (soma dos itens subordinados ou identidade horizontal equivalente).",
        "Revisar o subtotal em {celula} para refletir todos os itens subordinados (valor esperado: {esperado}).",
        "Compara o valor armazenado do grupo com a soma dos seus filhos diretos, respeitando fórmulas horizontais equivalentes válidas (como saldo = contrato − acumulado ou acumulado = anterior + medição).",
        "Valores colados como constante truncada ou somas parciais em cabeçalhos de grupo suprimem valores reais medidos nos serviços.",
        "O acumulado anterior de uma categoria foi colado como constante somando apenas quatro dos cinco serviços subordinados.",
        recalculo=True,
    ),
    _r(
        "total_vs_soma_das_folhas", "aritmetica", "comprovado", "alta",
        "Conferência do total geral frente à soma dos serviços",
        "Verifica por conservação contábil se o total geral da obra coincide com a soma independente de todos os serviços individuais.",
        "Revisar primeiro as ocorrências primárias indicadas nas causas raiz; {celula} convergirá para {esperado} após o recálculo.",
        "Soma diretamente cada grandeza financeira sobre todos os serviços (folhas) recalculados e confronta com o valor registrado na linha de total geral.",
        "Garante que nenhum erro intermediário em categorias ou lotes passe despercebido no fechamento global da medição.",
        "Uma omissão de 98,69 em uma subcategoria faz o total medido da obra fechar abaixo da soma real dos 88 serviços.",
        recalculo=True,
    ),
    _r(
        "valor_armazenado_diverge_do_recalculo", "aritmetica", "comprovado", "media",
        "Identificação de efeito em cascata no recálculo independente",
        "Sinaliza células cuja fórmula própria está correta, mas cujo valor armazenado está incorreto por herdar erro primário de células precedentes.",
        "Não alterar a fórmula de {celula}; revisar primeiro as causas raiz indicadas para que a célula reflita {esperado} ao recalcular.",
        "Compara o valor armazenado de células localmente íntegras com o valor obtido pela propagação completa das entradas primárias e rastreia todas as causas raiz a montante.",
        "Separa claramente onde está o defeito real (erro primário) de onde apenas aparece a consequência (cascata), impedindo alterações indevidas em fórmulas corretas e dupla contagem financeira.",
        "O saldo de um lote usa a fórmula válida =H80-L80, mas exibe saldo inflado porque o acumulado L80 herdou seções sem fórmula.",
        recalculo=True,
    ),

    # --- exceções legítimas (2 regras)
    _r(
        "resíduo_de_truncamento", "aritmetica", "excecao_legitima", "baixa",
        "Registro de resíduo de centavos por truncamento",
        "Registra saldos residuais de até um centavo em serviços integralmente medidos decorrentes do uso da função TRUNC em duas casas decimais.",
        "Nenhuma alteração necessária; trata-se de comportamento esperado da convenção de truncamento.",
        "Identifica serviços com avanço completo cujo saldo residual absoluto situa-se entre meio centavo e o limite de tolerância de truncamento.",
        "Evita classificar como erro contábil diferenças de um centavo inerentes ao padrão contratual de truncamento.",
        "Um serviço com 3 unidades ao preço de 3,333 trunca o contrato em 9,99 e apresenta resíduo de truncamento sem erro de medição.",
    ),
    _r(
        "acumulado_anterior_digitado_em_grupos", "aritmetica", "excecao_legitima", "baixa",
        "Registro de acumulado anterior informado como constante em grupos",
        "Registra que a coluna de acumulado anterior contém valores numéricos colados em cabeçalhos de categoria ou lote, prática aceitável quando coincidem com a soma dos serviços.",
        "Nenhuma ação obrigatória quando os valores coincidirem; recomenda-se preferir fórmulas de subtotal para evitar divergências futuras.",
        "Verifica linhas de grupo com valores constantes na coluna de acumulado anterior; eventuais divergências numéricas reais são apuradas pelas regras aritméticas.",
        "Documenta transparência sobre valores estáticos herdados de boletins anteriores sem gerar falsos positivos onde a soma bate.",
        "Ao abrir nova medição, os valores acumulados da medição anterior foram colados como números também nas linhas de cabeçalho de lote.",
    ),

    # --- contrato e validação documental (3 regras)
    _r(
        "medido_acima_do_contrato", "contrato", "depende_validacao_contratual", "media",
        "Verificação de valor acumulado superior ao contratado",
        "Sinaliza serviços ou total da obra cujo valor acumulado medido ultrapassa o valor contratado vigente na planilha.",
        "Conferir se há termo aditivo ou realinhamento aprovado; sem respaldo contratual, limitar o acumulado a {esperado}.",
        "Compara o valor acumulado atual com o valor contratado da própria linha além da tolerância de centavos.",
        "Execução acima do contratado exige formalização por aditivo contratual antes de pagamento para evitar glosa.",
        "Um serviço contratado por 300,00 apresenta acumulado medido de 330,00 sem aditivo registrado na planilha.",
        recalculo=True,
    ),
    _r(
        "contrato_controle_vs_resumo", "contrato", "depende_validacao_contratual", "alta",
        "Conferência do valor contratual entre controle financeiro e resumo",
        "Verifica se o valor contratual exibido no cabeçalho do controle financeiro coincide com o total contratado na aba de resumo.",
        "Conferir o contrato e termos aditivos vigentes para alinhar o controle financeiro e o resumo ({esperado}).",
        "Localiza o valor contratual de referência no controle financeiro e compara com o total contratado na linha final do resumo da medição.",
        "Divergências entre as duas abas podem indicar aditivo ou supressão lançado em apenas um dos quadros da medição.",
        "O controle financeiro registra um aditamento que ainda não foi distribuído nos itens da aba de resumo.",
    ),
    _r(
        "mesmo_serviço_preço_ou_unidade_diferente", "contrato", "suspeita", "media",
        "Verificação de mesmo código de serviço com preço ou unidade distintos",
        "Sinaliza ocorrências em que o mesmo código referencial de serviço aparece em frentes diferentes da planilha com preço unitário ou unidade divergentes.",
        "Confirmar na planilha contratual se a diferença de preço ou unidade entre os lotes possui justificativa específica.",
        "Agrupa os serviços da mesma medição pelo par (código de referência, fonte) e verifica variações de preço unitário ou unidade de medida.",
        "Ajuda a distinguir composições legitimamente diferenciadas de erros de digitação na tabela de preços unitários.",
        "O mesmo código SINAPI aparece em dois lotes distintos com preços unitários diferentes sem observação explicativa.",
    ),

    # --- controle financeiro e cronograma (6 regras)
    _r(
        "período_repetido", "controle", "comprovado", "alta",
        "Verificação de período de medição repetido",
        "Verifica no controle financeiro se duas medições seguidas apresentam exatamente as mesmas datas de início e fim.",
        "Atualizar as datas de início e término do período em {celula} conforme o boletim de medição vigente.",
        "Lê a sequência cronológica de períodos na tabela do controle financeiro e identifica datas idênticas em linhas consecutivas.",
        "Datas repetidas indicam esquecimento de atualização do cabeçalho ao copiar a planilha da medição anterior.",
        "A 2ª medição mantém o período 01/09 a 30/09 idêntico ao da 1ª medição.",
    ),
    _r(
        "período_sobreposto", "controle", "comprovado", "alta",
        "Verificação de sobreposição cronológica entre medições",
        "Verifica se a data inicial de uma medição começa antes ou no mesmo dia da data final da medição imediatamente anterior.",
        "Revisar o intervalo cronológico informado em {celula} para eliminar sobreposição de datas.",
        "Compara a data inicial de cada medição no controle financeiro com a data de encerramento da medição precedente.",
        "Períodos sobrepostos comprometem a rastreabilidade jurídica e contratual da competência de faturamento.",
        "A medição seguinte inicia em 25/09 embora a medição anterior tenha encerrado em 30/09.",
    ),
    _r(
        "lacuna_entre_períodos", "controle", "suspeita", "media",
        "Identificação de intervalo sem cobertura entre medições",
        "Sinaliza saltos de dias sem cobertura cronológica entre o término de uma medição e o início da medição seguinte.",
        "Confirmar se houve paralisação formal ou ajustar a data inicial em {celula}.",
        "Calcula a diferença em dias corridos entre o fim da medição anterior e o início da medição subsequente no controle financeiro.",
        "Permite confirmar se houve ordem de paralisação documentada ou simples erro de digitação de datas.",
        "A 1ª medição termina em 30/09 e a 2ª medição inicia apenas em 15/10 sem registro de suspensão.",
    ),
    _r(
        "controle_vs_resumo", "controle", "comprovado", "alta",
        "Conferência do valor da medição entre controle financeiro e resumo",
        "Verifica se o valor medido no período registrado no controle financeiro reflete o total medido recalculado na aba de resumo.",
        "Revisar {celula} e as causas primárias no resumo da medição (valor esperado: {esperado}).",
        "Compara o valor da medição no controle financeiro com o total medido da aba de resumo (armazenado e recalculado), distinguindo erro próprio do controle de cascata vinda do resumo.",
        "Assegura que o valor levado para faturamento no quadro financeiro coincida com a execução física real apurada nos serviços.",
        "Uma soma incompleta de -98,69 no resumo propaga-se pelo vínculo ='Resumo Medição'!N131 para a linha de faturamento do controle financeiro.",
        recalculo=True,
    ),
    _r(
        "acumulado_controle_vs_resumo", "controle", "comprovado", "alta",
        "Conferência do acumulado entre controle financeiro e resumo",
        "Verifica a consistência entre o valor acumulado no controle financeiro, o total acumulado armazenado no resumo e o total acumulado recalculado.",
        "Revisar as causas primárias na aba de resumo (e eventuais constantes históricas no controle) para alinhar o acumulado em {esperado}.",
        "Confronta o acumulado da última medição no controle financeiro com o acumulado da aba de resumo e rastreia se a divergência decorre de fórmulas válidas alimentadas por erros no resumo.",
        "Impede tomar o resumo defeituoso como verdade contra o controle (ou vice-versa), revelando perdas de transporte entre medições.",
        "O controle financeiro soma 1ª + 2ª medição em 410.000,00, enquanto o resumo exibe 406.000,00 por ter perdido 4.000,00 no transporte do acumulado anterior.",
        recalculo=True,
    ),
    _r(
        "divergência_cronograma_resumo", "controle", "comprovado", "media",
        "Conferência do cronograma físico-financeiro com a medição",
        "Verifica se a aba de cronograma físico-financeiro (CFF) herda divergências das células vinculadas ao resumo da medição ou valores históricos desatualizados.",
        "Revisar primeiro as causas raiz no resumo da medição (e eventuais valores fixados de meses anteriores) para reconciliar {celula} em {esperado}.",
        "Inspeciona abas visíveis de cronograma que referenciam os lotes do resumo da medição e verifica se os totais mensais/acumulados divergem do recálculo independente.",
        "Mantém o cronograma físico-financeiro aderente ao valor contratual total e à medição real de cada período.",
        "O cronograma lê ='Resumo Medição'!N4 com -98,69 a menor e fecha o total previsto da obra 98,69 abaixo do contrato.",
        recalculo=True,
    ),

    # --- continuidade entre medições consecutivas (4 regras)
    _r(
        "item_removido_entre_medicoes", "entre_medicoes", "depende_validacao_contratual", "alta",
        "Verificação de serviço suprimido entre medições",
        "Identifica serviços presentes na medição anterior que deixaram de existir na medição seguinte.",
        "Confirmar termo aditivo de supressão e verificar se o acumulado anterior da categoria foi devidamente ajustado.",
        "Compara o conjunto de códigos hierárquicos de serviços entre medições consecutivas da mesma obra e confere eventual resíduo no grupo pai.",
        "Remoções sem respaldo contratual ou com saldo residual mantido no cabeçalho distorcem o histórico acumulado.",
        "Um serviço medido na medição anterior é excluído da planilha seguinte sem ajuste correspondente ou termo de supressão.",
    ),
    _r(
        "item_incluido_entre_medicoes", "entre_medicoes", "depende_validacao_contratual", "media",
        "Verificação de novo serviço incluído entre medições",
        "Identifica serviços inexistentes na medição anterior que passaram a integrar a planilha na medição atual.",
        "Confirmar o termo aditivo contratual que formaliza a inclusão do serviço em {celula}.",
        "Compara os códigos de serviço de medições consecutivas e lista itens recém-inseridos com seus valores contratuais.",
        "Novos serviços exigem aprovação contratual formal antes de medição e pagamento.",
        "Um item extra é adicionado ao final de uma seção na 2ª medição sem registro de aditivo no controle financeiro.",
    ),
    _r(
        "cadastro_alterado_entre_medicoes", "entre_medicoes", "depende_validacao_contratual", "media",
        "Verificação de alteração cadastral de serviço entre medições",
        "Identifica mudanças de quantidade contratada, preço unitário, valor de contrato, unidade ou código de referência em um mesmo serviço entre medições.",
        "Confirmar o termo aditivo, apostilamento ou reequilíbrio que respalda a alteração observada em {celula}.",
        "Compara os atributos contratuais de cada serviço comum a duas medições consecutivas.",
        "Alterações unilaterais de preço unitário ou quantidade contratada sem aditivo invalidam o saldo contratual.",
        "O preço unitário de um serviço muda entre a 1ª e a 2ª medição sem termo aditivo registrado.",
    ),
    _r(
        "acumulado_anterior_descontinuo", "entre_medicoes", "comprovado", "alta",
        "Conferência do acumulado anterior entre medições consecutivas",
        "Verifica se o acumulado anterior informado em cada serviço na medição atual coincide exatamente com o acumulado atual recalculado (e armazenado) da medição imediatamente anterior.",
        "Reconciliar {celula} na medição atual com o acumulado atual apurado ao final da medição anterior ({esperado}).",
        "Compara para cada serviço de cadastro inalterado o valor de acumulado anterior da medição N com o acumulado final recalculado da medição N−1, preservando rastreabilidade entre os dois arquivos.",
        "Garante continuidade contábil entre boletins: valores esquecidos na cópia ou recalculados sobre bases subavaliadas amputam valores já medidos e faturados.",
        "Um serviço que mediu 4.000,00 na 1ª medição (mas tinha fórmula ausente em L) é copiado em branco para o acumulado anterior da 2ª medição, suprimindo 4.000,00 do histórico.",
        recalculo=True,
    ),
]

CATALOGO: dict[str, Regra] = {r.id: r for r in _REGRAS}


def get(regra_id: str) -> Regra:
    return CATALOGO[regra_id]


def as_json() -> dict:
    return {
        "versao": CATALOG_VERSION,
        "parametros": PARAMETROS,
        "regras": [asdict(r) for r in CATALOGO.values()],
    }
