# Elevator Standby Scheduling Strategy

This repo implements the paper:
**_Optimization of Elevator Standby Scheduling Strategy in Smart Buildings_**

## Overview

Simulate and compare elevator dispatching strategies, focusing on standby scheduling to
improve wait times. Dispatching is **online**: each hall call is assigned using only the
current state, with no knowledge of future arrivals.

For a full technical walkthrough (algorithms, energy model, day-phase controller, solvers),
see **[`DOCUMENTACAO.md`](DOCUMENTACAO.md)**.

The repo has two layers:

1. **Batch scripts** (`standby_strategy.py`, `closest_car_algorithm.py`, `THV_algorithm.py`,
   `fuzzy_logic.py`, `standby_center.py`): run a whole simulation at once over pre-generated
   passenger CSVs and print aggregate metrics (wait time, floors traveled, energy).
2. **Real-time accelerated simulation** (`realtime_engine.py` + `realtime_simulation.ipynb`):
   an animated, observable run of **one service day in ~1 minute of wall-clock time**,
   comparing the common elevator behavior against the optimized one, side by side, under the
   **same demand**, and producing a comparison report.

---

## Requirements

```bash
pip install -r requirements.txt
```

The real-time notebook also needs Jupyter widgets and `nbformat` (for regenerating the
notebook). If you only run the notebook, `ipywidgets` is enough:

```bash
pip install ipywidgets nbformat
```

Tested with Python 3.12, simpy 4.1, pandas 2+, numpy 1.26+/2.0, matplotlib 3.9, ipywidgets 8.

---

## Usage

### 1. Generate data

```bash
python generate_passengers.py          # time-of-day arrival rate + directional bias
python custom_demand_profile.py         # classic office-building profile (event-based)
```

`generate_passengers.py` produced the datasets in `passengers_dataset/`. See
`arrival_rate.png` for the arrival rate.

### 2. Run the batch strategies

```bash
python standby_strategy.py              # closest-car + standby scheduling (main contribution)
python closest_car_algorithm.py         # baseline
python THV_algorithm.py                 # THV cost baseline
python fuzzy_logic.py                   # fuzzy-logic baseline
python standby_center.py                # ablation: standby fixed at the middle floor
```

Each script runs the three `passenger_arrivals{1,2,3}.csv` files and prints averaged metrics.

### 3. Real-time accelerated simulation (notebook)

This is the interactive, observable comparison for sharing with reviewers.

```bash
jupyter lab            # or: jupyter notebook, or open in VS Code
```

Open **`realtime_simulation.ipynb`** and run the cells top to bottom. In the animation cell:

- Press **▶ Iniciar** to start. One simulated day plays in about 1 minute of real time; the
  two buildings (common vs. optimized) animate side by side with a day clock.
- Press **⏹ Parar** at any time (or let the day finish). The run ends.
- Run the next cell to generate the **comparison report** (wait-time and cost charts, plus the
  day-phase controller log).

**What you observe on screen:** the elevators moving up and down (color = state: grey idle,
blue servicing, green repositioning to standby), the day clock, the detected day phase, and
live panels for each system — people waiting now, cumulative average wait, cumulative energy.

---

## Real-time engine: how it works

`realtime_engine.py` runs **one SimPy clock** with **two elevator systems** inside it:

| System | Dispatch | Standby |
|---|---|---|
| **baseline** | closest-car | none (idle cars stay put) |
| **optimized** | closest-car | repositions idle cars to a standby floor |

The same passenger is injected into both systems at its arrival instant, so any performance
difference comes only from the strategy.

The optimization has two parts:

- **(A) Standby floor, recomputed per call** — combines a *demand score* (recent arrivals per
  floor, with time decay over a window) and an *energy score* (proximity to the current
  floor), weighted by `w`.
- **(B) Day-phase controller** — every `review_every` simulated minutes, it detects the day
  phase from recent arrivals (uppeak / downpeak / lunch / interfloor / idle) and re-tunes the
  standby parameters (`w`, `window`, `decay_mode`). Still online: it looks only at the recent
  past. Phase switches are logged and shown in the report.

The energy model (car + passenger mass + start/stop cost, in kWh) matches the batch scripts,
so numbers are comparable across the repo.

### Editing the notebook

Edit `realtime_simulation.ipynb` directly in Jupyter. A local generator script
(`_build_notebook.py`) was used to scaffold it; it is kept out of version control (see
`.gitignore`) and is not needed to run the notebook.

---

## Files

| File | Purpose |
|---|---|
| `DOCUMENTACAO.md` | Full technical documentation (architecture, algorithms, energy model, solvers) |
| `realtime_engine.py` | Real-time, stepped, two-system simulation engine + day-phase controller + report |
| `realtime_simulation.ipynb` | Animated notebook: live comparison + stop button + final report |
| `standby_strategy.py` | Batch: closest-car + standby scheduling (main method) |
| `standby_center.py` | Batch: ablation with fixed middle-floor standby |
| `closest_car_algorithm.py`, `THV_algorithm.py`, `fuzzy_logic.py` | Batch baselines |
| `generate_passengers.py` | Synthetic demand (time-of-day rate + directional bias) |
| `custom_demand_profile.py` | Synthetic demand (classic office profile, event-based) |
| `explore_synthetic_data.ipynb` | Exploratory analysis of the datasets |
| `custom_demand_profile.ipynb` | Builds/validates the office-profile instance |
| `passengers_dataset/` | Pre-generated 10- and 20-floor datasets |

---

## Citation

If used, please cite:
_Optimization of Elevator Standby Scheduling Strategy in Smart Buildings_
