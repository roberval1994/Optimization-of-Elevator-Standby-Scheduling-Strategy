"""Testes dos pontos de robustez empresarial (Fase 3).

Cobrem os riscos que a revisao critica apontou: truncamento de servico,
series vazias, melhoria nao-comparavel, erros de leitura amigaveis, uppeak
rodando sozinho, estabilidade do RNG por sistema e o veredito de negocio.
"""

import numpy as np
import pandas as pd
import pytest

from elevator_sim.core.config import SimConfig, BuildingConfig, PhysicsConfig
from elevator_sim.core.simulation import Simulation
from elevator_sim.io import Instance, InstanceError, generate_instance, load_instance
from elevator_sim.report.metrics import (
    business_verdict, collect_metrics, metrics_dataframe)


# --- P1 #1: servico nao e truncado; todos sao atendidos sob carga ---------- #
def test_heavy_load_eventually_serves_everyone():
    inst = generate_instance(num_floors=12, num_elevators=2,
                             num_passengers=800, seed=7)
    cfg = SimConfig(building=BuildingConfig(num_floors=12, num_elevators=2),
                    physics=PhysicsConfig(capacity=4))  # capacidade baixa -> filas
    sim = Simulation(inst.to_passengers(), cfg, policy_names=["baseline"])
    sim.run(dt_s=60.0)
    assert sim.done
    assert not sim.incomplete
    assert sim.systems[0].served_count() == inst.count
    assert sim.unserved_counts()["baseline"] == 0
    # terminou DEPOIS da ultima chegada (drenou as filas)
    assert sim.env.now >= sim.last_arrival


# --- P1 #2: serie vazia vira NaN, nao 0.0 ---------------------------------- #
def test_empty_series_is_nan_not_zero():
    # sistema sem ninguem atendido: metricas de espera devem ser NaN
    inst = generate_instance(num_floors=6, num_elevators=1, num_passengers=20, seed=1)
    cfg = SimConfig(building=BuildingConfig(num_floors=6, num_elevators=1))
    sim = Simulation(inst.to_passengers(), cfg, policy_names=["baseline"])
    # NAO roda: nenhum passageiro foi atendido ainda
    m = collect_metrics(sim.systems[0], sim.total_passengers)
    assert m["served"] == 0
    assert np.isnan(m["avg_wait_s"])
    assert np.isnan(m["p90_wait_s"])
    assert np.isnan(m["max_wait_s"])


# --- P1 #3: melhoria so quando a populacao atendida coincide --------------- #
def test_improvement_only_when_comparable():
    inst = generate_instance(num_floors=10, num_elevators=3,
                             num_passengers=150, seed=4)
    cfg = SimConfig(building=BuildingConfig(num_floors=10, num_elevators=3))
    sim = Simulation(inst.to_passengers(), cfg, policy_names=["baseline", "standby"])
    sim.run(dt_s=60.0)
    df = metrics_dataframe(sim)
    col = [c for c in df.columns if c.startswith("melhoria_")]
    assert col, "deveria haver coluna de melhoria"
    # ambos atenderam todos -> melhoria calculada (nao toda NaN)
    assert df[col[0]].notna().any()


# --- P1 #4: leitura de arquivo invalido da erro amigavel ------------------- #
def test_friendly_error_on_bad_cell(tmp_path):
    p = tmp_path / "ruim.csv"
    pd.DataFrame({"id": [0, 1], "origin": [0, "xx"], "destination": [3, 2],
                  "arrival_time": [10, 20]}).to_csv(p, index=False)
    with pytest.raises(InstanceError, match="linha"):
        load_instance(p, num_floors=5, num_elevators=2)


def test_friendly_error_on_missing_file(tmp_path):
    with pytest.raises(InstanceError, match="nao encontrado"):
        load_instance(tmp_path / "nao_existe.xlsx", num_floors=5, num_elevators=2)


def test_friendly_error_on_empty_file(tmp_path):
    p = tmp_path / "vazio.csv"
    pd.DataFrame(columns=["id", "origin", "destination", "arrival_time"]).to_csv(p, index=False)
    with pytest.raises(InstanceError):
        load_instance(p, num_floors=5, num_elevators=2)


# --- P2 #10: uppeak sozinho ativa (ganha controlador proprio) -------------- #
def test_uppeak_alone_has_phase_controller():
    inst = generate_instance(num_floors=16, num_elevators=3,
                             num_passengers=400, seed=7, uppeak_intensity=1.6)
    cfg = SimConfig(building=BuildingConfig(num_floors=16, num_elevators=3))
    sim = Simulation(inst.to_passengers(), cfg, policy_names=["uppeak"])
    assert "uppeak" in sim.controllers        # tem controlador proprio
    # o provider de fase da politica aponta para um controlador real
    assert sim.systems[0].policy._phase_provider is not None
    sim.run(dt_s=60.0)
    # em algum momento detectou uppeak
    phases = {e["phase"] for e in sim.controllers["uppeak"].log}
    assert "uppeak" in phases


# --- P1 #11: RNG por sistema estavel independente das politicas comparadas -- #
def test_baseline_result_stable_across_policy_sets():
    inst = generate_instance(num_floors=10, num_elevators=3,
                             num_passengers=250, seed=5)
    cfg = SimConfig(building=BuildingConfig(num_floors=10, num_elevators=3))

    sim_a = Simulation(inst.to_passengers(), cfg, policy_names=["baseline"])
    sim_a.run(dt_s=60.0)
    wait_a = collect_metrics(sim_a.systems[0])["avg_wait_s"]

    sim_b = Simulation(inst.to_passengers(), cfg,
                       policy_names=["baseline", "standby", "uppeak"])
    sim_b.run(dt_s=60.0)
    base_b = next(s for s in sim_b.systems if s.name == "baseline")
    wait_b = collect_metrics(base_b)["avg_wait_s"]

    # o baseline deve dar o MESMO resultado, com ou sem as outras politicas
    assert wait_a == pytest.approx(wait_b, rel=1e-9)


# --- veredito de negocio --------------------------------------------------- #
def test_business_verdict_has_headline_and_best():
    inst = generate_instance(num_floors=10, num_elevators=3,
                             num_passengers=200, seed=3)
    cfg = SimConfig(building=BuildingConfig(num_floors=10, num_elevators=3))
    sim = Simulation(inst.to_passengers(), cfg, policy_names=["baseline", "standby"])
    sim.run(dt_s=60.0)
    v = business_verdict(sim)
    assert v["headline"]
    assert v["best"] in ("baseline", "standby")
    assert v["warnings"] == []   # todos atendidos
