"""Relatorio POR FASE DO DIA: como cada politica se saiu em cada regime de
trafego (uppeak, lunch, downpeak, interfloor, idle), separadamente.

Ideia: cada passageiro e atribuido a UMA fase - a fase vigente no instante da
sua chegada. A linha do tempo de fases e a MESMA para todas as politicas (vem
do controlador de fase do sistema 'standby'/'uppeak', ou, se so houver
baseline, e reconstruida da demanda compartilhada). Assim a comparacao por fase
e justa: todos os sistemas classificam os mesmos passageiros nas mesmas fases.

Depois, para cada (fase, politica), calculamos as metricas de espera sobre os
passageiros daquela fase. Fases sem passageiros sao omitidas.
"""

from __future__ import annotations

import bisect

import numpy as np
import pandas as pd

from ..core.phase import detect_phase
from ..core.simulation import Simulation, seconds_to_clock

# ordem natural das fases ao longo do dia (as presentes aparecem nesta ordem)
PHASE_ORDER = ["idle", "uppeak", "interfloor", "lunch", "downpeak"]
PHASE_LABEL = {
    "idle": "Ocioso",
    "uppeak": "Pico de subida (manha)",
    "interfloor": "Entre andares",
    "lunch": "Almoco",
    "downpeak": "Pico de descida (tarde)",
}


def build_phase_timeline(sim: Simulation) -> list[tuple[float, str]]:
    """Linha do tempo compartilhada: lista de (instante_s, fase) crescente.

    Prefere o log de um controlador existente (standby > uppeak). Se nenhum
    existir (ex.: so baseline), reconstroi a partir da demanda, aplicando o
    MESMO detector de fase numa grade de revisao.
    """
    log = None
    for name in ("standby", "uppeak"):
        ctrl = sim.controllers.get(name)
        if ctrl is not None and ctrl.log:
            log = ctrl.log
            break
    if log:
        pairs = [(float(e["time_s"]), e["phase"]) for e in log]
        if pairs[0][0] > 0:
            pairs = [(0.0, "idle")] + pairs
        return pairs
    return _timeline_from_demand(sim)


def _timeline_from_demand(sim: Simulation) -> list[tuple[float, str]]:
    """Classifica a fase numa grade de revisao usando so a demanda (passado
    recente), para o caso de nao haver controlador de fase na corrida."""
    review = sim.review_every_s
    recent = 3600.0
    arrivals = [(p.arrival_time, p.origin, p.destination) for p in sim.passengers]
    arrivals.sort()
    times = [a[0] for a in arrivals]
    end = sim.sim_end
    pairs = [(0.0, "idle")]
    t = review
    while t <= end:
        lo = bisect.bisect_left(times, t - recent)
        hi = bisect.bisect_right(times, t)
        od = [(o, d) for (_, o, d) in arrivals[lo:hi]]
        phase = detect_phase(od)
        if phase != pairs[-1][1]:
            pairs.append((t, phase))
        t += review
    return pairs


def _phase_lookup(timeline):
    starts = [t for t, _ in timeline]
    labels = [p for _, p in timeline]

    def at(t: float) -> str:
        i = bisect.bisect_right(starts, t) - 1
        return labels[max(0, i)]

    return at


def _wait_stats(waits: list[float]) -> dict:
    if not waits:
        return {"n": 0, "avg_wait_s": float("nan"), "median_wait_s": float("nan"),
                "p90_wait_s": float("nan"), "max_wait_s": float("nan")}
    a = np.array(waits, dtype=float)
    return {
        "n": len(waits),
        "avg_wait_s": float(np.mean(a)),
        "median_wait_s": float(np.median(a)),
        "p90_wait_s": float(np.percentile(a, 90)),
        "max_wait_s": float(np.max(a)),
    }


def phase_breakdown(sim: Simulation) -> dict:
    """Estrutura aninhada {fase: {politica: {metricas}}} + contagem por fase.

    'n' por fase e a mesma para todas as politicas (mesmos passageiros), exceto
    quando uma politica nao atendeu alguem (ai conta so os atendidos dela).
    """
    timeline = build_phase_timeline(sim)
    phase_at = _phase_lookup(timeline)

    # quais fases ocorreram (pela demanda) e sua contagem total de chegadas
    phase_total = {}
    for p in sim.passengers:
        ph = phase_at(p.arrival_time)
        phase_total[ph] = phase_total.get(ph, 0) + 1

    out = {}
    for ph in phase_total:
        out[ph] = {}
        for s in sim.systems:
            waits = [pax.wait_time for pax in s.completed
                     if pax.pickup_time is not None
                     and phase_at(pax.arrival_time) == ph]
            out[ph][s.name] = _wait_stats(waits)
    return {"phases": out, "phase_total": phase_total, "timeline": timeline}


def phase_breakdown_dataframe(sim: Simulation) -> pd.DataFrame:
    """Tabela longa: uma linha por (fase, politica) com as metricas de espera.

    Colunas: fase, politica, chegadas_na_fase, atendidos, espera_media_s,
    mediana_s, p90_s, maxima_s. Ordenada pela ordem natural do dia.
    """
    bd = phase_breakdown(sim)
    phases = bd["phases"]
    phase_total = bd["phase_total"]
    names = [s.name for s in sim.systems]

    present = [p for p in PHASE_ORDER if p in phases]
    present += [p for p in phases if p not in PHASE_ORDER]

    rows = []
    for ph in present:
        for name in names:
            st = phases[ph][name]
            rows.append({
                "fase": PHASE_LABEL.get(ph, ph),
                "fase_chave": ph,
                "politica": name,
                "chegadas_na_fase": phase_total[ph],
                "atendidos": st["n"],
                "espera_media_s": st["avg_wait_s"],
                "mediana_s": st["median_wait_s"],
                "p90_s": st["p90_wait_s"],
                "maxima_s": st["max_wait_s"],
            })
    return pd.DataFrame(rows)


def phase_winner_lines(sim: Simulation) -> list[str]:
    """Uma frase por fase dizendo qual politica teve a menor espera media nela.

    Util para o relatorio: destaca em que regime cada estrategia brilha.
    """
    bd = phase_breakdown(sim)
    phases = bd["phases"]
    present = [p for p in PHASE_ORDER if p in phases]
    present += [p for p in phases if p not in PHASE_ORDER]

    lines = []
    for ph in present:
        valid = {n: st["avg_wait_s"] for n, st in phases[ph].items()
                 if st["n"] > 0 and st["avg_wait_s"] == st["avg_wait_s"]}
        if not valid:
            continue
        best = min(valid, key=valid.get)
        from .metrics import _fmt_seconds
        label = PHASE_LABEL.get(ph, ph)
        if len(valid) == 1:
            lines.append(f"{label}: '{best}' "
                         f"(espera media {_fmt_seconds(valid[best])}).")
        else:
            ref = "baseline" if "baseline" in valid else None
            extra = ""
            if ref and ref != best and valid[ref] > 0:
                dw = (valid[ref] - valid[best]) / valid[ref] * 100.0
                extra = f", {dw:.0f}% abaixo de '{ref}'"
            lines.append(f"{label}: melhor e '{best}' "
                         f"({_fmt_seconds(valid[best])}{extra}).")
    return lines
