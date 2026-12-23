"""Orquestrador: monta o env SimPy, N sistemas (um por politica escolhida) sob
a mesma demanda, e expoe step()/snapshot()/run() para headless ou UI.

Cada sistema tem sua COPIA da config (o controlador de fase so altera a sua).
O sistema com politica 'standby' ou 'uppeak' ganha um PhaseController; a
politica 'uppeak' le a fase do controlador do sistema 'standby' quando existe,
senao do seu proprio.
"""

from __future__ import annotations

import copy
import random

import numpy as np
import simpy

from .config import SimConfig
from .engine import ElevatorSystem, passenger_feed
from .entities import Passenger
from .phase import PhaseController
from .policies import POLICIES, UppeakPolicy


class Simulation:
    def __init__(self, passengers: list[Passenger], config: SimConfig,
                 policy_names: list[str]):
        if not policy_names:
            raise ValueError("escolha ao menos uma politica")
        for n in policy_names:
            if n not in POLICIES:
                raise ValueError(f"politica desconhecida: {n}")
        self.base_config = config
        self.policy_names = list(policy_names)
        np.random.seed(config.seed)
        self.env = simpy.Environment()

        self.systems: list[ElevatorSystem] = []
        self.controllers: dict[str, PhaseController] = {}

        # cria os sistemas (cada um com RNG proprio e derivado do seed + nome,
        # para reprodutibilidade estavel independente de quais politicas foram
        # escolhidas na comparacao).
        for name in policy_names:
            cfg = copy.deepcopy(config)
            policy = UppeakPolicy() if name == "uppeak" else POLICIES[name]()
            rng = random.Random(f"{config.seed}:{name}")
            system = ElevatorSystem(self.env, cfg, policy, name=name, rng=rng)
            self.systems.append(system)
            if name in ("standby", "uppeak"):
                self.controllers[name] = PhaseController(
                    system, review_every_s=config.review_every_s)

        # a politica de uppeak le a fase de um controlador: prefere o do sistema
        # 'standby' (para os dois verem a mesma fase); se nao houver, usa o SEU
        # proprio controlador — assim sub-zoning/batch ativam mesmo rodando so.
        if "uppeak" in self.controllers:
            source_ctrl = self.controllers.get("standby", self.controllers["uppeak"])
            for s in self.systems:
                if s.name == "uppeak":
                    s.policy._phase_provider = lambda c=source_ctrl: c.current_phase

        self.passengers = sorted(passengers, key=lambda p: p.arrival_time)
        self.total_passengers = len(self.passengers)
        self.env.process(passenger_feed(self.env, self.systems, self.passengers))
        self.last_arrival = (self.passengers[-1].arrival_time
                             if self.passengers else 0.0)
        # Teto de seguranca: nunca rodar mais que isto de tempo SIMULADO apos a
        # ultima chegada (evita loop infinito se uma politica nunca atender
        # alguem). Ao atingir o teto, a corrida e marcada INCOMPLETA.
        self.max_drain_s = 24 * 3600.0
        self.hard_cap_s = self.last_arrival + self.max_drain_s
        self.review_every_s = config.review_every_s
        self._next_review = config.review_every_s
        self.done = False
        self.incomplete = False          # True se parou pelo teto, nao por terminar

    # ---- criterio de termino ---------------------------------------------- #
    def _all_served(self) -> bool:
        return all(s.served_count() == self.total_passengers for s in self.systems)

    def _check_done(self):
        # so pode terminar depois que a ultima chamada ja entrou no sistema
        if self.env.now < self.last_arrival:
            return
        if self._all_served():
            self.done = True
        elif self.env.now >= self.hard_cap_s:
            self.done = True
            self.incomplete = True

    def unserved_counts(self) -> dict:
        """Passageiros NAO atendidos por sistema (0 quando a corrida completou)."""
        return {s.name: self.total_passengers - s.served_count()
                for s in self.systems}

    # ---- avanco em passos (para a UI) ------------------------------------- #
    def step(self, dt_s: float):
        if self.done:
            return
        target = self.env.now + dt_s
        while self._next_review <= target and self._next_review <= self.hard_cap_s:
            if self._next_review > self.env.now:
                self.env.run(until=self._next_review)
            for ctrl in self.controllers.values():
                ctrl.review(self.env.now)
            self._next_review += self.review_every_s
        stop = min(target, self.hard_cap_s)
        if stop > self.env.now:
            self.env.run(until=stop)
        self._check_done()

    def run(self, dt_s: float = 60.0):
        """Roda ate todos serem atendidos (ou ate o teto de seguranca)."""
        while not self.done:
            self.step(dt_s)

    @property
    def sim_end(self) -> float:
        """Instante (s) em que a corrida efetivamente terminou."""
        return self.env.now

    # ---- estado ----------------------------------------------------------- #
    def current_phase(self) -> str:
        for ctrl in self.controllers.values():
            if ctrl.current_phase:
                return ctrl.current_phase
        return "idle"

    def snapshot(self) -> dict:
        return {
            "time_s": self.env.now,
            "clock": seconds_to_clock(self.env.now),
            "phase": self.current_phase(),
            "systems": {s.name: s.snapshot() for s in self.systems},
        }


def seconds_to_clock(seconds: float) -> str:
    s = int(round(seconds)) % 86400
    return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:{s % 60:02d}"
