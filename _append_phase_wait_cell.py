# Anexa ao realtime_simulation.ipynb UMA secao (markdown + codigo) que calcula
# a media de espera POR FASE do dia, comparando baseline vs. otimizado.
# NAO altera nenhuma celula existente; apenas acrescenta ao final.
#
# Uso: python _append_phase_wait_cell.py
from pathlib import Path

import nbformat as nbf

NB = Path(__file__).resolve().parent / "realtime_simulation.ipynb"

MARKER = "# [celula] media de espera por fase do dia"  # evita duplicar se rodar 2x

md_text = r"""## 8. Diferença na média de espera por fase do dia

Esta célula **não refaz a simulação**: ela lê as estruturas já existentes no
kernel após as seções 5 e 6 (`sim.controller.log` para a linha do tempo de fases
e os `logs` de cada sistema para as esperas individuais) e cruza as duas.

Para cada passageiro, descobrimos a **fase vigente no instante da sua chegada**
(a fase vem do controlador do sistema otimizado, e os dois sistemas recebem os
mesmos passageiros, então a comparação por fase é justa). Depois agregamos a
**média de espera** de cada sistema por fase e mostramos a **diferença** e a
**melhoria %** do otimizado sobre o comum (menor espera é melhor).

> Pré-requisito: ter rodado as seções 5 e 6 nesta mesma sessão (os objetos `sim`
> e `report` precisam estar na memória). Se interrompeu a simulação, os números
> refletem o que foi simulado até ali.
"""

code_text = r'''# [celula] media de espera por fase do dia
import numpy as np
import pandas as pd

assert 'sim' in globals(), "Rode as secoes 5 e 6 antes: o objeto `sim` precisa existir."

# 1) Linha do tempo de fases a partir do log do controlador (sistema otimizado).
phase_log = pd.DataFrame(sim.controller.log)
if phase_log.empty:
    # sem trocas registradas: tudo cai numa unica fase corrente
    phase_starts = [(0.0, sim.controller.current_phase or 'idle')]
else:
    phase_starts = list(zip(phase_log['sim_time'].astype(float), phase_log['phase']))
    if phase_starts[0][0] > 0:
        # antes da 1a troca registrada, vale a fase inicial ('idle' por padrao)
        phase_starts = [(0.0, 'idle')] + phase_starts

starts = np.array([t for t, _ in phase_starts], dtype=float)
labels = [p for _, p in phase_starts]

def phase_at(t):
    """Fase vigente no instante t (minutos): ultima troca com sim_time <= t."""
    idx = np.searchsorted(starts, t, side='right') - 1
    idx = max(0, idx)
    return labels[idx]

# 2) Espera por passageiro + fase da chegada, para cada sistema.
def waits_by_phase(system, sys_label):
    rows = []
    for r in system.logs:
        if r.get('pickup_time') is None:
            continue  # nao atendido -> sem tempo de espera
        wait = r['pickup_time'] - r['arrival_time']
        rows.append({'sistema': sys_label,
                     'fase': phase_at(r['arrival_time']),
                     'wait': wait})
    return pd.DataFrame(rows)

df_all = pd.concat([
    waits_by_phase(sim.baseline, 'comum'),
    waits_by_phase(sim.optimized, 'otimizado'),
], ignore_index=True)

# 3) Media de espera por (fase, sistema) -> tabela comparativa lado a lado.
pivot_mean = (df_all.groupby(['fase', 'sistema'])['wait'].mean()
              .unstack('sistema'))
counts = (df_all.groupby(['fase', 'sistema'])['wait'].size()
          .unstack('sistema').add_prefix('n_'))

for col in ['comum', 'otimizado']:
    if col not in pivot_mean.columns:
        pivot_mean[col] = np.nan

tabela = pivot_mean[['comum', 'otimizado']].copy()
tabela['diferenca (otim-comum)'] = tabela['otimizado'] - tabela['comum']
tabela['melhoria_%'] = np.where(
    tabela['comum'] > 0,
    (tabela['comum'] - tabela['otimizado']) / tabela['comum'] * 100.0,
    np.nan,
)
tabela = tabela.join(counts)

# ordena pelas fases na ordem natural do dia quando presentes
ordem = ['idle', 'uppeak', 'interfloor', 'lunch', 'downpeak']
tabela = tabela.reindex([f for f in ordem if f in tabela.index]
                        + [f for f in tabela.index if f not in ordem])

pd.set_option('display.float_format', lambda v: f'{v:,.2f}')
print('Media de espera por fase (minutos) — menor e melhor\n')
display(tabela)

# 4) Grafico: media de espera por fase, barras lado a lado.
import matplotlib.pyplot as plt
fases = tabela.index.tolist()
x = np.arange(len(fases)); w = 0.38
fig, ax = plt.subplots(figsize=(10, 5))
ax.bar(x - w/2, tabela['comum'].values, w, label='Comum', color='#E67E22')
ax.bar(x + w/2, tabela['otimizado'].values, w, label='Otimizado', color='#27AE60')
ax.set_xticks(x); ax.set_xticklabels(fases)
ax.set_ylabel('Espera media (min)')
ax.set_title('Media de espera por fase do dia (menor e melhor)')
ax.legend(); ax.grid(axis='y', alpha=0.3)
for i, f in enumerate(fases):
    imp = tabela['melhoria_%'].iloc[i]
    if pd.notna(imp):
        top = np.nanmax([tabela['comum'].iloc[i], tabela['otimizado'].iloc[i]])
        ax.text(i, top, f'{imp:+.0f}%', ha='center', va='bottom',
                fontsize=9, fontweight='bold')
plt.tight_layout(); plt.show()
'''

nb = nbf.read(NB, as_version=4)

already = any(MARKER in "".join(c.source) for c in nb.cells if c.cell_type == "code")
if already:
    print("Secao ja existe no notebook (marcador encontrado). Nada a fazer.")
else:
    nb.cells.append(nbf.v4.new_markdown_cell(md_text))
    nb.cells.append(nbf.v4.new_code_cell(code_text))
    nbf.write(nb, NB)
    print(f"Anexado. Notebook agora tem {len(nb.cells)} celulas.")
