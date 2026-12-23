"""Testes do gravador de quadros usado pela animacao."""

import pytest

from elevator_sim.core.config import SimConfig, BuildingConfig
from elevator_sim.core.simulation import Simulation
from elevator_sim.core.recorder import record_simulation
from elevator_sim.io import generate_instance


def _rec(policies, floors=10, elevators=3, passengers=180, dt=5.0, seed=3):
    inst = generate_instance(floors, elevators, passengers, seed=seed)
    cfg = SimConfig(building=BuildingConfig(num_floors=floors, num_elevators=elevators))
    sim = Simulation(inst.to_passengers(), cfg, policy_names=policies)
    return record_simulation(sim, dt_s=dt), inst


def test_recording_shapes():
    rec, inst = _rec(["baseline", "standby"])
    assert rec.num_floors == 10
    assert rec.num_elevators == 3
    assert rec.policy_names == ["baseline", "standby"]
    assert len(rec.frames) > 10
    fr = rec.frames[len(rec.frames) // 2]
    for name in ["baseline", "standby"]:
        sf = fr.systems[name]
        assert len(sf.cars) == 3
        assert len(sf.waiting_by_floor) == 10


def test_frames_time_monotonic_and_clock():
    rec, _ = _rec(["baseline"])
    times = [f.time_s for f in rec.frames]
    assert times == sorted(times)
    assert rec.frames[0].clock.count(":") == 2   # HH:MM:SS


def test_cars_within_building_and_doors_bounded():
    rec, _ = _rec(["standby", "uppeak"])
    for fr in rec.frames:
        for sf in fr.systems.values():
            for c in sf.cars:
                assert -0.05 <= c.floor <= rec.num_floors - 1 + 0.05
                assert 0.0 <= c.doors <= 1.0
                assert c.onboard >= 0


def test_served_monotonic_and_reaches_total():
    rec, inst = _rec(["baseline"])
    served = [fr.systems["baseline"].served for fr in rec.frames]
    assert served == sorted(served)              # nunca decresce
    assert served[-1] == inst.count              # todos atendidos ao fim


def test_queue_nonnegative_and_empties_at_end():
    rec, _ = _rec(["standby"])
    last = rec.frames[-1].systems["standby"]
    assert all(w >= 0 for w in last.waiting_by_floor)
    assert sum(last.waiting_by_floor) == 0       # fila vazia ao fim do dia
