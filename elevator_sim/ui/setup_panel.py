"""Painel de configuracao: define a instancia (gerar ou carregar), a geometria
do predio, a capacidade e as politicas a comparar. Emite um dict de config
quando o usuario manda rodar.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QPushButton, QRadioButton, QSpinBox,
    QVBoxLayout, QWidget,
)

POLICY_LABELS = {
    "baseline": "Comum (closest-car)",
    "standby": "Otimizada (standby + fase)",
    "uppeak": "Uppeak (sub-zoning + batch)",
}


class SetupPanel(QWidget):
    run_requested = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._loaded_path = None
        root = QVBoxLayout(self)

        # ---- fonte da instancia ------------------------------------------- #
        src_box = QGroupBox("Instancia")
        src_lay = QVBoxLayout(src_box)
        self.rb_generate = QRadioButton("Gerar sintetica (perfil de escritorio)")
        self.rb_load = QRadioButton("Carregar de arquivo (.csv / .xlsx)")
        self.rb_generate.setChecked(True)
        grp = QButtonGroup(self)
        grp.addButton(self.rb_generate)
        grp.addButton(self.rb_load)
        src_lay.addWidget(self.rb_generate)
        src_lay.addWidget(self.rb_load)

        load_row = QHBoxLayout()
        self.ed_path = QLineEdit()
        self.ed_path.setPlaceholderText("nenhum arquivo selecionado")
        self.ed_path.setEnabled(False)
        self.btn_browse = QPushButton("Procurar...")
        self.btn_browse.setEnabled(False)
        self.cb_unit = QComboBox()
        self.cb_unit.addItems(["segundos", "minutos"])
        self.cb_unit.setEnabled(False)
        load_row.addWidget(self.ed_path)
        load_row.addWidget(self.btn_browse)
        load_row.addWidget(QLabel("tempo em:"))
        load_row.addWidget(self.cb_unit)
        src_lay.addLayout(load_row)
        root.addWidget(src_box)

        # ---- geometria e fisica ------------------------------------------- #
        geo_box = QGroupBox("Predio e simulacao")
        form = QFormLayout(geo_box)
        self.sp_floors = _spin(2, 60, 12)
        self.sp_elevators = _spin(1, 12, 3)
        self.sp_capacity = _spin(1, 30, 8)
        self.sp_passengers = _spin(10, 20000, 650)
        self.sp_seed = _spin(0, 10_000_000, 42)
        form.addRow("Andares:", self.sp_floors)
        form.addRow("Elevadores:", self.sp_elevators)
        form.addRow("Capacidade da cabine:", self.sp_capacity)
        self._row_pass = QLabel("Passageiros (gerar):")
        form.addRow(self._row_pass, self.sp_passengers)
        form.addRow("Semente (seed):", self.sp_seed)
        root.addWidget(geo_box)

        # ---- politicas ---------------------------------------------------- #
        pol_box = QGroupBox("Politicas a comparar (lado a lado)")
        pol_lay = QVBoxLayout(pol_box)
        self.pol_checks = {}
        for key, label in POLICY_LABELS.items():
            cb = QCheckBox(label)
            cb.setChecked(True)
            self.pol_checks[key] = cb
            pol_lay.addWidget(cb)
        root.addWidget(pol_box)

        # ---- velocidade de reproducao ------------------------------------- #
        speed_box = QGroupBox("Reproducao")
        sp_form = QFormLayout(speed_box)
        self.cb_speed = QComboBox()
        self.cb_speed.addItems(["Muito lenta", "Lenta", "Media",
                                "Rapida", "Muito rapida"])
        self.cb_speed.setCurrentIndex(0)
        sp_form.addRow("Velocidade:", self.cb_speed)
        root.addWidget(speed_box)

        self.btn_run = QPushButton("Rodar simulacao")
        self.btn_run.setStyleSheet(
            "QPushButton{background:#27AE60;color:white;font-weight:bold;"
            "padding:8px;border-radius:4px;}"
            "QPushButton:hover{background:#2ECC71;}")
        root.addWidget(self.btn_run)
        root.addStretch(1)

        # ---- ligacoes ----------------------------------------------------- #
        self.rb_generate.toggled.connect(self._toggle_source)
        self.btn_browse.clicked.connect(self._browse)
        self.btn_run.clicked.connect(self._emit_run)
        self._toggle_source()

    def _toggle_source(self):
        gen = self.rb_generate.isChecked()
        self.ed_path.setEnabled(not gen)
        self.btn_browse.setEnabled(not gen)
        self.cb_unit.setEnabled(not gen)
        self.sp_passengers.setEnabled(gen)
        self._row_pass.setEnabled(gen)

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Selecionar instancia", "",
            "Instancias (*.csv *.xlsx *.xls)")
        if path:
            self._loaded_path = path
            self.ed_path.setText(path)

    # minutos simulados por segundo de relogio real (menor = mais devagar).
    # "Muito lenta" (0,75 min/s = 45 s simulados por segundo real) mostra as
    # cabines, portas e filas bem devagar, ideal para observar o detalhe; as
    # demais aceleram ate varrer o dia todo rapidamente.
    _SPEED_MAP = {0: 0.75, 1: 3.0, 2: 15.0, 3: 120.0, 4: 900.0}

    def _emit_run(self):
        policies = [k for k, cb in self.pol_checks.items() if cb.isChecked()]
        if not policies:
            self.btn_run.setText("Selecione ao menos uma politica!")
            return
        self.btn_run.setText("Rodar simulacao")
        cfg = {
            "source": "generate" if self.rb_generate.isChecked() else "load",
            "path": self._loaded_path,
            "time_unit": "minutes" if self.cb_unit.currentIndex() == 1 else "seconds",
            "num_floors": self.sp_floors.value(),
            "num_elevators": self.sp_elevators.value(),
            "capacity": self.sp_capacity.value(),
            "num_passengers": self.sp_passengers.value(),
            "seed": self.sp_seed.value(),
            "policies": policies,
            "sim_min_per_real_s": self._SPEED_MAP[self.cb_speed.currentIndex()],
        }
        self.run_requested.emit(cfg)

    def set_busy(self, busy: bool):
        self.btn_run.setEnabled(not busy)
        self.btn_run.setText("Rodando..." if busy else "Rodar simulacao")


def _spin(lo, hi, val):
    s = QSpinBox()
    s.setRange(lo, hi)
    s.setValue(val)
    return s
