"""Gravacao de quadros para reproducao animada.

A animacao nao roda o motor em tempo real: isso tornaria o ritmo refem da
velocidade do SimPy e dificultaria pausar/retroceder. Em vez disso, rodamos a
simulacao uma vez gravando QUADROS em instantes regulares de tempo simulado, e
a UI apenas reproduz esses quadros num relogio proprio (acelerado, pausavel).

Cada quadro captura, para cada sistema (politica):
  * posicao, estado, nº a bordo e abertura de porta de cada cabine
    (interpolados da trilha real da cabine -> fisica precisa);
  * nº de pessoas esperando em cada andar (fila do hall);
  * metricas acumuladas (espera media, energia, esperando/atendidos).

Assim a animacao reflete exatamente a mesma corrida, com tempos reais de
viagem/porta/embarque, e qualquer visualizador (PySide6, matplotlib, web) pode
consumir a mesma lista de quadros.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field

from .simulation import Simulation, seconds_to_clock


@dataclass
class CarFrame:
    floor: float
    state: str
    onboard: int
    doors: float          # 0 fechada .. 1 aberta


@dataclass
class SystemFrame:
    cars: list[CarFrame]
    waiting_by_floor: list[int]
    avg_wait_s: float
    energy_kwh: float
    waiting: int
    served: int


@dataclass
class Frame:
    time_s: float
    clock: str
    phase: str
    systems: dict[str, SystemFrame]


@dataclass
class Recording:
    """Resultado de uma corrida gravada, pronto para reproducao."""

    frames: list[Frame]
    num_floors: int
    num_elevators: int
    policy_names: list[str]
    dt_s: float
    total_passengers: int
    sim_end_s: float
    seed: int = 42
    incomplete: bool = False          # True se a corrida parou pelo teto
    unserved: dict = field(default_factory=dict)  # nao atendidos por politica

    @property
    def duration_s(self) -> float:
        return self.frames[-1].time_s if self.frames else 0.0


def _interp_car_track(track, t):
    """Estado da cabine no instante t, interpolando a trilha gravada.

    track: lista de (t, floor, state, onboard, doors_frac) crescente em t.
    Para a posicao usamos interpolacao linear entre amostras (a trilha ja foi
    gravada em passos curtos durante o movimento trapezoidal, entao a posicao
    interpolada e fiel). Estado/onboard/doors usam a amostra vigente.
    """
    times = track._times
    i = bisect.bisect_right(times, t) - 1
    if i < 0:
        _, fl, st, ob, dr = track.rows[0]
        return fl, st, ob, dr
    if i >= len(track.rows) - 1:
        _, fl, st, ob, dr = track.rows[-1]
        return fl, st, ob, dr
    t0, fl0, st0, ob0, dr0 = track.rows[i]
    t1, fl1, _st1, _ob1, _dr1 = track.rows[i + 1]
    # posicao interpolada linearmente; demais campos da amostra vigente
    frac = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
    floor = fl0 + (fl1 - fl0) * frac
    return floor, st0, ob0, dr0


class _Track:
    """Embrulha a lista de tuplas da cabine para busca binaria rapida."""

    def __init__(self, rows):
        self.rows = rows
        self._times = [r[0] for r in rows]


def record_simulation(sim: Simulation, dt_s: float = 5.0,
                      max_frames: int = 18000,
                      progress=None) -> Recording:
    """Roda a simulacao ate o fim gravando as trilhas, depois amostra quadros.

    dt_s e a RESOLUCAO alvo da gravacao (tempo simulado por quadro). Se o dia
    for longo demais para o orcamento de quadros (max_frames), dt_s e AUMENTADO
    automaticamente para caber - a animacao fica um pouco menos suave, mas nunca
    e truncada no meio do dia (corrige o truncamento silencioso anterior).

    progress: callable opcional progress(fracao_0a1, mensagem) para feedback na
    UI durante a corrida (que pode demorar em cenarios grandes).
    """
    # roda ate o fim (todos atendidos ou teto) para ter as trilhas completas
    if progress is not None:
        _run_with_progress(sim, progress)
    else:
        sim.run(dt_s=max(5.0, dt_s * 5))

    cfg = sim.base_config
    nf = cfg.building.num_floors
    ne = cfg.building.num_elevators

    # embrulha as trilhas de cada cabine para interpolacao
    tracks = {s.name: [_Track(c.track) for c in s.cars] for s in sim.systems}

    end = sim.sim_end
    # ajusta dt_s para caber no orcamento de quadros, sem truncar o dia
    if end / dt_s + 1 > max_frames:
        dt_s = end / (max_frames - 1)
    n_frames = int(end / dt_s) + 1
    grid = [i * dt_s for i in range(n_frames)]

    # Para cada sistema, pre-computa por SWEEP (uma passada) os vetores por
    # quadro: fila por andar, nº esperando, atendidos e espera media acumulada.
    # Evita rescanear todos os passageiros em cada quadro (O(frames*pax) -> O).
    per_system = {}
    for s in sim.systems:
        per_system[s.name] = _sweep_system(s, grid, nf)

    frames: list[Frame] = []
    for fi, t in enumerate(grid):
        systems_frame = {}
        for s in sim.systems:
            cars = []
            for tr in tracks[s.name]:
                floor, st, ob, dr = _interp_car_track(tr, t)
                cars.append(CarFrame(floor=floor, state=st, onboard=ob, doors=dr))
            sw = per_system[s.name]
            systems_frame[s.name] = SystemFrame(
                cars=cars,
                waiting_by_floor=sw["waiting_by_floor"][fi],
                avg_wait_s=sw["avg_wait"][fi],
                energy_kwh=sw["energy"][fi],
                waiting=sw["waiting"][fi],
                served=sw["served"][fi],
            )
        frames.append(Frame(
            time_s=t, clock=seconds_to_clock(t),
            phase=_phase_at(sim, t), systems=systems_frame,
        ))

    if progress is not None:
        progress(1.0, "Pronto.")
    return Recording(
        frames=frames, num_floors=nf, num_elevators=ne,
        policy_names=[s.name for s in sim.systems], dt_s=dt_s,
        total_passengers=sim.total_passengers, sim_end_s=end, seed=cfg.seed,
        incomplete=sim.incomplete, unserved=sim.unserved_counts(),
    )


def _run_with_progress(sim: Simulation, progress):
    """Avanca a simulacao reportando progresso ate terminar."""
    total = max(1.0, sim.hard_cap_s)
    last_pct = -1
    while not sim.done:
        sim.step(dt_s=60.0)
        frac = min(0.98, sim.env.now / total)
        pct = int(frac * 100)
        if pct != last_pct:
            served = min(s.served_count() for s in sim.systems)
            progress(frac, f"Simulando... {seconds_to_clock(sim.env.now)} "
                           f"({served}/{sim.total_passengers} atendidos)")
            last_pct = pct


def _sweep_system(system, grid, nf):
    """Uma passada para produzir, por quadro da grade de tempo:
    waiting_by_floor, waiting, served, avg_wait acumulada e energia acumulada.
    """
    import bisect as _bis
    nfr = len(grid)
    waiting_by_floor = [[0] * nf for _ in range(nfr)]
    waiting = [0] * nfr
    served = [0] * nfr
    avg_wait = [0.0] * nfr

    # --- filas: para cada pessoa, marca +1 nos quadros [arrival, pickup) ----
    for p in system.completed:
        if p.pickup_time is None:
            continue
        a = _bis.bisect_left(grid, p.arrival_time)
        b = _bis.bisect_left(grid, p.pickup_time)
        o = p.origin
        for fi in range(a, min(b, nfr)):
            waiting[fi] += 1
            if 0 <= o < nf:
                waiting_by_floor[fi][o] += 1

    # --- atendidos e espera media acumulada (por dropoff) -------------------
    done = sorted([p for p in system.completed if p.dropoff_time is not None],
                  key=lambda p: p.dropoff_time)
    cum_n = 0
    cum_wait = 0.0
    di = 0
    for fi, t in enumerate(grid):
        while di < len(done) and done[di].dropoff_time <= t:
            cum_n += 1
            cum_wait += done[di].wait_time or 0.0
            di += 1
        served[fi] = cum_n
        avg_wait[fi] = (cum_wait / cum_n) if cum_n else 0.0

    energy = _energy_curve(system, grid)
    return {"waiting_by_floor": waiting_by_floor, "waiting": waiting,
            "served": served, "avg_wait": avg_wait, "energy": energy}


def _energy_curve(system, grid):
    """Energia acumulada (kWh) por quadro, numa passada pelas trilhas.

    Soma a distancia percorrida e as paradas ate cada instante da grade, mais a
    energia dos passageiros ja desembarcados, usando o mesmo modelo do motor.
    """
    import bisect as _bis
    p = system.config.physics
    h = system.config.building.floor_height_m
    e_start = p.start_energy_kj * 1000.0
    e_stop = p.stop_energy_kj * 1000.0
    nfr = len(grid)

    # distancia e paradas acumuladas por quadro (somadas sobre as cabines)
    dist_m = [0.0] * nfr
    stops = [0] * nfr
    for c in system.cars:
        rows = c.track
        prev_floor = rows[0][1]
        prev_state = rows[0][2]
        gi = 0
        acc_m = 0.0
        acc_s = 0
        for (rt, fl, st, _ob, _dr) in rows:
            # despeja o acumulado nos quadros que ja passaram deste evento
            while gi < nfr and grid[gi] < rt:
                dist_m[gi] += acc_m
                stops[gi] += acc_s
                gi += 1
            acc_m += abs(fl - prev_floor) * h
            if prev_state == "doors_closing" and st != "doors_closing":
                acc_s += 1
            prev_floor = fl
            prev_state = st
        while gi < nfr:
            dist_m[gi] += acc_m
            stops[gi] += acc_s
            gi += 1

    # energia dos passageiros desembarcados ate cada quadro
    done = sorted([pax for pax in system.completed if pax.dropoff_time is not None],
                  key=lambda pax: pax.dropoff_time)
    drop_times = [pax.dropoff_time for pax in done]
    pass_j = [0.0] * nfr
    cum = 0.0
    di = 0
    for fi, t in enumerate(grid):
        while di < len(done) and drop_times[di] <= t:
            pax = done[di]
            cum += p.avg_passenger_mass_kg * p.g * abs(pax.destination - pax.origin) * h
            di += 1
        pass_j[fi] = cum

    out = []
    for fi in range(nfr):
        e_car = p.car_mass_kg * p.g * dist_m[fi]
        e_ss = stops[fi] * (e_start + e_stop)
        out.append((e_car + pass_j[fi] + e_ss) / 3.6e6)
    return out


def _phase_at(sim: Simulation, t: float) -> str:
    """Fase vigente em t, a partir do log de algum controlador de fase."""
    log = None
    for ctrl in sim.controllers.values():
        if ctrl.log:
            log = ctrl.log
            break
    if not log:
        return "idle"
    phase = "idle"
    for entry in log:
        if entry["time_s"] <= t:
            phase = entry["phase"]
        else:
            break
    return phase



