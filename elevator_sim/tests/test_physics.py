"""Testes da cinematica trapezoidal (fisica estendida)."""

import math

import pytest

from elevator_sim.core.entities import travel_time_s, position_at


def test_zero_distance():
    assert travel_time_s(0, 2.5, 1.0) == 0.0
    assert position_at(5.0, 0, 2.5, 1.0) == 0.0


def test_triangular_profile_short_trip():
    # distancia curta: nao atinge v_max -> perfil triangular
    v_max, a = 2.5, 1.0
    d_accel = v_max * v_max / (2 * a)       # 3.125 m
    dist = d_accel                           # metade do necessario p/ trapezio
    t = travel_time_s(dist, v_max, a)
    # perfil triangular: t = 2*sqrt(dist/a) ... v_peak = sqrt(dist*a)
    v_peak = math.sqrt(dist * a)
    assert v_peak < v_max                    # confirma que e triangular
    assert t == pytest.approx(2 * v_peak / a, rel=1e-9)


def test_trapezoidal_profile_long_trip():
    v_max, a = 2.5, 1.0
    dist = 35.0                              # 10 andares de 3.5 m
    t = travel_time_s(dist, v_max, a)
    t_accel = v_max / a
    d_accel = v_max * v_max / (2 * a)
    t_cruise = (dist - 2 * d_accel) / v_max
    assert t == pytest.approx(2 * t_accel + t_cruise, rel=1e-9)


def test_position_monotonic_and_bounded():
    v_max, a = 2.5, 1.0
    dist = 35.0
    total = travel_time_s(dist, v_max, a)
    prev = -1.0
    for frac in [0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0, 1.2]:
        pos = position_at(frac * total, dist, v_max, a)
        assert 0.0 <= pos <= dist + 1e-9     # nunca passa do alvo
        assert pos >= prev - 1e-9            # monotonica
        prev = pos
    # no fim do tempo total, chegou ao destino
    assert position_at(total, dist, v_max, a) == pytest.approx(dist, rel=1e-9)


def test_longer_trip_takes_more_time():
    v_max, a = 2.5, 1.0
    assert travel_time_s(7.0, v_max, a) < travel_time_s(35.0, v_max, a)
