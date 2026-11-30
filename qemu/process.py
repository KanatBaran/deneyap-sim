"""QEMU (ESP32-S3) sürecini başlatır; UART'ı stdin/stdout borusu üzerinden köprüler."""

# ----- IMPORTS ----- #
import os
import subprocess
import tempfile
import threading

from qemu.gpio import GpioBridge
from qemu.install import find_qemu_bin
from qemu.rmt import RmtBridge
# ----- ./IMPORTS ----- #

DEFAULT_BINARY = None  # None -> find_qemu_bin() ile otomatik bul
DEFAULT_MACHINE = "esp32s3"


class QemuProcess:
    def __init__(self, on_output, binary=DEFAULT_BINARY, machine=DEFAULT_MACHINE,
                 on_gpio_change=None, on_rgb=None, log=print):
        self.on_output = on_output  # UART çıkışı (kart -> IDE): callback(bytes)
        self.binary = binary or find_qemu_bin()
        self.machine = machine
        self.log = log
        self.proc = None
        self.tmp = None
        self.flash_path = None
        self.gpio_sock_path = None
        self.rmt_sock_path = None
        self.gpio = GpioBridge(on_pin_change=on_gpio_change, log=log)
        self.rmt = RmtBridge(on_rgb=on_rgb, log=log)

    @property
    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def command(self, flash_path, gpio_sock_path=None, rmt_sock_path=None):
        cmd = [
            self.binary,
            "-M", self.machine,
            "-display", "none",
            "-monitor", "none",
            "-serial", "stdio",  # UART0 <-> stdin/stdout
            "-drive", f"file={flash_path},if=mtd,format=raw",
        ]
        if self.machine == "esp32s3":
            if gpio_sock_path:
                cmd.extend([
                    "-chardev", f"socket,id=gpio0,path={gpio_sock_path},server=on,wait=off",
                    "-global", "driver=esp32s3.gpio,property=chardev,value=gpio0",
                ])
            if rmt_sock_path:
                cmd.extend([
                    "-chardev", f"socket,id=rmt0,path={rmt_sock_path},server=on,wait=off",
                    "-global", "driver=esp32s3.rmt,property=chardev,value=rmt0",
                ])
        return cmd

    def start(self, flash):
        """Verilen flash içeriğiyle QEMU'yu başlatır."""
        self.stop()
        self.tmp = tempfile.TemporaryDirectory(prefix="deneyap-qemu-")
        self.flash_path = os.path.join(self.tmp.name, "flash.bin")
        self.gpio_sock_path = os.path.join(self.tmp.name, "gpio.sock")
        self.rmt_sock_path = os.path.join(self.tmp.name, "rmt.sock")
        with open(self.flash_path, "wb") as f:
            f.write(flash)

        cmd = self.command(self.flash_path, self.gpio_sock_path, self.rmt_sock_path)
        self.log(f"[qemu] başlatılıyor: {' '.join(cmd)}")
        try:
            self.proc = subprocess.Popen(
                cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
            )
        except FileNotFoundError:
            self._cleanup()
            raise FileNotFoundError(
                f"'{self.binary}' bulunamadı. Kurmak için: python3 -m qemu.install "
                "(veya --qemu-bin ile yolunu verin)."
            )
        if self.machine == "esp32s3":
            self.gpio.connect(self.gpio_sock_path)
            self.rmt.connect(self.rmt_sock_path)
        threading.Thread(target=self._pump_stdout, args=(self.proc,), daemon=True).start()
        threading.Thread(target=self._pump_stderr, args=(self.proc,), daemon=True).start()

    def write(self, data):
        """UART girişi (IDE -> kart)."""
        if not self.running:
            return
        try:
            self.proc.stdin.write(data)
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError):
            pass

    def stop(self):
        """QEMU'yu durdurur; çalışırken değişen flash içeriğini (NVS vb.) döndürür."""
        self.gpio.close()
        self.rmt.close()
        proc, self.proc = self.proc, None
        flash = None
        if proc:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            for pipe in (proc.stdin, proc.stdout, proc.stderr):
                try:
                    pipe.close()
                except OSError:
                    pass
            try:
                with open(self.flash_path, "rb") as f:
                    flash = f.read()
            except OSError:
                pass
            self.log("[qemu] durduruldu")
        self._cleanup()
        return flash

    def _cleanup(self):
        if self.tmp:
            self.tmp.cleanup()
            self.tmp = None

    # ----- Arka plan iş parçacıkları ----- #
    def _pump_stdout(self, proc):
        fd = proc.stdout.fileno()
        while True:
            try:
                data = os.read(fd, 4096)
            except OSError:
                break
            if not data:
                break
            if proc is self.proc:  # durdurulmuş süreçten gelen veriyi yut
                self.on_output(data)

    def _pump_stderr(self, proc):
        for line in iter(proc.stderr.readline, b""):
            self.log(f"[qemu] {line.decode(errors='replace').rstrip()}")
