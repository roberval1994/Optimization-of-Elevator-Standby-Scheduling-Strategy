# -*- coding: utf-8 -*-
"""Gera um PDF didatico explicando o notebook realtime_simulation.ipynb.

Parte 1-7: explicacao tecnica detalhada.
Parte final: apresentacao simplificada, sem termos tecnicos.
"""

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_JUSTIFY, TA_CENTER, TA_LEFT
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, PageBreak, Table, TableStyle,
    HRFlowable, KeepTogether,
)

OUTPUT = "Explicacao_realtime_simulation.pdf"

# ---------------------------------------------------------------- paleta ---
VERDE = colors.HexColor("#27AE60")
LARANJA = colors.HexColor("#E67E22")
AZUL = colors.HexColor("#2C3E50")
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
quote = ParagraphStyle("quote", parent=body, leftIndent=12, rightIndent=12,
                       fontName="Helvetica-Oblique", textColor=AZUL,
                       backColor=AZUL_SUAVE, borderPadding=8, spaceBefore=4,
                       spaceAfter=10)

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
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, CINZA_CLARO]),
    ]
    t.setStyle(TableStyle(style))
    return t


story = []

# ============================================================== CAPA ======
story.append(Spacer(1, 70))
story.append(P("Simulacao de Elevadores em Tempo Acelerado", cover_title))
story.append(Spacer(1, 6))
story.append(rule(VERDE, 2))
story.append(Spacer(1, 10))
story.append(P("Como funciona o notebook <b>realtime_simulation.ipynb</b>", cover_sub))
story.append(P("Estrategia de standby para reduzir o tempo de espera", cover_sub))
story.append(Spacer(1, 40))

box_data = [
    ["Sistema", "Despacho", "Reposicionamento em standby"],
    ["Comum (baseline)", "closest-car", "Nao"],
    ["Otimizado", "closest-car + standby", "Sim, com controlador de fase"],
]
story.append(table(box_data, [55 * mm, 55 * mm, 55 * mm]))
story.append(Spacer(1, 40))
story.append(P("Documento explicativo gerado a partir do codigo-fonte do projeto<br/>"
               "<font color='#7F8C8D'>Modulos analisados: realtime_engine.py, custom_demand_profile.py</font>",
               cap))
story.append(PageBreak())

# ============================================================== SUMARIO ===
story.append(P("Sumario", h1))
story.append(rule())
sumario = [
    ("Visao geral", "A ideia central da simulacao"),
    ("1. A base: simulacao de eventos discretos (SimPy)", "O relogio e o tempo acelerado"),
    ("2. Como as chamadas sao simuladas", "O gerador de demanda de escritorio"),
    ("3. O modelo fisico do elevador", "Movimento, paradas e energia"),
    ("4. O despacho: algoritmo closest-car", "Qual elevador atende cada chamada"),
    ("5. Otimizacao A: o andar de standby", "Para onde vai o elevador ocioso"),
    ("6. Otimizacao B: o controlador de fase do dia", "Ajuste automatico pelo horario"),
    ("7. O laco em tempo real e o relatorio", "O que o notebook mostra na tela"),
    ("Apresentacao simplificada (sem termos tecnicos)", "Para explicar a qualquer pessoa"),
]
rows = [["Secao", "Conteudo"]]
for a, b in sumario:
    rows.append([a, b])
story.append(table(rows, [95 * mm, 70 * mm], body_font=9.5))
story.append(PageBreak())

# ============================================================== VISAO GERAL
story.append(P("Visao geral", h1))
story.append(rule())
story.append(P(
    "O notebook em si e apenas a <b>camada de apresentacao</b>: ele gera a demanda de um dia, "
    "roda um laco que imprime o estado na tela e desenha os graficos no fim. Toda a logica de "
    "verdade esta em dois arquivos de apoio: <b>realtime_engine.py</b> (o motor da simulacao) e "
    "<b>custom_demand_profile.py</b> (o gerador das chamadas de elevador)."))
story.append(P(
    "A ideia central e rodar <b>dois sistemas de elevadores ao mesmo tempo, sob exatamente a "
    "mesma demanda</b>, dentro de um unico relogio. Um sistema e o 'comum' (baseline) e o outro "
    "e o 'otimizado'. Como os dois recebem os mesmos passageiros nos mesmos instantes, qualquer "
    "diferenca de desempenho vem so da estrategia, nunca do acaso."))
story.append(P(
    "Um ponto de projeto importante: a decisao e <b>online</b>. Em cada chegada de passageiro, o "
    "sistema decide qual elevador atende usando apenas o estado atual. A lista de passageiros do "
    "dia e so a fonte de eventos (quando cada pessoa aperta o botao); nada do futuro vaza para as "
    "decisoes. A aceleracao do tempo so muda o ritmo de observacao, nao a logica.", ))
story.append(PageBreak())

# ============================================================== 1. SIMPY ==
story.append(P("1. A base: simulacao de eventos discretos (SimPy)", h1))
story.append(rule())
story.append(P(
    "O motor usa a biblioteca <b>SimPy</b>, um framework de simulacao por eventos discretos "
    "(<i>discrete-event simulation</i>). Em vez de avancar o tempo segundo a segundo, o relogio "
    "salta de evento em evento: chegada de passageiro, fim de uma viagem, fim de um periodo de "
    "ociosidade. E isso que permite simular 'um dia por minuto de relogio real' - o tempo "
    "simulado fica desacoplado do tempo de parede."))
story.append(P("Existe <b>um unico ambiente SimPy</b>. Dentro dele vivem:"))
story.append(B("dois <b>ElevatorSystem</b> (baseline e otimizado), cada um com seus elevadores;"))
story.append(B("um processo <b>passenger_feed</b> que injeta os passageiros no horario certo;"))
story.append(B("um <b>PhaseController</b> que ajusta parametros ao longo do dia."))
story.append(P(
    "O 'tempo acelerado' nao esta no SimPy, e sim no notebook. O laco chama "
    "<font face='Courier'>sim.step(dt=2.0)</font> para avancar 2 minutos simulados, imprime o "
    "estado e faz uma pequena pausa de tempo real (<font face='Courier'>time.sleep</font>). Essa "
    "fatia so controla <b>quando voce observa</b> o estado; nao muda a logica. Sem as pausas, o "
    "dia inteiro rodaria em uma fracao de segundo."))
story.append(PageBreak())

# ============================================================== 2. DEMANDA
story.append(P("2. Como as chamadas sao simuladas", h1))
story.append(rule())
story.append(P(
    "A demanda <b>nao e aleatoria uniforme</b>. E um modelo baseado em eventos que reproduz o "
    "perfil classico de trafego de um predio de escritorios ao longo de um dia util. O gerador "
    "roda <b>antes</b> da simulacao e produz uma tabela com as colunas "
    "<font face='Courier'>id, origin, destination, arrival_time</font>."))
story.append(P(
    "O modelo e <b>centrado na pessoa</b>, nao na viagem. Para cada pessoa que trabalha no predio "
    "naquele dia, ele gera uma cadeia de eventos encadeados:"))

story.append(P("1. Chegada ao predio (subida pelo terreo)", h3))
story.append(P(
    "O horario de chegada e sorteado de uma mistura de curvas em sino (gaussianas): o "
    "<b>uppeak</b> da manha (pico alto e estreito por volta das 7h52), trafego disperso de manha, "
    "retorno pos-almoco (~13h) e um fundo baixo a tarde. A pessoa sobe do andar 0 para um andar "
    "aleatorio. Gera o evento (origem=0, destino=andar)."))

story.append(P("2. Almoco (opcional)", h3))
story.append(P(
    "Cerca de 55% das pessoas saem por volta de meio-dia (descem ao terreo = <b>lunch out</b>) e "
    "voltam ~13h (sobem de novo = <b>lunch in</b>), possivelmente para outro andar. Isso cria o "
    "par de picos do meio-dia nos dois sentidos."))

story.append(P("3. Saida do expediente (descida -> down peak)", h3))
story.append(P(
    "O horario de saida e ancorado a um alvo (~17h40, com dispersao), respeitando um tempo minimo "
    "de permanencia. Gera o evento (origem=andar, destino=0)."))

story.append(P("4. Viagens interfloor", h3))
story.append(P(
    "Geradas a parte, nao tocam o terreo (origem e destino ambos diferentes de 0), concentradas "
    "de manha e a tarde."))

story.append(P(
    "<b>Conservacao garantida:</b> cada descida pelo terreo corresponde a uma subida anterior (a "
    "mesma pessoa que sobe e a que desce). Descidas que cairiam depois do fim do dia sao "
    "descartadas, entao sempre vale descidas &le; subidas."))

story.append(P("Como as chamadas entram na simulacao", h3))
story.append(P(
    "O processo <b>passenger_feed</b> ordena os passageiros por horario de chegada e, para cada "
    "um, espera o relogio chegar naquele instante. So entao injeta <b>o mesmo passageiro nos dois "
    "sistemas</b>. E isso que torna a decisao online: nenhum sistema ve o futuro; o evento so "
    "dispara quando o relogio o alcanca."))
story.append(PageBreak())

# ============================================================== 3. FISICA =
story.append(P("3. O modelo fisico do elevador", h1))
story.append(rule())
story.append(P(
    "Cada cabine e um processo com um laco infinito. Padroes: velocidade de 12 andares/min, "
    "capacidade 8 passageiros, inicio no terreo."))

story.append(P("Quando tem trabalho", h3))
story.append(B("monta a lista de paradas: origens de quem chamou + destinos de quem esta a bordo;"))
story.append(B("<b>ordena as paradas pela distancia ao andar atual</b> - heuristica de 'parada mais proxima primeiro';"))
story.append(B("move-se para cada parada (o tempo gasto = distancia / velocidade) e acumula andares percorridos;"))
story.append(B("em cada parada: desembarca quem chegou ao destino e embarca quem espera ali, respeitando a capacidade."))

story.append(P("Quando esta ocioso", h3))
story.append(B("o <b>baseline fica parado</b> onde esta (comportamento comum do predio);"))
story.append(B("o <b>otimizado</b>, se ficar ocioso alem de um limiar, calcula um <b>andar de standby</b> "
               "e se desloca para la. Esse deslocamento pode ser <b>interrompido</b> no meio por uma "
               "chamada nova, fixando a posicao parcial atingida."))

story.append(P("O modelo de energia", h3))
story.append(P(
    "A energia (em Joules, depois convertida para kWh) e identica a dos outros scripts do projeto "
    "e soma tres componentes:"))
story.append(B("<b>massa do carro</b> subindo/descendo: massa_carro x g x (andares percorridos x altura);"))
story.append(B("<b>massa dos passageiros</b>: por viagem, massa x g x (|destino - origem| x altura);"))
story.append(B("<b>custo de partida/parada</b>: numero de segmentos x (energia de partida + energia de parada)."))
story.append(P(
    "Como o otimizado faz movimentos extras (reposicionar cabines ociosas), ele gasta mais "
    "energia. Esse e o <b>trade-off central</b> do estudo: menos espera ao custo de mais energia."))
story.append(PageBreak())

# ============================================================== 4. DESPACHO
story.append(P("4. O despacho: algoritmo closest-car", h1))
story.append(rule())
story.append(P(
    "Este e o algoritmo que escolhe <b>qual elevador atende cada chamada</b>, e e o <b>mesmo nos "
    "dois sistemas</b>. Quando um passageiro chega:"))
story.append(B("1. registra a chegada no historico do andar e na lista de chamadas ativas;"))
story.append(B("2. separa os elevadores em dois grupos: <b>ociosos ou indo para standby</b> (preferenciais) "
               "e <b>em servico</b> (secundarios);"))
story.append(B("3. se ha algum ocioso/standby: escolhe o <b>mais proximo</b> do andar de origem. Se o "
               "escolhido estava a caminho do standby, <b>interrompe</b> esse deslocamento e o manda atender;"))
story.append(B("4. se todos estao ocupados: escolhe pelo menor par (tamanho da fila, distancia da ultima "
               "parada ate a nova origem) - o menos sobrecarregado e mais conveniente."))
story.append(P(
    "E um despacho <b>ganancioso e online</b>: decide com o estado atual, sem planejar a sequencia "
    "futura. Um embaralhamento aleatorio antes da ordenacao desempata de forma justa quando varios "
    "elevadores estao igualmente proximos."))
story.append(PageBreak())

# ============================================================== 5. STANDBY =
story.append(P("5. Otimizacao A: o andar de standby", h1))
story.append(rule())
story.append(P(
    "So o sistema otimizado usa isto. Quando uma cabine fica ociosa, para onde ela deve ir "
    "esperar? A resposta combina <b>dois escores</b>, calculados por andar:"))

story.append(P("Escore de demanda", h3))
story.append(P(
    "'Onde a proxima chamada provavelmente vai surgir'. Para cada andar, soma as chegadas recentes "
    "com <b>decaimento temporal</b> - chamadas mais antigas pesam menos. Ha tres modos de "
    "decaimento: quadratico (reativo), linear e exponencial (suave, cauda longa). So conta o que "
    "esta dentro da janela recente, entao continua online. No fim, e normalizado para somar 1."))

story.append(P("Escore de energia", h3))
story.append(P(
    "Uma curva em sino centrada no <b>andar atual da cabine</b>. Andares mais proximos pontuam "
    "mais, porque reposicionar para longe gasta energia. Tambem normalizado."))

story.append(P("Combinacao e escolha", h3))
story.append(P("Os dois escores se combinam por um peso w:"))
story.append(P("combined = w &times; escore_demanda + (1 - w) &times; escore_energia", code))
story.append(P(
    "O peso w da o balanco entre 'ir onde a demanda esta' e 'gastar pouco para me mover'. Para "
    "escolher o andar, o sistema nao pega simplesmente o maior escore. Ele calcula, para cada "
    "andar candidato x, o <b>custo de deslocamento esperado</b> - a soma de |andar - x| ponderada "
    "pelo escore combinado - e escolhe o x que <b>minimiza</b> esse custo. E o ponto que minimiza "
    "a distancia esperada ate a proxima chamada."))
story.append(PageBreak())

# ============================================================== 6. FASE ===
story.append(P("6. Otimizacao B: o controlador de fase do dia", h1))
story.append(rule())
story.append(P(
    "Esta e a camada de cima. A cada 30 minutos simulados, o controlador reconstroi as viagens "
    "recentes (so o passado), <b>classifica a fase do dia</b> pela proporcao dos fluxos e, se a "
    "fase mudou, <b>re-sintoniza os parametros do standby</b> do sistema otimizado."))

story.append(P("Como a fase e detectada", h3))
story.append(B("<b>interfloor</b>: &ge; 50% das viagens nao tocam o terreo;"))
story.append(B("<b>lunch</b>: fluxo forte nos dois sentidos (&ge; 30% subindo e &ge; 30% descendo);"))
story.append(B("<b>uppeak</b>: &ge; 55% sobem do terreo;"))
story.append(B("<b>downpeak</b>: &ge; 55% descem ao terreo;"))
story.append(B("<b>idle</b>: poucas chegadas recentes."))

story.append(P("Parametros de cada fase", h3))
fase_rows = [
    ["Fase", "w", "Janela (min)", "Decaimento", "Intuicao"],
    ["uppeak", "0.85", "120", "quadratico", "peso a demanda, janela curta e reativa"],
    ["downpeak", "0.80", "180", "quadratico", "peso a demanda, janela media"],
    ["lunch", "0.65", "150", "linear", "equilibrio demanda/energia"],
    ["interfloor", "0.45", "300", "exponencial", "peso a energia, janela longa e suave"],
    ["idle", "0.40", "300", "exponencial", "fica perto, gasta menos"],
]
story.append(table(fase_rows, [24 * mm, 12 * mm, 22 * mm, 24 * mm, 58 * mm], body_font=8.8))
story.append(Spacer(1, 8))
story.append(P(
    "Nos picos, o sistema confia mais na demanda (posiciona-se perto de onde o movimento esta). "
    "Nos periodos calmos, confia mais na energia (fica perto, nao se mexe a toa). Cada troca de "
    "fase e registrada e aparece no relatorio final."))
story.append(PageBreak())

# ============================================================== 7. RELATORIO
story.append(P("7. O laco em tempo real e o relatorio", h1))
story.append(rule())
story.append(P("Secao 5 do notebook - o laco ao vivo", h3))
story.append(P(
    "Recria a simulacao e, enquanto o dia nao termina: avanca o relogio em 2 minutos simulados "
    "(aplicando as revisoes de fase no caminho), pega um retrato leve do estado "
    "(relogio HH:MM:SS, fase, e por sistema: nº esperando, espera media, energia, atendidos), "
    "imprime a linha sobrescrevendo a anterior e faz uma pausa. Voce pode interromper o kernel a "
    "qualquer momento - o tratamento de interrupcao garante que o relatorio funcione com o que ja "
    "foi simulado."))
story.append(P("Secao 6 - o relatorio comparativo", h3))
story.append(P(
    "Compara os dois sistemas em espera media/mediana/percentil 90/maxima, desvio-padrao, andares "
    "percorridos e energia, com uma coluna de <b>melhoria %</b> (positiva = otimizado melhor). Os "
    "graficos deixam o trade-off explicito: o otimizado reduz a espera, mas as custas de mais "
    "andares percorridos e mais energia."))
story.append(P("Secao 8 - ganho por fase do dia", h3))
story.append(P(
    "Cruza o registro de fases com as esperas individuais para mostrar o ganho de espera por fase "
    "- sem refazer a simulacao, apenas lendo os objetos em memoria."))

story.append(Spacer(1, 10))
story.append(rule(VERDE, 1.4))
story.append(P("Resumo em uma frase", h3))
story.append(P(
    "E uma simulacao por eventos discretos que roda o comum e o otimizado sob a mesma demanda de "
    "escritorio; ambos despacham por <b>closest-car online</b>, e a otimizacao acrescenta duas "
    "coisas: (A) <b>reposicionar cabines ociosas</b> para o andar que minimiza a distancia "
    "esperada ate a proxima chamada, e (B) um <b>controlador de fase</b> que, a cada 30 minutos, "
    "detecta o regime de trafego e re-sintoniza os pesos desse reposicionamento - trocando menos "
    "espera por mais energia.", big))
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

story.append(P("A pergunta que o projeto responde", h1))
story.append(rule(LARANJA))
story.append(P(
    "Imagine um predio de escritorios com varios elevadores. Durante o dia, as pessoas chamam o "
    "elevador o tempo todo: de manha todo mundo quer subir, no almoco sobe e desce, no fim da "
    "tarde todo mundo quer descer.", big))
story.append(P(
    "A pergunta e simples: <b>quando um elevador fica vazio e parado, ele deveria ficar onde "
    "esta, ou ir se posicionar num andar melhor para atender o proximo chamado mais rapido?</b>", big))

story.append(P("A ideia do 'motorista esperto'", h1))
story.append(rule(LARANJA))
story.append(P(
    "Pense num taxi. Um motorista comum, quando deixa um passageiro, simplesmente estaciona ali e "
    "espera. Um motorista esperto vai ate uma regiao onde sabe que logo vai aparecer gente "
    "chamando - perto de um shopping na hora do rush, por exemplo.", big))
story.append(P(
    "Este projeto compara exatamente esses dois tipos de elevador:", big))
story.append(B("<b>Elevador comum:</b> quando fica vazio, para e espera onde estiver."))
story.append(B("<b>Elevador esperto:</b> quando fica vazio, se desloca para um andar onde a proxima "
               "chamada provavelmente vai acontecer."))

story.append(P("Como o elevador esperto decide para onde ir", h1))
story.append(rule(LARANJA))
story.append(P("Ele pesa duas coisas, como qualquer pessoa faria:", big))
story.append(B("<b>Onde o movimento esta acontecendo.</b> Ele olha os ultimos chamados e nota onde "
               "as pessoas estao aparecendo mais."))
story.append(B("<b>Quanto custa se mexer.</b> Ir muito longe gasta energia, entao ele evita "
               "deslocamentos desnecessarios."))
story.append(P(
    "No fim, ele escolhe um andar que seja um bom equilibrio: perto o bastante para nao gastar "
    "muito, mas bem posicionado para o proximo chamado.", big))

story.append(P("O elevador que entende a hora do dia", h1))
story.append(rule(LARANJA))
story.append(P(
    "O sistema esperto tambem percebe <b>em que momento do dia esta</b>, so olhando o movimento "
    "recente:", big))
story.append(B("de manha, quase todo mundo sobe do terreo -> ele fica de olho no terreo;"))
story.append(B("no almoco, sobe e desce ao mesmo tempo -> ele se equilibra;"))
story.append(B("no fim da tarde, todo mundo desce -> ele se espalha pelos andares para pegar quem desce;"))
story.append(B("nos momentos calmos, ele economiza e quase nao se mexe."))
story.append(P(
    "Ninguem programa esses horarios na mao. O sistema descobre sozinho, observando o que acabou "
    "de acontecer.", big))

story.append(P("O que ganhamos e o que custa", h1))
story.append(rule(LARANJA))
ganho_rows = [
    ["", "Elevador comum", "Elevador esperto"],
    ["Tempo de espera", "Maior", "Menor (melhor)"],
    ["Energia gasta", "Menor", "Maior (pior)"],
    ["Movimento das cabines", "Menos", "Mais"],
]
story.append(table(ganho_rows, [45 * mm, 55 * mm, 55 * mm],
                   header_bg=LARANJA, body_font=10))
story.append(Spacer(1, 10))
story.append(P(
    "Em resumo: o elevador esperto faz voce <b>esperar menos</b>, porque ja esta posicionado perto "
    "de onde voce vai chama-lo. O preco e que ele <b>se mexe mais e gasta mais energia</b>, ja que "
    "fica se reposicionando mesmo quando ninguem o chamou.", big))
story.append(P(
    "A simulacao mostra os dois lado a lado, com um relogio correndo o dia inteiro, para que se "
    "possa ver com numeros se vale a pena. Quanto mais cheio o predio (mais andares, mais gente, "
    "menos elevadores), maior tende a ser o ganho de tempo do elevador esperto.", big))

story.append(Spacer(1, 16))
story.append(rule(VERDE, 1.4))
story.append(P(
    "<b>A grande sacada:</b> um elevador parado e uma oportunidade perdida. Em vez de esperar o "
    "chamado, o sistema esperto se antecipa e ja fica no lugar certo - do mesmo jeito que um bom "
    "motorista de taxi se posiciona antes de ser chamado.",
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
    canvas.drawString(25 * mm, 10 * mm, "Simulacao de Elevadores em Tempo Acelerado")
    canvas.drawRightString(185 * mm, 10 * mm, "Pagina %d" % doc.page)
    canvas.restoreState()


doc = SimpleDocTemplate(
    OUTPUT, pagesize=A4,
    leftMargin=25 * mm, rightMargin=25 * mm,
    topMargin=20 * mm, bottomMargin=20 * mm,
    title="Explicacao - realtime_simulation",
    author="Analise do codigo-fonte",
)
doc.build(story, onFirstPage=footer, onLaterPages=footer)
print("PDF gerado:", OUTPUT)
