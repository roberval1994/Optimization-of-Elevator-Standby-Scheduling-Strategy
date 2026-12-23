# -*- coding: utf-8 -*-
"""Gera um PDF didatico explicando o notebook uppeak_simulation.ipynb.

Parte 1-8: explicacao tecnica detalhada (sub-zoning + batch dispatch).
Parte final: apresentacao simplificada, sem termos tecnicos.
Mesmo estilo visual do PDF do realtime_simulation.
"""

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_JUSTIFY, TA_CENTER, TA_LEFT
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle,
    HRFlowable,
)

OUTPUT = "Explicacao_uppeak_simulation.pdf"

# ---------------------------------------------------------------- paleta ---
VERDE = colors.HexColor("#27AE60")
LARANJA = colors.HexColor("#E67E22")
AZUL = colors.HexColor("#2C3E50")
AZUL_MED = colors.HexColor("#2980B9")
CINZA = colors.HexColor("#7F8C8D")
CINZA_CLARO = colors.HexColor("#ECF0F1")
AZUL_SUAVE = colors.HexColor("#EAF2F8")

styles = getSampleStyleSheet()

h1 = ParagraphStyle("h1", parent=styles["Heading1"], fontName="Helvetica-Bold",
                    fontSize=19, textColor=AZUL, spaceBefore=6, spaceAfter=10,
                    leading=23)
h2 = ParagraphStyle("h2", parent=styles["Heading2"], fontName="Helvetica-Bold",
                    fontSize=14, textColor=AZUL, spaceBefore=14, spaceAfter=6,
                    leading=18)
h3 = ParagraphStyle("h3", parent=styles["Heading3"], fontName="Helvetica-Bold",
                    fontSize=11.5, textColor=LARANJA, spaceBefore=10, spaceAfter=4,
                    leading=15)
body = ParagraphStyle("body", parent=styles["BodyText"], fontName="Helvetica",
                      fontSize=10.3, leading=15.5, alignment=TA_JUSTIFY,
                      spaceAfter=7, textColor=colors.HexColor("#1C2833"))
bullet = ParagraphStyle("bullet", parent=body, leftIndent=16, bulletIndent=4,
                        spaceAfter=4)
code = ParagraphStyle("code", parent=styles["BodyText"], fontName="Courier",
                      fontSize=9, leading=12.5, textColor=colors.HexColor("#154360"),
                      backColor=CINZA_CLARO, borderPadding=6, spaceBefore=4,
                      spaceAfter=8, leftIndent=4, rightIndent=4)
cap = ParagraphStyle("cap", parent=body, fontSize=9, textColor=CINZA,
                     alignment=TA_CENTER, spaceAfter=10)
big = ParagraphStyle("big", parent=body, fontSize=12.5, leading=19,
                     alignment=TA_LEFT, spaceAfter=10)

cover_title = ParagraphStyle("ct", parent=h1, fontSize=27, alignment=TA_CENTER,
                             leading=32, textColor=AZUL, spaceAfter=8)
cover_sub = ParagraphStyle("cs", parent=body, fontSize=13, alignment=TA_CENTER,
                           textColor=CINZA, spaceAfter=4)


def P(txt, style=body):
    return Paragraph(txt, style)


def B(txt):
    return Paragraph(txt, bullet, bulletText="•")


def rule(color=VERDE, w=1.1):
    return HRFlowable(width="100%", thickness=w, color=color,
                      spaceBefore=2, spaceAfter=10)


def table(data, col_widths, header_bg=AZUL, header_fg=colors.white,
          body_font=9.2, header_font=9.6):
    t = Table(data, colWidths=col_widths, repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("TEXTCOLOR", (0, 0), (-1, 0), header_fg),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), header_font),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 1), (-1, -1), body_font),
        ("TEXTCOLOR", (0, 1), (-1, -1), colors.HexColor("#1C2833")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#BDC3C7")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, CINZA_CLARO]),
    ]
    t.setStyle(TableStyle(style))
    return t


story = []

# ============================================================== CAPA ======
story.append(Spacer(1, 70))
story.append(P("Estrategia de Uppeak", cover_title))
story.append(P("Sub-zoning + Batch Dispatch", ParagraphStyle(
    "ct2", parent=cover_title, fontSize=18, textColor=VERDE, spaceAfter=10)))
story.append(Spacer(1, 6))
story.append(rule(VERDE, 2))
story.append(Spacer(1, 10))
story.append(P("Como funciona o notebook <b>uppeak_simulation.ipynb</b>", cover_sub))
story.append(P("Reduzir o tempo de espera no pico matinal de subida", cover_sub))
story.append(Spacer(1, 36))

box_data = [
    ["Sistema", "Despacho", "Standby", "Especial no uppeak"],
    ["Comum (baseline)", "closest-car", "Nao", "Nao"],
    ["Otimizado (artigo)", "closest-car + standby", "Sim (controle de fase)", "Nao"],
    ["Uppeak (esta estrategia)", "closest-car + standby", "Sim", "Sub-zoning + batch"],
]
story.append(table(box_data, [40 * mm, 42 * mm, 42 * mm, 40 * mm], body_font=8.4,
                   header_font=8.6))
story.append(Spacer(1, 34))
story.append(P("Documento explicativo gerado a partir do codigo-fonte do projeto<br/>"
               "<font color='#7F8C8D'>Modulos analisados: uppeak_strategy.py, realtime_engine.py, "
               "custom_demand_profile.py</font>", cap))
story.append(PageBreak())

# ============================================================== SUMARIO ===
story.append(P("Sumario", h1))
story.append(rule())
sumario = [
    ("Visao geral", "Um terceiro sistema, especializado no uppeak"),
    ("1. O que e o uppeak e por que e um caso a parte", "O gargalo do intervalo do lobby"),
    ("2. Sub-zoning (sub-zoneamento)", "Cada elevador atende uma faixa de andares"),
    ("3. Batch dispatch (despacho em lote)", "A cabine so parte quando enche ou estoura o tempo"),
    ("4. Standby forcado ao lobby", "No uppeak, o elevador vazio volta ao terreo"),
    ("5. Quando a estrategia liga e desliga", "A deteccao de fase decide tudo"),
    ("6. Qual algoritmo, qual metodo, de qual artigo", "Regras online de controle de grupo"),
    ("7. O que o notebook mostra na tela", "Os tres sistemas e os relatorios"),
    ("8. Honestidade sobre o escopo", "Onde a estrategia compensa (e onde nao)"),
    ("Apresentacao simplificada (sem termos tecnicos)", "Para explicar a qualquer pessoa"),
]
rows = [["Secao", "Conteudo"]]
for a, b in sumario:
    rows.append([a, b])
story.append(table(rows, [98 * mm, 67 * mm], body_font=9.3))
story.append(PageBreak())

# ============================================================== VISAO GERAL
story.append(P("Visao geral", h1))
story.append(rule())
story.append(P(
    "Este notebook e irmao do <b>realtime_simulation.ipynb</b>: roda um dia de elevadores em tempo "
    "acelerado, com os mesmos dois sistemas (comum e otimizado) sob a mesma demanda. A novidade e "
    "um <b>terceiro sistema</b>, especializado em reduzir o tempo de espera durante o <b>uppeak</b> "
    "- o pico matinal em que quase todo mundo entra pelo terreo e sobe."))
story.append(P(
    "Os tres sistemas rodam no <b>mesmo relogio</b> e recebem <b>a mesma demanda</b>, injetada "
    "passageiro a passageiro no instante exato da chegada. Qualquer diferenca de desempenho vem so "
    "da estrategia, nunca do acaso."))
story.append(P(
    "O ponto central: a metrica que importa aqui <b>nao</b> e a media de espera do dia inteiro, e "
    "sim a <b>espera dos passageiros que chegam durante o uppeak</b>. E nessa janela que a "
    "estrategia precisa provar seu valor (secao 7 do notebook)."))
story.append(P(
    "Toda a logica nova vive em <b>uppeak_strategy.py</b>, construido <b>por cima</b> do "
    "realtime_engine.py sem alterar o motor existente. Ele reaproveita o modelo fisico, o modelo de "
    "energia e a deteccao de fase ja validados no projeto."))
story.append(PageBreak())

# ============================================================== 1. UPPEAK ==
story.append(P("1. O que e o uppeak e por que e um caso a parte", h1))
story.append(rule())
story.append(P(
    "De manha, quase todos os passageiros entram pelo <b>terreo (andar 0)</b> e sobem. Nesse "
    "regime, o tempo de espera <b>nao</b> e dominado por 'qual elevador esta mais perto da "
    "chamada'. Ele e dominado pelo <b>intervalo entre partidas do lobby</b>: com que frequencia "
    "uma cabine vazia volta ao terreo para levar o proximo grupo."))
story.append(P(
    "A literatura de controle de grupo (EGCS) chama isso de <b>interval</b> - o tempo medio ate "
    "haver uma cabine pronta a servir no terreo. Portanto, a equacao do uppeak e simples:"))
story.append(P(
    "reduzir a espera no uppeak = <b>encurtar esse intervalo</b> + <b>levar mais gente por "
    "viagem</b>.", big))
story.append(P(
    "A estrategia ataca os dois lados dessa conta com duas tecnicas classicas (secoes 2 e 3), "
    "ativadas <b>somente quando a fase detectada e uppeak</b>. Fora do uppeak, o sistema se "
    "comporta exatamente como o otimizado do artigo (closest-car + standby + controlador de fase)."))
story.append(PageBreak())

# ============================================================== 2. ZONING ==
story.append(P("2. Sub-zoning (sub-zoneamento)", h1))
story.append(rule())
story.append(P(
    "Os andares acima do terreo sao particionados em <b>faixas contiguas, uma por elevador</b>. "
    "Durante o uppeak, cada cabine atende preferencialmente as chamadas de subida cujo "
    "<b>destino</b> cai na sua faixa."))
story.append(P("Como as zonas sao montadas (build_zones)", h3))
story.append(P(
    "A funcao divide os andares de forma equilibrada. Por exemplo, um predio de 12 andares com 3 "
    "elevadores (lobby = 0) resulta em:"))
story.append(P(
    "Elevador 0 -> andares 1, 2, 3, 4<br/>"
    "Elevador 1 -> andares 5, 6, 7<br/>"
    "Elevador 2 -> andares 8, 9, 10, 11", code))
story.append(P("Por que isso ajuda", h3))
story.append(P(
    "Com cada cabine servindo uma faixa estreita, <b>cada viagem sobe menos e para menos vezes</b>. "
    "Resultado: a cabine <b>retorna ao lobby mais rapido</b>, o intervalo entre partidas cai, e os "
    "passageiros esperam menos."))
story.append(P("Como isso aparece no despacho", h3))
story.append(P(
    "No metodo <font face='Courier'>assign_passenger</font>, se a fase e uppeak e a chamada e de "
    "subida a partir do lobby, o passageiro e atribuido diretamente ao <b>elevador dono da zona do "
    "destino</b> (<font face='Courier'>_zone_owner</font>). Chamadas que nao se encaixam numa zona "
    "- ou qualquer chamada fora do uppeak - caem no despacho <b>closest-car</b> herdado do motor."))
story.append(PageBreak())

# ============================================================== 3. BATCH ===
story.append(P("3. Batch dispatch (despacho em lote)", h1))
story.append(rule())
story.append(P(
    "Uma cabine parada no terreo <b>nao parte a cada chamada individual</b>. Ela segura a partida "
    "ate valer a pena subir, acumulando passageiros. Assim sobe mais cheia e faz menos viagens "
    "quase vazias."))
story.append(P("Os dois gatilhos de partida", h3))
story.append(P("A cabine segura no lobby ate <b>um</b> destes acontecer (o que vier primeiro):"))
story.append(B("<b>gatilho de carga</b>: atingiu uma fracao da capacidade "
               "(<font face='Courier'>load_fraction</font>, padrao 60%);"))
story.append(B("<b>gatilho de tempo</b>: estourou o tempo maximo de espera no lobby "
               "(<font face='Courier'>max_hold_min</font>, padrao ~0,4-0,5 min)."))
story.append(P(
    "A regra esta em <font face='Courier'>should_hold_at_lobby</font>: ela retorna 'segurar' "
    "enquanto <b>nenhum</b> gatilho de partida disparou. Enquanto segura, a cabine fica no estado "
    "<font face='Courier'>holding_lobby</font> e reavalia a cada instante curto."))
story.append(P("Condicoes para o batch valer", h3))
story.append(P("O batch so age quando <b>todas</b> estas condicoes valem:"))
story.append(B("o batch esta habilitado <b>e</b> a fase corrente e uppeak;"))
story.append(B("a cabine esta no lobby, sem ninguem a bordo (so gente esperando embarcar);"))
story.append(B("ha pelo menos uma chamada de subida ja atribuida a ela."))
story.append(P(
    "Fora do uppeak, nao ha segura: a cabine parte imediatamente, como o baseline. A implementacao "
    "fica num elevador especializado (<font face='Courier'>UppeakElevator</font>) que herda todo o "
    "resto do motor e so acrescenta essa pausa no lobby."))
story.append(PageBreak())

# ============================================================== 4. STANDBY ==
story.append(P("4. Standby forcado ao lobby", h1))
story.append(rule())
story.append(P(
    "No sistema otimizado padrao, uma cabine ociosa vai para o andar de maior escore combinado "
    "(demanda + energia). No uppeak, a estrategia faz algo mais direto: <b>forca o andar de standby "
    "ao proprio lobby (terreo)</b>, onde a demanda esta concentrada."))
story.append(P(
    "No metodo <font face='Courier'>compute_standby_floor</font>, se a fase e uppeak, a resposta e "
    "simplesmente o andar do lobby; caso contrario, usa o standby padrao do motor (escore de "
    "demanda + energia com decaimento temporal)."))
story.append(P(
    "Isso <b>encurta o intervalo de partidas</b>: assim que uma cabine termina uma viagem, ela ja "
    "volta ao terreo e fica pronta para o proximo grupo. A inspiracao vem do artigo do projeto, que "
    "mostra que no uppeak os andares de standby escolhidos se concentram perto do terreo - aqui a "
    "ideia e levada ao limite."))
story.append(PageBreak())

# ============================================================== 5. FASE ====
story.append(P("5. Quando a estrategia liga e desliga", h1))
story.append(rule())
story.append(P(
    "Tudo gira em torno da <b>deteccao de fase</b>. Sub-zoning, batch e standby no lobby so agem "
    "enquanto a fase corrente e <b>uppeak</b>. E a mesma deteccao ja usada no projeto: classifica a "
    "fase do dia pela proporcao das chegadas recentes (so o passado -> continua online)."))
story.append(P(
    "A fase e detectada <b>uma vez</b>, no sistema otimizado, e <b>reusada</b> pelo sistema de "
    "uppeak - o <font face='Courier'>UppeakElevatorSystem</font> le a fase do "
    "<font face='Courier'>PhaseController</font> do otimizado. Assim os dois 'veem' o mesmo dia e a "
    "comparacao e justa."))
story.append(P(
    "A cada 30 minutos simulados, o controlador reavalia o mix de viagens recentes e, se a fase "
    "mudou, atualiza os parametros. O uppeak, alem de ler a fase, tambem re-sintoniza seus proprios "
    "parametros de standby fora do pico (via um segundo controlador)."))
story.append(P("Fases possiveis (lembrete)", h3))
fase_rows = [
    ["Fase", "Como e detectada (mix recente)"],
    ["uppeak", "maioria sobe do terreo (ESTRATEGIA ATIVA)"],
    ["downpeak", "maioria desce ao terreo"],
    ["lunch", "fluxo forte nos dois sentidos"],
    ["interfloor", "maioria das viagens nao toca o terreo"],
    ["idle", "poucas chegadas recentes"],
]
story.append(table(fase_rows, [34 * mm, 100 * mm], body_font=9.2))
story.append(PageBreak())

# ============================================================== 6. METODO ==
story.append(P("6. Qual algoritmo, qual metodo, de qual artigo", h1))
story.append(rule())
story.append(P(
    "Todas as decisoes continuam <b>online</b> (usam so o estado atual, sem ver o futuro). O metodo "
    "sao <b>regras deterministicas</b> de controle de grupo - nao ha solver de otimizacao "
    "matematica nem aprendizado de maquina."))
met_rows = [
    ["Decisao", "Metodo"],
    ["Qual elevador atende?", "closest-car + restricao por zona no uppeak"],
    ["A cabine parte do lobby?", "batch: parte se encheu ou estourou o tempo"],
    ["Para onde vai quando ociosa?", "no uppeak -> lobby; senao -> escore demanda+energia"],
    ["Qual e a fase do dia?", "deteccao por mix de chegadas recentes (PhaseController)"],
]
story.append(table(met_rows, [52 * mm, 82 * mm], body_font=9))
story.append(Spacer(1, 10))
story.append(P("Inspiracao (artigos na pasta Artigos/)", h3))
story.append(B("<b>Tsai et al. (MDPI, 2025)</b> - artigo do projeto: no uppeak os andares de "
               "standby se concentram perto do terreo. Aqui o standby e o proprio terreo."))
story.append(B("<b>Fernandez &amp; Cortes (survey EGCS)</b> - define o <i>interval</i> como a "
               "metrica que domina o uppeak e descreve sub-zoning e quando as cabines do lobby "
               "devem partir (a base do batch)."))
story.append(B("<b>Hanif &amp; Mohammad (Soft Computing, 2023)</b> - trata uppeak/downpeak como "
               "regimes proprios, com estrategias dedicadas."))
story.append(B("<b>Beamurgia et al. (Soft Computing, 2022)</b> - parking policy para uppeak e uso "
               "dos elevadores 'in batches' (o nosso batch dispatch)."))
story.append(PageBreak())

# ============================================================== 7. NOTEBOOK =
story.append(P("7. O que o notebook mostra na tela", h1))
story.append(rule())
story.append(P("Secao 6 - o laco ao vivo", h3))
story.append(P(
    "Avanca o relogio de 2 em 2 minutos simulados e imprime uma linha por atualizacao, "
    "sobrescrevendo a anterior. Mostra, para os <b>tres</b> sistemas sob a mesma demanda: espera "
    "media acumulada, energia (kWh) e esperando/atendidos. Vale observar a coluna UPPEAK quando a "
    "fase for uppeak."))
story.append(P("Secao 7 - relatorio focado no uppeak", h3))
story.append(P(
    "A avaliacao central: considera <b>apenas os passageiros que chegaram durante a fase uppeak</b> "
    "e compara a espera (media, mediana, percentil 90, maxima) dos tres sistemas. Mostra tambem a "
    "melhoria do sistema uppeak sobre o comum e sobre o otimizado. Menor e melhor."))
story.append(P("Secao 8 - relatorio do dia inteiro e o trade-off", h3))
story.append(P(
    "Para contexto, cobre o dia inteiro. Num uppeak saturado, o batch costuma reduzir <b>ao mesmo "
    "tempo</b> a espera <b>e</b> a energia/movimento - porque substitui muitas viagens quase vazias "
    "por menos viagens cheias. E o ganho duplo que nao aparece num predio folgado."))
story.append(P("Secao 9 - varredura de carga", h3))
story.append(P(
    "Roda o dia inteiro (sem animacao) para varios niveis de demanda e mede o ganho do sistema "
    "uppeak sobre o otimizado. A expectativa: o ganho <b>cresce com a carga</b> e pode ser "
    "<b>negativo</b> com pouca demanda."))
story.append(PageBreak())

# ============================================================== 8. ESCOPO ==
story.append(P("8. Honestidade sobre o escopo", h1))
story.append(rule())
story.append(P(
    "Sub-zoning e batch so compensam quando o lobby e de fato um <b>gargalo</b>: uppeak intenso, "
    "poucas cabines para a demanda. Num predio folgado, eles <b>adicionam</b> espera (segurar "
    "cabines no lobby) sem aliviar um gargalo que nao existe."))
story.append(P(
    "Por isso o cenario padrao do notebook e <b>carregado de proposito</b>: predio alto (16 "
    "andares), poucas cabines (3) e uppeak matinal intenso e concentrado. E onde a estrategia tem "
    "o que resolver."))
story.append(P("O trade-off, em uma tabela", h3))
to_rows = [
    ["Situacao", "Efeito da estrategia de uppeak"],
    ["Uppeak saturado (lobby e gargalo)", "Menos espera E menos energia (ganho duplo)"],
    ["Carga baixa (predio folgado)", "Mais espera: segura cabines a toa"],
]
story.append(table(to_rows, [55 * mm, 80 * mm], header_bg=LARANJA, body_font=9.2))
story.append(Spacer(1, 10))
story.append(rule(VERDE, 1.4))
story.append(P("Resumo em uma frase", h3))
story.append(P(
    "A estrategia de uppeak acrescenta um terceiro elevador 'inteligente' que, so durante o pico "
    "matinal, <b>divide os andares entre as cabines</b> (sub-zoning), <b>segura cada cabine no "
    "lobby ate encher</b> (batch) e <b>mantem as ociosas no terreo</b> - encurtando o intervalo de "
    "partidas, o verdadeiro gargalo do uppeak. Tudo com regras online simples e auditaveis, "
    "ligadas e desligadas pela deteccao de fase do projeto.", big))
story.append(PageBreak())

# ====================================================== PARTE SIMPLIFICADA =
story.append(Spacer(1, 30))
story.append(P("Parte 2", ParagraphStyle("p2", parent=cover_sub, fontSize=14,
                                          textColor=VERDE)))
story.append(P("Explicando de forma simples", cover_title))
story.append(Spacer(1, 6))
story.append(rule(LARANJA, 2))
story.append(Spacer(1, 10))
story.append(P("Sem termos tecnicos - para explicar a qualquer pessoa", cover_sub))
story.append(PageBreak())

story.append(P("O problema da manha", h1))
story.append(rule(LARANJA))
story.append(P(
    "Pense num predio de escritorios as 8 da manha. Todo mundo chega quase ao mesmo tempo, entra "
    "pelo terreo e quer subir. Forma-se aquela fila enorme no saguao esperando elevador.", big))
story.append(P(
    "Esse momento tem um nome: <b>pico da manha</b>. E e um problema diferente do resto do dia. "
    "Durante o dia, o que importa e ter um elevador por perto. De manha, o que importa e outra "
    "coisa: <b>com que rapidez um elevador vazio volta la embaixo para pegar o proximo grupo</b>.", big))

story.append(P("A ideia do restaurante self-service", h1))
story.append(rule(LARANJA))
story.append(P(
    "Imagine um garcom levando pratos da cozinha ate as mesas. Se ele leva um prato por vez, passa "
    "o dia inteiro indo e voltando e nunca da conta. Se ele espera encher a bandeja e leva varios "
    "de uma vez, atende muito mais gente. Os elevadores de manha funcionam igual.", big))
story.append(P("Este projeto usa tres truques, todos valendo so no pico da manha:", big))

story.append(P("Truque 1: cada elevador cuida de um grupo de andares", h1))
story.append(rule(LARANJA))
story.append(P(
    "Em vez de todo elevador parar em todos os andares, cada um fica responsavel por uma faixa: um "
    "leva quem vai para os andares de baixo, outro para os do meio, outro para os de cima.", big))
story.append(P(
    "Assim cada viagem e mais curta e para menos vezes. O elevador volta rapido la embaixo para "
    "pegar o proximo grupo - como caixas de supermercado separados por 'ate 10 itens' e 'compra "
    "grande', que fazem a fila andar mais rapido.", big))

story.append(P("Truque 2: esperar encher antes de subir", h1))
story.append(rule(LARANJA))
story.append(P(
    "Em vez de subir com uma ou duas pessoas, o elevador espera alguns segundos para encher e "
    "entao sobe cheio. Ele parte quando <b>enche</b> ou quando <b>ja esperou demais</b> - o que "
    "acontecer primeiro, para ninguem ficar plantado la embaixo.", big))
story.append(P(
    "E a mesma logica do garcom com a bandeja cheia, ou de um onibus que espera encher um pouco "
    "antes de sair. Menos viagens vazias, mais gente transportada.", big))

story.append(P("Truque 3: elevador vazio sempre volta la embaixo", h1))
story.append(rule(LARANJA))
story.append(P(
    "Quando um elevador termina de deixar as pessoas la em cima e fica vazio, ele nao espera parado "
    "no meio do predio. Ele volta direto para o terreo, onde esta a fila, para ja estar pronto "
    "assim que chegar o proximo grupo.", big))

story.append(P("O melhor dessa estrategia", h1))
story.append(rule(LARANJA))
story.append(P(
    "Diferente de outras otimizacoes, aqui normalmente nao ha um preco a pagar. No pico da manha, "
    "transportar grupos cheios em vez de muitas viagens vazias faz as pessoas <b>esperarem menos</b> "
    "e ainda <b>gasta menos energia</b> ao mesmo tempo.", big))
porem_rows = [
    ["Situacao", "O que acontece"],
    ["Manha cheia, fila grande", "Espera menor E menos energia (so vantagem)"],
    ["Predio vazio, pouca gente", "Atrapalha: segura o elevador a toa"],
]
story.append(table(porem_rows, [50 * mm, 85 * mm], header_bg=LARANJA, body_font=10))
story.append(Spacer(1, 8))
story.append(P(
    "Por isso os truques so ligam <b>quando o sistema percebe que e hora de pico</b>. Fora dele, o "
    "elevador volta a se comportar normalmente. E o proprio sistema descobre a hora do pico, "
    "sozinho, so observando o movimento recente.", big))

story.append(Spacer(1, 14))
story.append(rule(VERDE, 1.4))
story.append(P(
    "<b>A grande sacada:</b> o pico da manha nao e resolvido tendo um elevador por perto, e sim "
    "fazendo a fila la embaixo andar mais rapido - levando grupos cheios, por viagens curtas, com "
    "os elevadores sempre prontos no terreo. Como um bom self-service na hora do almoco.",
    ParagraphStyle("final", parent=big, backColor=AZUL_SUAVE, borderPadding=10,
                   textColor=AZUL)))


# ------------------------------------------------------------- rodape -----
def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#BDC3C7"))
    canvas.setLineWidth(0.5)
    canvas.line(25 * mm, 15 * mm, 185 * mm, 15 * mm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(CINZA)
    canvas.drawString(25 * mm, 10 * mm, "Estrategia de Uppeak - Sub-zoning + Batch Dispatch")
    canvas.drawRightString(185 * mm, 10 * mm, "Pagina %d" % doc.page)
    canvas.restoreState()


doc = SimpleDocTemplate(
    OUTPUT, pagesize=A4,
    leftMargin=25 * mm, rightMargin=25 * mm,
    topMargin=20 * mm, bottomMargin=20 * mm,
    title="Explicacao - uppeak_simulation",
    author="Analise do codigo-fonte",
)
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print("PDF gerado:", OUTPUT)
