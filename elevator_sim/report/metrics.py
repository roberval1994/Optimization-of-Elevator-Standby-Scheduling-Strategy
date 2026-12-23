"""Coleta de metricas por sistema, tabela comparativa e veredito de negocio.

Decisoes de projeto para uso empresarial:
  * series vazias (politica que nao atendeu ninguem) viram NaN, NUNCA 0.0, para
    uma politica que falhou nao parecer "perfeita";
  * tempos em segundos E em minutos (coluna _min) para leitura humana;
  * melhoria % so e calculada quando o nº de atendidos BATE com a referencia
    (populacoes comparaveis); caso contrario fica NaN;
  * a energia e rotulada como INDICE RELATIVO, nao previsao de consumo real.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.engine import ElevatorSystem, compute_energy_joules
from ..core.simulation import Simulation

SECONDS_PER_MINUTE = 60.0


def collect_metrics(system: ElevatorSystem, total_passengers: int | None = None) -> dict:
    waits = [p.wait_time for p in system.completed if p.wait_time is not None]
    ttd = [p.time_to_destination for p in system.completed
           if p.time_to_destination is not None]
    served = system.served_count()
    total = total_passengers if total_passengers is not None else served

    def stat(arr, fn):
        return float(fn(arr)) if len(arr) else float("nan")

    warr = np.array(waits, dtype=float)
    tarr = np.array(ttd, dtype=float)
    return {
        "served": served,
        "unserved": max(0, total - served),
        "pct_served": (served / total * 100.0) if total else float("nan"),
        "avg_wait_s": stat(warr, np.mean),
        "median_wait_s": stat(warr, np.median),
        "p90_wait_s": stat(warr, lambda a: np.percentile(a, 90)),
        "max_wait_s": stat(warr, np.max),
        "std_wait_s": (float(np.std(warr, ddof=1)) if warr.size > 1 else float("nan")),
        "avg_time_to_dest_s": stat(tarr, np.mean),
        "total_distance_m": float(sum(c.distance_m for c in system.cars)),
        "total_stops": int(sum(c.stops for c in system.cars)),
        "energy_index_kwh": compute_energy_joules(system) / 3.6e6,
    }


# (rotulo, chave, menor_e_melhor, eh_tempo_em_segundos)
_METRIC_LABELS = [
    ("Passageiros atendidos", "served", False, False),
    ("Taxa de atendimento (%)", "pct_served", False, False),
    ("Tempo medio de espera", "avg_wait_s", True, True),
    ("Mediana da espera", "median_wait_s", True, True),
    ("Espera no percentil 90", "p90_wait_s", True, True),
    ("Espera maxima", "max_wait_s", True, True),
    ("Desvio-padrao da espera", "std_wait_s", True, True),
    ("Tempo medio ate o destino", "avg_time_to_dest_s", True, True),
    ("Distancia total percorrida (m)", "total_distance_m", True, False),
    ("Paradas totais", "total_stops", True, False),
    ("Indice de energia (kWh rel.)", "energy_index_kwh", True, False),
]


def _fmt_seconds(v: float) -> str:
    if v != v:  # NaN
        return "—"
    m, s = divmod(int(round(v)), 60)
    return f"{m}:{s:02d} min" if m else f"{s} s"


def metrics_dataframe(sim: Simulation) -> pd.DataFrame:
    """Tabela comparativa: uma linha por metrica, uma coluna por sistema.

    Para metricas de tempo, acrescenta tambem a versao formatada em mm:ss.
    Melhoria % vs. referencia so quando os atendidos coincidem.
    """
    stats = {s.name: collect_metrics(s, sim.total_passengers) for s in sim.systems}
    names = list(stats.keys())
    ref = "baseline" if "baseline" in names else names[0]

    rows = []
    for label, key, less_better, is_time in _METRIC_LABELS:
        row = {"metrica": label}
        for name in names:
            row[name] = stats[name][key]
        if is_time:
            for name in names:
                row[f"{name}_fmt"] = _fmt_seconds(stats[name][key])
        rows.append(row)
    df = pd.DataFrame(rows)

    # melhoria % (so quando a populacao e comparavel)
    for name in names:
        if name == ref:
            continue
        imp = []
        comparable = stats[name]["served"] == stats[ref]["served"]
        for label, key, less_better, is_time in _METRIC_LABELS:
            if key in ("served", "pct_served") or not comparable:
                imp.append(np.nan)
                continue
            base, val = stats[ref][key], stats[name][key]
            if base in (0, None) or base != base or val != val:
                imp.append(np.nan)
            else:
                delta = (base - val) / base * 100.0
                imp.append(delta if less_better else -delta)
        df[f"melhoria_{name}_vs_{ref}_%"] = imp
    df.attrs["stats"] = stats
    df.attrs["ref"] = ref
    return df


def business_verdict(sim: Simulation) -> dict:
    """Resumo de decisao: qual politica entrega menor espera media e a que
    custo de energia, mais avisos de atendimento incompleto.

    Retorna um dict com 'headline' (frase), 'best' (nome) e 'warnings' (lista).
    """
    stats = {s.name: collect_metrics(s, sim.total_passengers) for s in sim.systems}
    names = list(stats.keys())
    warnings = []

    # avisa sobre atendimento incompleto
    for name in names:
        u = stats[name]["unserved"]
        if u > 0:
            warnings.append(
                f"'{name}' deixou {u} de {sim.total_passengers} passageiros "
                f"sem atendimento ({stats[name]['pct_served']:.1f}% atendidos).")

    # so compara espera entre sistemas que atenderam todo mundo
    fully = [n for n in names if stats[n]["unserved"] == 0]
    pool = fully if fully else names
    valid = [n for n in pool if stats[n]["avg_wait_s"] == stats[n]["avg_wait_s"]]
    if not valid:
        return {"headline": "Sem dados suficientes para um veredito.",
                "best": None, "warnings": warnings, "stats": stats}

    best = min(valid, key=lambda n: stats[n]["avg_wait_s"])
    ref = "baseline" if "baseline" in valid else valid[0]
    if best == ref or len(valid) == 1:
        headline = (f"A politica '{best}' teve a menor espera media "
                    f"({_fmt_seconds(stats[best]['avg_wait_s'])}).")
    else:
        dw = (stats[ref]["avg_wait_s"] - stats[best]["avg_wait_s"]) / stats[ref]["avg_wait_s"] * 100.0
        de = (stats[best]["energy_index_kwh"] - stats[ref]["energy_index_kwh"]) / stats[ref]["energy_index_kwh"] * 100.0
        headline = (f"A politica '{best}' reduz a espera media em {dw:.0f}% vs. "
                    f"'{ref}' ({_fmt_seconds(stats[ref]['avg_wait_s'])} -> "
                    f"{_fmt_seconds(stats[best]['avg_wait_s'])}), "
                    f"com {abs(de):.0f}% {'mais' if de >= 0 else 'menos'} energia.")
    return {"headline": headline, "best": best, "warnings": warnings, "stats": stats}
