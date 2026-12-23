"""Entrada/saida de instancias: geracao e leitura de Excel/CSV."""

from .instance import (
    Instance,
    InstanceError,
    generate_instance,
    load_instance,
    save_instance,
    passengers_from_dataframe,
)

__all__ = [
    "Instance",
    "InstanceError",
    "generate_instance",
    "load_instance",
    "save_instance",
    "passengers_from_dataframe",
]
