"""CLI headless: gera ou carrega uma instancia, roda as politicas escolhidas e
escreve o relatorio (CSV e PDF), com um veredito de negocio no terminal.

Exemplos:
    python -m elevator_sim.cli --generate --floors 12 --elevators 3 \
        --passengers 650 --policies baseline standby uppeak --out relatorio

    python -m elevator_sim.cli --load dados_reais.xlsx --time-unit minutes \
        --floors 20 --elevators 5 --policies baseline standby --out real
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from . import __version__, setup_logging
from .core.config import SimConfig, BuildingConfig, PhysicsConfig
from .core.simulation import Simulation, seconds_to_clock
from .io import InstanceError, generate_instance, load_instance
from .report.metrics import business_verdict, metrics_dataframe
from .report.phase_report import phase_breakdown_dataframe, phase_winner_lines
from .report.writer import write_csv, write_pdf

log = logging.getLogger("elevator_sim.cli")


def build_parser():
    p = argparse.ArgumentParser(
        prog="elevator-sim",
        description="Simulador de elevadores em predios corporativos (headless).")
    p.add_argument("--version", action="version", version=f"elevator-sim {__version__}")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--generate", action="store_true", help="gera instancia sintetica")
    src.add_argument("--load", metavar="ARQ", help="carrega instancia de .csv/.xlsx")

    p.add_argument("--floors", type=int, default=12)
    p.add_argument("--elevators", type=int, default=3)
    p.add_argument("--capacity", type=int, default=8)
    p.add_argument("--passengers", type=int, default=650, help="(so com --generate)")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--time-unit", choices=["seconds", "minutes"], default="seconds",
                   help="unidade de arrival_time no arquivo carregado")
    p.add_argument("--policies", nargs="+", default=["baseline", "standby", "uppeak"],
                   choices=["baseline", "standby", "uppeak"])
    p.add_argument("--out", default="relatorio", help="prefixo dos arquivos de saida")
    p.add_argument("--verbose", "-v", action="store_true", help="log detalhado")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    setup_logging("DEBUG" if args.verbose else "INFO")

    try:
        if args.generate:
            inst = generate_instance(
                num_floors=args.floors, num_elevators=args.elevators,
                num_passengers=args.passengers, seed=args.seed, name="sintetica")
        else:
            inst = load_instance(args.load, num_floors=args.floors,
                                 num_elevators=args.elevators, time_unit=args.time_unit)
    except InstanceError as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 2

    s = inst.summary()
    log.info("Instancia '%s': %d passageiros (%d sobem / %d descem / %d interfloor)",
             s["name"], s["passengers"], s["incoming"], s["outgoing"], s["interfloor"])
    print(f"Instancia '{s['name']}': {s['passengers']} passageiros "
          f"({s['incoming']} sobem / {s['outgoing']} descem / {s['interfloor']} interfloor)")

    cfg = SimConfig(
        building=BuildingConfig(num_floors=args.floors, num_elevators=args.elevators),
        physics=PhysicsConfig(capacity=args.capacity),
        seed=args.seed,
    )
    sim = Simulation(inst.to_passengers(), cfg, policy_names=args.policies)
    print(f"Rodando politicas: {', '.join(args.policies)} ...")
    sim.run(dt_s=60.0)
    status = "INCOMPLETA" if sim.incomplete else "completa"
    print(f"Corrida {status}. Tempo simulado: {seconds_to_clock(sim.env.now)}")
    for name, u in sim.unserved_counts().items():
        if u:
            print(f"  AVISO: '{name}' deixou {u} passageiro(s) sem atendimento.")

    df = metrics_dataframe(sim)
    _print_table(df, args.policies)

    verdict = business_verdict(sim)
    print("\n=> " + verdict["headline"])
    for w in verdict["warnings"]:
        print("   AVISO: " + w)

    # desempenho por fase do dia
    print("\n--- Desempenho por fase do dia ---")
    _print_phase_table(phase_breakdown_dataframe(sim), args.policies)
    print()
    for ln in phase_winner_lines(sim):
        print("  • " + ln)

    csv_path = write_csv(sim, Path(f"{args.out}.csv"))
    pdf_path = write_pdf(sim, Path(f"{args.out}.pdf"), instance_name=s["name"],
                         app_version=__version__)
    print(f"\nRelatorio CSV: {csv_path}")
    print(f"Relatorio PDF: {pdf_path}")
    return 0


def _print_table(df, policies):
    import pandas as pd
    show = ["metrica"] + [p for p in policies if p in df.columns]
    pd.set_option("display.width", 160)
    pd.set_option("display.max_columns", 30)
    pd.set_option("display.float_format", lambda v: f"{v:,.2f}")
    print("\n" + df[show].to_string(index=False))


def _print_phase_table(df, policies):
    import pandas as pd
    if df.empty:
        print("(sem fases detectadas)")
        return
    cols = ["fase", "politica", "chegadas_na_fase", "atendidos",
            "espera_media_s", "p90_s"]
    pd.set_option("display.width", 160)
    pd.set_option("display.float_format", lambda v: f"{v:,.1f}")
    print(df[cols].to_string(index=False))


if __name__ == "__main__":
    sys.exit(main())
