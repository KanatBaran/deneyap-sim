"""
Arka plan simülatör iş parçacığı (threading.Thread + queue.Queue):
  - Tam mod (varsayılan, sudo): UsbipPort (/dev/ttyACM0) + RomBootloader + QemuProcess + Simulator
  - Yerel mod (--no-usb, root gerekmez): flash.bin doğrudan QEMU üzerinde çalıştırılır
"""

# ----- IMPORTS ----- #
import os
import queue
import threading
import time

from bootloader.rom import FLASH_SIZE, RomBootloader
from qemu.install import find_qemu_bin
from qemu.process import DEFAULT_MACHINE, QemuProcess
from qemu.sim import DOWNLOAD, IDLE, RUN, Simulator
# ----- ./IMPORTS ----- #


class SimulatorWorker(threading.Thread):
    def __init__(self, flash_path="flash.bin", qemu_bin=None,
                 machine=DEFAULT_MACHINE, use_usb=True):
        super().__init__(daemon=True)
        self.flash_path = flash_path
        self.qemu_bin = qemu_bin or find_qemu_bin()
        self.machine = machine
        self.use_usb = use_usb

        self.events = queue.Queue()
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self.bl = RomBootloader()
        self.port = None
        self.qemu = None
        self.sim = None

    # ----- Güvenli arayüz çağrıları (GUI -> Worker) ----- #
    def press_boot(self):
        with self._lock:
            if self.qemu:
                self.qemu.gpio.press_button(0)

    def release_boot(self):
        with self._lock:
            if self.qemu:
                self.qemu.gpio.release_button(0)

    def set_pin_input(self, pin: int, level):
        with self._lock:
            if self.qemu:
                self.qemu.gpio.set_input(pin, level)

    def send_uart(self, text: str):
        data = text.encode("utf-8", errors="replace")
        with self._lock:
            if self.qemu and self.qemu.running:
                self.qemu.write(data)

    def reset_board(self):
        with self._lock:
            if self.sim:
                self._emit_log("[gui] kart resetleniyor...")
                self.sim._enter(RUN)
                self._post("mode_changed", self.sim.mode)

    def load_flash_file(self, path: str):
        if not path or not os.path.exists(path):
            self._emit_log(f"[gui] dosya bulunamadı: {path}")
            return
        with open(path, "rb") as f:
            data = f.read()
        if len(data) > FLASH_SIZE:
            self._emit_log(f"[gui] flash dosyası çok büyük ({len(data)} > {FLASH_SIZE})")
            return
        with self._lock:
            self.bl.flash[:] = b"\xff" * FLASH_SIZE
            self.bl.flash[:len(data)] = data
            self.flash_path = path
            self._emit_log(f"[gui] flash yüklendi ({len(data)} B): {path}")
            if self.sim:
                self.sim._enter(RUN)
                self._post("mode_changed", self.sim.mode)

    def stop_sim(self):
        self._stop_event.set()

    # ----- Arka plan ana döngüsü ----- #
    def run(self):
        self._load_initial_flash()

        def on_uart(data: bytes):
            if self.port is not None:
                self.port.write(data)

        def on_gpio(pin: int, level: int, is_out: bool):
            self._post("gpio_changed", pin, level, is_out)

        def on_rgb(pin: int, r: int, g: int, b: int, ch: int):
            self._post("rgb_changed", pin, r, g, b)

        self.qemu = QemuProcess(
            on_output=on_uart,
            binary=self.qemu_bin,
            machine=self.machine,
            on_gpio_change=on_gpio,
            on_rgb=on_rgb,
            log=self._emit_log,
        )
        self.qemu.gpio.on_state = lambda o, e, i: self._post("gpio_state", o, e, i)

        port_write = (lambda b: None)
        port_clear = None

        if self.use_usb:
            try:
                from port.usbip_port import UsbipPort
                self.port = UsbipPort()
                self.port.open()
                port_write = self.port.write
                port_clear = self.port.clear_tx
                self._post("port_ready", self.port.name)
                self._emit_log(f"[sim] sanal USB hazır: {self.port.name}")
            except Exception as exc:
                self.port = None
                self._post("port_ready", "Yerel mod (USB yok)")
                self._emit_log(f"[sim] sanal USB açılamadı ({exc}); yerel modda devam ediliyor.")
        else:
            self._post("port_ready", "Yerel mod (--no-usb)")

        self.sim = Simulator(
            self.bl,
            self.qemu,
            port_write,
            port_clear=port_clear,
            log=self._emit_log,
        )

        last_mode = None
        try:
            self.sim.start()
            last_mode = self.sim.mode
            self._post("mode_changed", last_mode)

            while not self._stop_event.is_set():
                if self.port is not None:
                    while not self.port.line_events.empty():
                        self.sim.on_line_event(*self.port.line_events.get_nowait())
                        if self.sim.mode != last_mode:
                            last_mode = self.sim.mode
                            self._post("mode_changed", last_mode)
                    data = self.port.read()
                    if data:
                        self.sim.on_host_data(data)
                else:
                    time.sleep(0.05)
        except Exception as exc:
            self._emit_log(f"[sim] hata: {exc}")
        finally:
            with self._lock:
                if self.sim:
                    self.sim.shutdown()
                if self.port:
                    self.port.close()
                    self.port = None
            self._save_flash()
            self._post("mode_changed", IDLE)

    # ----- Yardımcılar ----- #
    def _post(self, kind: str, *args):
        self.events.put((kind, args))

    def _emit_log(self, msg: str):
        print(str(msg), flush=True)

    def _load_initial_flash(self):
        if self.flash_path and os.path.exists(self.flash_path):
            size = os.path.getsize(self.flash_path)
            if size == FLASH_SIZE:
                with open(self.flash_path, "rb") as f:
                    self.bl.flash[:] = f.read()
                self._emit_log(f"[sim] flash yüklendi: {self.flash_path}")

    def _save_flash(self):
        if self.flash_path:
            try:
                with open(self.flash_path, "wb") as f:
                    f.write(self.bl.flash)
            except OSError:
                pass
