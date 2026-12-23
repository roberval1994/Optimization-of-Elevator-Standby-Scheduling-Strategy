"""elevator_sim - simulador de elevadores em predios corporativos.

Pacote organizado em camadas:

    core/    modelo fisico (cabine, portas, embarque, aceleracao) + politicas
    io/      geracao de instancias + leitura de Excel/CSV
    report/  relatorio PDF/CSV
    ui/      aplicativo desktop (PySide6) - Fase 2

A Fase 1 entrega core + io + report, utilizaveis sem interface grafica.
"""

__version__ = "1.0.0"


def setup_logging(level="INFO"):
    """Configura logging basico para a aplicacao (idempotente)."""
    import logging
    root = logging.getLogger("elevator_sim")
    if root.handlers:
        return root
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s", "%H:%M:%S"))
    root.addHandler(handler)
    root.setLevel(level)
    return root
