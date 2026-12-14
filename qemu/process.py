"""QEMU (ESP32-S3) sürecini başlatır; UART'ı stdin/stdout borusu üzerinden köprüler."""

# ----- IMPORTS ----- #
import os
import subprocess
import tempfile
import threading

from qemu.bridge import GpioBridge, RmtBridge
from qemu.install import find_qemu_bin
# ----- ./IMPORTS ----- #


class QemuProcess:
    def __init__(self, on_output, binary=None, on_gpio_change=None, on_gpio_state=None,
                 on_rgb=None, log=print):
        self.on_output = on_output  # UART çıkışı (kart -> IDE): callback(bytes)
        self.binary = binary or find_qemu_bin()
        self.log = log
        self.proc = None
        self.tmp = None
        self.gpio = GpioBridge(on_gpio_change, on_gpio_state, log)
        self.rmt = RmtBridge(on_rgb, log)

    @property
    def running(self):
        return self.proc is not None and self.proc.poll() is None

    def start(self, flash):
        """Verilen flash içeriğiyle QEMU'yu başlatır."""
        self.stop()
        self.tmp = tempfile.TemporaryDirectory(prefix="deneyap-qemu-")
        with open(self._path("flash.bin"), "wb") as f:
            f.write(flash)

        cmd = [
            self.binary,
            "-M", "esp32s3",
            "-m", "8M",  # Deneyap Kart v2 Type-C: 8 MB Octal PSRAM
            "-global", "driver=ssi_psram,property=is_octal,value=true",
            "-display", "none",
            "-monitor", "none",
            "-serial", "stdio",  # UART0 <-> stdin/stdout
            "-drive", f"file={self._path('flash.bin')},if=mtd,format=raw",
        ]
        for name in ("gpio", "rmt"):
            cmd += [
                "-chardev", f"socket,id={name}0,path={self._path(name + '.sock')},server=on,wait=off",
                "-global", f"driver=esp32s3.{name},property=chardev,value={name}0",
            ]

        self.log(f"[qemu] başlatılıyor: {' '.join(cmd)}")
        try:
            self.proc = subprocess.Popen(
                cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
            )
        except FileNotFoundError:
            self._cleanup()
            raise FileNotFoundError(
                f"'{self.binary}' bulunamadı. Kurmak için: ./scripts/build_qemu.sh "
                "(veya --qemu-bin ile yolunu verin)."
            )
        self.gpio.connect(self._path("gpio.sock"))
        self.rmt.connect(self._path("rmt.sock"))
        threading.Thread(target=self._pump_stdout, args=(self.proc,), daemon=True).start()
        threading.Thread(target=self._pump_stderr, args=(self.proc,), daemon=True).start()

    def write(self, data):
        """UART girişi (IDE -> kart)."""
        if not self.running:
            return
        try:
            self.proc.stdin.write(data)
            self.proc.stdin.flush()
        except OSError:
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
                with open(self._path("flash.bin"), "rb") as f:
                    flash = f.read()
            except OSError:
                pass
            self.log("[qemu] durduruldu")
        self._cleanup()
        return flash

    # ----- İç ----- #
    def _path(self, name):
        return os.path.join(self.tmp.name, name)

    def _cleanup(self):
        if self.tmp:
            self.tmp.cleanup()
            self.tmp = None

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
