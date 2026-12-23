"""Politicas de despacho e standby, como plugins intercambiaveis.

Uma Policy decide tres coisas, sempre ONLINE (so o estado atual):
  * assign(passenger)   -> a qual cabine a chamada vai;
  * standby_floor(car)  -> para onde uma cabine ociosa se reposiciona (ou None);
  * should_hold(car)    -> se a cabine segura a partida no lobby (batch).

Tres politicas concretas:
  * BaselinePolicy  -> closest-car, sem standby (o "comum").
  * StandbyPolicy   -> closest-car + reposicionamento por escore demanda+energia.
  * UppeakPolicy    -> StandbyPolicy + sub-zoning e batch durante o uppeak.

Registrar uma nova politica no futuro e so criar uma subclasse e adiciona-la a
POLICIES. A deteccao de fase do dia (para a uppeak) e feita pelo PhaseController.
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING, Optional

import numpy as np

if TYPE_CHECKING:
    from .engine import Car, ElevatorSystem


class Policy:
    """Interface base. bind() liga a politica ao seu sistema."""

    name = "base"
    label = "Base"

    def bind(self, system: "ElevatorSystem"):
        self.system = system
        self.cfg = system.config

    # --- despacho closest-car (compartilhado) ------------------------------ #
    def _closest_car_assign(self, passenger):
        sysm = self.system
        idle, servicing = [], []
        for c in sysm.cars:
            is_idle = not c.onboard and not c.assigned
            dist = abs(c.floor - passenger.origin)
            if is_idle or c.state.value == "repositioning":
                idle.append((c, dist, is_idle))
            else:
                stops = [p.destination for p in c.onboard] + \
                        [p.origin for p in c.assigned]
                last = stops[-1] if stops else c.floor
                servicing.append((c, len(c.assigned), abs(last - passenger.origin)))
        rng = self.system.rng
        if idle:
            rng.shuffle(idle)
            idle.sort(key=lambda x: (x[1], not x[2]))
            chosen = idle[0][0]
            if chosen.state.value == "repositioning" and chosen.proc is not None:
                try:
                    chosen.proc.interrupt()
                except RuntimeError:
                    pass
        else:
            rng.shuffle(servicing)
            servicing.sort(key=lambda x: (x[1], x[2]))
            chosen = servicing[0][0]
        passenger.assigned_car = chosen.id
        chosen.assigned.append(passenger)

    def assign(self, passenger):
        self._closest_car_assign(passenger)

    def standby_floor(self, car: "Car") -> Optional[int]:
        return None

    def should_hold(self, car: "Car") -> bool:
        return False


class BaselinePolicy(Policy):
    """Comum: closest-car, cabine ociosa fica onde esta."""

    name = "baseline"
    label = "Comum (closest-car)"


class StandbyPolicy(Policy):
    """Otimizada: closest-car + reposicionamento por escore demanda+energia.

    Porta do realtime_engine.compute_standby_floor, com janela em segundos.
    Os parametros (w, window, decay) podem ser re-sintonizados pelo
    PhaseController ao longo do dia.
    """

    name = "standby"
    label = "Otimizada (standby + fase)"

    def standby_floor(self, car: "Car") -> Optional[int]:
        sysm = self.system
        sb = self.cfg.standby
        # so reposiciona apos ocioso por um limiar
        idle_for = sysm.env.now - car.last_active
        if idle_for < sb.idle_threshold_s:
            return None

        nf = self.cfg.building.num_floors
        now = sysm.env.now
        window = sb.window_s
        demand = np.zeros(nf)
        for floor in range(nf):
            score = 0.0
            for t in sysm.history[floor]:
                dt = now - t
                if 0 <= dt <= window:
                    if sb.decay_mode == "exponential":
                        score += np.exp(-(3 * dt) / (sb.type_parameter * window))
                    elif sb.decay_mode == "linear":
                        score += max(0.0, 1 - dt / (sb.type_parameter * window))
                    else:
                        score += max(0.0, 1 - (dt / (sb.type_parameter * window)) ** 2)
            demand[floor] = score
        if demand.sum() > 0:
            score_wait = demand / demand.sum()
        else:
            score_wait = np.ones(nf) / nf

        floors = np.arange(nf)
        score_energy = np.exp(-((floors - car.floor) ** 2) / (2 * sb.std ** 2))
        score_energy /= score_energy.sum()
        combined = sb.w * score_wait + (1 - sb.w) * score_energy

        if sb.optimal_cost_func:
            costs = np.array([np.sum(np.abs(floors - x) * combined) for x in range(nf)])
            return int(np.argmin(costs))
        return int(np.argmax(combined))


def build_zones(num_floors, num_elevators, lobby_floor=0):
    """Particiona andares acima do lobby em faixas contiguas, uma por cabine."""
    upper = list(range(lobby_floor + 1, num_floors))
    if num_elevators <= 0 or not upper:
        return [set(upper) for _ in range(max(1, num_elevators))]
    chunks = np.array_split(np.array(upper), num_elevators)
    return [set(int(f) for f in chunk) for chunk in chunks]


class UppeakPolicy(StandbyPolicy):
    """Uppeak: durante a fase 'uppeak', aplica sub-zoning e batch; fora dela,
    comporta-se como a StandbyPolicy. Le a fase de um phase_provider."""

    name = "uppeak"
    label = "Uppeak (sub-zoning + batch)"

    def __init__(self, phase_provider=None):
        self._phase_provider = phase_provider
        self._zones = None

    def bind(self, system):
        super().bind(system)
        self._zones = build_zones(
            self.cfg.building.num_floors,
            self.cfg.building.num_elevators,
            self.cfg.building.lobby_floor,
        )

    @property
    def zones(self):
        return self._zones

    def _phase(self):
        if self._phase_provider is not None:
            return self._phase_provider() or "idle"
        return "idle"

    def _in_uppeak(self):
        return self._phase() == "uppeak"

    def _zone_owner(self, floor):
        for car, zone in zip(self.system.cars, self._zones):
            if floor in zone:
                return car
        return None

    def assign(self, passenger):
        up = self.cfg.uppeak
        lobby = self.cfg.building.lobby_floor
        if self._in_uppeak() and up.enforce_zoning:
            is_up_from_lobby = (passenger.origin == lobby
                                and passenger.destination > passenger.origin)
            if is_up_from_lobby:
                owner = self._zone_owner(passenger.destination)
                if owner is not None:
                    passenger.assigned_car = owner.id
                    owner.assigned.append(passenger)
                    return
        super().assign(passenger)

    def standby_floor(self, car):
        if self._in_uppeak():
            idle_for = self.system.env.now - car.last_active
            if idle_for < self.cfg.standby.idle_threshold_s:
                return None
            return self.cfg.building.lobby_floor
        return super().standby_floor(car)

    def should_hold(self, car):
        up = self.cfg.uppeak
        lobby = self.cfg.building.lobby_floor
        if not (up.enforce_batch and self._in_uppeak()):
            return False
        if round(car.floor) != lobby or car.onboard:
            return False
        waiting_here = [p for p in car.assigned if p.origin == lobby]
        if not waiting_here:
            return False
        load_trigger = len(waiting_here) >= max(
            1, int(up.load_fraction * self.cfg.physics.capacity))
        held = 0.0 if car.hold_started is None else self.system.env.now - car.hold_started
        time_trigger = held >= up.max_hold_s
        return not (load_trigger or time_trigger)


# registro de politicas disponiveis (nome -> fabrica)
POLICIES = {
    "baseline": BaselinePolicy,
    "standby": StandbyPolicy,
    "uppeak": UppeakPolicy,
}
