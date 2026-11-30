# custom_demand_profile.py
#
# Gerador reutilizavel de dados sinteticos de passageiros reproduzindo o
# PERFIL CLASSICO de trafego de elevador em predio de escritorios:
#
#     Up Traffic (subida, origem = terreo):
#         - Uppeak de manha: pico alto e estreito (chegada ao trabalho)
#         - Morning interfloor: trafego de subida moderado/irregular na manha
#         - Lunch (in): pessoas voltando do almoco (subindo) ~13h
#         - fundo de subida mais baixo a tarde
#
#     Down Traffic (descida, destino = terreo):
#         - Lunch (out): saida para o almoco ~12h (uma hora antes do lunch-in)
#         - Afternoon interfloor: descidas crescendo a tarde
#         - Down peak: pico alto e estreito no fim do expediente (saida)
#
#     Interfloor (origem != 0 e destino != 0):
#         - Morning interfloor e afternoon interfloor
#
# MODELO BASEADO EM EVENTOS (garante verossimilhanca e conservacao):
#   Cada pessoa ENTRA no predio (sobe do terreo num horario amostrado do perfil
#   de chegada), PERMANECE um tempo (dwell time, lognormal; quem entra de manha
#   tende a ficar o dia todo, quem volta do almoco fica menos) e depois SAI
#   (desce ao terreo). Assim, para cada subida existe no maximo uma descida
#   correspondente => numero de descidas <= numero de subidas no dia.
#   Descidas que cairiam depois do fim da simulacao do dia sao descartadas,
#   reforcando descidas <= subidas.
#
#   Viagens interfloor sao geradas a parte, como trafego secundario, e nao
#   envolvem o terreo (nao afetam a contagem subida/descida pelo terreo).
#
# Saida: CSV com colunas id, origin, destination, arrival_time  (compativel com
# as simulacoes do projeto, ex. standby_strategy.py).

import math
import random

import numpy as np
import pandas as pd

MINUTES_PER_DAY = 1440


# --------------------------------------------------------------------------- #
# Perfil de CHEGADA ao predio (quando as pessoas ENTRAM / sobem do terreo)     #
# --------------------------------------------------------------------------- #
# Cada componente e uma gaussiana (centro_min, sigma_min, amplitude relativa).
# A amplitude controla quantas pessoas chegam naquele periodo.
ARRIVAL_COMPONENTS = [
    # Uppeak da manha: alto e estreito, ~7h52 (janela 7h30-8h15).
    {"center": 7 * 60 + 52, "sigma": 12.0, "amp": 1.00},
    # Morning interfloor via terreo: chegadas espalhadas pela manha.
    {"center": 9 * 60 + 30, "sigma": 55.0, "amp": 0.22},
    # Lunch (in): retorno do almoco, subindo, ~13h (menor que o uppeak).
    {"center": 13 * 60, "sigma": 20.0, "amp": 0.30},
    # Fundo de chegadas da tarde (baixo).
    {"center": 15 * 60 + 30, "sigma": 90.0, "amp": 0.08},
]

# Numero medio de pessoas que ENTRAM por dia (escala o volume total).
ARRIVALS_PER_DAY = 420

# --------------------------------------------------------------------------- #
# Saida do EXPEDIENTE (gera o down peak da tarde)                              #
# --------------------------------------------------------------------------- #
# A saida e ancorada a um horario-alvo de fim de expediente (nao a um dwell
# puro), para o down peak ficar concentrado no fim da tarde (como no perfil
# classico), em vez de arrastar saidas pela noite adentro. O horario de saida
# de cada pessoa = max(hora_chegada + minimo, N(fim_expediente, sigma)).
END_OF_DAY_CENTER = 17 * 60 + 40   # horario-alvo de saida (~17h40) -> down peak
END_OF_DAY_SIGMA = 42.0            # dispersao da saida (min); estreito => pico alto
MIN_STAY_MIN = 25.0                # tempo minimo no predio antes de poder sair
LUNCH_RETURN_MIN = 11 * 60 + 30    # marco do retorno do almoco (usado abaixo)

# --------------------------------------------------------------------------- #
# Saida explicita para o ALMOCO (lunch out) e respectivo retorno (lunch in)    #
# --------------------------------------------------------------------------- #
# Uma fracao das pessoas presentes sai para almocar ~12h e volta ~13h. Isso
# cria o par Lunch(out) -> Lunch(in) sem violar conservacao (sai e volta, logo
# ainda ha uma saida final ao terreo no fim do dia).
LUNCH_OUT_FRACTION = 0.55      # fracao dos presentes que saem para almocar
LUNCH_OUT_CENTER = 12 * 60     # ~12h00
LUNCH_OUT_SIGMA = 16.0
LUNCH_BREAK_MEAN_MIN = 55.0    # duracao media do almoco
LUNCH_BREAK_SIGMA_MIN = 15.0

# --------------------------------------------------------------------------- #
# Viagens INTERFLOOR (nao passam pelo terreo)                                  #
# --------------------------------------------------------------------------- #
INTERFLOOR_COMPONENTS = [
    # Morning interfloor.
    {"center": 10 * 60, "sigma": 70.0, "amp": 0.35},
    # Afternoon interfloor (cresce a tarde).
    {"center": 15 * 60 + 30, "sigma": 80.0, "amp": 0.55},
]
INTERFLOOR_PER_DAY = 120


def _gaussian(x, mu, sigma, amp):
    return amp * math.exp(-0.5 * ((x - mu) / sigma) ** 2)


def _arrival_density(t):
    """Densidade (nao normalizada) de chegadas ao predio no minuto t."""
    return sum(_gaussian(t, c["center"], c["sigma"], c["amp"]) for c in ARRIVAL_COMPONENTS)


def _interfloor_density(t):
    return sum(_gaussian(t, c["center"], c["sigma"], c["amp"]) for c in INTERFLOOR_COMPONENTS)


def _sample_from_density(density_fn, n, rng, lo=0, hi=MINUTES_PER_DAY):
    """Amostra n instantes (minutos) proporcional a density_fn via rejeicao."""
    grid = np.arange(lo, hi)
    weights = np.array([density_fn(t) for t in grid], dtype=float)
    weights = np.clip(weights, 0, None)
    total = weights.sum()
    if total <= 0:
        return rng.sample(range(lo, hi), min(n, hi - lo))
    probs = weights / total
    # amostragem com numpy para eficiencia; jitter dentro do minuto
    rs = np.random.RandomState(rng.randint(0, 2**31 - 1))
    chosen = rs.choice(grid, size=n, p=probs)
    jitter = rs.random(n)
    return (chosen + jitter).tolist()


def _sample_leave_time(present_since_min, rng):
    """Horario (min do dia) em que a pessoa sai do expediente (desce ao terreo).

    Ancorado ao fim do expediente: N(END_OF_DAY_CENTER, END_OF_DAY_SIGMA),
    respeitando um tempo minimo de permanencia desde que entrou/voltou.
    """
    leave = rng.gauss(END_OF_DAY_CENTER, END_OF_DAY_SIGMA)
    return max(leave, present_since_min + MIN_STAY_MIN)


def classify_trip(row):
    """incoming = sobe do terreo | outgoing = desce ao terreo | interfloor."""
    if row["origin"] == 0:
        return "incoming"
    if row["destination"] == 0:
        return "outgoing"
    return "interfloor"


def generate_passengers(
    sim_time=MINUTES_PER_DAY * 30,
    num_floors=10,
    output_csv="custom_demand_1month.csv",
    seed=None,
):
    """Gera a instancia sintetica (perfil classico) e salva em CSV.

    Modelo baseado em eventos: cada pessoa entra (sobe), opcionalmente sai e
    volta para almocar, e no fim do dia desce ao terreo. Garante que o numero
    de descidas pelo terreo e <= numero de subidas pelo terreo em cada dia.

    Args:
        sim_time: tempo total em minutos (padrao 30 dias).
        num_floors: andares do predio (0 = terreo).
        output_csv: caminho de saida ('' ou None para nao salvar).
        seed: semente opcional.

    Returns:
        DataFrame com id, origin, destination, arrival_time (ordenado por tempo).
    """
    rng = random.Random(seed)
    num_days = int(math.ceil(sim_time / MINUTES_PER_DAY))
    events = []  # (arrival_time, origin, destination)

    for day in range(num_days):
        day_offset = day * MINUTES_PER_DAY

        # 1) Chegadas ao predio (SUBIDAS pelo terreo) ------------------------
        n_arrivals = rng.randint(int(ARRIVALS_PER_DAY * 0.9), int(ARRIVALS_PER_DAY * 1.1))
        arrival_times = _sample_from_density(_arrival_density, n_arrivals, rng)

        for at in arrival_times:
            upper = rng.randint(1, num_floors - 1)
            arrive_abs = day_offset + at
            if arrive_abs < sim_time:
                events.append((arrive_abs, 0, upper))  # subida

            # 2) Almoco: parte das pessoas desce (~12h) e volta (~13h) --------
            did_lunch = (at < LUNCH_OUT_CENTER + 60) and (rng.random() < LUNCH_OUT_FRACTION)
            dwell_start_floor = upper
            if did_lunch:
                out_t = rng.gauss(LUNCH_OUT_CENTER, LUNCH_OUT_SIGMA)
                out_t = max(out_t, at + 30)  # so almoca se ja chegou ha um tempo
                back_t = out_t + max(15.0, rng.gauss(LUNCH_BREAK_MEAN_MIN, LUNCH_BREAK_SIGMA_MIN))
                out_abs = day_offset + out_t
                back_abs = day_offset + back_t
                # desce para almocar (Lunch out)
                if out_abs < sim_time:
                    events.append((out_abs, upper, 0))
                # sobe de volta (Lunch in) - pode ir para outro andar
                new_upper = rng.randint(1, num_floors - 1)
                if back_abs < sim_time:
                    events.append((back_abs, 0, new_upper))
                dwell_start_floor = new_upper
                base_time = back_t
            else:
                base_time = at

            # 3) Saida final do expediente (DESCIDA => down peak) -------------
            leave_t = _sample_leave_time(base_time, rng)
            leave_abs = day_offset + leave_t
            # So conta a descida se ocorre dentro do dia/simulacao; caso
            # contrario a pessoa "ainda esta no predio" => descidas <= subidas.
            if leave_t < MINUTES_PER_DAY and leave_abs < sim_time:
                events.append((leave_abs, dwell_start_floor, 0))

        # 4) Viagens interfloor (nao passam pelo terreo) ---------------------
        n_inter = rng.randint(int(INTERFLOOR_PER_DAY * 0.8), int(INTERFLOOR_PER_DAY * 1.2))
        if num_floors > 2:
            inter_times = _sample_from_density(_interfloor_density, n_inter, rng)
            for it in inter_times:
                o = rng.randint(1, num_floors - 1)
                d = rng.randint(1, num_floors - 1)
                while d == o:
                    d = rng.randint(1, num_floors - 1)
                it_abs = day_offset + it
                if it_abs < sim_time:
                    events.append((it_abs, o, d))

    events.sort(key=lambda e: e[0])
    df = pd.DataFrame(
        [{"id": i, "origin": o, "destination": d, "arrival_time": t}
         for i, (t, o, d) in enumerate(events)]
    )

    if output_csv:
        df.to_csv(output_csv, index=False)
        up = int((df["origin"] == 0).sum())
        down = int((df["destination"] == 0).sum())
        print(f"[INFO] Gerados {len(df)} eventos e salvos em {output_csv}")
        print(f"[INFO] Subidas (incoming)={up}  Descidas (outgoing)={down}  "
              f"=> descidas<=subidas: {down <= up}")
    return df


def expected_rate_curve(step=1, num_floors=10, seed=0, days=30):
    """Curva media amostrada de uso por direcao ao longo de um dia.

    Roda a geracao, agrega por faixa e devolve (horas, up, down, interfloor)
    como MEDIA por dia. Subida positiva; descida negativa. Util para o notebook.
    """
    df = generate_passengers(
        sim_time=MINUTES_PER_DAY * days, num_floors=num_floors,
        output_csv="", seed=seed,
    )
    df["trip_type"] = df.apply(classify_trip, axis=1)
    df["minute_of_day"] = df["arrival_time"] % MINUTES_PER_DAY
    df["bin"] = (df["minute_of_day"] // step) * step
    counts = df.groupby(["bin", "trip_type"]).size().unstack(fill_value=0).div(days)
    for col in ["incoming", "outgoing", "interfloor"]:
        if col not in counts.columns:
            counts[col] = 0.0
    hours = counts.index.to_numpy() / 60.0
    return hours, counts["incoming"].to_numpy(), -counts["outgoing"].to_numpy(), counts["interfloor"].to_numpy()


if __name__ == "__main__":
    generate_passengers()
