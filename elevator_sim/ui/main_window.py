"""Janela principal: painel de configuracao + predios animados lado a lado +
controles de reproducao + exportacao de relatorio.

A simulacao roda em uma THREAD de trabalho (para a UI nao congelar), gravando
uma Recording. Terminada, um QTimer reproduz os quadros no ritmo escolhido,
atualizando todas as BuildingView e o slider de tempo.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QThread, QTimer, Signal
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QProgressBar,
    QPushButton, QScrollArea, QSlider, QSplitter, QStatusBar, QVBoxLayout,
    QWidget,
)

from ..core.config import BuildingConfig, PhysicsConfig, SimConfig
from ..core.recorder import Recording, record_simulation
from ..core.simulation import Simulation
from ..io import InstanceError, generate_instance, load_instance
from ..report.metrics import business_verdict
from .building_view import BuildingView, STATE_COLOR, STATE_LABEL
from .setup_panel import POLICY_LABELS, SetupPanel


# --------------------------------------------------------------------------- #
# Worker: roda a simulacao + gravacao fora da thread da UI                     #
# --------------------------------------------------------------------------- #
class SimWorker(QThread):
    finished_ok = Signal(object, object)   # (Recording, instance_summary)
    failed = Signal(str, str)              # (mensagem_amigavel, detalhe_tecnico)
    progress = Signal(float, str)          # (fracao 0..1, mensagem)

    def __init__(self, cfg: dict):
        super().__init__()
        self.cfg = cfg

    def run(self):
        import logging
        log = logging.getLogger("elevator_sim.ui")
        try:
            c = self.cfg
            self.progress.emit(0.0, "Preparando a instancia...")
            if c["source"] == "generate":
                inst = generate_instance(
                    num_floors=c["num_floors"], num_elevators=c["num_elevators"],
                    num_passengers=c["num_passengers"], seed=c["seed"],
                    name="sintetica")
            else:
                if not c["path"]:
                    raise InstanceError("Nenhum arquivo foi selecionado.")
                inst = load_instance(c["path"], num_floors=c["num_floors"],
                                     num_elevators=c["num_elevators"],
                                     time_unit=c["time_unit"])
            log.info("Instancia '%s': %d passageiros", inst.name, inst.count)
            sim_cfg = SimConfig(
                building=BuildingConfig(num_floors=c["num_floors"],
                                        num_elevators=c["num_elevators"]),
                physics=PhysicsConfig(capacity=c["capacity"]),
                seed=c["seed"],
            )
            sim = Simulation(inst.to_passengers(), sim_cfg,
                             policy_names=c["policies"])
            rec = record_simulation(
                sim, dt_s=5.0,
                progress=lambda f, m: self.progress.emit(f, m))
            rec._sim = sim                    # guarda para o relatorio final
            log.info("Corrida concluida em %s (incompleta=%s)",
                     sim.env.now, sim.incomplete)
            self.finished_ok.emit(rec, inst.summary())
        except InstanceError as exc:
            # erro ja amigavel ao usuario
            self.failed.emit(str(exc), "")
        except Exception as exc:              # noqa: BLE001
            import traceback
            log.exception("Falha na simulacao")
            self.failed.emit(
                "Ocorreu um erro inesperado ao rodar a simulacao. "
                "Verifique os parametros e o arquivo de entrada.",
                traceback.format_exc())


# --------------------------------------------------------------------------- #
# Janela principal                                                            #
# --------------------------------------------------------------------------- #
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Simulador de Elevadores - predios lado a lado")
        self.resize(1280, 820)

        self.recording: Recording | None = None
        self.frame_idx = 0
        self._frame_pos = 0.0                 # posicao fracionaria na reproducao
        self.sim_min_per_real_s = 6.0
        self.start_hour = 6                   # comeca a reproducao as 06:00
        self.views: dict[str, BuildingView] = {}
        self.worker: SimWorker | None = None

        self.timer = QTimer(self)
        self.timer.setInterval(40)            # ~25 fps de relogio real
        self.timer.timeout.connect(self._advance)

        splitter = QSplitter(Qt.Horizontal)

        # painel de configuracao (esquerda)
        self.setup = SetupPanel()
        self.setup.run_requested.connect(self._on_run)
        setup_scroll = QScrollArea()
        setup_scroll.setWidgetResizable(True)
        setup_scroll.setWidget(self.setup)
        setup_scroll.setMinimumWidth(340)
        setup_scroll.setMaximumWidth(420)
        splitter.addWidget(setup_scroll)

        # area de animacao (direita)
        right = QWidget()
        rlay = QVBoxLayout(right)

        self.clock_label = QLabel("Rode uma simulacao para comecar.")
        self.clock_label.setAlignment(Qt.AlignCenter)
        self.clock_label.setStyleSheet(
            "font-size:16px;font-weight:bold;color:#2C3E50;padding:6px;")
        rlay.addWidget(self.clock_label)

        # barra de progresso (visivel so durante a simulacao)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(True)
        self.progress.hide()
        rlay.addWidget(self.progress)

        self.buildings_row = QHBoxLayout()
        rlay.addLayout(self.buildings_row, stretch=1)

        # banner de veredito (qual politica venceu + avisos)
        self.verdict_label = QLabel("")
        self.verdict_label.setWordWrap(True)
        self.verdict_label.setAlignment(Qt.AlignCenter)
        self.verdict_label.hide()
        rlay.addWidget(self.verdict_label)

        rlay.addWidget(self._legend())
        rlay.addLayout(self._transport())
        splitter.addWidget(right)
        splitter.setStretchFactor(1, 1)

        self.setCentralWidget(splitter)
        self.setStatusBar(QStatusBar())
        self.statusBar().showMessage("Pronto.")

    # ---- barra de transporte ---------------------------------------------- #
    def _transport(self):
        lay = QHBoxLayout()
        self.btn_play = QPushButton("Play")
        self.btn_play.setEnabled(False)
        self.btn_play.clicked.connect(self._toggle_play)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setEnabled(False)
        self.slider.sliderMoved.connect(self._seek)
        self.btn_report = QPushButton("Salvar relatorio...")
        self.btn_report.setEnabled(False)
        self.btn_report.clicked.connect(self._save_report)
        lay.addWidget(self.btn_play)
        lay.addWidget(self.slider, stretch=1)
        lay.addWidget(self.btn_report)
        return lay

    def _legend(self):
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(4, 0, 4, 0)
        lay.addWidget(QLabel("Estados:"))
        for state in ["idle", "moving", "doors_open", "repositioning", "holding"]:
            chip = QLabel(f"  {STATE_LABEL[state]}  ")
            chip.setStyleSheet(
                f"background:{STATE_COLOR[state]};color:white;"
                f"border-radius:3px;padding:2px 6px;")
            lay.addWidget(chip)
        q = QLabel("  pessoa esperando ")
        q.setStyleSheet("padding-left:12px;")
        sq = QLabel(" ")
        sq.setStyleSheet("background:#E74C3C;min-width:12px;max-width:12px;")
        lay.addWidget(q)
        lay.addWidget(sq)
        lay.addStretch(1)
        return w

    # ---- rodar ------------------------------------------------------------- #
    def _on_run(self, cfg: dict):
        self.timer.stop()
        self.sim_min_per_real_s = cfg["sim_min_per_real_s"]
        self.setup.set_busy(True)
        self.btn_play.setEnabled(False)
        self.slider.setEnabled(False)
        self.btn_report.setEnabled(False)
        self.verdict_label.hide()
        self.progress.setValue(0)
        self.progress.setFormat("Iniciando...")
        self.progress.show()
        self.clock_label.setText("Rodando a simulacao...")
        self.statusBar().showMessage("Simulando...")

        self.worker = SimWorker(cfg)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _on_progress(self, frac: float, msg: str):
        self.progress.setValue(int(frac * 100))
        self.progress.setFormat(msg)

    def _on_failed(self, msg: str, detail: str):
        self.setup.set_busy(False)
        self.progress.hide()
        self.clock_label.setText("Falhou. Verifique a configuracao.")
        self.statusBar().showMessage("Erro.")
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Critical)
        box.setWindowTitle("Nao foi possivel rodar")
        box.setText(msg)
        if detail:
            box.setDetailedText(detail)
        box.exec()

    def _on_done(self, rec: Recording, summary: dict):
        self.recording = rec
        self.setup.set_busy(False)
        self.progress.hide()
        self._build_views(rec)
        # comeca a reproducao as 06:00 (pula a madrugada sem movimento)
        start = self._frame_at_hour(rec, self.start_hour)
        self.frame_idx = start
        self._frame_pos = float(start)
        self.slider.setRange(0, len(rec.frames) - 1)
        self.slider.setValue(start)
        self.slider.setEnabled(True)
        self.btn_play.setEnabled(True)
        self.btn_report.setEnabled(True)
        self._apply_speed()
        self._show_verdict(rec)
        self.statusBar().showMessage(
            f"Instancia: {summary['passengers']} passageiros "
            f"({summary['incoming']} sobem / {summary['outgoing']} descem). "
            f"{len(rec.frames)} quadros.")
        self._render(start)
        self._toggle_play()   # ja comeca tocando

    @staticmethod
    def _frame_at_hour(rec: Recording, hour: int) -> int:
        """Indice do primeiro quadro em/apos a hora dada (0..23)."""
        target_s = hour * 3600.0
        for i, fr in enumerate(rec.frames):
            if fr.time_s >= target_s:
                return i
        return 0

    def _show_verdict(self, rec: Recording):
        sim = getattr(rec, "_sim", None)
        if sim is None:
            return
        v = business_verdict(sim)
        parts = [f"🏆 {v['headline']}"]
        if rec.incomplete:
            parts.append("⚠ Corrida interrompida pelo teto de tempo: "
                         "alguns passageiros podem nao ter sido atendidos.")
        parts.extend("⚠ " + w for w in v["warnings"])
        warn = rec.incomplete or v["warnings"]
        self.verdict_label.setText("\n".join(parts))
        bg = "#FDEBD0" if warn else "#D5F5E3"
        fg = "#9C640C" if warn else "#1E8449"
        self.verdict_label.setStyleSheet(
            f"background:{bg};color:{fg};font-weight:bold;"
            f"border-radius:5px;padding:8px;font-size:12px;")
        self.verdict_label.show()

    def _build_views(self, rec: Recording):
        # limpa a linha de predios
        while self.buildings_row.count():
            item = self.buildings_row.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.views.clear()
        for name in rec.policy_names:
            view = BuildingView(POLICY_LABELS.get(name, name),
                                rec.num_floors, rec.num_elevators)
            self.views[name] = view
            self.buildings_row.addWidget(view)

    # ---- reproducao -------------------------------------------------------- #
    def _toggle_play(self):
        if self.recording is None:
            return
        if self.timer.isActive():
            self.timer.stop()
            self.btn_play.setText("Play")
        else:
            if self.frame_idx >= len(self.recording.frames) - 1:
                # chegou ao fim: recomeca a partir da hora inicial (06:00)
                start = self._frame_at_hour(self.recording, self.start_hour)
                self.frame_idx = start
                self._frame_pos = float(start)
            self._apply_speed()
            self.timer.start()
            self.btn_play.setText("Pause")

    # alvo de atualizacoes por segundo durante a reproducao
    _TARGET_FPS = 25.0

    def _apply_speed(self):
        """Ajusta o ritmo da reproducao a partir da velocidade escolhida.

        Para velocidades em que caberia MENOS de 1 quadro por atualizacao a
        25 fps (as lentas), diminuimos o intervalo entre atualizacoes para
        mostrar TODOS os quadros, um por vez (fluido, sem pular). Para as
        rapidas, mantemos ~25 fps e pulamos varios quadros por atualizacao.
        """
        rec = self.recording
        if rec is None:
            return
        sim_s_per_real_s = max(1e-6, self.sim_min_per_real_s * 60.0)
        frames_per_s = sim_s_per_real_s / rec.dt_s          # quadros/s de relogio real
        if frames_per_s <= self._TARGET_FPS:
            # lento: 1 quadro por tick, intervalo = 1/frames_per_s
            self._frames_per_tick = 1
            interval_ms = 1000.0 / max(1e-6, frames_per_s)
        else:
            # rapido: ~25 fps, varios quadros por tick
            self._frames_per_tick = max(1, int(round(frames_per_s / self._TARGET_FPS)))
            interval_ms = 1000.0 / self._TARGET_FPS
        self.timer.setInterval(int(max(16.0, min(1000.0, interval_ms))))

    def _advance(self):
        rec = self.recording
        if rec is None:
            return
        self.frame_idx += getattr(self, "_frames_per_tick", 1)
        if self.frame_idx >= len(rec.frames) - 1:
            self.frame_idx = len(rec.frames) - 1
            self._frame_pos = float(self.frame_idx)
            self._render(self.frame_idx)
            self.timer.stop()
            self.btn_play.setText("Play")
            return
        self._frame_pos = float(self.frame_idx)
        self._render(self.frame_idx)

    def _seek(self, value: int):
        self.frame_idx = value
        self._frame_pos = float(value)
        self._render(value)

    def _render(self, idx: int):
        rec = self.recording
        if rec is None:
            return
        fr = rec.frames[idx]
        self.clock_label.setText(f"Relogio {fr.clock}     |     fase: {fr.phase}")
        for name, view in self.views.items():
            view.render_frame(fr.systems[name], fr.clock, fr.phase)
        self.slider.blockSignals(True)
        self.slider.setValue(idx)
        self.slider.blockSignals(False)

    # ---- relatorio --------------------------------------------------------- #
    def _save_report(self):
        rec = self.recording
        if rec is None or not hasattr(rec, "_sim"):
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Salvar relatorio", "relatorio.pdf",
            "PDF (*.pdf);;CSV (*.csv)")
        if not path:
            return
        from ..report.writer import write_csv, write_pdf
        from .. import __version__
        try:
            if path.lower().endswith(".csv"):
                write_csv(rec._sim, path)
            else:
                write_pdf(rec._sim, path, instance_name="simulacao",
                          app_version=__version__)
            self.statusBar().showMessage(f"Relatorio salvo em {path}")
            QMessageBox.information(self, "Relatorio salvo",
                                    f"Relatorio salvo em:\n{path}")
        except PermissionError as exc:
            QMessageBox.warning(self, "Arquivo em uso", str(exc))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Erro ao salvar", str(exc))
