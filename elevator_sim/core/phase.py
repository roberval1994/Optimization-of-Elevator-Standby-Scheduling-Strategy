"""Deteccao da fase do dia e re-sintonia de parametros do standby.

Mesma logica do realtime_engine.PhaseController, adaptada para segundos. A fase
e detectada pelo mix de chegadas recentes (so o passado -> online) e mapeia
para um ajuste de (w, window, decay) da politica de standby.
"""

from __future__ import annotations

PHASE_PARAMS = {
    "uppeak":     {"w": 0.85, "window_s": 7200.0,  "decay_mode": "quadratic"},
    "downpeak":   {"w": 0.80, "window_s": 10800.0, "decay_mode": "quadratic"},
    "lunch":      {"w": 0.65, "window_s": 9000.0,  "decay_mode": "linear"},
    "interfloor": {"w": 0.45, "window_s": 18000.0, "decay_mode": "exponential"},
    "idle":       {"w": 0.40, "window_s": 18000.0, "decay_mode": "exponential"},
}


def detect_phase(recent_od, min_sample=6):
    n = len(recent_od)
    if n < min_sample:
        return "idle"
    up = sum(1 for o, d in recent_od if o == 0)
    down = sum(1 for o, d in recent_od if d == 0)
    inter = n - up - down
    up_f, down_f, inter_f = up / n, down / n, inter / n
    if inter_f >= 0.5:
        return "interfloor"
    if up_f >= 0.30 and down_f >= 0.30:
        return "lunch"
    if up_f >= 0.55:
        return "uppeak"
    if down_f >= 0.55:
        return "downpeak"
    return "interfloor"


class PhaseController:
    """A cada review_every_s, detecta a fase e re-sintoniza a politica de
    standby do sistema. Registra as trocas para o relatorio."""

    def __init__(self, system, review_every_s=1800.0, recent_window_s=3600.0):
        self.system = system
        self.review_every_s = review_every_s
        self.recent_window_s = recent_window_s
        self.current_phase = None
        self.log = []

    def _recent_od(self, now):
        od = []
        for p in self.system.completed:
            if now - p.arrival_time <= self.recent_window_s:
                od.append((p.origin, p.destination))
        for c in self.system.cars:
            for p in c.assigned:
                if now - p.arrival_time <= self.recent_window_s:
                    od.append((p.origin, p.destination))
            for p in c.onboard:
                if p.pickup_time is None and now - p.arrival_time <= self.recent_window_s:
                    od.append((p.origin, p.destination))
        return od

    def review(self, now):
        phase = detect_phase(self._recent_od(now))
        if phase != self.current_phase:
            params = PHASE_PARAMS[phase]
            sb = self.system.config.standby
            sb.w = params["w"]
            sb.window_s = params["window_s"]
            sb.decay_mode = params["decay_mode"]
            self.current_phase = phase
            self.log.append({"time_s": now, "phase": phase, **params})
        return phase
