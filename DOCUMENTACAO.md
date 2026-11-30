# Documentação técnica — Otimização do agendamento de standby de elevadores

Este documento detalha como o projeto funciona: a arquitetura da simulação, os
algoritmos de decisão (despacho, standby e controlador de fase do dia), o modelo
de energia, o gerador de demanda e a simulação em tempo acelerado do notebook.

Índice:
1. [Visão geral e objetivo](#1-visão-geral-e-objetivo)
2. [Arquitetura e ferramentas](#2-arquitetura-e-ferramentas)
3. [Como o tempo avança: SimPy e eventos discretos](#3-como-o-tempo-avança-simpy-e-eventos-discretos)
4. [As três políticas de decisão](#4-as-três-políticas-de-decisão)
   - [4.1 Despacho (closest-car)](#41-despacho-closest-car)
   - [4.2 Andar de standby (otimização A)](#42-andar-de-standby-otimização-a)
   - [4.3 Controlador de fase do dia (otimização B)](#43-controlador-de-fase-do-dia-otimização-b)
5. [Modelo de energia](#5-modelo-de-energia)
6. [Gerador de demanda](#6-gerador-de-demanda)
7. [Simulação em tempo acelerado (notebook)](#7-simulação-em-tempo-acelerado-notebook)
8. [Métricas e relatório](#8-métricas-e-relatório)
9. [Sobre "solvers" e métodos de otimização](#9-sobre-solvers-e-métodos-de-otimização)
10. [Limitações e próximos passos](#10-limitações-e-próximos-passos)

---

## 1. Visão geral e objetivo

O projeto implementa e avalia uma estratégia de **agendamento de standby**: quando um
elevador fica ocioso, em vez de deixá-lo parado onde está, ele é **reposicionado** para um
andar onde a próxima demanda tende a surgir. O objetivo é reduzir o **tempo de espera** dos
passageiros. O custo é mais **movimento** e, portanto, mais **energia** — o projeto mede
explicitamente esse trade-off.

A avaliação compara dois sistemas sob **a mesma demanda**:

| Sistema | Despacho | Standby | Controlador de fase |
|---|---|---|---|
| **Comum (baseline)** | closest-car | não (fica parado) | não |
| **Otimizado** | closest-car | sim | sim |

Toda decisão é **online**: tomada no instante do evento, usando apenas o estado atual, sem
conhecer as chegadas futuras.

---

## 2. Arquitetura e ferramentas

**Linguagem:** Python 3.12.

**Bibliotecas** (ver `requirements.txt`):
- **SimPy 4** — motor de **simulação de eventos discretos** (DES). É o "relógio" que
  agenda e dispara os eventos (chegada de passageiro, término de uma viagem do elevador).
- **NumPy** — vetores e contas dos escores de standby e da energia.
- **pandas** — leitura/escrita dos CSVs de demanda e montagem das tabelas de resultado.
- **matplotlib** — gráficos do relatório.
- **ipywidgets** — presente para os notebooks exploratórios; o notebook de tempo real usa
  saída de texto simples (`print`), não widgets.

**Arquivos principais do fluxo de tempo real:**
- `realtime_engine.py` — todo o motor: entidades, as três políticas, o modelo de energia, o
  controlador de fase, a orquestração dos dois sistemas e o relatório.
- `realtime_simulation.ipynb` — o notebook que roda tudo em tempo acelerado e imprime as
  métricas ao vivo.
- `custom_demand_profile.py` — gerador de demanda com perfil clássico de prédio de escritório.

**Scripts batch** (a versão "roda tudo de uma vez" de cada estratégia, úteis para medir em
lote): `standby_strategy.py`, `closest_car_algorithm.py`, `THV_algorithm.py`,
`fuzzy_logic.py`, `standby_center.py`.

---

## 3. Como o tempo avança: SimPy e eventos discretos

SimPy modela o tempo como uma fila de **eventos** ordenados por instante, não como um laço
que avança de segundo em segundo. Cada elevador e o gerador de passageiros são **processos**
(corrotinas Python) que cedem controle com `yield` quando precisam esperar.

Peças centrais em `realtime_engine.py`:

- **`Elevator.move_to(floor)`** — espera `|destino − atual| / velocidade` minutos
  (`yield env.timeout(...)`) e então atualiza o andar. A velocidade é constante
  (`speed` andares/min); não há modelo de aceleração.

- **`Elevator.run()`** — laço de vida da cabine:
  - Sem chamadas e sem passageiros → fica **ocioso**; se o standby está habilitado e passou o
    limiar de ociosidade, chama a política de standby.
  - Com chamadas/passageiros → monta a lista de paradas (origens de quem espera +
    destinos de quem está a bordo), **ordena pela proximidade** ao andar atual e visita uma a
    uma, embarcando e desembarcando.

- **`passenger_feed(env, systems, df)`** — lê o CSV de demanda ordenado por tempo e, para
  cada passageiro, espera até o `arrival_time` dele e então o injeta **nos dois sistemas**.
  Isso garante a mesma sequência de eventos para baseline e otimizado — a diferença de
  resultado vem só da estratégia, não do acaso.

- **`RealtimeSimulation.step(dt)`** — avança o relógio `dt` minutos simulados
  (`env.run(until=...)`), aplicando o controlador de fase nos marcos de revisão. Rodar em
  passos (em vez de rodar o dia inteiro de uma vez) é o que permite imprimir o estado ao vivo
  e interromper no meio.

> **Importante:** executar em passos **não** muda nenhuma decisão. O despacho e o standby
> reagem a eventos conforme eles ocorrem; o passo só controla quando observamos o estado.

---

## 4. As três políticas de decisão

Há três decisões no sistema. O baseline usa só a primeira; o otimizado usa as três.

```
chegada de passageiro ──► 4.1 Despacho: qual elevador atende?      [baseline + otimizado]
elevador fica ocioso ───► 4.2 Standby: para qual andar ir?         [só otimizado]
a cada 30 min ──────────► 4.3 Fase do dia: reajusta parâmetros     [só otimizado]
```

### 4.1 Despacho (closest-car)

Função: `ElevatorSystem.assign_passenger(passenger)`. Roda a cada chegada.

Os elevadores são separados em dois grupos e escolhe-se por ordem de prioridade:

**Grupo A — ocioso ou indo para standby.** Ordena por:
```python
idle_or_standby.sort(key=lambda x: (distância_até_origem, não_é_ocioso))
```
Ganha o **mais próximo** da origem da chamada; em empate, prefere o já ocioso sobre o que
está a caminho do standby. Se o escolhido estava indo para o standby, esse movimento é
**interrompido** (`standby_proc.interrupt()`) e ele passa a atender.

**Grupo B — todos ocupados.** Ordena por:
```python
servicing.sort(key=lambda x: (tamanho_da_fila, distância_da_última_parada_até_origem))
```
Ganha o **menos carregado**; em empate, aquele cuja última parada já prevista fica mais perto
de onde pegar o novo passageiro.

Um `random.shuffle` antes de ordenar desempata casos idênticos sem favorecer sempre o mesmo
elevador.

Esse é o algoritmo **closest-car** (nearest-car), heurística clássica de controle de grupo de
elevadores. O baseline termina aqui: ao ficar ocioso, a cabine **fica parada**.

### 4.2 Andar de standby (otimização A)

Função: `ElevatorSystem.compute_standby_floor(elevator)`. Chamada quando uma cabine fica
ociosa além de `standby_threshold`.

A ideia: escolher um andar de espera que equilibre **estar perto da demanda futura provável**
com **não gastar energia indo longe**. Isso é feito combinando dois escores, calculados para
cada andar `f`.

**(1) Escore de demanda — `score_wait`.** Para cada andar, somamos as chegadas recentes (dos
últimos `window` minutos), dando **mais peso às mais recentes** via uma função de decaimento.
Três formas disponíveis (`decay_mode`), onde `dt` é há quanto tempo a chegada ocorreu:

| Modo | Peso de uma chegada |
|---|---|
| `linear` | `max(0, 1 − dt / (k·window))` |
| `quadratic` | `max(0, 1 − (dt / (k·window))²)` |
| `exponential` | `exp(−3·dt / (k·window))` |

(`k` = `type_parameter`, molda a largura efetiva da janela.) O vetor é normalizado para somar
1. Andares com muita chegada recente ficam com escore alto.

**(2) Escore de energia — `score_energy`.** Uma **gaussiana** centrada no andar atual da
cabine:
```
score_energy(f) = exp( −(f − andar_atual)² / (2·std²) )
```
normalizada. Andares perto de onde o elevador já está recebem escore alto; ir para longe é
penalizado (custa energia).

**(3) Combinação** pelo peso `w ∈ [0,1]`:
```
combined(f) = w · score_wait(f) + (1 − w) · score_energy(f)
```
`w` alto prioriza seguir a demanda; `w` baixo prioriza economia de energia.

**(4) Escolha do andar.** Não se pega o máximo direto. Por padrão (`optimal_cost_func=True`),
escolhe-se o andar `x` que **minimiza o deslocamento esperado** até a demanda combinada:
```
custo(x) = Σ_f |f − x| · combined(f)
andar_de_standby = argmin_x custo(x)
```
Lê-se: "de qual andar `x` a distância média até os andares prováveis (ponderada pela
demanda/energia) é menor?". O resultado é um ponto central ponderado — próximo de uma
**mediana ponderada** da distribuição `combined`. É uma busca exaustiva simples sobre os
andares (são poucos), não um solver externo.

Se `optimal_cost_func=False`, usa-se `argmax(combined)` — vai direto ao andar de maior escore.

### 4.3 Controlador de fase do dia (otimização B)

Classe: `PhaseController`. Roda a cada `review_every` minutos (padrão 30). Ele **detecta a
fase do dia** e **reescreve os parâmetros** do standby (`w`, `window`, `decay_mode`) do
sistema otimizado. Olha apenas o passado recente, então continua online.

**Detecção (`detect_phase`).** Reconstrói as viagens das últimas `recent_window` minutos
(padrão 60) a partir dos logs concluídos e das chamadas ainda ativas (`_recent_od`). Calcula
três frações:
- `up` = origem no térreo (sobe), `down` = destino no térreo (desce), `inter` = nenhum dos
  dois (entre andares).

Regras em cascata (com amostra mínima de 6 viagens; abaixo disso → `idle`):

| Condição | Fase |
|---|---|
| `inter ≥ 50%` | **interfloor** |
| `up ≥ 30%` e `down ≥ 30%` | **lunch** |
| `up ≥ 55%` | **uppeak** |
| `down ≥ 55%` | **downpeak** |
| caso contrário | **interfloor** |

**Ação.** Cada fase mapeia para um conjunto de parâmetros (`PHASE_PARAMS`):

| Fase | `w` | `window` (min) | `decay_mode` | Intuição |
|---|---|---|---|---|
| uppeak | 0.85 | 120 | quadratic | demanda concentrada no térreo → segue a demanda, janela curta e reativa |
| downpeak | 0.80 | 180 | quadratic | chamadas espalhadas pelos andares → segue a demanda, janela média |
| lunch | 0.65 | 150 | linear | bidirecional → equilíbrio demanda/energia |
| interfloor | 0.45 | 300 | exponential | pouca pista → prioriza energia, janela longa e suave |
| idle | 0.40 | 300 | exponential | quase sem chegadas → fica perto, gasta pouco |

Quando a fase muda, o controlador grava os novos parâmetros no `config` do sistema otimizado
e registra a troca (horário + parâmetros) para o relatório. Na prática, o mesmo
`compute_standby_floor` passa a se comportar de formas diferentes ao longo do dia.

---

## 5. Modelo de energia

Função: `compute_total_energy_joules(elevators, logs, config)`. É uma **aproximação física**,
em Joules, convertida para kWh (÷ 3,6·10⁶). Três parcelas:

```
E_total = E_carro + E_passageiros + E_partida_parada
```

1. **`E_carro`** — energia para mover a cabine: `massa_carro · g · (andares_percorridos ·
   altura_andar)`. Conta todo deslocamento (sobe e desce) do carro.
2. **`E_passageiros`** — `massa_média_passageiro · g · (|destino − origem| · altura_andar)`,
   somado sobre as viagens concluídas.
3. **`E_partida_parada`** — custo fixo por parada: `nº_de_segmentos · (E_partida + E_parada)`,
   com `E_partida = 5 kJ` e `E_parada = 3 kJ` por padrão.

Parâmetros padrão (em `EngineConfig`): altura do andar 3,5 m; massa do carro 1000 kg; massa
média por passageiro 60 kg; `g = 9,8 m/s²`. É o **mesmo modelo** dos scripts batch, para os
números serem comparáveis entre as versões.

> **Simplificações:** não há contrapeso, nem regeneração de energia na frenagem, nem
> eficiência de inversor. São aproximações didáticas; a seção 10 discute o que mudaria num
> sistema real.

---

## 6. Gerador de demanda

Arquivo: `custom_demand_profile.py`. Produz um CSV com colunas `id, origin, destination,
arrival_time` (minutos desde o início), compatível com todas as simulações.

Reproduz o **perfil clássico de prédio de escritório** com um **modelo baseado em eventos**:
cada pessoa **entra** (sobe do térreo num horário amostrado), **permanece**, opcionalmente
**sai e volta para almoçar**, e no fim do expediente **desce** ao térreo. Como toda descida
deriva de uma subida anterior, o modelo garante **descidas ≤ subidas por dia** (conservação).

Componentes do dia:
- **Uppeak** de manhã (pico alto e estreito de chegadas, ~7h52).
- **Morning interfloor** e **afternoon interfloor** (viagens entre andares).
- **Lunch out → lunch in** (saída ~12h, retorno ~13h).
- **Down peak** no fim do expediente (~17h40).

Os horários de chegada são amostrados por **rejeição/ponderação** a partir de densidades
gaussianas (`ARRIVAL_COMPONENTS`, `INTERFLOOR_COMPONENTS`). Tudo é ajustável no topo do
módulo: `ARRIVALS_PER_DAY`, `END_OF_DAY_CENTER/SIGMA`, parâmetros do almoço etc.

Há também o gerador original `generate_passengers.py` (taxa de chegada dependente do horário
com viés direcional por hora), que produziu os datasets em `passengers_dataset/`.

---

## 7. Simulação em tempo acelerado (notebook)

`realtime_simulation.ipynb` roda **um dia em tempo acelerado** e imprime as métricas ao vivo.
Estrutura das células:

1. Imports e localização do projeto.
2. Parâmetros do cenário e geração da demanda do dia.
3. Tabela dos parâmetros por fase (`PHASE_PARAMS`).
4. Montagem da `RealtimeSimulation` (os dois sistemas no mesmo relógio).
5. **Laço de tempo real:** avança o relógio em passos e imprime, a cada atualização, uma linha
   com relógio (`HH:MM:SS` acelerado), fase e, para os dois sistemas, espera média acumulada,
   energia acumulada e esperando/atendidos. Usa `clear_output` para atualizar no lugar. Roda
   até o dia acabar; para interromper antes, usa-se o botão **interromper o kernel** do Jupyter.
6. **Relatório comparativo** (tabela + gráficos).
7. Leitura dos resultados.

O ritmo é controlado por `TARGET_DAY_SECONDS` (tempo real aproximado para um dia) e
`SIM_MIN_PER_STEP` (minutos simulados por impressão).

> Nos primeiros instantes (madrugada) os números ficam em zero porque o primeiro passageiro
> só chega de manhã — é o comportamento esperado.

---

## 8. Métricas e relatório

Função: `build_report(...)`. Compara os dois sistemas e calcula a **melhoria** do otimizado
sobre o comum. Para espera, energia e andares percorridos, **menos é melhor**, então melhoria
positiva = o otimizado foi melhor.

Métricas por sistema:
- **Tempo de espera** (`pickup_time − arrival_time`): média, mediana, percentil 90, máximo,
  desvio-padrão.
- **Andares percorridos** (total pelas cabines).
- **Energia total** (kWh, modelo da seção 5).
- **Passageiros atendidos**.

O relatório também traz o **registro de trocas de fase** (horário + parâmetros ativados),
mostrando o controlador em ação ao longo do dia.

**Resultado típico** (12 andares, 3 elevadores, ~1900 passageiros/dia): o otimizado reduz a
espera média (~9%) e a mediana (~11%) ao custo de mais energia/movimento (~12%). Esse é o
trade-off central: standby compra tempo de espera gastando movimento extra. O ganho de espera
cresce quanto mais carregado o prédio (mais andares/gente, menos elevadores).

---

## 9. Sobre "solvers" e métodos de otimização

Uma observação importante para evitar mal-entendidos: **o projeto não usa um solver de
otimização matemática** (não há programação linear/inteira, nem CPLEX/Gurobi/OR-Tools, nem
aprendizado por reforço). A "otimização" aqui é **baseada em heurísticas e escores**, decididas
online. Em detalhe:

- **Despacho:** heurística **closest-car** com critérios de desempate (regras de ordenação).
  Complexidade O(nº de elevadores) por chamada.
- **Andar de standby:** função de escore (demanda com decaimento + energia gaussiana) seguida
  de uma **minimização exaustiva** do deslocamento esperado sobre os andares — uma busca
  O(nº de andares²) trivial, sem solver externo. É um problema pequeno (poucos andares), então
  a enumeração direta é exata e instantânea.
- **Controlador de fase:** **classificador por regras** (limiares sobre as frações up/down/
  inter) que seleciona um conjunto pré-definido de parâmetros. Não há aprendizado; os limiares
  e os parâmetros de cada fase são fixos, calibrados manualmente.

Essa escolha é deliberada: para um controle que precisa decidir em tempo real e ser
auditável, heurísticas transparentes são preferíveis a um otimizador caixa-preta. A seção 10
aponta onde um método de otimização "pesado" poderia entrar, se desejado.

---

## 10. Limitações e próximos passos

**Simplificações do modelo:**
- Velocidade constante por andar (sem aceleração/desaceleração).
- Energia sem contrapeso, regeneração ou eficiência de inversor.
- Capacidade e embarque simplificados (sem tempo de porta explícito).
- Os parâmetros de fase e seus limiares são fixos (calibração manual).

**Caminhos de evolução:**
- **Sintonia automática** dos `PHASE_PARAMS` e limiares (busca em grade, otimização bayesiana
  ou aprendizado por reforço) em vez de valores fixos.
- **Despacho preditivo** usando a demanda esperada das próximas N min (hoje o standby já é
  reativo ao passado recente; isso o tornaria antecipativo).
- **Stream de eventos ao vivo** no lugar do CSV pré-carregado, primeiro passo para integrar
  dados reais.
- Um modelo físico mais fiel (aceleração, contrapeso, regeneração) para os números de energia.

Para o uso em um prédio real, o algoritmo de despacho é a parte menor: o grosso seria
integração com o controlador do fabricante (via protocolos como CAN/Modbus ou APIs como a da
KONE), estimativa de estado a partir de sensores, conformidade com normas de segurança de
elevadores (EN 81-20/50, ASME A17.1) e validação em modo passivo (shadow mode) antes de um
piloto supervisionado.

---

*Documento gerado para acompanhar o repositório. Para rodar, ver o `README.md`.*
