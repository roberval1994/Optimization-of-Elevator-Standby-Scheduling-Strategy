"""Testes de geracao, validacao e leitura/escrita de instancias."""

import pandas as pd
import pytest

from elevator_sim.io import (
    Instance, generate_instance, load_instance, save_instance,
)


def test_generate_basic():
    inst = generate_instance(num_floors=10, num_elevators=3, num_passengers=200, seed=1)
    assert inst.num_floors == 10
    assert inst.count > 0
    # colunas e limites
    df = inst.passengers
    assert list(df.columns)[:4] == ["id", "origin", "destination", "arrival_time"]
    assert df["origin"].between(0, 9).all()
    assert df["destination"].between(0, 9).all()
    assert (df["origin"] != df["destination"]).all()
    # tempo em segundos (um dia ~ 86400 s)
    assert df["arrival_time"].max() <= 86400 * 1.01


def test_validation_rejects_out_of_range():
    df = pd.DataFrame({"id": [0], "origin": [0], "destination": [99],
                       "arrival_time": [10.0]})
    with pytest.raises(ValueError, match="destination"):
        Instance(num_floors=10, num_elevators=2, passengers=df)


def test_validation_rejects_same_floor():
    df = pd.DataFrame({"id": [0], "origin": [3], "destination": [3],
                       "arrival_time": [10.0]})
    with pytest.raises(ValueError, match="origem igual ao destino"):
        Instance(num_floors=10, num_elevators=2, passengers=df)


def test_missing_columns():
    df = pd.DataFrame({"id": [0], "origin": [0]})
    with pytest.raises(ValueError, match="(?i)colunas obrigatorias"):
        Instance(num_floors=10, num_elevators=2, passengers=df)


def test_roundtrip_csv(tmp_path):
    inst = generate_instance(num_floors=8, num_elevators=2, num_passengers=120, seed=5)
    p = tmp_path / "inst.csv"
    save_instance(inst, p)
    back = load_instance(p, num_floors=8, num_elevators=2)
    assert back.count == inst.count
    assert back.passengers["arrival_time"].max() == pytest.approx(
        inst.passengers["arrival_time"].max())


def test_roundtrip_excel_minutes(tmp_path):
    inst = generate_instance(num_floors=8, num_elevators=2, num_passengers=80, seed=5)
    p = tmp_path / "inst.xlsx"
    # salva em minutos e le de volta em minutos -> deve bater
    save_instance(inst, p, time_unit="minutes")
    back = load_instance(p, num_floors=8, num_elevators=2, time_unit="minutes")
    assert back.passengers["arrival_time"].max() == pytest.approx(
        inst.passengers["arrival_time"].max(), rel=1e-6)


def test_column_aliases(tmp_path):
    df = pd.DataFrame({
        "pessoa": [0, 1],
        "andar_origem": [0, 2],
        "andar_destino": [3, 0],
        "horario": [10.0, 20.0],
    })
    p = tmp_path / "alias.csv"
    df.to_csv(p, index=False)
    inst = load_instance(p, num_floors=5, num_elevators=2)
    assert inst.count == 2
    assert set(["id", "origin", "destination", "arrival_time"]).issubset(
        inst.passengers.columns)
