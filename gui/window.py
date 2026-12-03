"""Deneyap Simülatörü ana PySide6 penceresi."""

# ----- IMPORTS ----- #
import queue

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from gui.board_widget import RGBLED_GPIO, BoardWidget
from gui.worker import SimulatorWorker
# ----- ./IMPORTS ----- #

DARK_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0f1218;
    color: #e2e8f0;
    font-family: "Inter", "Segoe UI", sans-serif;
    font-size: 13px;
}
QFrame#Panel {
    background-color: #161b24;
    border: 1px solid #262e3d;
    border-radius: 10px;
}
QPushButton {
    background-color: #212836;
    color: #e2e8f0;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 6px 12px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #2c3648;
    border-color: #475569;
}
QPushButton:pressed {
    background-color: #1d4ed8;
    border-color: #3b82f6;
}
"""


class MainWindow(QMainWindow):
    def __init__(self, worker: SimulatorWorker):
        super().__init__()
        self.worker = worker
        self.setWindowTitle("Deneyap Simülatörü — ESP32-S3")
        self.resize(480, 720)
        self.setStyleSheet(DARK_STYLESHEET)

        self._build_ui()
        self._connect_signals()
        self.worker.start()

    # ----- Arayüz kurulumu ----- #
    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        # Üst durum & kontrol çubuğu
        topbar = QFrame()
        topbar.setObjectName("Panel")
        tb_lay = QHBoxLayout(topbar)
        tb_lay.setContentsMargins(12, 8, 12, 8)
        tb_lay.setSpacing(10)

        self.mode_badge = QLabel("IDLE")
        self.mode_badge.setAlignment(Qt.AlignCenter)
        self.mode_badge.setMinimumWidth(92)
        self._style_badge("idle")

        self.port_label = QLabel("Port: hazırlanıyor...")
        self.port_label.setStyleSheet("color: #94a3b8; font-family: Monospace;")

        self.btn_load = QPushButton("Flash Yükle (.bin)")

        tb_lay.addWidget(self.mode_badge)
        tb_lay.addWidget(self.port_label)
        tb_lay.addStretch()
        tb_lay.addWidget(self.btn_load)
        root.addWidget(topbar)

        # Ana panel: Etkileşimli Kart
        board_panel = QFrame()
        board_panel.setObjectName("Panel")
        board_lay = QVBoxLayout(board_panel)
        board_lay.setContentsMargins(10, 10, 10, 10)
        board_lay.setSpacing(8)

        self.board = BoardWidget()
        board_lay.addWidget(self.board, stretch=1)

        root.addWidget(board_panel, stretch=1)

    # ----- Sinyal bağlantıları ----- #
    def _connect_signals(self):
        # Kart -> Worker
        self.board.on_boot_pressed = self.worker.press_boot
        self.board.on_boot_released = self.worker.release_boot
        self.board.on_reset_clicked = self.worker.reset_board

        # Üst çubuk -> Worker
        self.btn_load.clicked.connect(self._choose_flash)

        # Worker -> GUI (ana iş parçacığında güvenli kuyruk okuma)
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._drain_events)
        self._poll_timer.start(16)

    # ----- Olay işleyici ----- #
    def _drain_events(self):
        while True:
            try:
                kind, args = self.worker.events.get_nowait()
            except queue.Empty:
                break
            if kind == "gpio_changed":
                self.board.update_pin(*args)
            elif kind == "gpio_state":
                self.board.set_gpio_state(*args)
            elif kind == "rgb_changed":
                pin, r, g, b = args
                # Sadece dahili LED'i yak; harici pinlerdeki WS2812'ler kartı etkilemesin.
                # pin == -1: QEMU hedef pini çözemedi, dahili LED kabul et.
                if pin in (RGBLED_GPIO, -1):
                    self.board.set_rgb(r, g, b)
            elif kind == "mode_changed":
                self._on_mode(*args)
            elif kind == "port_ready":
                self.port_label.setText(f"Port: {args[0]}")

    def _on_mode(self, mode: str):
        self._style_badge(mode)
        self.board.set_powered(mode != "idle")

    def _choose_flash(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Firmware Flash Dosyası Seç", "", "Binary (*.bin);;Tüm Dosyalar (*)"
        )
        if path:
            self.worker.load_flash_file(path)

    def _style_badge(self, mode: str):
        styles = {
            "run": ("RUN", "#14532d", "#22c55e"),
            "download": ("DOWNLOAD", "#7c2d12", "#fb923c"),
            "idle": ("IDLE", "#1e293b", "#94a3b8"),
        }
        text, bg, fg = styles.get(mode, (mode.upper(), "#1e293b", "#94a3b8"))
        self.mode_badge.setText(text)
        self.mode_badge.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border: 1px solid {fg}; "
            "border-radius: 6px; padding: 3px 10px; font-weight: 700; font-family: Monospace;"
        )

    def closeEvent(self, event):
        self._poll_timer.stop()
        self.worker.stop_sim()
        self.worker.join(timeout=3.0)
        event.accept()
