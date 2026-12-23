"""Widget que desenha UM predio animado (uma politica).

Usa QGraphicsScene: um poco por elevador, cada cabine um retangulo que sobe e
desce na posicao exata vinda da gravacao, com as portas abrindo/fechando e o
numero de pessoas a bordo. A esquerda de cada andar, uma fila de quadradinhos
coloridos representa as pessoas esperando (uma forma por pessoa, ate um limite,
depois um "+N"). No topo, as metricas acumuladas do sistema.

O widget nao roda a simulacao: recebe um SystemFrame por quadro e redesenha.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QGraphicsItemGroup, QGraphicsScene, QGraphicsView)

# cores por estado da cabine
STATE_COLOR = {
    "idle": "#95A5A6",
    "moving": "#34495E",
    "doors_opening": "#16A085",
    "doors_open": "#27AE60",
    "doors_closing": "#16A085",
    "repositioning": "#2980B9",
    "holding": "#F39C12",
}
STATE_LABEL = {
    "idle": "ocioso", "moving": "em movimento", "doors_opening": "abrindo",
    "doors_open": "portas abertas", "doors_closing": "fechando",
    "repositioning": "indo p/ standby", "holding": "aguardando (lobby)",
}


class BuildingView(QGraphicsView):
    FLOOR_H = 40          # altura de um andar em pixels
    SHAFT_W = 46          # largura de um poco
    SHAFT_GAP = 10        # espaco entre pocos
    LEFT_MARGIN = 150     # espaco a esquerda para filas + rotulo de andar
    TOP_MARGIN = 54       # espaco no topo para titulo/metricas
    MAX_QUEUE_DOTS = 10   # quadradinhos de pessoa antes de "+N"

    def __init__(self, title: str, num_floors: int, num_elevators: int, parent=None):
        super().__init__(parent)
        self.title = title
        self.num_floors = num_floors
        self.num_elevators = num_elevators

        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)
        self.setRenderHint(QPainter.Antialiasing)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setBackgroundBrush(QBrush(QColor("#FAFAFA")))

        w = self.LEFT_MARGIN + num_elevators * (self.SHAFT_W + self.SHAFT_GAP) + 20
        h = self.TOP_MARGIN + num_floors * self.FLOOR_H + 20
        self.scene.setSceneRect(0, 0, w, h)
        self._w, self._h = w, h

        # cenario ESTATICO (pocos, grade, rotulos de andar, titulo) construido
        # uma unica vez; so a camada dinamica e refeita a cada quadro, para a
        # animacao ficar fluida mesmo em predios altos.
        self._dynamic: QGraphicsItemGroup | None = None
        self._build_static()

    # posicao Y (topo da scene = andar mais alto)
    def _floor_y(self, floor: float) -> float:
        return self.TOP_MARGIN + (self.num_floors - 1 - floor) * self.FLOOR_H

    def _shaft_x(self, car_idx: int) -> float:
        return self.LEFT_MARGIN + car_idx * (self.SHAFT_W + self.SHAFT_GAP)

    # ---- cenario estatico (uma vez) --------------------------------------- #
    def _build_static(self):
        sc = self.scene
        f_title = QFont("Segoe UI", 11, QFont.Bold)
        t = sc.addText(self.title, f_title)
        t.setDefaultTextColor(QColor("#2C3E50"))
        t.setPos(8, 4)

        pen_grid = QPen(QColor("#E5E8E8"))
        shafts_right = self._shaft_x(self.num_elevators - 1) + self.SHAFT_W
        f_floor = QFont("Segoe UI", 8)
        for fl in range(self.num_floors):
            y = self._floor_y(fl)
            sc.addLine(self.LEFT_MARGIN - 8, y + self.FLOOR_H / 2,
                       shafts_right, y + self.FLOOR_H / 2, pen_grid)
            lab = sc.addText(("Terreo" if fl == 0 else f"{fl}"), f_floor)
            lab.setDefaultTextColor(QColor("#7F8C8D"))
            lab.setPos(4, y + self.FLOOR_H / 2 - 10)

        pen_shaft = QPen(QColor("#D5D8DC"))
        for ci in range(self.num_elevators):
            x = self._shaft_x(ci)
            sc.addRect(x, self.TOP_MARGIN, self.SHAFT_W,
                       self.num_floors * self.FLOOR_H, pen_shaft,
                       QBrush(QColor("#F4F6F7")))

    # ---- camada dinamica (por quadro) ------------------------------------- #
    def render_frame(self, system_frame, clock: str, phase: str):
        sc = self.scene
        if self._dynamic is not None:
            sc.removeItem(self._dynamic)
        self._dynamic = QGraphicsItemGroup()
        sc.addItem(self._dynamic)
        g = self._dynamic

        sf = system_frame
        f_small = QFont("Segoe UI", 8)
        info = (f"espera {sf.avg_wait_s:6.1f}s   |   indice {sf.energy_kwh:5.1f} kWh   |   "
                f"{sf.waiting} esperando / {sf.served} atendidos")
        it = sc.addText(info, f_small)
        it.setDefaultTextColor(QColor("#34495E"))
        it.setPos(8, 26)
        g.addToGroup(it)

        for fl in range(self.num_floors):
            self._draw_queue(g, sf.waiting_by_floor[fl], self._floor_y(fl))
        for ci, car in enumerate(sf.cars):
            self._draw_car(g, ci, car)

    def _draw_queue(self, g, n: int, y: float):
        if n <= 0:
            return
        sc = self.scene
        dot = 9
        gap = 2
        shown = min(n, self.MAX_QUEUE_DOTS)
        x0 = self.LEFT_MARGIN - 14
        brush = QBrush(QColor("#E74C3C"))
        pen = QPen(QColor("#922B21"))
        pen.setWidthF(0.5)
        for k in range(shown):
            x = x0 - k * (dot + gap)
            g.addToGroup(sc.addRect(x - dot, y + self.FLOOR_H / 2 - dot / 2,
                                    dot, dot, pen, brush))
        if n > shown:
            f = QFont("Segoe UI", 7, QFont.Bold)
            txt = sc.addText(f"+{n - shown}", f)
            txt.setDefaultTextColor(QColor("#C0392B"))
            txt.setPos(x0 - shown * (dot + gap) - 20, y + self.FLOOR_H / 2 - 9)
            g.addToGroup(txt)

    def _draw_car(self, g, car_idx: int, car):
        sc = self.scene
        x = self._shaft_x(car_idx)
        y = self._floor_y(car.floor)
        margin = 4
        cw = self.SHAFT_W - 2 * margin
        ch = self.FLOOR_H - 2 * margin
        color = QColor(STATE_COLOR.get(car.state, "#34495E"))

        # corpo da cabine
        pen = QPen(QColor("#1C2833"))
        pen.setWidthF(1.0)
        g.addToGroup(sc.addRect(x + margin, y + margin, cw, ch, pen, QBrush(color)))

        # portas: duas folhas que se abrem conforme car.doors (0..1)
        if car.doors > 0.01:
            open_w = (cw / 2) * min(1.0, car.doors)
            door_brush = QBrush(QColor("#ECF0F1"))
            door_pen = QPen(QColor("#AEB6BF"))
            door_pen.setWidthF(0.5)
            g.addToGroup(sc.addRect(x + margin, y + margin, (cw / 2) - open_w, ch,
                                    door_pen, door_brush))
            g.addToGroup(sc.addRect(x + margin + cw / 2 + open_w, y + margin,
                                    (cw / 2) - open_w, ch, door_pen, door_brush))

        # numero de pessoas a bordo
        f = QFont("Segoe UI", 9, QFont.Bold)
        txt = sc.addText(str(car.onboard), f)
        txt.setDefaultTextColor(QColor("white") if car.doors < 0.5 else QColor("#1C2833"))
        br = txt.boundingRect()
        txt.setPos(x + self.SHAFT_W / 2 - br.width() / 2,
                   y + self.FLOOR_H / 2 - br.height() / 2)
        g.addToGroup(txt)

    def resizeEvent(self, event):
        self.fitInView(QRectF(0, 0, self._w, self._h), Qt.KeepAspectRatio)
        super().resizeEvent(event)
