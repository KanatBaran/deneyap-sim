"""
Arka plan simülatör iş parçacığı:
  - Tam mod (varsayılan, sudo): UsbipPort (/dev/ttyACM0) + RomBootloader + QemuProcess + Simulator
  - Yerel mod (--no-usb, root gerekmez): flash.bin doğrudan QEMU üzerinde çalıştırılır

GUI ile iletişim iki kuyruk üzerinden yapılır; simülatör durumu yalnızca bu iş parçacığında değişir:
  - events   : Worker -> GUI  (tür, argümanlar)
  - _commands: GUI -> Worker  (worker iş parçacığında çağrılacak fonksiyonlar)
"""

# ----- IMPORTS ----- #
import os
import queue
import threading
import time

from bootloader.rom import RomBootloader
from gui.board_widget import GPKEY_GPIO
from qemu.process import QemuProcess
from qemu.sim import Simulator
# ----- ./IMPORTS ----- #


class SimulatorWorker(threading.Thread):
    def __init__(self, flash_path="flash.bin", qemu_bin=None, use_usb=True):
        super().__init__(daemon=True)
        self.flash_path = flash_path
        self.use_usb = use_usb

        self.events = queue.Queue()
        self._commands = queue.Queue()
        self._stop_event = threading.Event()

        self.bl = RomBootloader()
        self.port = None
        self.sim = None
        self.qemu = QemuProcess(
            on_output=self._on_uart,
            binary=qemu_bin,
            on_gpio_change=lambda *a: self._post("gpio_changed", *a),
            on_gpio_state=lambda *a: self._post("gpio_state", *a),
            on_rgb=lambda *a: self._post("rgb_changed", *a),
        )

    # ----- GUI -> Worker ----- #
    # GPIO köprüsü kendi kilidiyle korunur; doğrudan çağrılabilir.
    def press_boot(self):
        self.qemu.gpio.set_input(GPKEY_GPIO, 0)

    def release_boot(self):
        self.qemu.gpio.set_input(GPKEY_GPIO, 1)  # PCB harici pull-up direnci ile HIGH'a döner

    def reset_board(self):
        self._commands.put(self._reset)

    def load_flash_file(self, path: str):
        self._commands.put(lambda: self._load_file(path))

    def stop_sim(self):
        self._stop_event.set()

    # ----- Arka plan ana döngüsü ----- #
    def run(self):
        if os.path.exists(self.flash_path):
            try:
                self.bl.load(self.flash_path)
                print(f"[sim] flash yüklendi: {self.flash_path}")
            except (OSError, ValueError) as exc:
                print(f"[sim] flash yüklenemedi: {exc}")
        self._open_port()
        self.sim = Simulator(
            self.bl, self.qemu, self.port,
            on_mode=lambda mode: self._post("mode_changed", mode),
        )
        try:
            self.sim.start()
            while not self._stop_event.is_set():
                while not self._commands.empty():
                    self._commands.get_nowait()()
                if self.port:
                    self.sim.poll()
                else:
                    time.sleep(0.05)
        except Exception as exc:
            print(f"[sim] hata: {exc}")
        finally:
            self.sim.shutdown()
            if self.port:
                self.port.close()
            try:
                self.bl.save(self.flash_path)
            except OSError as exc:
                print(f"[sim] flash kaydedilemedi: {exc}")

    # ----- Yardımcılar (worker iş parçacığında) ----- #
    def _post(self, kind: str, *args):
        self.events.put((kind, args))

    def _on_uart(self, data: bytes):
        if self.port:
            self.port.write(data)

    def _open_port(self):
        if not self.use_usb:
            self._post("port_ready", "Yerel mod (--no-usb)")
            return
        try:
            from port.usbip_port import UsbipPort
            port = UsbipPort()
            port.open()
        except Exception as exc:
            self._post("port_ready", "Yerel mod (USB yok)")
            print(f"[sim] sanal USB açılamadı ({exc}); yerel modda devam ediliyor.")
            return
        self.port = port
        self._post("port_ready", port.name)
        print(f"[sim] sanal USB hazır: {port.name}")

    def _reset(self):
        print("[gui] kart resetleniyor...")
        self.sim.reset()

    def _load_file(self, path: str):
        try:
            self.sim.load_flash(path)
            print(f"[gui] flash yüklendi: {path}")
        except (OSError, ValueError) as exc:
            print(f"[gui] flash yüklenemedi: {exc}")
