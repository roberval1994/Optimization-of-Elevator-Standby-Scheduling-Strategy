# -*- coding: utf-8 -*-
"""Gera realtime_simulation_animado.ipynb.

Reaproveita o setup do realtime_simulation (imports, demanda, montagem da
simulacao com realtime_engine) e acrescenta uma secao de VISUALIZACAO com TRES
metodos diferentes de animacao do MESMO estado da simulacao:

  Metodo 1 - Matplotlib FuncAnimation -> HTML5 (video JS embutido no notebook).
  Metodo 2 - ipywidgets Play + sliders (controle interativo, redesenho ao vivo).
  Metodo 3 - Plotly (player interativo no navegador, com frames/slider nativo).

Nenhum dos metodos altera a logica do motor: todos leem o estado real dos
elevadores (current_floor, state, passengers) e as chamadas em espera.
"""

import nbformat as nbf

nb = nbf.v4.new_notebook()
cells = []


def md(text):
    cells.append(nbf.v4.new_markdown_cell(text))


def code(text):
    cells.append(nbf.v4.new_code_cell(text))


# =================================================================== CAPA ===
md(r"""# Simulação em tempo acelerado: **versão animada**

Este notebook é a cópia animada do `realtime_simulation.ipynb`. Ele roda a **mesma**
simulação (elevador **comum** vs. **otimizado**, sob a mesma demanda, usando `realtime_engine.py`)
e acrescenta uma seção de **visualização** com **três métodos diferentes de animação**:

| Método | Biblioteca | Onde aparece | Interativo? | Precisa instalar? |
|---|---|---|---|---|
| **1** | `matplotlib.animation.FuncAnimation` → HTML5 | vídeo embutido no notebook | play/pause do player | não |
| **2** | `ipywidgets` (Play + sliders) | dentro do notebook, ao vivo | sim (velocidade, passo) | não |
| **3** | `plotly` (frames + slider) | navegador / notebook | sim (arrastar o tempo) | `pip install plotly` |

> **Nada da lógica muda.** As três animações apenas **leem o estado real** de cada elevador
> (`current_floor`, `state`, passageiros a bordo) e as chamadas em espera por andar. O motor
> continua decidindo tudo de forma *online*, como no notebook original.

**Como usar:** rode as seções 1–4 (setup, igual ao original) e depois escolha **uma** das
seções de animação (5, 6 ou 7). A seção 5A pré-calcula os *quadros* uma única vez e os três
métodos reaproveitam esses quadros.
""")

# =============================================================== 1. SETUP ===
md(r"""## 1. Imports e localização do projeto

Idêntico ao notebook original: carrega o motor (`realtime_engine.py`) e o gerador de demanda
(`custom_demand_profile.py`), localizando a raiz do projeto mesmo que o kernel inicie em outra
pasta.
""")

code(r"""%matplotlib inline
import importlib
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from IPython.display import display, HTML

def _find_project_root():
    candidates = [Path.cwd(), *Path.cwd().parents]
    for base in candidates:
        if (base / 'realtime_engine.py').exists():
            return base
        hit = list(base.glob('**/realtime_engine.py'))
        if hit:
            return hit[0].parent
    return Path.cwd()

PROJECT_ROOT = _find_project_root()
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import realtime_engine as re
import custom_demand_profile as cdp
importlib.reload(cdp)
importlib.reload(re)

print('Projeto :', PROJECT_ROOT)
print('Motor   : realtime_engine.py OK')
""")

# =============================================================== 2. DEMANDA =
md(r"""## 2. Cenário e demanda

Mesmos parâmetros do notebook original. Um prédio com `NUM_FLOORS` andares e `NUM_ELEVATORS`
cabines; a demanda de um dia é gerada com o perfil clássico de escritório.
""")

code(r"""# ----- Parâmetros do cenário (ajuste à vontade) -----
NUM_FLOORS = 12        # andares (0 = térreo)
NUM_ELEVATORS = 3      # cabines
SIM_DAYS = 1           # dias de demanda a simular
SEED = 42              # reprodutibilidade

cdp.ARRIVALS_PER_DAY = 650
cdp.INTERFLOOR_PER_DAY = 160

demand_df = cdp.generate_passengers(
    sim_time=re.MINUTES_PER_DAY * SIM_DAYS,
    num_floors=NUM_FLOORS,
    output_csv='',
    seed=SEED,
)

print(f'Passageiros gerados : {len(demand_df):,}')
print(f'Janela de tempo     : {demand_df.arrival_time.min():.0f}-{demand_df.arrival_time.max():.0f} min')
demand_df.head()
""")

# =============================================================== 3. MONTAGEM
md(r"""## 3. Montagem da simulação

`RealtimeSimulation` cria um único relógio SimPy com os dois sistemas (baseline e otimizado)
dentro dele. A mesma demanda é injetada nos dois, então qualquer diferença vem só da estratégia.
""")

code(r"""config = re.EngineConfig(num_floors=NUM_FLOORS, num_elevators=NUM_ELEVATORS)
REVIEW_EVERY = 30.0   # minutos simulados entre revisões de fase

sim = re.RealtimeSimulation(demand_df, config, review_every=REVIEW_EVERY, seed=SEED)
print('Fim da simulação (min):', round(sim.sim_end, 1))
print('Passageiros no dia     :', sim.total_passengers)
""")

# =============================================================== 4. HELPERS =
md(r"""## 4. Lendo o estado real dos elevadores

As animações precisam, a cada instante, de um **retrato do estado físico**: em que andar está
cada cabine, se está ociosa / servindo / indo para standby, quantas pessoas leva a bordo e
quantas esperam em cada andar. O motor já expõe tudo isso:

- `sim.baseline.elevators` e `sim.optimized.elevators` → lista de cabines;
- cada cabine tem `current_floor`, `state`, `passengers` (a bordo) e `requests` (atribuídas);
- as chamadas ainda esperando no hall estão em `system.active_hall_calls` como `(andar, id)`.

A função abaixo transforma esse estado num dicionário leve (um **quadro**). Ela **não altera**
nada da simulação — só lê.
""")

code(r"""def read_system_state(system, num_floors):
    '''Retrato fisico de um sistema: posicao/estado de cada cabine e
    nº esperando por andar. So LEITURA do estado atual.'''
    cars = []
    for e in system.elevators:
        cars.append({
            'floor': float(e.current_floor),
            'state': e.state,                 # idle | servicing | moving_to_standby
            'onboard': len(e.passengers),
            'capacity': e.capacity,
        })
    # pessoas esperando por andar (chamadas de hall ainda nao atendidas)
    waiting_by_floor = np.zeros(num_floors, dtype=int)
    for floor, _pid in system.active_hall_calls:
        if 0 <= floor < num_floors:
            waiting_by_floor[floor] += 1
    return {'cars': cars, 'waiting': waiting_by_floor}


# cores por estado da cabine (reusadas pelos tres metodos)
STATE_COLOR = {
    'idle': '#95A5A6',               # cinza  (parado)
    'servicing': '#27AE60',          # verde  (levando gente)
    'moving_to_standby': '#2980B9',  # azul   (reposicionando)
    'holding_lobby': '#F39C12',      # laranja (so no uppeak; aqui nao ocorre)
}
print('Helpers de leitura de estado prontos.')
""")

# =============================================================== 5A. FRAMES =
md(r"""## 5. Pré-cálculo dos quadros (base para os três métodos)

Para que as animações fiquem fluidas e reproduzíveis, rodamos a simulação **uma vez** e
guardamos um **quadro por passo**: relógio, fase, estado físico dos dois sistemas e métricas
acumuladas. Os três métodos de animação depois só **reproduzem** esta lista de quadros — nenhum
deles roda a simulação de novo, então os três mostram exatamente o mesmo dia.

`STEP_MIN` controla a resolução temporal (minutos simulados por quadro). Menor = mais quadros,
animação mais suave, porém mais pesada.
""")

code(r"""# ----- Resolucao da animacao -----
STEP_MIN = 3.0         # minutos simulados por quadro
MAX_FRAMES = 500       # teto de seguranca de quadros

# (Re)cria a simulacao do zero e grava um quadro por passo.
sim = re.RealtimeSimulation(demand_df, config, review_every=REVIEW_EVERY, seed=SEED)

frames = []
while not sim.done and len(frames) < MAX_FRAMES:
    sim.step(dt=STEP_MIN)
    snap = sim.snapshot()
    frames.append({
        'clock': snap['clock_seconds'],
        'phase': snap['phase'],
        'baseline_metrics': snap['baseline'],
        'optimized_metrics': snap['optimized'],
        'baseline_state': read_system_state(sim.baseline, NUM_FLOORS),
        'optimized_state': read_system_state(sim.optimized, NUM_FLOORS),
    })

print(f'Quadros gravados: {len(frames)}')
print(f'Ultimo relogio  : {frames[-1]["clock"]}  |  fase: {frames[-1]["phase"]}')
""")

# =========================================================== desenho comum ==
md(r"""### 4.1 Função de desenho compartilhada (matplotlib)

Os métodos 1 e 2 usam o mesmo desenho: o prédio em **corte**, com os dois sistemas lado a lado.
Cada cabine é um retângulo colorido pelo seu estado, posicionado no seu andar; o número dentro é
quantas pessoas leva. As barras cinza à esquerda de cada poço mostram **quantas pessoas esperam
em cada andar**. No topo: relógio, fase e métricas acumuladas.
""")

code(r"""import matplotlib.patches as mpatches

def draw_frame(ax, fr):
    '''Desenha um quadro (dict de `frames`) no eixo `ax` ja limpo.'''
    ax.clear()
    n = NUM_FLOORS
    systems = [('COMUM', fr['baseline_state'], fr['baseline_metrics'], 0.0),
               ('OTIMIZADO', fr['optimized_state'], fr['optimized_metrics'], 10.0)]

    # faixa horizontal de cada sistema; dentro dela, uma coluna por cabine
    for title, st, mt, x0 in systems:
        cars = st['cars']
        ncar = len(cars)
        # andares (linhas de grade) e rotulos
        for f in range(n):
            ax.hlines(f, x0 - 0.4, x0 + ncar + 1.2, color='#ECECEC', lw=0.8, zorder=0)
        # barra de espera por andar (cinza), a esquerda do poco
        wmax = max(1, st['waiting'].max())
        for f in range(n):
            w = st['waiting'][f]
            if w > 0:
                ax.barh(f, 0.8 * w / wmax, left=x0 - 0.4, height=0.5,
                        color='#BDC3C7', zorder=1)
                ax.text(x0 - 0.5, f, str(int(w)), ha='right', va='center',
                        fontsize=7, color='#7F8C8D')
        # cabines
        for i, c in enumerate(cars):
            cx = x0 + 0.4 + i
            color = STATE_COLOR.get(c['state'], '#34495E')
            ax.add_patch(mpatches.Rectangle(
                (cx - 0.33, c['floor'] - 0.35), 0.66, 0.7,
                facecolor=color, edgecolor='black', lw=1.0, zorder=3))
            ax.text(cx, c['floor'], str(c['onboard']), ha='center', va='center',
                    color='white', fontsize=8, fontweight='bold', zorder=4)
        ax.text(x0 + ncar / 2.0, n + 0.3, title, ha='center', va='bottom',
                fontsize=11, fontweight='bold')
        ax.text(x0 + ncar / 2.0, n - 0.4,
                f"espera {mt['avg_wait']:.2f} min | {mt['energy_kwh']:.0f} kWh\n"
                f"{mt['waiting']} esperando / {mt['served']} atendidos",
                ha='center', va='top', fontsize=8, color='#2C3E50')

    ax.set_ylim(-0.8, n + 1.4)
    ax.set_xlim(-1.4, 10 + NUM_ELEVATORS + 1.4)
    ax.set_yticks(range(n))
    ax.set_yticklabels([f'{f}' for f in range(n)], fontsize=7)
    ax.set_xticks([])
    ax.set_ylabel('Andar')
    ax.set_title(f"Relogio {fr['clock']}   |   fase: {fr['phase']}",
                 fontsize=13, fontweight='bold')
    # legenda de estados
    handles = [mpatches.Patch(color=c, label=l) for l, c in [
        ('ocioso', STATE_COLOR['idle']),
        ('servindo', STATE_COLOR['servicing']),
        ('-> standby', STATE_COLOR['moving_to_standby']),
    ]]
    ax.legend(handles=handles, loc='upper right', fontsize=7, framealpha=0.9)

print('Funcao de desenho pronta.')
""")

# =============================================================== METODO 1 ===
md(r"""## 5 · Método 1 — Matplotlib `FuncAnimation` (vídeo HTML5)

Gera um **vídeo** (JavaScript/HTML5) embutido no notebook, com controles de **play/pause** e
barra de progresso. É o método mais portátil: não depende de backend interativo nem de
instalação extra, e o resultado pode ser salvo em `.mp4`/`.gif` ou exportado com o notebook.

> Pode levar alguns segundos para renderizar todos os quadros. Se quiser mais leve, aumente
> `STEP_MIN` na seção 5 (menos quadros) e rode de novo.
""")

code(r"""from matplotlib.animation import FuncAnimation
from IPython.display import HTML

fig, ax = plt.subplots(figsize=(10, 6))

def _update(i):
    draw_frame(ax, frames[i])
    return ax.patches

anim = FuncAnimation(fig, _update, frames=len(frames), interval=120, blit=False)
plt.close(fig)  # evita exibir o quadro estatico alem do video

HTML(anim.to_jshtml())
""")

code(r"""# (Opcional) salvar em arquivo. GIF usa Pillow (ja vem com o ambiente).
# anim.save('realtime_simulation.gif', writer='pillow', fps=8)
# print('GIF salvo em realtime_simulation.gif')
""")

# =============================================================== METODO 2 ===
md(r"""## 6 · Método 2 — `ipywidgets` (controle interativo ao vivo)

Aqui você **controla a reprodução**: um botão **Play/Pause**, um **slider de tempo** para pular
para qualquer instante e um controle de **velocidade**. O quadro é redesenhado na hora com a
mesma `draw_frame`. Bom para inspecionar um momento específico (ex.: o uppeak da manhã) com
calma.

> Requer apenas `ipywidgets` (já instalado). Se os controles não aparecerem, verifique se a
> extensão de widgets do Jupyter está habilitada.
""")

code(r"""import ipywidgets as widgets
from IPython.display import display, clear_output

out = widgets.Output()
slider = widgets.IntSlider(value=0, min=0, max=len(frames) - 1, step=1,
                           description='Quadro', continuous_update=False,
                           layout=widgets.Layout(width='60%'))
play = widgets.Play(value=0, min=0, max=len(frames) - 1, step=1, interval=150,
                    description='Play')
speed = widgets.IntSlider(value=150, min=40, max=600, step=20,
                          description='ms/quadro')
widgets.jslink((play, 'value'), (slider, 'value'))
widgets.jslink((speed, 'value'), (play, 'interval'))

def _show(i):
    with out:
        clear_output(wait=True)
        fig, ax = plt.subplots(figsize=(10, 6))
        draw_frame(ax, frames[i])
        plt.show()

slider.observe(lambda ch: _show(ch['new']), names='value')
_show(0)

display(widgets.HBox([play, speed]), slider, out)
""")

# =============================================================== METODO 3 ===
md(r"""## 7 · Método 3 — `plotly` (player interativo no navegador)

O Plotly monta um player com **slider de tempo** e botões **play/pause** nativos, totalmente
interativo (hover mostra valores, zoom, etc.). Cada cabine vira um marcador colorido por estado;
o tamanho do marcador cresce com o número de pessoas a bordo. Roda no notebook e no navegador.

> Requer `plotly`. Se não estiver instalado, rode a célula de instalação abaixo **uma vez**.
""")

code(r"""# Rode UMA vez se o plotly nao estiver instalado:
# %pip install plotly
try:
    import plotly.graph_objects as go
    print('plotly OK')
except ImportError:
    print('plotly nao instalado -> rode:  %pip install plotly   e execute esta celula de novo.')
""")

code(r"""import plotly.graph_objects as go

# Posicao X fixa de cada cabine (dois blocos: comum a esquerda, otimizado a direita)
def _car_x(sys_idx, car_idx):
    base = sys_idx * (NUM_ELEVATORS + 2)
    return base + car_idx

STATE_COLOR_PLOTLY = {
    'idle': '#95A5A6', 'servicing': '#27AE60',
    'moving_to_standby': '#2980B9', 'holding_lobby': '#F39C12',
}

def _scatter_for_frame(fr):
    xs, ys, colors, texts, sizes = [], [], [], [], []
    for sys_idx, key in [(0, 'baseline_state'), (1, 'optimized_state')]:
        for car_idx, c in enumerate(fr[key]['cars']):
            xs.append(_car_x(sys_idx, car_idx))
            ys.append(c['floor'])
            colors.append(STATE_COLOR_PLOTLY.get(c['state'], '#34495E'))
            texts.append(f"{c['state']}<br>{c['onboard']} a bordo")
            sizes.append(16 + 3 * c['onboard'])
    return go.Scatter(x=xs, y=ys, mode='markers',
                      marker=dict(size=sizes, color=colors,
                                  line=dict(width=1, color='black')),
                      text=texts, hoverinfo='text', name='cabines')

fig = go.Figure(
    data=[_scatter_for_frame(frames[0])],
    frames=[go.Frame(data=[_scatter_for_frame(fr)], name=str(i))
            for i, fr in enumerate(frames)],
)

# anotacoes de bloco (COMUM / OTIMIZADO)
fig.add_annotation(x=_car_x(0, (NUM_ELEVATORS - 1) / 2), y=NUM_FLOORS + 0.6,
                   text='COMUM', showarrow=False, font=dict(size=14, color='#E67E22'))
fig.add_annotation(x=_car_x(1, (NUM_ELEVATORS - 1) / 2), y=NUM_FLOORS + 0.6,
                   text='OTIMIZADO', showarrow=False, font=dict(size=14, color='#27AE60'))

steps = [dict(method='animate',
              args=[[str(i)], dict(mode='immediate',
                                   frame=dict(duration=0, redraw=True),
                                   transition=dict(duration=0))],
              label=frames[i]['clock']) for i in range(len(frames))]

fig.update_layout(
    title='Elevadores: comum (esq.) vs. otimizado (dir.) - arraste o tempo',
    xaxis=dict(title='cabines', showticklabels=False,
               range=[-1, 2 * (NUM_ELEVATORS + 2)]),
    yaxis=dict(title='Andar', range=[-1, NUM_FLOORS + 1.2], dtick=1),
    height=620, width=820,
    updatemenus=[dict(type='buttons', showactive=False, y=1.12, x=0.0,
                      buttons=[
                          dict(label='Play', method='animate',
                               args=[None, dict(frame=dict(duration=120, redraw=True),
                                                fromcurrent=True)]),
                          dict(label='Pause', method='animate',
                               args=[[None], dict(frame=dict(duration=0, redraw=False),
                                                  mode='immediate')]),
                      ])],
    sliders=[dict(active=0, y=0, x=0.1, len=0.9,
                  currentvalue=dict(prefix='Relogio: '), steps=steps)],
)
fig.show()
""")

# =============================================================== NOTA FINAL =
md(r"""## 8 · Como escolher entre os três

- **Método 1 (FuncAnimation/HTML5):** melhor para **exportar** (vídeo embutido, GIF/MP4) e para
  compartilhar o notebook já renderizado. Não precisa de nada extra.
- **Método 2 (ipywidgets):** melhor para **explorar interativamente** dentro do Jupyter — pular
  para um instante, ir quadro a quadro, mudar a velocidade.
- **Método 3 (plotly):** melhor para **interatividade rica no navegador** (hover, zoom, slider
  nativo) e para incorporar numa página web / dashboard.

Todos leem a **mesma** lista `frames`, gerada uma única vez na seção 5 a partir do estado real
do motor `realtime_engine.py` — portanto mostram exatamente o mesmo dia simulado.
""")

nb['cells'] = cells
nb['metadata'] = {
    'kernelspec': {'display_name': 'Python 3', 'language': 'python', 'name': 'python3'},
    'language_info': {'name': 'python'},
}

with open('realtime_simulation_animado.ipynb', 'w', encoding='utf-8') as f:
    nbf.write(nb, f)
print('Notebook gerado: realtime_simulation_animado.ipynb  (%d celulas)' % len(cells))
