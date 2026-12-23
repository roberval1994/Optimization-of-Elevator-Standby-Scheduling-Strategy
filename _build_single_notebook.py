# Gera um UNICO notebook com todos os modulos .py do projeto, cada um em sua
# secao com cabecalho Markdown. Sem outputs. Serve como prototipo de referencia
# para reconstruir a estrutura depois.
#
# Uso:  python _build_single_notebook.py
# Saida: elevator_prototype_single.ipynb
from pathlib import Path

import nbformat as nbf

HERE = Path(__file__).resolve().parent

# Ordem de leitura = ordem logica de dependencia (dados -> algoritmos -> motor).
MODULES = [
    ("generate_passengers.py",
     "Gerador base de passageiros sinteticos (eventos de chegada via SimPy)."),
    ("custom_demand_profile.py",
     "Gerador de demanda com o perfil classico de escritorio: uppeak, "
     "interfloor, almoco (lunch out/in) e down peak."),
    ("closest_car_algorithm.py",
     "Despacho closest-car: atribui a chamada ao elevador ocioso mais proximo."),
    ("THV_algorithm.py",
     "Algoritmo THV (Three-passage / heuristica de varredura) de despacho."),
    ("fuzzy_logic.py",
     "Despacho por logica fuzzy."),
    ("standby_strategy.py",
     "Estrategia de standby: reposiciona elevadores ociosos combinando escore "
     "de demanda e escore de energia. Inclui o modelo de energia (kWh)."),
    ("standby_center.py",
     "Variante de standby centrada (andar de espera central)."),
    ("realtime_engine.py",
     "Motor de simulacao em tempo acelerado que roda baseline vs. otimizado "
     "sob a mesma demanda. Consome os modulos acima."),
]

nb = nbf.v4.new_notebook()
cells = []


def md(text):
    cells.append(nbf.v4.new_markdown_cell(text))


def code(text):
    cells.append(nbf.v4.new_code_cell(text))


# ---- Capa ----
md(r"""# Optimization of Elevator Standby Scheduling — prototipo em notebook unico

Este notebook reune **todos os modulos de codigo** do projeto, cada um em sua
secao, para servir de **referencia consultavel** e permitir reconstruir a
estrutura em arquivos `.py` separados depois.

**Importante:** os modulos tem dependencias entre si (ex.: `realtime_engine`
importa `custom_demand_profile`). Executar as celulas em sequencia neste unico
notebook **nao** recria automaticamente os imports entre modulos — para rodar de
fato, salve cada secao no seu arquivo `.py` correspondente (o nome esta no
cabecalho de cada secao). Como prototipo de leitura/consulta, basta percorrer as
secoes na ordem.

## Indice
""" + "\n".join(f"{i+1}. `{name}` — {desc}"
                 for i, (name, desc) in enumerate(MODULES)))

# ---- Uma secao por modulo ----
missing = []
for i, (name, desc) in enumerate(MODULES, start=1):
    path = HERE / name
    if not path.exists():
        missing.append(name)
        continue
    source = path.read_text(encoding="utf-8")
    md(f"## {i}. `{name}`\n\n{desc}")
    code(source)

nb["cells"] = cells
nb["metadata"] = {
    "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
    "language_info": {"name": "python"},
}

out = HERE / "elevator_prototype_single.ipynb"
with open(out, "w", encoding="utf-8") as f:
    nbf.write(nb, f)

print(f"Gerado: {out.name} com {len(cells)} celulas "
      f"({len(MODULES) - len(missing)} modulos).")
if missing:
    print("AVISO - modulos nao encontrados:", ", ".join(missing))
