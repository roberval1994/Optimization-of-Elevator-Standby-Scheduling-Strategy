# elevator_sim

Simulador de elevadores em prédios corporativos. Construído sobre o núcleo do
projeto (perfil de demanda de escritório, políticas de despacho e standby),
reorganizado como um pacote com modelo físico estendido, leitura de instâncias
e relatórios.

Entrega **incremental**:

- **Fase 1 (pronta):** núcleo + instâncias + relatórios, usável sem interface.
- **Fase 2 (pronta):** aplicativo desktop PySide6 com animação lado a lado.
- **Fase 3 (pronta):** robustez para uso empresarial (ver abaixo).

## Robustez para uso empresarial (Fase 3)

- **Serviço completo garantido.** A simulação roda até **todos** os passageiros
  serem atendidos (ou um teto de segurança), em vez de parar cedo e descartar
  quem ficou na fila. Se o teto for atingido, a corrida é marcada
  **INCOMPLETA** e os não atendidos aparecem no relatório — nunca são omitidos.
- **Veredito de negócio.** CLI, PDF e app mostram **qual política venceu** e a
  que custo (ex.: "standby reduz a espera média em 24% vs. comum, com 10% mais
  energia"), com a melhor célula de cada métrica destacada.
- **Análise por fase do dia.** Além do agregado do dia, o relatório mostra como
  **cada política se saiu em cada fase** (pico de subida, almoço, pico de
  descida, entre andares, ocioso), classificando cada passageiro pela fase
  vigente na sua chamada — com a mesma linha do tempo para todas as políticas,
  então a comparação é justa. Aparece no CLI, no PDF (segunda página, com o
  "vencedor" de cada fase) e num CSV companheiro `*_por_fase.csv`.
- **Métricas legíveis.** Tempos em mm:ss; energia rotulada como **índice
  relativo** (comparação entre políticas), não previsão de consumo. Séries
  vazias viram "—" (uma política que não atendeu ninguém não parece perfeita).
- **Comparação justa.** Melhoria % só é calculada quando o nº de atendidos
  coincide; cada política usa um RNG próprio, então o resultado do comum não
  muda conforme quais outras políticas estão na comparação.
- **Leitura de arquivo à prova de usuário.** Erros de planilha viram mensagens
  claras apontando a linha ("Coluna 'destino' vazia na linha 42"); arquivo
  aberto em outro programa, corrompido ou com coluna faltando dão avisos
  amigáveis, não tracebacks.
- **Feedback e auditoria.** Barra de progresso durante a simulação; `logging`
  configurável (`--verbose` na CLI); versão registrada no relatório.
- **Empacotamento.** `pyproject.toml` com pontos de entrada `elevator-sim`
  (CLI) e `elevator-sim-ui` (app).

## Estrutura

```
elevator_sim/
  core/        modelo físico (cabine, portas, embarque, aceleração), políticas,
               detecção de fase e orquestrador da simulação
  io/          geração sintética + leitura/escrita de instâncias (CSV/Excel)
  report/      métricas, CSV e PDF
  ui/          aplicativo desktop PySide6 (Fase 2)
  tests/       testes (pytest)
  cli.py       interface de linha de comando (headless)
```

## Modelo físico (o que a Fase 1 adiciona)

Tudo em **segundos** e **metros**:

- **Movimento trapezoidal:** a cabine acelera até a velocidade de cruzeiro,
  viaja e desacelera para parar. Viagens curtas usam perfil triangular. Isso dá
  tempos de viagem realistas (e posição interpolável, para a animação).
- **Portas:** tempos explícitos de abrir, _dwell_ mínimo e fechar.
- **Embarque/desembarque:** consomem tempo **por pessoa**.
- **Capacidade:** respeitada no embarque.
- **Energia:** modelo compatível com o `realtime_engine.py` original.

Cada cabine grava uma **trilha** `(t, andar, estado, a_bordo, fração_porta)`,
que a UI da Fase 2 vai consumir para animar com precisão.

## Políticas

Plugins intercambiáveis (registradas em `core/policies.py`):

- `baseline` — closest-car, sem reposicionamento (o "comum").
- `standby` — closest-car + reposicionamento por escore demanda+energia, com
  controlador de fase do dia.
- `uppeak` — `standby` + sub-zoning e batch dispatch durante o uppeak.

## Instâncias

Uma instância = geometria do prédio + passageiros. Cada passageiro é uma linha:

| coluna | significado |
|---|---|
| `id` | identificador |
| `origin` | andar de origem (0 = térreo) |
| `destination` | andar de destino |
| `arrival_time` | instante da chamada (segundos; minutos na leitura, se pedido) |

- **Gerar:** `generate_instance(num_floors, num_elevators, num_passengers, ...)`.
- **Carregar:** `load_instance(path, num_floors, num_elevators, time_unit=...)`
  aceita `.csv` e `.xlsx`, reconhece sinônimos de coluna
  (`origem`, `andar_destino`, `horario`, ...) e valida limites.
- **Salvar:** `save_instance(instance, path, time_unit=...)`.

## Uso (CLI)

Gerar uma instância sintética e rodar as três políticas:

```
python -m elevator_sim.cli --generate --floors 12 --elevators 3 \
    --passengers 650 --policies baseline standby uppeak --out relatorio
```

Carregar dados reais (arquivo em minutos):

```
python -m elevator_sim.cli --load dados_reais.xlsx --time-unit minutes \
    --floors 20 --elevators 5 --policies baseline standby --out real
```

Saídas: `<out>.csv` e `<out>.pdf` com a tabela comparativa.

## Aplicativo desktop (Fase 2)

Interface gráfica com os prédios animados **lado a lado**, um por política:

```
pip install pyside6
python -m elevator_sim.ui
```

Como funciona a tela:

- **Painel esquerdo** — configura a instância (gerar sintética ou carregar
  `.csv`/`.xlsx`), a geometria do prédio, a capacidade, as políticas a comparar
  e a velocidade de reprodução.
- **Área direita** — cada prédio aparece em corte, com um poço por elevador. As
  cabines sobem e descem na posição **exata** vinda da física (perfil
  trapezoidal), com as **portas abrindo/fechando** e o número de pessoas a
  bordo. À esquerda de cada andar, uma **fila de quadradinhos vermelhos** mostra
  quem está esperando; ela cresce e esvazia conforme as chamadas são atendidas.
- **Controles** — Play/Pause, barra de tempo (arrastável) e **Salvar
  relatório** (PDF/CSV).
- No topo: **relógio** do dia e a **fase** detectada.

Internamente, a simulação roda uma vez numa thread de trabalho e grava
*quadros* (`core/recorder.py`); a UI apenas reproduz esses quadros num relógio
próprio, acelerado e pausável — então a animação reflete exatamente a mesma
corrida, com os tempos reais de viagem/porta/embarque.

## Testes

```
python -m pytest elevator_sim/tests -q
```
