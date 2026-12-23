# uppeak_strategy.py
#
# ESTRATEGIA DEDICADA AO UPPEAK (pico matinal de subida)
# =======================================================
# Modulo MODULAR, construido POR CIMA de realtime_engine.py (sem alterar o
# motor existente). Ele adiciona um terceiro sistema de elevadores ao lado dos
# dois ja existentes (baseline e otimizado-standby), especializado para reduzir
# o TEMPO DE ESPERA durante o UPPEAK.
#
# POR QUE O UPPEAK E UM CASO ESPECIAL
# -----------------------------------
# No pico matinal, quase todos os passageiros entram pelo terreo (andar 0) e
# sobem. Nesse regime, o tempo de espera NAO e dominado por "qual elevador esta
# mais perto da chamada", e sim pelo INTERVALO entre partidas do lobby: com que
# frequencia uma cabine vazia volta ao terreo para levar o proximo grupo. Logo,
# reduzir a espera no uppeak = encurtar esse intervalo e levar mais gente por
# viagem.
#
# As duas tecnicas classicas de controle de grupo para isso, implementadas aqui
# e ATIVADAS SO QUANDO A FASE DETECTADA E 'uppeak':
#
#   (1) SUB-ZONING (sub-zoneamento de uppeak)
#       Os andares acima do terreo sao particionados em faixas contiguas, uma
#       por elevador. Durante o uppeak, cada cabine atende preferencialmente
#       chamadas cujo DESTINO caia na sua faixa. Resultado: cada viagem sobe
#       menos e para menos vezes, entao a cabine retorna ao lobby mais rapido e
#       o intervalo cai.
#
#   (2) BATCH DISPATCH (despacho em lote / partida do lobby por gatilho)
#       Uma cabine parada no terreo NAO parte a cada chamada individual. Ela
#       segura a partida ate encher ate um limiar de ocupacao (LOAD_FRACTION da
#       capacidade) OU ate estourar um tempo maximo de espera no lobby
#       (MAX_HOLD_MIN). Assim ela sobe mais cheia e faz menos viagens vazias.
#       Fora do uppeak, nao ha segura: parte imediatamente (como o baseline).
#
# De onde vem a inspiracao (artigos na pasta Artigos/):
#   * Tsai, Wu, Huang, Chen, Ding. "Optimization of Elevator Standby Scheduling
#     Strategy in Smart Buildings", Applied System Innovation (MDPI), 2025.
#     -> asi-08-00132.pdf. E o artigo do projeto; documenta que, no uppeak, os
#        andares de standby se concentram nos andares baixos (perto do lobby).
#        Aqui levamos isso ao limite: no uppeak, o standby e o PROPRIO terreo.
#   * Fernandez & Cortes. "A Survey of Elevator Group Control Systems for
#     Vertical Transportation". -> VerticalTransportation-survey.pdf. Define o
#     'interval' (tempo medio para ter uma cabine pronta no lobby) como a
#        metrica que domina o uppeak, e descreve sub-zoning e idle-car parking
#        e um modelo que decide QUANDO as cabines do lobby devem partir.
#   * Hanif & Mohammad. "Metaheuristic algorithms for elevator group control
#     system: a holistic review", Soft Computing, 2023.
#     -> Metaheuristic...Review.pdf. Trata uppeak/downpeak como regimes proprios.
#   * Beamurgia et al. "Improving waiting time and energy ... bi-objective GA ...
#     passenger flow estimation", Soft Computing, 2022. -> s00500-022-07358-4.pdf.
#        Descreve parking policy para uppeak e uso dos elevadores "in batches".
#
# METODO (todas as decisoes continuam ONLINE: usam so o estado atual):
#   - deteccao de fase: reaproveita realtime_engine.PhaseController (mesma
#     deteccao por mix de chegadas recentes que o sistema otimizado ja usa);
#   - sub-zoning e batch: regras deterministicas (nao ha solver/ML aqui);
#   - energia e metricas: o MESMO modelo de realtime_engine, para os tres
#     sistemas serem comparaveis numa unica tabela.

import random

import numpy as np
import simpy

import realtime_engine as re


# --------------------------------------------------------------------------- #
# Configuracao da estrategia de uppeak                                        #
# --------------------------------------------------------------------------- #
class UppeakConfig:
    """Parametros SO da especializacao de uppeak.

    Mantidos separados do EngineConfig para deixar claro o que e novo. Todos os
    demais parametros (predio, energia, standby) vem do EngineConfig padrao.
    """

    def __init__(
        self,
        load_fraction=0.6,     # parte do lobby quando >= 60% da capacidade...
        max_hold_min=0.5,      # ...ou apos no maximo 0,5 min segurando no lobby
        lobby_floor=0,         # andar do lobby (terreo)
        enforce_zoning=True,   # liga o sub-zoneamento durante o uppeak
        enforce_batch=True,    # liga o despacho em lote durante o uppeak
    ):
        self.load_fraction = load_fraction
        self.max_hold_min = max_hold_min
        self.lobby_floor = lobby_floor
        self.enforce_zoning = enforce_zoning
        self.enforce_batch = enforce_batch


def build_zones(num_floors, num_elevators, lobby_floor=0):
    """Particiona os andares ACIMA do lobby em faixas contiguas, uma por
    elevador. Devolve uma lista de sets (uma zona por elevador).

    Ex.: 12 andares, 3 elevadores, lobby=0 -> andares 1..11 divididos em
    [1,2,3,4], [5,6,7], [8,9,10,11]. A divisao e o mais equilibrada possivel.
    """
    upper = list(range(lobby_floor + 1, num_floors))
    if num_elevators <= 0 or not upper:
        return [set(upper) for _ in range(max(1, num_elevators))]
    # reparticao equilibrada (numpy.array_split cuida de restos)
    chunks = np.array_split(np.array(upper), num_elevators)
    return [set(int(f) for f in chunk) for chunk in chunks]


# --------------------------------------------------------------------------- #
# Elevador com suporte a batch no lobby (herda todo o resto do engine)        #
# --------------------------------------------------------------------------- #
class UppeakElevator(re.Elevator):
    """Elevador identico ao do engine, com UMA adicao: quando esta no lobby
    durante o uppeak, pode SEGURAR a partida (batch) ate encher ou estourar o
    tempo. A decisao de segurar e delegada ao sistema (should_hold_at_lobby),
    para toda a logica de fase/zoneamento ficar em um unico lugar.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.hold_started = None   # instante em que comecou a segurar no lobby

    def run(self):
        while True:
            if not self.requests and not self.passengers:
                # ---- ocioso: mesma logica de standby do engine -------------
                self.state = "idle"
                self.hold_started = None
                if self.use_standby:
                    idle_duration = self.env.now - self.last_active_time
                    if idle_duration >= self.config.standby_threshold:
                        standby_floor = self.system.compute_standby_floor(self)
                        if standby_floor != round(self.current_floor):
                            yield from self._go_to_standby(standby_floor)
                yield self.env.timeout(0.1)
                continue

            # ---- BATCH: segura a partida se estiver no lobby em uppeak ------
            if self.system.should_hold_at_lobby(self):
                if self.hold_started is None:
                    self.hold_started = self.env.now
                self.state = "holding_lobby"
                yield self.env.timeout(0.05)   # reavalia em breve
                continue
            self.hold_started = None

            # ---- servindo chamadas (identico ao engine) --------------------
            self.last_active_time = self.env.now
            self.state = "servicing"

            all_stops = list(set(
                [p.origin for p in self.requests] +
                [p.destination for p in self.passengers]
            ))
            all_stops.sort(key=lambda x: abs(self.current_floor - x))

            for target_floor in all_stops:
                yield self.env.process(self.move_to(target_floor))
                self.total_segments += 1

                for p in [p for p in self.passengers if p.destination == target_floor]:
                    p.dropoff_time = self.env.now
                    self.system.logs.append({
                        "id": p.id, "origin": p.origin, "destination": p.destination,
                        "arrival_time": p.arrival_time, "pickup_time": p.pickup_time,
                        "dropoff_time": p.dropoff_time,
                    })
                    self.passengers.remove(p)

                for p in [p for p in self.requests if p.origin == target_floor]:
                    if len(self.passengers) < self.capacity:
                        p.pickup_time = self.env.now
                        self.passengers.append(p)
                        self.requests.remove(p)
                        self.system.active_hall_calls.discard((p.origin, p.id))


# --------------------------------------------------------------------------- #
# Sistema de elevadores com sub-zoning + batch durante o uppeak               #
# --------------------------------------------------------------------------- #
class UppeakElevatorSystem(re.ElevatorSystem):
    """Sistema que, QUANDO a fase corrente e 'uppeak', aplica sub-zoning no
    despacho e habilita o batch no lobby. Fora do uppeak, comporta-se como o
    sistema otimizado padrao (closest-car + standby).

    A fase corrente e lida de um objeto 'phase_source' (o PhaseController do
    engine), de modo que esta especializacao usa EXATAMENTE a mesma deteccao de
    fase online ja validada no projeto.
    """

    def __init__(self, env, config, name, uppeak_cfg, phase_source=None):
        # usa o Elevator especializado em vez do padrao
        self.env = env
        self.config = config
        self.use_standby = True
        self.name = name
        self.uppeak = uppeak_cfg
        self.phase_source = phase_source

        self.logs = []
        from collections import deque
        self.history = {f: deque() for f in range(config.num_floors)}
        self.active_hall_calls = set()

        self.zones = build_zones(config.num_floors, config.num_elevators,
                                 uppeak_cfg.lobby_floor)
        self.elevators = [
            UppeakElevator(env, i, self, config, use_standby=True)
            for i in range(config.num_elevators)
        ]

    # -- fase corrente ------------------------------------------------------ #
    def current_phase(self):
        if self.phase_source is not None:
            return self.phase_source.current_phase or "idle"
        return "idle"

    def _in_uppeak(self):
        return self.current_phase() == "uppeak"

    # -- despacho com sub-zoning no uppeak ---------------------------------- #
    def assign_passenger(self, passenger):
        """No uppeak, restringe os candidatos a chamadas DE SUBIDA ao elevador
        dono da zona do destino. Nos demais casos (e para chamadas que nao se
        encaixam numa zona), cai no despacho closest-car herdado do engine.
        """
        if self._in_uppeak() and self.uppeak.enforce_zoning:
            is_up_from_lobby = (passenger.origin == self.uppeak.lobby_floor
                                and passenger.destination > passenger.origin)
            if is_up_from_lobby:
                owner = self._zone_owner(passenger.destination)
                if owner is not None:
                    self.history[passenger.origin].append(passenger.arrival_time)
                    self.active_hall_calls.add((passenger.origin, passenger.id))
                    owner.requests.append(passenger)
                    return
        # fallback: despacho padrao do engine (closest-car)
        super().assign_passenger(passenger)

    def _zone_owner(self, floor):
        for e, zone in zip(self.elevators, self.zones):
            if floor in zone:
                return e
        return None

    # -- batch: decide se a cabine segura a partida no lobby ---------------- #
    def should_hold_at_lobby(self, elevator):
        """True se a cabine deve SEGURAR no lobby acumulando passageiros.

        Condicoes (todas necessarias):
          - batch habilitado e fase == uppeak;
          - cabine no lobby, sem ninguem a bordo (so esperando embarcar), e com
            pelo menos uma chamada de subida ja atribuida a ela;
          - ainda nao atingiu o gatilho de partida: nem LOAD_FRACTION da
            capacidade, nem MAX_HOLD_MIN de espera.
        """
        if not (self.uppeak.enforce_batch and self._in_uppeak()):
            return False
        if round(elevator.current_floor) != self.uppeak.lobby_floor:
            return False
        if elevator.passengers:
            return False
        waiting_here = [p for p in elevator.requests
                        if p.origin == self.uppeak.lobby_floor]
        if not waiting_here:
            return False

        load_trigger = len(waiting_here) >= max(
            1, int(self.uppeak.load_fraction * elevator.capacity))
        held_for = (0.0 if elevator.hold_started is None
                    else self.env.now - elevator.hold_started)
        time_trigger = held_for >= self.uppeak.max_hold_min
        # segura ENQUANTO nenhum gatilho de partida disparou
        return not (load_trigger or time_trigger)

    # -- standby forcado ao lobby durante o uppeak -------------------------- #
    def compute_standby_floor(self, elevator):
        """No uppeak, cabines ociosas voltam ao LOBBY (onde a demanda esta),
        encurtando o intervalo de partidas. Fora do uppeak, usa o standby
        padrao do engine (escore de demanda + energia)."""
        if self._in_uppeak():
            return self.uppeak.lobby_floor
        return super().compute_standby_floor(elevator)


# --------------------------------------------------------------------------- #
# Simulacao de 3 sistemas no mesmo relogio                                    #
# --------------------------------------------------------------------------- #
class UppeakSimulation:
    """Roda TRES sistemas sob a MESMA demanda, no mesmo relogio SimPy:

        baseline  -> closest-car, sem standby                 (comum)
        optimized -> closest-car + standby + controle de fase (artigo do projeto)
        uppeak    -> optimized + sub-zoning + batch no uppeak  (esta estrategia)

    O MESMO passageiro e injetado nos tres sistemas no instante da chegada, de
    modo que qualquer diferenca de desempenho vem so da estrategia.

    A deteccao de fase e feita UMA vez (no sistema otimizado) e reusada pelo
    sistema de uppeak, garantindo que os dois "veem" a mesma fase do dia.
    """

    def __init__(self, passenger_df, config, uppeak_cfg=None,
                 review_every=30.0, seed=42):
        random.seed(seed)
        np.random.seed(seed)
        self.config = config
        self.uppeak_cfg = uppeak_cfg or UppeakConfig()
        self.env = simpy.Environment()

        self.baseline = re.ElevatorSystem(
            self.env, re._copy_config(config), use_standby=False, name="baseline")
        self.optimized = re.ElevatorSystem(
            self.env, re._copy_config(config), use_standby=True, name="optimized")

        # controlador de fase do sistema otimizado (deteccao padrao do engine)
        self.controller = re.PhaseController(self.optimized, review_every=review_every)

        # sistema de uppeak: config propria, mas LE a fase do controlador acima
        self.uppeak = UppeakElevatorSystem(
            self.env, re._copy_config(config), name="uppeak",
            uppeak_cfg=self.uppeak_cfg, phase_source=self.controller)
        # tambem re-sintoniza os parametros de standby do sistema uppeak por fase
        self.uppeak_controller = re.PhaseController(self.uppeak, review_every=review_every)

        self.systems = [self.baseline, self.optimized, self.uppeak]

        self.env.process(re.passenger_feed(self.env, self.systems, passenger_df))
        self.total_passengers = len(passenger_df)
        self.sim_end = float(passenger_df["arrival_time"].max()) + 60.0
        self.review_every = review_every
        self._next_review = review_every
        self.done = False

    def step(self, dt):
        target = self.env.now + dt
        while self._next_review <= target and self._next_review <= self.sim_end:
            if self._next_review > self.env.now:
                self.env.run(until=self._next_review)
            # a deteccao roda no otimizado; o uppeak reusa a mesma fase, mas
            # ainda re-sintoniza seus proprios parametros de standby
            self.controller.review(self.env.now)
            self.uppeak_controller.review(self.env.now)
            self._next_review += self.review_every
        stop = min(target, self.sim_end)
        if stop > self.env.now:
            self.env.run(until=stop)
        if self.env.now >= self.sim_end:
            self.done = True

    def snapshot(self):
        return {
            "now": self.env.now,
            "clock": re.minute_to_clock(self.env.now),
            "clock_seconds": re.minute_to_clock_seconds(self.env.now),
            "phase": self.controller.current_phase or "idle",
            "baseline": self.baseline.snapshot(),
            "optimized": self.optimized.snapshot(),
            "uppeak": self.uppeak.snapshot(),
        }

    # -- relatorios --------------------------------------------------------- #
    def final_report(self):
        """Tabela comparando os TRES sistemas (mesmas metricas do engine)."""
        import pandas as pd
        b = re._system_stats(self.baseline)
        o = re._system_stats(self.optimized)
        u = re._system_stats(self.uppeak)
        metricas = [
            ("Passageiros atendidos", "served"),
            ("Tempo medio de espera (min)", "avg_wait"),
            ("Mediana da espera (min)", "median_wait"),
            ("Espera no percentil 90 (min)", "p90_wait"),
            ("Espera maxima (min)", "max_wait"),
            ("Desvio-padrao da espera (min)", "std_wait"),
            ("Andares percorridos (total)", "total_floors"),
            ("Energia total (kWh)", "energy_kwh"),
        ]
        rows = []
        for nome, key in metricas:
            rows.append({
                "metrica": nome,
                "comum": b[key], "otimizado": o[key], "uppeak": u[key],
            })
        summary = pd.DataFrame(rows)

        def imp(base, val):
            return (base - val) / base * 100.0 if base else float("nan")

        # melhoria do uppeak sobre cada referencia (menor e melhor; served NaN)
        summary["uppeak_vs_comum_%"] = [
            float("nan") if key == "served" else imp(b[key], u[key])
            for _, key in metricas
        ]
        summary["uppeak_vs_otim_%"] = [
            float("nan") if key == "served" else imp(o[key], u[key])
            for _, key in metricas
        ]
        return {
            "summary": summary,
            "stats": {"comum": b, "otimizado": o, "uppeak": u},
            "phase_log": pd.DataFrame(self.controller.log),
            "sim_minutes": self.env.now,
            "total_passengers": self.total_passengers,
            "zones": self.uppeak.zones,
        }

    def uppeak_only_report(self):
        """Media de espera considerando SO os passageiros que chegaram durante
        a fase 'uppeak' (quando a estrategia esta ativa). E a metrica que mede
        diretamente o objetivo: reduzir a espera no uppeak.
        """
        import pandas as pd
        log = pd.DataFrame(self.controller.log)
        if log.empty:
            starts = np.array([0.0]); labels = [self.controller.current_phase or "idle"]
        else:
            pairs = list(zip(log["sim_time"].astype(float), log["phase"]))
            if pairs[0][0] > 0:
                pairs = [(0.0, "idle")] + pairs
            starts = np.array([t for t, _ in pairs], dtype=float)
            labels = [p for _, p in pairs]

        def phase_at(t):
            idx = max(0, int(np.searchsorted(starts, t, side="right")) - 1)
            return labels[idx]

        out = {}
        for name, system in [("comum", self.baseline),
                             ("otimizado", self.optimized),
                             ("uppeak", self.uppeak)]:
            w = [r["pickup_time"] - r["arrival_time"] for r in system.logs
                 if r["pickup_time"] is not None
                 and phase_at(r["arrival_time"]) == "uppeak"]
            out[name] = {
                "n": len(w),
                "avg_wait": float(np.mean(w)) if w else float("nan"),
                "median_wait": float(np.median(w)) if w else float("nan"),
                "p90_wait": float(np.percentile(w, 90)) if w else float("nan"),
                "max_wait": float(np.max(w)) if w else float("nan"),
            }
        return pd.DataFrame(out).T
