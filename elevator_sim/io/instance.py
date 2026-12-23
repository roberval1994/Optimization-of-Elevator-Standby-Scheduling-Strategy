"""Instancias de simulacao: geracao sintetica e leitura de Excel/CSV.

Uma Instance guarda a geometria do predio (andares, elevadores) e a lista de
passageiros. Cada passageiro e uma linha com:

    id, origin, destination, arrival_time

CONVENCAO DE TEMPO: arrival_time e lido em SEGUNDOS por padrao. Para arquivos
reais em minutos, use load_instance(..., time_unit="minutes") e a camada
converte para segundos. Internamente o motor trabalha em segundos.

A geracao sintetica reaproveita o perfil classico de escritorio do projeto
(custom_demand_profile.py), convertendo os minutos para segundos.
"""

from __future__ import annotations

import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from ..core.entities import Passenger

# protege a mutacao dos globais do gerador legado (custom_demand_profile)
_CDP_LOCK = threading.Lock()

REQUIRED_COLUMNS = ["id", "origin", "destination", "arrival_time"]
SECONDS_PER_MINUTE = 60.0
MINUTES_PER_DAY = 1440


class InstanceError(ValueError):
    """Erro de instancia com mensagem amigavel ao usuario final."""


@dataclass
class Instance:
    """Geometria do predio + passageiros (arrival_time em SEGUNDOS)."""

    num_floors: int
    num_elevators: int
    passengers: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=REQUIRED_COLUMNS))
    name: str = "instancia"

    def __post_init__(self):
        _validate_passengers(self.passengers, self.num_floors)

    @property
    def count(self) -> int:
        return len(self.passengers)

    def to_passengers(self) -> list[Passenger]:
        return passengers_from_dataframe(self.passengers)

    def summary(self) -> dict:
        df = self.passengers
        up = int((df["origin"] == 0).sum()) if len(df) else 0
        down = int((df["destination"] == 0).sum()) if len(df) else 0
        return {
            "name": self.name,
            "num_floors": self.num_floors,
            "num_elevators": self.num_elevators,
            "passengers": self.count,
            "incoming": up,
            "outgoing": down,
            "interfloor": self.count - up - down,
            "first_arrival_s": float(df["arrival_time"].min()) if len(df) else 0.0,
            "last_arrival_s": float(df["arrival_time"].max()) if len(df) else 0.0,
        }


# --------------------------------------------------------------------------- #
# Validacao                                                                   #
# --------------------------------------------------------------------------- #
def _excel_rows(idx_list):
    """Converte indices 0-based do DataFrame em numeros de linha de planilha
    (1 = cabecalho, entao dados comecam na linha 2)."""
    return [int(i) + 2 for i in idx_list]


def _validate_passengers(df: pd.DataFrame, num_floors: int):
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise InstanceError(
            f"Colunas obrigatorias ausentes: {', '.join(missing)}. "
            f"O arquivo precisa ter: {', '.join(REQUIRED_COLUMNS)} "
            f"(aceita sinonimos como origem, andar_destino, horario).")
    if len(df) == 0:
        return
    for col in ("origin", "destination"):
        bad = df[(df[col] < 0) | (df[col] >= num_floors)]
        if len(bad):
            rows = _excel_rows(bad.index[:5])
            raise InstanceError(
                f"{len(bad)} linha(s) com '{col}' fora do predio "
                f"(permitido 0 a {num_floors - 1}). "
                f"Verifique a(s) linha(s) {rows} da planilha. "
                f"Dica: confira se o numero de andares esta correto.")
    same = df[df["origin"] == df["destination"]]
    if len(same):
        rows = _excel_rows(same.index[:5])
        raise InstanceError(
            f"{len(same)} linha(s) com origem igual ao destino. "
            f"Verifique a(s) linha(s) {rows} da planilha.")
    if (df["arrival_time"] < 0).any():
        bad = df[df["arrival_time"] < 0]
        rows = _excel_rows(bad.index[:5])
        raise InstanceError(
            f"Horario de chegada negativo na(s) linha(s) {rows} da planilha.")


def passengers_from_dataframe(df: pd.DataFrame) -> list[Passenger]:
    out = []
    for _, r in df.sort_values("arrival_time").iterrows():
        out.append(Passenger(int(r["id"]), int(r["origin"]),
                             int(r["destination"]), float(r["arrival_time"])))
    return out


# --------------------------------------------------------------------------- #
# Geracao sintetica (perfil classico de escritorio)                           #
# --------------------------------------------------------------------------- #
def generate_instance(
    num_floors: int = 12,
    num_elevators: int = 3,
    num_passengers: int = 650,
    interfloor: int = 160,
    sim_days: int = 1,
    seed: int = 42,
    name: str = "sintetica",
    uppeak_intensity: float | None = None,
) -> Instance:
    """Gera uma instancia com o perfil classico de escritorio do projeto.

    num_passengers controla o volume de chegadas/dia; interfloor, o trafego que
    nao toca o terreo. uppeak_intensity (se dado) intensifica o pico matinal.
    arrival_time sai em SEGUNDOS.
    """
    cdp = _import_demand_profile()

    # O gerador legado usa estado de MODULO (globais). Para ser seguro sob
    # concorrencia (a UI roda em thread), serializamos o trecho que mexe nos
    # globais e restauramos ao fim.
    with _CDP_LOCK:
        saved = (cdp.ARRIVALS_PER_DAY, cdp.INTERFLOOR_PER_DAY,
                 cdp.ARRIVAL_COMPONENTS[0]["amp"], cdp.ARRIVAL_COMPONENTS[0]["sigma"])
        try:
            cdp.ARRIVALS_PER_DAY = int(num_passengers)
            cdp.INTERFLOOR_PER_DAY = int(interfloor)
            if uppeak_intensity is not None:
                cdp.ARRIVAL_COMPONENTS[0]["amp"] = float(uppeak_intensity)
                cdp.ARRIVAL_COMPONENTS[0]["sigma"] = 9.0
            df = cdp.generate_passengers(
                sim_time=MINUTES_PER_DAY * sim_days,
                num_floors=num_floors,
                output_csv="",
                seed=seed,
            )
        finally:
            (cdp.ARRIVALS_PER_DAY, cdp.INTERFLOOR_PER_DAY,
             cdp.ARRIVAL_COMPONENTS[0]["amp"], cdp.ARRIVAL_COMPONENTS[0]["sigma"]) = saved

    df = df[REQUIRED_COLUMNS].copy()
    df["arrival_time"] = df["arrival_time"] * SECONDS_PER_MINUTE  # min -> s
    return Instance(num_floors, num_elevators, df.reset_index(drop=True), name=name)


def _import_demand_profile():
    root = _project_root()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    import custom_demand_profile as cdp
    return cdp


def _project_root() -> Path:
    here = Path(__file__).resolve()
    for base in [here.parent, *here.parents]:
        if (base / "custom_demand_profile.py").exists():
            return base
    return Path.cwd()


# --------------------------------------------------------------------------- #
# Leitura / escrita de arquivos                                               #
# --------------------------------------------------------------------------- #
def load_instance(
    path: str | Path,
    num_floors: int,
    num_elevators: int,
    time_unit: str = "seconds",
    name: str | None = None,
) -> Instance:
    """Le uma instancia de .csv/.xlsx/.xls com as colunas obrigatorias.

    time_unit = "seconds" | "minutes": como interpretar arrival_time no arquivo.
    O resultado sempre fica em segundos.
    """
    path = Path(path)
    if not path.exists():
        raise InstanceError(f"Arquivo nao encontrado: {path}")
    suffix = path.suffix.lower()
    if suffix not in (".xlsx", ".xls", ".csv"):
        raise InstanceError(
            f"Formato nao suportado ('{suffix}'). Use .csv ou .xlsx.")
    try:
        df = pd.read_excel(path) if suffix in (".xlsx", ".xls") else pd.read_csv(path)
    except Exception as exc:  # arquivo corrompido, planilha vazia, etc.
        raise InstanceError(
            f"Nao foi possivel ler o arquivo. Ele pode estar corrompido, "
            f"aberto em outro programa, ou nao ser uma planilha valida.\n"
            f"Detalhe tecnico: {exc}") from exc

    if df.empty:
        raise InstanceError("O arquivo nao contem nenhuma linha de dados.")

    df.columns = [str(c).strip().lower() for c in df.columns]
    df = _coerce_columns(df)

    if time_unit not in ("seconds", "minutes"):
        raise InstanceError("Unidade de tempo deve ser 'seconds' ou 'minutes'.")

    # garante colunas presentes antes de converter tipos
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise InstanceError(
            f"Colunas obrigatorias ausentes: {', '.join(missing)}. "
            f"Esperado: {', '.join(REQUIRED_COLUMNS)}.")

    df = df[REQUIRED_COLUMNS].copy()
    _coerce_numeric(df)  # levanta InstanceError apontando a linha com erro

    if time_unit == "minutes":
        df["arrival_time"] = df["arrival_time"] * SECONDS_PER_MINUTE

    return Instance(num_floors, num_elevators, df.reset_index(drop=True),
                    name=name or path.stem)


def _coerce_numeric(df: pd.DataFrame):
    """Converte as colunas para numerico, apontando a linha da planilha em caso
    de celula vazia ou nao numerica. Altera df in-place."""
    for col, as_int in (("id", True), ("origin", True),
                        ("destination", True), ("arrival_time", False)):
        coerced = pd.to_numeric(df[col], errors="coerce")
        bad = coerced.isna() & df[col].notna() | coerced.isna()
        if bad.any():
            rows = _excel_rows(df.index[bad][:5])
            raise InstanceError(
                f"Coluna '{col}' tem celula(s) vazia(s) ou nao numerica(s) "
                f"na(s) linha(s) {rows} da planilha.")
        df[col] = coerced.astype(int if as_int else float)


def _coerce_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Aceita alguns sinonimos comuns de nomes de coluna."""
    aliases = {
        "origem": "origin", "andar_origem": "origin", "from": "origin",
        "destino": "destination", "andar_destino": "destination", "to": "destination",
        "horario": "arrival_time", "tempo": "arrival_time", "time": "arrival_time",
        "chegada": "arrival_time", "arrival": "arrival_time",
        "pessoa": "id", "passenger": "id", "pid": "id",
    }
    renamed = {c: aliases[c] for c in df.columns if c in aliases}
    df = df.rename(columns=renamed)
    if "id" not in df.columns:
        df = df.reset_index().rename(columns={"index": "id"})
    return df


def save_instance(instance: Instance, path: str | Path, time_unit: str = "seconds"):
    """Salva a instancia em .csv ou .xlsx. time_unit controla a unidade de
    arrival_time escrita no arquivo (o objeto permanece em segundos)."""
    path = Path(path)
    df = instance.passengers.copy()
    if time_unit == "minutes":
        df["arrival_time"] = df["arrival_time"] / SECONDS_PER_MINUTE
    elif time_unit != "seconds":
        raise InstanceError("Unidade de tempo deve ser 'seconds' ou 'minutes'.")
    suffix = path.suffix.lower()
    if suffix not in (".xlsx", ".xls", ".csv"):
        raise InstanceError(f"Formato nao suportado ('{suffix}'). Use .csv ou .xlsx.")
    try:
        if suffix in (".xlsx", ".xls"):
            df.to_excel(path, index=False)
        else:
            df.to_csv(path, index=False)
    except PermissionError as exc:
        raise InstanceError(
            f"Nao foi possivel salvar em {path.name}: o arquivo esta aberto em "
            f"outro programa (feche-o) ou a pasta e somente leitura.") from exc
    return path
