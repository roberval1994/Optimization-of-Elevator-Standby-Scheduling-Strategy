"""Motor de simulacao por eventos discretos (SimPy) com fisica estendida.

Diferencas em relacao ao realtime_engine.py original (que continua intacto):

  * tempo em SEGUNDOS; movimento com perfil trapezoidal (aceleracao real);
  * portas com tempos explicitos de abrir/fechar/dwell;
  * embarque/desembarque consomem tempo POR PESSOA;
  * cada cabine registra uma trilha de eventos (event log) que a Fase 2 (UI)
    consome para animar com precisao - posicao da cabine, estado das portas,
    quantas pessoas a bordo, filas por andar.

A decisao de despacho e DELEGADA a uma Policy (ver policies.py), de modo que o
mesmo motor roda as tres politicas sem alteracao.
"""

from __future__ import annotations

from collections import deque
from typing import TYPE_CHECKING, Callable

import numpy as np
import simpy

from .config import SimConfig
from .entities import CarState, Passenger, PassengerState, position_at, travel_time_s

if TYPE_CHECKING:
    from .policies import Policy


class Car:
    """Uma cabine. Toda a fisica (mover, portas, embarque) vive aqui."""

    def __init__(self, env: simpy.Environment, cid: int, system: "ElevatorSystem"):
        self.env = env
        self.id = cid
        self.system = system
        self.cfg = system.config
        self.phys = self.cfg.physics

        self.floor: float = float(self.cfg.building.lobby_floor)
        self.state: CarState = CarState.IDLE
        self.onboard: list[Passenger] = []
        self.assigned: list[Passenger] = []        # chamadas atribuidas, esperando
        self.last_active: float = 0.0
        self.hold_started: float | None = None

        # metricas fisicas
        self.distance_m: float = 0.0
        self.stops: int = 0

        # trilha para animacao: lista de (t, floor, state, onboard, doors_frac)
        self.track: list[tuple] = []
        self._record()

        self.proc = env.process(self.run())

    # ---- util -------------------------------------------------------------- #
    def _record(self, doors_frac: float = 0.0):
        self.track.append((
            float(self.env.now), float(self.floor), self.state.value,
            len(self.onboard), float(doors_frac),
        ))

    def _floor_height(self) -> float:
        return self.cfg.building.floor_height_m

    # ---- fisica: mover para um andar --------------------------------------- #
    def move_to(self, target: int):
        start = self.floor
        dist_m = abs(target - start) * self._floor_height()
        if dist_m <= 0:
            return
        total = travel_time_s(dist_m, self.phys.rated_speed_mps,
                              self.phys.acceleration_mps2)
        self.distance_m += dist_m
        direction = 1 if target > start else -1
        # anima em passos curtos para a posicao ser precisa
        t0 = self.env.now
        n_steps = max(2, int(total / 0.4))
        for k in range(1, n_steps + 1):
            yield self.env.timeout(total / n_steps)
            elapsed = self.env.now - t0
            travelled = position_at(elapsed, dist_m, self.phys.rated_speed_mps,
                                    self.phys.acceleration_mps2)
            self.floor = start + direction * (travelled / self._floor_height())
            self._record()
        self.floor = float(target)
        self._record()

    # ---- fisica: ciclo de portas + embarque/desembarque -------------------- #
    def serve_doors(self, floor: int):
        # abre
        self.state = CarState.DOORS_OPENING
        steps = max(1, int(self.phys.door_open_s / 0.2))
        for k in range(1, steps + 1):
            yield self.env.timeout(self.phys.door_open_s / steps)
            self._record(doors_frac=k / steps)

        self.state = CarState.DOORS_OPEN
        # desembarque (por pessoa)
        leaving = [p for p in self.onboard if p.destination == floor]
        for p in leaving:
            yield self.env.timeout(self.phys.alight_time_s)
            p.dropoff_time = self.env.now
            p.state = PassengerState.ARRIVED
            self.onboard.remove(p)
            self.system.completed.append(p)
            self._record(doors_frac=1.0)
        # embarque (por pessoa, respeitando capacidade)
        boarding = [p for p in self.assigned if p.origin == floor]
        for p in boarding:
            if len(self.onboard) >= self.phys.capacity:
                break
            yield self.env.timeout(self.phys.board_time_s)
            p.pickup_time = self.env.now
            p.state = PassengerState.ONBOARD
            self.onboard.append(p)
            self.assigned.remove(p)
            self.system.hall_calls.discard((p.origin, p.id))
            self._record(doors_frac=1.0)
        # dwell minimo
        yield self.env.timeout(self.phys.door_dwell_s)
        # fecha
        self.state = CarState.DOORS_CLOSING
        for k in range(1, steps + 1):
            yield self.env.timeout(self.phys.door_close_s / steps)
            self._record(doors_frac=1.0 - k / steps)
        self.stops += 1

    # ---- laco principal ---------------------------------------------------- #
    def run(self):
        standby_evaluated = False   # ja avaliamos standby neste episodio ocioso?
        while True:
            if not self.assigned and not self.onboard:
                self.state = CarState.IDLE
                self._record()
                # Avalia standby UMA vez por episodio ocioso, e so depois de o
                # carro ter passado o limiar de ociosidade. Evita recomputar o
                # escore de demanda a cada poll (caro) sem mudar o comportamento.
                if not standby_evaluated:
                    target = self.system.policy.standby_floor(self)
                    if target is not None:
                        standby_evaluated = True
                        if target != round(self.floor):
                            self.state = CarState.REPOSITIONING
                            self._record()
                            rep = self.env.process(self.move_to(target))
                            try:
                                yield rep
                            except simpy.Interrupt:
                                pass  # chamada chegou: para e volta a servir
                            self.state = CarState.IDLE
                            self._record()
                yield self.env.timeout(0.5)
                continue
            standby_evaluated = False   # saiu do ocioso: reseta para o proximo

            # batch: a politica pode pedir para segurar no lobby
            if self.system.policy.should_hold(self):
                if self.hold_started is None:
                    self.hold_started = self.env.now
                self.state = CarState.HOLDING
                self._record()
                yield self.env.timeout(0.5)
                continue
            self.hold_started = None

            self.last_active = self.env.now
            self.state = CarState.MOVING
            # sequencia de paradas: ordena por proximidade (closest-first)
            stops = set(p.origin for p in self.assigned) | \
                set(p.destination for p in self.onboard)
            order = sorted(stops, key=lambda f: abs(self.floor - f))
            for target in order:
                self.state = CarState.MOVING
                yield self.env.process(self.move_to(target))
                yield self.env.process(self.serve_doors(target))


class ElevatorSystem:
    """Um conjunto de cabines sob UMA politica. Varios rodam no mesmo env."""

    def __init__(self, env: simpy.Environment, config: SimConfig,
                 policy: "Policy", name: str, rng=None):
        self.env = env
        self.config = config
        self.name = name
        self.policy = policy
        # RNG PROPRIO por sistema: garante que adicionar/remover uma politica da
        # comparacao nao muda o fluxo aleatorio (nem o resultado) das demais.
        import random as _random
        self.rng = rng if rng is not None else _random.Random(config.seed)
        policy.bind(self)

        self.completed: list[Passenger] = []
        self.hall_calls: set[tuple[int, int]] = set()
        nf = config.building.num_floors
        self.history: dict[int, deque] = {f: deque() for f in range(nf)}

        self.cars = [Car(env, i, self) for i in range(config.building.num_elevators)]

    def assign(self, passenger: Passenger):
        """Despacha uma chamada nova via politica (decisao online)."""
        self.history[passenger.origin].append(passenger.arrival_time)
        self.hall_calls.add((passenger.origin, passenger.id))
        self.policy.assign(passenger)

    # ---- metricas ---------------------------------------------------------- #
    def waiting_count(self) -> int:
        return len(self.hall_calls)

    def served_count(self) -> int:
        return len(self.completed)

    def avg_wait_s(self) -> float:
        waits = [p.wait_time for p in self.completed if p.wait_time is not None]
        return float(np.mean(waits)) if waits else 0.0

    def energy_kwh(self) -> float:
        return compute_energy_joules(self) / 3.6e6

    def snapshot(self) -> dict:
        return {
            "name": self.name,
            "waiting": self.waiting_count(),
            "served": self.served_count(),
            "avg_wait_s": self.avg_wait_s(),
            "energy_kwh": self.energy_kwh(),
        }


def compute_energy_joules(system: ElevatorSystem) -> float:
    """Modelo de energia compativel com realtime_engine.py."""
    p = system.config.physics
    h = system.config.building.floor_height_m
    e_start = p.start_energy_kj * 1000.0
    e_stop = p.stop_energy_kj * 1000.0

    total_m = sum(c.distance_m for c in system.cars)
    total_stops = sum(c.stops for c in system.cars)
    e_car = p.car_mass_kg * p.g * total_m
    e_pass = 0.0
    for pax in system.completed:
        e_pass += p.avg_passenger_mass_kg * p.g * abs(pax.destination - pax.origin) * h
    e_startstop = total_stops * (e_start + e_stop)
    return e_car + e_pass + e_startstop


def passenger_feed(env: simpy.Environment, systems: list[ElevatorSystem],
                   passengers: list[Passenger]):
    """Injeta cada passageiro em TODOS os sistemas no instante da chegada.

    Cada sistema recebe sua propria copia (estados independentes), mas a mesma
    sequencia de eventos. Decisao online: dispara so quando o relogio chega.
    """
    ordered = sorted(passengers, key=lambda p: p.arrival_time)
    for row in ordered:
        delay = row.arrival_time - env.now
        if delay > 0:
            yield env.timeout(delay)
        for sysm in systems:
            clone = Passenger(row.id, row.origin, row.destination, row.arrival_time)
            sysm.assign(clone)
