"""Testes de integracao do motor: as tres politicas rodam, servem todo mundo,
e produzem metricas e trilha de animacao coerentes."""

import pandas as pd
import pytest

from elevator_sim.core.config import SimConfig, BuildingConfig
from elevator_sim.core.simulation import Simulation
from elevator_sim.io import Instance, generate_instance
from elevator_sim.report.metrics import metrics_dataframe


def _small_instance():
    df = pd.DataFrame({
        "id": [0, 1, 2, 3, 4],
        "origin": [0, 0, 3, 0, 5],
        "destination": [5, 3, 0, 4, 2],
        "arrival_time": [10.0, 12.0, 60.0, 90.0, 120.0],
    })
    return Instance(num_floors=8, num_elevators=2, passengers=df)


@pytest.mark.parametrize("policy", ["baseline", "standby", "uppeak"])
def test_single_policy_serves_everyone(policy):
    inst = _small_instance()
    cfg = SimConfig(building=BuildingConfig(num_floors=8, num_elevators=2))
    sim = Simulation(inst.to_passengers(), cfg, policy_names=[policy])
    sim.run(dt_s=30.0)
    assert sim.done
    # todos atendidos
    served = sum(s.served_count() for s in sim.systems)
    assert served == inst.count


def test_three_policies_side_by_side():
    inst = generate_instance(num_floors=10, num_elevators=3,
                             num_passengers=150, seed=3)
    cfg = SimConfig(building=BuildingConfig(num_floors=10, num_elevators=3))
    sim = Simulation(inst.to_passengers(), cfg,
                     policy_names=["baseline", "standby", "uppeak"])
    sim.run(dt_s=60.0)
    assert sim.done
    for s in sim.systems:
        assert s.served_count() == inst.count     # conservacao
    df = metrics_dataframe(sim)
    assert "baseline" in df.columns
    assert "standby" in df.columns
    assert "uppeak" in df.columns
    # ha colunas de melhoria contra o baseline
    assert any("vs_baseline" in c for c in df.columns)


def test_animation_track_is_recorded():
    inst = _small_instance()
    cfg = SimConfig(building=BuildingConfig(num_floors=8, num_elevators=2))
    sim = Simulation(inst.to_passengers(), cfg, policy_names=["baseline"])
    sim.run(dt_s=15.0)
    car = sim.systems[0].cars[0]
    assert len(car.track) > 5
    # track: (t, floor, state, onboard, doors_frac); tempos nao decrescem
    times = [row[0] for row in car.track]
    assert times == sorted(times)
    # andar sempre dentro do predio
    assert all(-0.01 <= row[1] <= 7.01 for row in car.track)


def test_capacity_never_exceeded():
    inst = generate_instance(num_floors=10, num_elevators=2,
                             num_passengers=300, seed=9)
    cfg = SimConfig(building=BuildingConfig(num_floors=10, num_elevators=2))
    cfg.physics.capacity = 6
    sim = Simulation(inst.to_passengers(), cfg, policy_names=["baseline"])
    # roda observando a lotacao ao longo do caminho
    max_onboard = 0
    while not sim.done:
        sim.step(dt_s=30.0)
        for c in sim.systems[0].cars:
            max_onboard = max(max_onboard, len(c.onboard))
    assert max_onboard <= 6


def test_wait_times_positive_and_finite():
    inst = generate_instance(num_floors=12, num_elevators=3,
                             num_passengers=200, seed=11)
    cfg = SimConfig(building=BuildingConfig(num_floors=12, num_elevators=3))
    sim = Simulation(inst.to_passengers(), cfg, policy_names=["standby"])
    sim.run(dt_s=60.0)
    for p in sim.systems[0].completed:
        assert p.wait_time is not None and p.wait_time >= 0
        assert p.travel_time is not None and p.travel_time >= 0
