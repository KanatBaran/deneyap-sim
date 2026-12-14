"""
examples/ altındaki örnekleri derler, QEMU'da çalıştırır ve RGB LED davranışını
tests/expectations/<isim>.json beklenti dosyasıyla karşılaştırır.

    python3 -m tests.run_examples                     # tüm örnekler
    python3 -m tests.run_examples examples/003_RGB.cpp
    python3 -m tests.run_examples --trace 003_RGB     # yakalanan izi özetle (beklenti yazarken)

Beklenti dosyası biçimi (bkz. tests/README.md):

    {
      "description": "...",
      "changes_only": false,         # true ise ardışık aynı renk yazımlarını tek olay sayar
      "setup": [ <adım>, ... ],      # setup() sırasında bir kez
      "loop":  [ <adım>, ... ],      # loop() gövdesi
      "loop_repeat": 2,              # loop kaç tur doğrulansın (varsayılan 1)
      "tolerance": {"abs_ms": 40, "rel": 0.25}   # isteğe bağlı
    }

    <adım> :
      {"set": [r, g, b], "hold_ms": 1000}                    # tek renk, sonraki yazıma kadar süre
      {"ramp": {"from": [r,g,b], "to": [r,g,b], "steps": 151, "step_ms": 12}, "hold_ms": 212}
                                                             # doğrusal geçiş (kanal başına ±1 tolerans);
                                                             # hold_ms: son adımdan sonraki süre
      {"gpio": {"pin": 0, "level": 0}}                       # önceki adımın hold_ms süresi sonunda pini sürer
                                                             # (isteğe bağlı: "after_ms", "pulse_ms")
      {"repeat": 4, "steps": [ <adım>, ... ]}                # tekrar bloğu

`hold_ms: null` zamanlama kontrolünü kapatır. Son loop turundan sonra bir sonraki
turun ilk yazımı da beklenir; böylece loop sonundaki bekleme de doğrulanır.
"""

# ----- IMPORTS ----- #
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from bootloader.rom import RomBootloader  # noqa: E402
from qemu.process import QemuProcess  # noqa: E402
# ----- ./IMPORTS ----- #

EXAMPLES_DIR = REPO_ROOT / "examples"
EXPECTATIONS_DIR = REPO_ROOT / "tests" / "expectations"
DEFAULT_FQBN = "deneyap:esp32:deneyapkartv2"
DEFAULT_RGB_PIN = 46
DEFAULT_TOLERANCE = {"abs_ms": 40, "rel": 0.25}
BOOT_TIMEOUT_S = 20.0


# ----- Beklenti modeli ----- #
@dataclass(frozen=True)
class GpioAction:
    pin: int
    level: object       # 0, 1 veya None (High-Z)
    delay_ms: float     # olay anından kaç ms sonra sürülsün (None = önceki hold_ms)
    pulse_ms: float = None  # verilirse bu süre sonunda ters seviyeye (1 - level) döner


@dataclass
class Expected:
    color: tuple
    tol: int            # kanal başına izin verilen fark
    gap_ms: float       # bu yazımdan sonrakine kadar beklenen süre (None = kontrol yok)
    label: str
    ramp_id: int = None
    actions: list = field(default_factory=list)


@dataclass
class Ramp:
    start: int
    end: int
    total_ms: float
    label: str


@dataclass
class Plan:
    events: list = field(default_factory=list)
    ramps: list = field(default_factory=list)
    leading_actions: list = field(default_factory=list)
    changes_only: bool = False


def _color(value, where):
    if not (isinstance(value, list) and len(value) == 3 and all(isinstance(c, int) and 0 <= c <= 255 for c in value)):
        raise ValueError(f"{where}: renk [r, g, b] (0-255) olmalı, gelen: {value!r}")
    return tuple(value)


def _flatten(steps, prefix, plan):
    for idx, step in enumerate(steps, 1):
        label = f"{prefix}adım {idx}"
        if "set" in step:
            color = _color(step["set"], label)
            if "hold_ms" not in step:
                raise ValueError(f"{label}: 'hold_ms' eksik (kontrol istemiyorsanız null verin)")
            plan.events.append(Expected(color, 0, step["hold_ms"], f"{label} set{list(color)}"))
        elif "ramp" in step:
            r = step["ramp"]
            start, end = _color(r["from"], label), _color(r["to"], label)
            n, step_ms = int(r["steps"]), r["step_ms"]
            if n < 2:
                raise ValueError(f"{label}: ramp en az 2 adım olmalı")
            ramp_id = len(plan.ramps)
            first = len(plan.events)
            name = f"{label} ramp {list(start)}→{list(end)}"
            for i in range(n):
                color = tuple(round(a + (b - a) * i / (n - 1)) for a, b in zip(start, end))
                gap = step_ms if i < n - 1 else step.get("hold_ms", step_ms)
                plan.events.append(Expected(color, 1, gap, f"{name} [{i + 1}/{n}]", ramp_id))
            plan.ramps.append(Ramp(first, first + n - 1, step_ms * (n - 1), name))
        elif "gpio" in step:
            g = step["gpio"]
            pin, level = int(g["pin"]), g["level"]
            if not 0 <= pin < 49:
                raise ValueError(f"{label}: geçersiz GPIO pini {pin}")
            if level not in (0, 1, None):
                raise ValueError(f"{label}: GPIO seviyesi 0, 1 veya null olmalı, gelen: {level!r}")
            pulse = g.get("pulse_ms")
            if pulse is not None and (pulse <= 0 or level is None):
                raise ValueError(f"{label}: 'pulse_ms' pozitif olmalı ve level 0/1 olmalı")
            after = g.get("after_ms")
            if plan.events:
                delay = (plan.events[-1].gap_ms or 0) if after is None else float(after)
                plan.events[-1].actions.append(GpioAction(pin, level, delay, pulse))
            else:
                plan.leading_actions.append(GpioAction(pin, level, None if after is None else float(after), pulse))
        elif "repeat" in step:
            times = int(step["repeat"])
            for k in range(times):
                _flatten(step["steps"], f"{label} tekrar {k + 1}/{times} > ", plan)
        else:
            raise ValueError(f"{label}: bilinmeyen adım türü {step!r}")


def build_plan(spec):
    plan = Plan(changes_only=bool(spec.get("changes_only", False)))
    _flatten(spec.get("setup", []), "setup > ", plan)
    loop = spec.get("loop", [])
    if not loop:
        raise ValueError("'loop' boş olamaz")
    repeat = int(spec.get("loop_repeat", 1))
    for k in range(repeat):
        _flatten(loop, f"loop#{k + 1} > ", plan)
    # Sonraki loop turunun ilk yazımı: son beklemenin ölçülebilmesi için
    nxt = Plan()
    _flatten(loop, "", nxt)
    for act in nxt.leading_actions:
        delay = (plan.events[-1].gap_ms or 0) if act.delay_ms is None else act.delay_ms
        plan.events[-1].actions.append(GpioAction(act.pin, act.level, delay, act.pulse_ms))
    first = nxt.events[0]
    plan.events.append(Expected(first.color, first.tol, None, f"loop#{repeat + 1} > ilk yazım {list(first.color)}"))
    return plan


# ----- Karşılaştırma ----- #
def _within(actual, expected, tol):
    return abs(actual - expected) <= tol["abs_ms"] + tol["rel"] * expected


def check_colors(plan, events):
    """İlk renk/sıra hatasını döndürür (yoksa None). Yalnızca mevcut olaylara bakar."""
    for i, (exp, ev) in enumerate(zip(plan.events, events)):
        color = ev[2:]
        if any(abs(a - b) > exp.tol for a, b in zip(color, exp.color)):
            return f"olay #{i}: {exp.label} bekleniyordu, gelen renk {list(color)}"
    return None


def check_timing(plan, events, tol):
    errors = []
    for i, exp in enumerate(plan.events[:-1]):
        if exp.gap_ms is None:
            continue
        actual = (events[i + 1][0] - events[i][0]) * 1000
        if exp.ramp_id is not None and i != plan.ramps[exp.ramp_id].end:
            # ramp içi adımlar: tek tek gevşek, toplamda sıkı kontrol (aşağıda)
            if not _within(actual, exp.gap_ms, {"abs_ms": tol["abs_ms"] * 2, "rel": tol["rel"] * 2}):
                errors.append(f"olay #{i}: {exp.label} sonrası {exp.gap_ms} ms beklendi, ölçülen {actual:.0f} ms")
            continue
        if not _within(actual, exp.gap_ms, tol):
            errors.append(f"olay #{i}: {exp.label} sonrası {exp.gap_ms} ms beklendi, ölçülen {actual:.0f} ms")
    for ramp in plan.ramps:
        actual = (events[ramp.end][0] - events[ramp.start][0]) * 1000
        if not _within(actual, ramp.total_ms, tol):
            errors.append(f"{ramp.label}: toplam {ramp.total_ms} ms beklendi, ölçülen {actual:.0f} ms")
    return errors


# ----- Derleme & çalıştırma ----- #
def compile_example(cpp, build_root, fqbn, arduino_cli):
    name = cpp.stem
    sketch_dir = build_root / name / name
    out_dir = build_root / name / "out"
    sketch_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(cpp, sketch_dir / f"{name}.ino")
    cmd = [arduino_cli, "compile", "--fqbn", fqbn, "--output-dir", str(out_dir), str(sketch_dir)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"derleme başarısız:\n{proc.stdout}\n{proc.stderr}")
    merged = out_dir / f"{name}.ino.merged.bin"
    if not merged.exists():
        raise RuntimeError(f"birleşik flash dosyası bulunamadı: {merged}")
    return merged


def run_in_qemu(flash_path, plan, rgb_pin, qemu_bin, verbose):
    """Beklenen sayıda olay gelene, renk hatası oluşana veya süre dolana kadar QEMU'yu çalıştırır."""
    bl = RomBootloader(log=lambda *_: None)
    bl.load(flash_path)

    events, uart, scheduled = [], bytearray(), []
    lock = threading.Lock()
    t0 = time.monotonic()

    def schedule_actions(base_t, actions):
        for act in actions:
            fire_t = base_t + (act.delay_ms or 0) / 1000.0
            scheduled.append((fire_t, act.pin, act.level))
            if act.pulse_ms is not None:
                scheduled.append((fire_t + act.pulse_ms / 1000.0, act.pin, 1 - int(act.level)))

    def on_rgb(pin, r, g, b):
        if pin != rgb_pin:
            return
        now = time.monotonic()
        with lock:
            if plan.changes_only and events and events[-1][2:] == (r, g, b):
                return
            idx = len(events)
            events.append((now - t0, pin, r, g, b))
            if idx < len(plan.events):
                schedule_actions(now, plan.events[idx].actions)

    qemu = QemuProcess(
        on_output=uart.extend,
        binary=qemu_bin,
        on_rgb=on_rgb,
        log=(lambda m: print(f"    {m}")) if verbose else (lambda *_: None),
    )
    expected_s = sum(e.gap_ms or 0 for e in plan.events) / 1000
    deadline = t0 + BOOT_TIMEOUT_S + expected_s * 1.5
    qemu.start(bytes(bl.flash))
    with lock:
        schedule_actions(time.monotonic(), plan.leading_actions)
    try:
        while time.monotonic() < deadline:
            now = time.monotonic()
            due = []
            with lock:
                snap = list(events)
                remain = []
                for item in scheduled:
                    (due if item[0] <= now else remain).append(item)
                scheduled[:] = remain
            for _, pin, level in sorted(due, key=lambda x: x[0]):
                if verbose:
                    print(f"    [gpio] pin {pin} -> {level} ({(now - t0) * 1000:.0f} ms)")
                qemu.gpio.set_input(pin, level)
            if len(snap) >= len(plan.events) or check_colors(plan, snap):
                break
            if not qemu.running:
                break
            time.sleep(0.01)
    finally:
        qemu.stop()
    return list(events)[:len(plan.events)], bytes(uart)


def summarize_trace(events):
    """Ardışık olayları (renk, adım sayısı, süre) bloklarına özetler: beklenti yazarken yardımcı."""
    lines = []
    prev_t = None
    seg = []

    def flush(gap_after):
        if not seg:
            return
        first, last = seg[0], seg[-1]
        peak = tuple(max(e[k] for e in seg) for k in (2, 3, 4))
        dur = (last[0] - first[0]) * 1000
        tail = f", sonraki bekleme {gap_after:.0f} ms" if gap_after is not None else ""
        lines.append(f"  {len(seg):4d} yazım, {dur:6.0f} ms: {list(first[2:])} → tepe {list(peak)} → {list(last[2:])}{tail}")

    for ev in events:
        if prev_t is not None and (ev[0] - prev_t) > 0.1:
            flush((ev[0] - prev_t) * 1000)
            seg = []
        seg.append(ev)
        prev_t = ev[0]
    flush(None)
    return "\n".join(lines)


def save_trace(path, events):
    with open(path, "w") as f:
        f.write("t_ms,pin,r,g,b\n")
        for t, pin, r, g, b in events:
            f.write(f"{t * 1000:.1f},{pin},{r},{g},{b}\n")


@dataclass
class Result:
    name: str
    ok: bool
    detail: str
    events: int = 0
    seconds: float = 0.0


def test_example(cpp, args, build_root, report_dir):
    name = cpp.stem
    started = time.monotonic()
    expect_path = EXPECTATIONS_DIR / f"{name}.json"
    if not expect_path.exists() and not args.trace:
        return Result(name, False, f"beklenti dosyası yok: {expect_path.relative_to(REPO_ROOT)}")
    try:
        spec = json.loads(expect_path.read_text(encoding="utf-8")) if expect_path.exists() else {
            "loop": [{"set": [0, 0, 0], "hold_ms": None}], "loop_repeat": 30}
        plan = build_plan(spec)
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        return Result(name, False, f"beklenti dosyası geçersiz: {exc}")

    tol = {**DEFAULT_TOLERANCE, **spec.get("tolerance", {})}
    try:
        flash = compile_example(cpp, build_root, spec.get("fqbn", args.fqbn), args.arduino_cli)
    except RuntimeError as exc:
        return Result(name, False, str(exc), seconds=time.monotonic() - started)

    attempts = 1 + args.retries
    for attempt in range(1, attempts + 1):
        events, uart = run_in_qemu(flash, plan, spec.get("rgb_pin", DEFAULT_RGB_PIN), args.qemu_bin, args.verbose)
        save_trace(report_dir / f"{name}.trace.csv", events)
        if args.trace:
            print(summarize_trace(events))

        color_err = check_colors(plan, events)
        if color_err:
            detail = f"renk/sıra hatası — {color_err}"
            break  # deterministik: tekrar denemeye gerek yok
        if len(events) < len(plan.events):
            detail = (f"eksik olay: {len(plan.events)} RGB yazımı beklendi, {len(events)} geldi "
                      f"(sıradaki: {plan.events[len(events)].label})")
            if uart:
                detail += "\n    UART son çıktı: " + uart[-500:].decode(errors="replace").strip()
            break
        timing = check_timing(plan, events, tol)
        if not timing:
            return Result(name, True, "", len(events), time.monotonic() - started)
        detail = "zamanlama hatası — " + "; ".join(timing[:5]) + (f" (+{len(timing) - 5} hata)" if len(timing) > 5 else "")
        if attempt < attempts:
            print(f"  [{name}] zamanlama hatası, yeniden deneniyor ({attempt + 1}/{attempts})...")
    return Result(name, False, detail, len(events), time.monotonic() - started)


def write_step_summary(results):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    with open(path, "a", encoding="utf-8") as f:
        f.write("## Örnek proje testleri\n\n| Örnek | Sonuç | RGB yazımı | Süre | Ayrıntı |\n| --- | --- | ---: | ---: | --- |\n")
        for r in results:
            detail = r.detail.splitlines()[0].replace("|", "\\|") if r.detail else ""
            f.write(f"| `{r.name}` | {'GEÇTİ' if r.ok else 'KALDI'} | {r.events} | {r.seconds:.0f} s | {detail} |\n")


def main():
    ap = argparse.ArgumentParser(description="examples/ altındaki örnekleri simülatörde test eder")
    ap.add_argument("examples", nargs="*", help="test edilecek .cpp dosyaları veya isimleri (varsayılan: hepsi)")
    ap.add_argument("--fqbn", default=DEFAULT_FQBN)
    ap.add_argument("--arduino-cli", default=shutil.which("arduino-cli") or "arduino-cli")
    ap.add_argument("--qemu-bin", default=None, help="qemu-system-xtensa yolu (varsayılan: otomatik bul)")
    ap.add_argument("--build-dir", default=None, help="derleme klasörü (varsayılan: geçici)")
    ap.add_argument("--report-dir", default=str(REPO_ROOT / "build" / "example-tests"))
    ap.add_argument("--retries", type=int, default=1, help="yalnızca zamanlama hatalarında yeniden deneme sayısı")
    ap.add_argument("--trace", action="store_true", help="yakalanan RGB izini özetleyerek yazdır")
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()

    if args.examples:
        files = []
        for item in args.examples:
            p = Path(item)
            if not p.exists():
                p = EXAMPLES_DIR / (item if item.endswith(".cpp") else f"{item}.cpp")
            files.append(p.resolve())
    else:
        files = sorted(EXAMPLES_DIR.glob("*.cpp"))
    if not files:
        print("Test edilecek örnek bulunamadı.")
        return 1

    report_dir = Path(args.report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)
    tmp = None
    if args.build_dir:
        build_root = Path(args.build_dir)
        build_root.mkdir(parents=True, exist_ok=True)
    else:
        tmp = tempfile.TemporaryDirectory(prefix="deneyap-examples-")
        build_root = Path(tmp.name)

    results = []
    try:
        for cpp in files:
            print(f"[TEST] {cpp.name}", flush=True)
            res = test_example(cpp, args, build_root, report_dir)
            results.append(res)
            status = "GEÇTİ" if res.ok else "KALDI"
            print(f"  {status} ({res.events} RGB yazımı, {res.seconds:.0f} s)")
            if res.detail:
                print(f"  {res.detail}")
    finally:
        if tmp:
            tmp.cleanup()

    write_step_summary(results)
    failed = [r.name for r in results if not r.ok]
    print(f"\n{len(results) - len(failed)}/{len(results)} örnek geçti." + (f" Kalanlar: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
