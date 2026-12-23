"""Configuracao da simulacao, separada por tema.

Todos os tempos sao em SEGUNDOS e as distancias em METROS, para que a fisica
estendida (aceleracao, portas, embarque por pessoa) seja realista e auditavel.
O instante de chegada dos passageiros (arrival_time) tambem e convertido para
segundos internamente pela camada de io.

Os defaults abaixo sao valores tipicos de literatura de trafego de elevadores
(ex.: survey de EGCS) e podem ser sobrescritos pelo usuario na interface.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class BuildingConfig:
    """Geometria do predio."""

    num_floors: int = 12          # andares servidos (0 = terreo/lobby)
    num_elevators: int = 3        # numero de cabines
    floor_height_m: float = 3.5   # altura de cada andar (m)
    lobby_floor: int = 0          # andar do lobby

    def __post_init__(self):
        if self.num_floors < 2:
            raise ValueError("num_floors deve ser >= 2")
        if self.num_elevators < 1:
            raise ValueError("num_elevators deve ser >= 1")
        if not (0 <= self.lobby_floor < self.num_floors):
            raise ValueError("lobby_floor fora do predio")


@dataclass
class PhysicsConfig:
    """Modelo fisico ESTENDIDO da cabine (o que a Fase 1 adiciona).

    A cabine usa um perfil de velocidade trapezoidal: acelera ate a velocidade
    de cruzeiro, viaja, e desacelera para parar. Portas e embarque consomem
    tempo explicito, para a animacao refletir tempos reais.
    """

    rated_speed_mps: float = 2.5        # velocidade de cruzeiro (m/s)
    acceleration_mps2: float = 1.0      # aceleracao/desaceleracao (m/s^2)
    jerk_mps3: float = 1.6              # jerk (so informativo/animacao)
    door_open_s: float = 2.0            # tempo para abrir portas (s)
    door_close_s: float = 2.0           # tempo para fechar portas (s)
    door_dwell_s: float = 1.0           # tempo minimo de porta aberta (s)
    board_time_s: float = 1.2           # tempo de embarque por pessoa (s)
    alight_time_s: float = 1.0          # tempo de desembarque por pessoa (s)
    capacity: int = 8                   # lotacao maxima (pessoas)

    # modelo de energia (mantido compativel com realtime_engine.py)
    car_mass_kg: float = 1000.0
    avg_passenger_mass_kg: float = 70.0
    start_energy_kj: float = 5.0        # custo de uma partida (kJ)
    stop_energy_kj: float = 3.0         # custo de uma parada (kJ)
    g: float = 9.8

    def __post_init__(self):
        for name in ("rated_speed_mps", "acceleration_mps2"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} deve ser > 0")
        if self.capacity < 1:
            raise ValueError("capacity deve ser >= 1")


@dataclass
class StandbyConfig:
    """Parametros do reposicionamento em standby (politica otimizada)."""

    idle_threshold_s: float = 12.0      # ocioso ate considerar ir a standby (s)
    w: float = 0.7                      # peso demanda vs. energia
    std: float = 1.0                    # dispersao do escore de energia
    window_s: float = 14400.0           # janela de chegadas recentes (s) = 240 min
    decay_mode: str = "quadratic"       # linear | exponential | quadratic
    type_parameter: float = 1.0
    optimal_cost_func: bool = True


@dataclass
class UppeakConfig:
    """Parametros da estrategia dedicada ao uppeak (sub-zoning + batch)."""

    load_fraction: float = 0.6          # parte ao atingir fracao da capacidade
    max_hold_s: float = 24.0            # ...ou apos segurar este tempo (s)
    enforce_zoning: bool = True
    enforce_batch: bool = True


@dataclass
class SimConfig:
    """Agrega toda a configuracao de uma corrida."""

    building: BuildingConfig = field(default_factory=BuildingConfig)
    physics: PhysicsConfig = field(default_factory=PhysicsConfig)
    standby: StandbyConfig = field(default_factory=StandbyConfig)
    uppeak: UppeakConfig = field(default_factory=UppeakConfig)
    review_every_s: float = 1800.0      # revisao de fase a cada 30 min
    seed: int = 42
