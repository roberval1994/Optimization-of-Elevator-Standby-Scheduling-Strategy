"""Entidades e cinematica da cabine.

Aqui fica a FISICA ESTENDIDA pedida na Fase 1: um perfil de velocidade
trapezoidal (aceleracao -> cruzeiro -> desaceleracao) para o tempo de viagem
entre dois andares ser realista, e os estados discretos que a animacao usa
(portas abrindo, embarque, etc.).
"""

from __future__ import annotations

import enum
import math
from dataclasses import dataclass, field
from typing import Optional


class PassengerState(enum.Enum):
    WAITING = "waiting"      # no hall, aguardando cabine
    BOARDING = "boarding"    # embarcando
    ONBOARD = "onboard"      # dentro da cabine
    ARRIVED = "arrived"      # chegou ao destino


class CarState(enum.Enum):
    IDLE = "idle"                  # parado, sem tarefa
    MOVING = "moving"              # viajando entre andares
    DOORS_OPENING = "doors_opening"
    DOORS_OPEN = "doors_open"      # embarque/desembarque
    DOORS_CLOSING = "doors_closing"
    REPOSITIONING = "repositioning"  # indo para andar de standby
    HOLDING = "holding"            # segurando no lobby (batch/uppeak)


@dataclass
class Passenger:
    """Uma chamada/pessoa. arrival_time e assigned/pickup/dropoff em SEGUNDOS."""

    id: int
    origin: int
    destination: int
    arrival_time: float
    state: PassengerState = PassengerState.WAITING
    assigned_car: Optional[int] = None
    pickup_time: Optional[float] = None
    dropoff_time: Optional[float] = None

    @property
    def direction(self) -> int:
        return 1 if self.destination > self.origin else -1

    @property
    def wait_time(self) -> Optional[float]:
        if self.pickup_time is None:
            return None
        return self.pickup_time - self.arrival_time

    @property
    def travel_time(self) -> Optional[float]:
        if self.pickup_time is None or self.dropoff_time is None:
            return None
        return self.dropoff_time - self.pickup_time

    @property
    def time_to_destination(self) -> Optional[float]:
        if self.dropoff_time is None:
            return None
        return self.dropoff_time - self.arrival_time


def travel_time_s(distance_m: float, v_max: float, accel: float) -> float:
    """Tempo (s) para percorrer `distance_m` com perfil trapezoidal.

    Acelera a `accel` ate `v_max`, cruza, desacelera a `accel` ate parar.
    Se a distancia for curta demais para atingir v_max, o perfil vira
    triangular (acelera e ja desacelera).
    """
    if distance_m <= 0:
        return 0.0
    # distancia para acelerar de 0 a v_max (e simetricamente para parar)
    d_accel = v_max * v_max / (2.0 * accel)
    if distance_m >= 2.0 * d_accel:
        # trapezoidal: fase de cruzeiro existe
        t_accel = v_max / accel
        d_cruise = distance_m - 2.0 * d_accel
        t_cruise = d_cruise / v_max
        return 2.0 * t_accel + t_cruise
    # triangular: atinge um pico de velocidade < v_max
    v_peak = math.sqrt(distance_m * accel)
    return 2.0 * (v_peak / accel)


def position_at(elapsed_s: float, distance_m: float, v_max: float,
                accel: float) -> float:
    """Posicao percorrida (m) apos `elapsed_s`, mesmo perfil trapezoidal.

    Usada pela animacao para interpolar a cabine de forma suave e precisa.
    Devolve um valor em [0, distance_m].
    """
    if distance_m <= 0 or elapsed_s <= 0:
        return 0.0
    total = travel_time_s(distance_m, v_max, accel)
    if elapsed_s >= total:
        return distance_m

    d_accel = v_max * v_max / (2.0 * accel)
    if distance_m >= 2.0 * d_accel:
        t_accel = v_max / accel
        t_cruise = (distance_m - 2.0 * d_accel) / v_max
        if elapsed_s <= t_accel:                      # acelerando
            return 0.5 * accel * elapsed_s ** 2
        if elapsed_s <= t_accel + t_cruise:           # cruzeiro
            return d_accel + v_max * (elapsed_s - t_accel)
        td = elapsed_s - t_accel - t_cruise           # desacelerando
        return d_accel + (v_max * t_cruise) + (v_max * td - 0.5 * accel * td ** 2)
    # triangular
    v_peak = math.sqrt(distance_m * accel)
    t_half = v_peak / accel
    if elapsed_s <= t_half:
        return 0.5 * accel * elapsed_s ** 2
    td = elapsed_s - t_half
    d_half = 0.5 * accel * t_half ** 2
    return d_half + (v_peak * td - 0.5 * accel * td ** 2)
