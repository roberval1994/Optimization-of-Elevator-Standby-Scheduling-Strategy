# realtime_engine.py
#
# Motor de simulacao em TEMPO ACELERADO para comparar, lado a lado e sob a
# MESMA demanda, dois sistemas de elevadores:
#
#   * baseline  -> despacho closest-car, SEM reposicionamento em standby
#                  (reproduz o comportamento "comum" do predio).
#   * optimized -> despacho closest-car + reposicionamento em STANDBY de
#                  elevadores ociosos (contribuicao do projeto), com um
#                  CONTROLADOR DE FASE DO DIA que re-sintoniza os parametros
#                  do standby conforme o trafego muda ao longo do dia.
#
# PONTOS DE PROJETO
# -----------------
# 1. Despacho ONLINE: a decisao de qual elevador atende cada chamada e tomada
#    no instante da chegada, usando apenas o estado atual. O simulador NAO
#    conhece as chegadas futuras. A lista de passageiros do dia e apenas a
#    fonte de eventos (quando cada pessoa aperta o botao); nada do futuro
#    vaza para as decisoes.
#
# 2. Execucao em PASSOS: em vez de rodar o dia inteiro de uma vez
#    (env.run(until=fim)), avancamos o relogio em fatias (step_sim) para poder
#    desenhar o estado e permitir que o usuario pare a qualquer momento. A
#    fatia so controla QUANDO observamos o estado; nao altera a logica.
#
# 3. Mesma demanda para os dois sistemas: a mesma sequencia de passageiros
#    (ordenada por arrival_time) e injetada nos dois ambientes SimPy, de modo
#    que a diferenca de desempenho venha so da estrategia, nao do acaso.
#
# O modelo fisico (tempo de viagem, energia em Joules) e o MESMO usado em
# standby_strategy.py / closest_car_algorithm.py, para manter coerencia.

from collections import deque
import random

import numpy as np
import pandas as pd
import simpy

MINUTES_PER_DAY = 1440


# --------------------------------------------------------------------------- #
# Configuracao                                                                #
# --------------------------------------------------------------------------- #
class EngineConfig:
    """Parametros do predio, do modelo de energia e do standby.

    Os defaults casam com os scripts do projeto (standby_strategy.py).
    """

    def __init__(
        self,
        num_floors=10,
        num_elevators=3,
        speed=12.0,                 # andares por minuto
        capacity=8,
        standby_threshold=0.2,      # min ocioso ate considerar ir para standby
        # --- parametros do standby (ponto A: recalculado a cada chamada) ---
        w=0.7,                      # peso do escore de demanda vs. energia
        std=1.0,                    # dispersao do escore de energia (gaussiana)
        window=240.0,               # janela (min) das chegadas recentes
        decay_mode="quadratic",     # linear | exponential | quadratic
        type_parameter=1,           # molda a largura efetiva da janela
        optimal_cost_func=True,     # custo de deslocamento esperado vs. argmax
        # --- modelo de energia (identico aos scripts do projeto) ----------
        floor_height_m=3.5,
        car_mass_kg=1000.0,
        avg_passenger_mass_kg=60.0,
        start_energy_kj=5.0,
        stop_energy_kj=3.0,
        g=9.8,
    ):
        self.num_floors = num_floors
        self.num_elevators = num_elevators
        self.speed = speed
        self.capacity = capacity
        self.standby_threshold = standby_threshold
        self.w = w
        self.std = std
        self.window = window
        self.decay_mode = decay_mode
        self.type_parameter = type_parameter
        self.optimal_cost_func = optimal_cost_func
        self.floor_height_m = floor_height_m
        self.car_mass_kg = car_mass_kg
        self.avg_passenger_mass_kg = avg_passenger_mass_kg
        self.start_energy_kj = start_energy_kj
        self.stop_energy_kj = stop_energy_kj
        self.g = g


# --------------------------------------------------------------------------- #
# Entidades                                                                   #
# --------------------------------------------------------------------------- #
class Passenger:
    def __init__(self, pid, origin, destination, arrival_time):
        self.id = pid
        self.origin = origin
        self.destination = destination
        self.arrival_time = arrival_time
        self.pickup_time = None
        self.dropoff_time = None


class Elevator:
    """Cabine com logica de movimento identica a dos scripts do projeto.

    use_standby=False reproduz o baseline (fica parado onde esta quando ocioso);
    use_standby=True habilita o reposicionamento para o andar de standby.
    """

    def __init__(self, env, eid, system, config, use_standby):
        self.env = env
        self.id = eid
        self.system = system          # ElevatorSystem dono deste elevador
        self.config = config
        self.use_standby = use_standby

        self.current_floor = 0.0
        self.passengers = []
        self.requests = []
        self.speed = config.speed
        self.num_floors = config.num_floors
        self.capacity = config.capacity

        self.last_active_time = env.now
        self.state = "idle"           # idle | servicing | moving_to_standby
        self.standby_proc = None
        self.target_standby_floor = None

        # metricas
        self.total_floors_traveled = 0.0
        self.total_segments = 0       # cada parada = 1 segmento (partida+parada)
        self.action = env.process(self.run())

    # -- movimento ---------------------------------------------------------- #
    def move_to(self, floor):
        travel_time = abs(floor - self.current_floor) / self.speed
        self.total_floors_traveled += abs(floor - self.current_floor)
        yield self.env.timeout(travel_time)
        self.current_floor = floor

    # -- laco principal ----------------------------------------------------- #
    def run(self):
        while True:
            if not self.requests and not self.passengers:
                # ocioso: eventualmente vai para standby (se habilitado)
                self.state = "idle"
                self.target_standby_floor = None
                if self.use_standby:
                    idle_duration = self.env.now - self.last_active_time
                    if idle_duration >= self.config.standby_threshold:
                        standby_floor = self.system.compute_standby_floor(self)
                        if standby_floor != round(self.current_floor):
                            yield from self._go_to_standby(standby_floor)
                yield self.env.timeout(0.1)
                continue

            # servindo chamadas
            self.last_active_time = self.env.now
            self.state = "servicing"
            self.target_standby_floor = None

            all_stops = list(set(
                [p.origin for p in self.requests] +
                [p.destination for p in self.passengers]
            ))
            all_stops.sort(key=lambda x: abs(self.current_floor - x))

            for target_floor in all_stops:
                yield self.env.process(self.move_to(target_floor))
                self.total_segments += 1

                # desembarque
                for p in [p for p in self.passengers if p.destination == target_floor]:
                    p.dropoff_time = self.env.now
                    self.system.logs.append({
                        "id": p.id, "origin": p.origin, "destination": p.destination,
                        "arrival_time": p.arrival_time, "pickup_time": p.pickup_time,
                        "dropoff_time": p.dropoff_time,
                    })
                    self.passengers.remove(p)

                # embarque
                for p in [p for p in self.requests if p.origin == target_floor]:
                    if len(self.passengers) < self.capacity:
                        p.pickup_time = self.env.now
                        self.passengers.append(p)
                        self.requests.remove(p)
                        self.system.active_hall_calls.discard((p.origin, p.id))

    def _go_to_standby(self, standby_floor):
        """Move para o andar de standby; pode ser interrompido por uma chamada."""
        self.state = "moving_to_standby"
        self.target_standby_floor = standby_floor
        start_floor = self.current_floor
        travel_start = self.env.now
        self.standby_proc = self.env.process(self.move_to(standby_floor))
        try:
            yield self.standby_proc
            self.total_segments += 1
            self.last_active_time = self.env.now
            self.state = "idle"
        except simpy.Interrupt:
            # parcialmente deslocado: fixa a posicao atingida
            travel_time = abs(standby_floor - start_floor) / self.speed
            ratio = 0.0 if travel_time == 0 else (self.env.now - travel_start) / travel_time
            ratio = max(0.0, min(1.0, ratio))
            direction = np.sign(standby_floor - start_floor)
            self.current_floor = start_floor + ratio * abs(standby_floor - start_floor) * direction
            self.last_active_time = self.env.now
            self.state = "idle"
        finally:
            self.standby_proc = None
            self.target_standby_floor = None


# --------------------------------------------------------------------------- #
# Sistema de elevadores (um por estrategia)                                   #
# --------------------------------------------------------------------------- #
class ElevatorSystem:
    """Agrupa os elevadores de UMA estrategia, o despachante e as metricas.

    Dois objetos destes rodam no mesmo env SimPy: 'baseline' e 'optimized'.
    """

    def __init__(self, env, config, use_standby, name):
        self.env = env
        self.config = config
        self.use_standby = use_standby
        self.name = name

        self.logs = []                                  # viagens concluidas
        self.history = {f: deque() for f in range(config.num_floors)}  # chegadas por andar
        self.active_hall_calls = set()                  # (andar, pid) ainda esperando

        self.elevators = [
            Elevator(env, i, self, config, use_standby)
            for i in range(config.num_elevators)
        ]

    # -- despacho ONLINE ---------------------------------------------------- #
    def assign_passenger(self, passenger):
        """Escolhe um elevador para a chamada, so com o estado atual."""
        self.history[passenger.origin].append(passenger.arrival_time)
        self.active_hall_calls.add((passenger.origin, passenger.id))

        idle_or_standby = []
        servicing = []
        for e in self.elevators:
            is_idle = not e.passengers and not e.requests
            is_standby = e.state == "moving_to_standby"
            distance = abs(e.current_floor - passenger.origin)
            if is_idle or is_standby:
                idle_or_standby.append((e, distance, is_idle))
            else:
                queue_len = len(e.requests)
                all_stops = [p.destination for p in e.passengers] + [p.origin for p in e.requests]
                last_stop = all_stops[-1] if all_stops else e.current_floor
                dist_last = abs(last_stop - passenger.origin)
                servicing.append((e, queue_len, dist_last))

        if idle_or_standby:
            random.shuffle(idle_or_standby)
            idle_or_standby.sort(key=lambda x: (x[1], not x[2]))
            chosen = idle_or_standby[0][0]
            if chosen.state == "moving_to_standby" and chosen.standby_proc is not None:
                chosen.standby_proc.interrupt()
                chosen.state = "idle"
                chosen.last_active_time = self.env.now
        else:
            random.shuffle(servicing)
            servicing.sort(key=lambda x: (x[1], x[2]))
            chosen = servicing[0][0]

        chosen.requests.append(passenger)

    # -- ponto A: andar de standov recalculado a cada necessidade ----------- #
    def compute_standby_floor(self, elevator):
        """Combina escore de DEMANDA (chegadas recentes, com decaimento) e
        escore de ENERGIA (proximidade ao andar atual), ponderados por w.

        w, window, decay_mode e type_parameter podem ser alterados em tempo de
        execucao pelo controlador de fase do dia (ponto B).
        """
        cfg = self.config
        num_floors = cfg.num_floors
        now = self.env.now
        window = cfg.window
        demand = np.zeros(num_floors)

        for floor in range(num_floors):
            score = 0.0
            for t in self.history[floor]:
                dt = now - t
                if 0 <= dt <= window:
                    if cfg.decay_mode == "exponential":
                        score += np.exp(-(3 * dt) / (cfg.type_parameter * window))
                    elif cfg.decay_mode == "linear":
                        score += max(0.0, 1 - dt / (cfg.type_parameter * window))
                    else:  # quadratic
                        score += max(0.0, 1 - (dt / (cfg.type_parameter * window)) ** 2)
            demand[floor] = score

        if demand.sum() > 0:
            score_wait = demand / demand.sum()
        else:
            score_wait = np.ones(num_floors) / num_floors

        floors = np.arange(num_floors)
        score_energy = np.exp(-((floors - elevator.current_floor) ** 2) / (2 * cfg.std ** 2))
        score_energy /= score_energy.sum()

        combined = cfg.w * score_wait + (1 - cfg.w) * score_energy

        if cfg.optimal_cost_func:
            costs = np.array([
                np.sum(np.abs(floors - x) * combined) for x in range(num_floors)
            ])
            return int(np.argmin(costs))
        return int(np.argmax(combined))

    # -- metricas ----------------------------------------------------------- #
    def waiting_count(self):
        return len(self.active_hall_calls)

    def avg_wait_so_far(self):
        waits = [r["pickup_time"] - r["arrival_time"] for r in self.logs
                 if r["pickup_time"] is not None]
        return float(np.mean(waits)) if waits else 0.0

    def energy_kwh_so_far(self):
        return compute_total_energy_joules(self.elevators, self.logs, self.config) / 3.6e6

    def snapshot(self):
        """Estado leve para a animacao."""
        cars = []
        for e in self.elevators:
            cars.append({
                "id": e.id,
                "floor": e.current_floor,
                "state": e.state,
                "load": len(e.passengers),
                "target_standby": e.target_standby_floor,
            })
        return {
            "name": self.name,
            "cars": cars,
            "waiting": self.waiting_count(),
            "avg_wait": self.avg_wait_so_far(),
            "energy_kwh": self.energy_kwh_so_far(),
            "served": len(self.logs),
        }


# --------------------------------------------------------------------------- #
# Modelo de energia (identico aos scripts do projeto)                         #
# --------------------------------------------------------------------------- #
def compute_total_energy_joules(elevators, logs, config):
    g, h = config.g, config.floor_height_m
    m_car, m_p = config.car_mass_kg, config.avg_passenger_mass_kg
    e_start = config.start_energy_kj * 1000.0
    e_stop = config.stop_energy_kj * 1000.0

    total_floors = sum(e.total_floors_traveled for e in elevators)
    total_segments = sum(e.total_segments for e in elevators)

    e_car = m_car * g * (total_floors * h)
    e_pass = 0.0
    for r in logs:
        df = r["destination"] - r["origin"]
        e_pass += m_p * g * (abs(df) * h)
    e_start_stop = total_segments * (e_start + e_stop)
    return e_car + e_pass + e_start_stop


# --------------------------------------------------------------------------- #
# Controlador de FASE DO DIA (ponto B)                                        #
# --------------------------------------------------------------------------- #
# Deteccao da fase pelo mix de chegadas recentes (SO o passado recente -> online):
#   uppeak     -> maioria sobe do terreo (chegada ao trabalho de manha)
#   downpeak   -> maioria desce ao terreo (saida no fim do expediente)
#   lunch      -> fluxo intenso nos dois sentidos pelo terreo (~meio-dia)
#   interfloor -> predominio de viagens que nao tocam o terreo
#   idle       -> pouca ou nenhuma chegada recente
#
# Cada fase mapeia para um ajuste dos parametros do standby. A intuicao:
#   - uppeak:   demanda concentrada no terreo -> da peso a demanda, janela curta
#               e reativa (quadratic) para seguir o pico.
#   - downpeak: chamadas espalhadas pelos andares (gente descendo) -> peso a
#               demanda, janela media para cobrir varios andares.
#   - lunch:    bidirecional -> equilibra demanda e energia.
#   - interfloor/idle: pouca informacao util -> pesa energia (fica perto, gasta
#               menos) com janela longa e suave (exponential).
PHASE_PARAMS = {
    "uppeak":     {"w": 0.85, "window": 120.0, "decay_mode": "quadratic"},
    "downpeak":   {"w": 0.80, "window": 180.0, "decay_mode": "quadratic"},
    "lunch":      {"w": 0.65, "window": 150.0, "decay_mode": "linear"},
    "interfloor": {"w": 0.45, "window": 300.0, "decay_mode": "exponential"},
    "idle":       {"w": 0.40, "window": 300.0, "decay_mode": "exponential"},
}


def detect_phase(recent_trips, min_sample=6):
    """Classifica a fase do dia a partir de uma janela de chegadas recentes.

    recent_trips: lista de (origin, destination). SO passado recente.
    """
    n = len(recent_trips)
    if n < min_sample:
        return "idle"
    up = sum(1 for o, d in recent_trips if o == 0)          # sobe do terreo
    down = sum(1 for o, d in recent_trips if d == 0)        # desce ao terreo
    inter = n - up - down                                   # nem toca o terreo
    up_f, down_f, inter_f = up / n, down / n, inter / n

    if inter_f >= 0.5:
        return "interfloor"
    if up_f >= 0.30 and down_f >= 0.30:
        return "lunch"
    if up_f >= 0.55:
        return "uppeak"
    if down_f >= 0.55:
        return "downpeak"
    return "interfloor"


class PhaseController:
    """Ponto B: a cada 'review_every' min, detecta a fase e re-sintoniza o
    standby do sistema OTIMIZADO. Registra as trocas para o relatorio.
    """

    def __init__(self, system, review_every=30.0, recent_window=60.0):
        self.system = system
        self.review_every = review_every
        self.recent_window = recent_window
        self.current_phase = None
        self.log = []                 # (sim_time, phase, params)

    def recent_trips(self, now):
        trips = []
        for floor, times in self.system.history.items():
            for t in times:
                if now - t <= self.recent_window:
                    # so sabemos a origem pelo historico; destino nao fica aqui.
                    # usamos origem==0 como "sobe" e >0 como "nao-terreo";
                    # para distinguir downpeak usamos os logs recentes abaixo.
                    trips.append((floor, None))
        return trips

    def _recent_od(self, now):
        """(origin, destination) das chegadas recentes, reconstruido dos logs
        concluidos + chamadas ainda ativas. SO passado."""
        od = []
        # viagens ja atendidas cuja CHEGADA foi recente
        for r in self.system.logs:
            if now - r["arrival_time"] <= self.recent_window:
                od.append((r["origin"], r["destination"]))
        # chamadas ainda esperando (sabemos origem; destino desconhecido ->
        # tratamos como nao-terreo se origem for terreo, senao desce)
        for e in self.system.elevators:
            for p in e.requests:
                if now - p.arrival_time <= self.recent_window:
                    od.append((p.origin, p.destination))
            for p in e.passengers:
                if p.pickup_time is None and now - p.arrival_time <= self.recent_window:
                    od.append((p.origin, p.destination))
        return od

    def review(self, now):
        od = self._recent_od(now)
        phase = detect_phase(od)
        if phase != self.current_phase:
            params = PHASE_PARAMS[phase]
            self.system.config.w = params["w"]
            self.system.config.window = params["window"]
            self.system.config.decay_mode = params["decay_mode"]
            self.current_phase = phase
            self.log.append({
                "sim_time": now,
                "clock": minute_to_clock(now),
                "phase": phase,
                **params,
            })
        return phase


# --------------------------------------------------------------------------- #
# Gerador de passageiros (MESMA fonte para os dois sistemas)                  #
# --------------------------------------------------------------------------- #
def passenger_feed(env, systems, passenger_df):
    """Injeta cada passageiro nos DOIS sistemas no instante da chegada.

    Online: o evento so dispara quando o relogio chega no arrival_time; nenhum
    sistema ve o futuro.
    """
    df = passenger_df.sort_values("arrival_time").reset_index(drop=True)
    for _, row in df.iterrows():
        delay = row["arrival_time"] - env.now
        if delay > 0:
            yield env.timeout(delay)
        for sysm in systems:
            p = Passenger(int(row["id"]), int(row["origin"]),
                          int(row["destination"]), float(row["arrival_time"]))
            sysm.assign_passenger(p)


# --------------------------------------------------------------------------- #
# Orquestrador: roda os dois sistemas em paralelo, em passos                  #
# --------------------------------------------------------------------------- #
class RealtimeSimulation:
    """Encapsula o env SimPy, os dois sistemas e o controlador de fase.

    Uso tipico:
        sim = RealtimeSimulation(df, config)
        while not sim.done:
            sim.step(dt=...)          # avanca o relogio
            snap = sim.snapshot()     # para desenhar
        report = sim.final_report()
    """

    def __init__(self, passenger_df, config, review_every=30.0, seed=42):
        random.seed(seed)
        np.random.seed(seed)
        self.config = config
        self.env = simpy.Environment()

        # dois sistemas, cada um com sua COPIA de config (o controlador so
        # altera a do otimizado).
        self.baseline = ElevatorSystem(self.env, _copy_config(config),
                                       use_standby=False, name="baseline")
        self.optimized = ElevatorSystem(self.env, _copy_config(config),
                                        use_standby=True, name="optimized")
        self.systems = [self.baseline, self.optimized]

        self.controller = PhaseController(self.optimized, review_every=review_every)
        self._next_review = review_every
        self.review_every = review_every

        self.env.process(passenger_feed(self.env, self.systems, passenger_df))
        self.total_passengers = len(passenger_df)
        self.sim_end = float(passenger_df["arrival_time"].max()) + 60.0
        self.done = False

    def step(self, dt):
        """Avanca o relogio em dt min simulados, aplicando o controlador."""
        target = self.env.now + dt
        # aplica revisoes de fase dentro do intervalo
        while self._next_review <= target and self._next_review <= self.sim_end:
            if self._next_review > self.env.now:
                self.env.run(until=self._next_review)
            self.controller.review(self.env.now)
            self._next_review += self.review_every
        stop = min(target, self.sim_end)
        if stop > self.env.now:
            self.env.run(until=stop)
        if self.env.now >= self.sim_end:
            self.done = True

    def snapshot(self):
        return {
            "now": self.env.now,
            "clock": minute_to_clock(self.env.now),
            "clock_seconds": minute_to_clock_seconds(self.env.now),
            "day": int(self.env.now // MINUTES_PER_DAY),
            "phase": self.controller.current_phase or "idle",
            "baseline": self.baseline.snapshot(),
            "optimized": self.optimized.snapshot(),
        }

    def final_report(self):
        return build_report(self.baseline, self.optimized, self.controller,
                            self.env.now, self.total_passengers)


# --------------------------------------------------------------------------- #
# Relatorio final                                                             #
# --------------------------------------------------------------------------- #
def _system_stats(system):
    waits = [r["pickup_time"] - r["arrival_time"] for r in system.logs
             if r["pickup_time"] is not None]
    waits = np.array(waits) if waits else np.array([0.0])
    energy_kwh = compute_total_energy_joules(system.elevators, system.logs, system.config) / 3.6e6
    return {
        "served": len(system.logs),
        "avg_wait": float(np.mean(waits)),
        "median_wait": float(np.median(waits)),
        "p90_wait": float(np.percentile(waits, 90)),
        "max_wait": float(np.max(waits)),
        "std_wait": float(np.std(waits, ddof=1)) if waits.size > 1 else 0.0,
        "total_floors": float(sum(e.total_floors_traveled for e in system.elevators)),
        "energy_kwh": energy_kwh,
    }


def _improvement(base, opt):
    return (base - opt) / base * 100.0 if base else 0.0


def build_report(baseline, optimized, controller, sim_now, total_passengers):
    b = _system_stats(baseline)
    o = _system_stats(optimized)
    summary = pd.DataFrame(
        {
            "metrica": [
                "Passageiros atendidos",
                "Tempo medio de espera (min)",
                "Mediana da espera (min)",
                "Espera no percentil 90 (min)",
                "Espera maxima (min)",
                "Desvio-padrao da espera (min)",
                "Andares percorridos (total)",
                "Energia total (kWh)",
            ],
            "baseline": [
                b["served"], b["avg_wait"], b["median_wait"], b["p90_wait"],
                b["max_wait"], b["std_wait"], b["total_floors"], b["energy_kwh"],
            ],
            "otimizado": [
                o["served"], o["avg_wait"], o["median_wait"], o["p90_wait"],
                o["max_wait"], o["std_wait"], o["total_floors"], o["energy_kwh"],
            ],
        }
    )
    # melhoria (%): para espera/energia/andares, menor e melhor
    summary["melhoria_%"] = [
        np.nan,  # atendidos nao e "melhoria"
        _improvement(b["avg_wait"], o["avg_wait"]),
        _improvement(b["median_wait"], o["median_wait"]),
        _improvement(b["p90_wait"], o["p90_wait"]),
        _improvement(b["max_wait"], o["max_wait"]),
        _improvement(b["std_wait"], o["std_wait"]),
        _improvement(b["total_floors"], o["total_floors"]),
        _improvement(b["energy_kwh"], o["energy_kwh"]),
    ]
    return {
        "summary": summary,
        "baseline_stats": b,
        "optimized_stats": o,
        "phase_log": pd.DataFrame(controller.log),
        "sim_minutes": sim_now,
        "total_passengers": total_passengers,
    }


# --------------------------------------------------------------------------- #
# Utilitarios                                                                 #
# --------------------------------------------------------------------------- #
def _copy_config(config):
    new = EngineConfig()
    new.__dict__.update(config.__dict__)
    return new


def minute_to_clock(minute):
    m = int(minute) % MINUTES_PER_DAY
    return f"{m // 60:02d}:{m % 60:02d}"


def minute_to_clock_seconds(minute):
    """Relogio HH:MM:SS a partir de um instante em minutos (com fracao)."""
    total_seconds = int(round((minute % MINUTES_PER_DAY) * 60))
    total_seconds %= 24 * 3600
    h = total_seconds // 3600
    m = (total_seconds % 3600) // 60
    s = total_seconds % 60
    return f"{h:02d}:{m:02d}:{s:02d}"
