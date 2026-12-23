"""Testes do relatorio por fase do dia."""

import numpy as np
import pytest

from elevator_sim.core.config import SimConfig, BuildingConfig
from elevator_sim.core.simulation import Simulation
from elevator_sim.io import generate_instance
from elevator_sim.report.phase_report import (
    build_phase_timeline, phase_breakdown, phase_breakdown_dataframe,
    phase_winner_lines)


def _run(policies, floors=14, elevators=3, passengers=400, seed=7, uppeak=1.6):
    inst = generate_instance(floors, elevators, passengers, seed=seed,
                             uppeak_intensity=uppeak)
    cfg = SimConfig(building=BuildingConfig(num_floors=floors, num_elevators=elevators))
    sim = Simulation(inst.to_passengers(), cfg, policy_names=policies)
    sim.run(dt_s=60.0)
    return sim, inst


def test_breakdown_detects_uppeak_and_downpeak():
    sim, _ = _run(["baseline", "standby", "uppeak"])
    phases = phase_breakdown(sim)["phases"]
    assert "uppeak" in phases
    assert "downpeak" in phases


def test_same_phase_counts_across_policies():
    # a mesma linha do tempo classifica os mesmos passageiros para todas
    sim, inst = _run(["baseline", "standby"])
    bd = phase_breakdown(sim)
    total_classified = sum(bd["phase_total"].values())
    assert total_classified == inst.count       # todo mundo caiu numa fase
    # ambos atenderam todos -> contagem por fase identica entre as politicas
    for ph, per in bd["phases"].items():
        counts = {name: per[name]["n"] for name in per}
        assert len(set(counts.values())) == 1, (ph, counts)


def test_dataframe_long_shape():
    sim, _ = _run(["baseline", "standby", "uppeak"])
    df = phase_breakdown_dataframe(sim)
    assert not df.empty
    expected = {"fase", "politica", "chegadas_na_fase", "atendidos",
                "espera_media_s", "mediana_s", "p90_s", "maxima_s"}
    assert expected.issubset(df.columns)
    # 3 politicas por fase
    for fase, sub in df.groupby("fase"):
        assert len(sub) == 3


def test_winner_lines_one_per_phase():
    sim, _ = _run(["baseline", "standby", "uppeak"])
    bd = phase_breakdown(sim)
    lines = phase_winner_lines(sim)
    assert len(lines) == len(bd["phases"])


def test_timeline_works_with_baseline_only():
    # sem controlador de fase, a linha do tempo vem da demanda
    sim, _ = _run(["baseline"])
    tl = build_phase_timeline(sim)
    assert tl and tl[0][0] == 0.0
    phases = {p for _, p in tl}
    # um dia de escritorio deve ter pelo menos o pico da manha
    assert "uppeak" in phases
    df = phase_breakdown_dataframe(sim)
    assert not df.empty
