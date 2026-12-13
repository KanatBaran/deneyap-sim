"""
Etkileşimli Deneyap Kart v2 Type-C (ESP32-S3) görsel bileşeni.

Kartın statik görünümü `images/board.svg` dosyasından (QSvgRenderer) çizilir.
SVG milimetre koordinatlıdır (25.4 x 63.5 mm); canlı öğeler aynı mm uzayında
SVG'nin üzerine QPainter ile bindirilir:
  - Dahili WS2812 RGB LED parlaması (RGBLED / GPIO46), merkez (12.7, 30.0)
  - Tıklanabilir RESET ve BUTON (GPKEY / GPIO0) tuşları
  - GÜÇ LED'i
  - 2 x 16 pin header üzerinde canlı HIGH/LOW göstergesi
"""

# ----- IMPORTS ----- #
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QPainter,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QToolTip, QWidget
# ----- ./IMPORTS ----- #


@dataclass(frozen=True)
class PinDef:
    label: str
    gpio: Optional[int]  # None -> güç / reset pini
    kind: str = "io"     # "io", "pwr", "gnd", "rst"


# Dahili RGB LED'in bağlı olduğu GPIO (header'a çıkmaz).
# Deneyap IDE kart çekirdeğinde RGBLED = SOC_GPIO_PIN_COUNT(49) + 46 = 95 olarak tanımlıdır.
RGBLED_GPIO = 46
# BOOT butonu (GPKEY) GPIO0'a bağlıdır; header'a çıkmaz.
GPKEY_GPIO = 0

# Deneyap Kart v2 Type-C fiziksel pin dizilimi.
# GPIO numaraları fiziksel kart üzerinde pins_arduino.h makroları yazdırılarak doğrulandı.
LEFT_PINS = [
    PinDef("EN", None, "rst"),
    PinDef("A0", 4),
    PinDef("A1", 5),
    PinDef("A2", 6),
    PinDef("A3", 7),
    PinDef("A4", 15),
    PinDef("A5", 16),
    PinDef("A6", 17),
    PinDef("A7", 18),
    PinDef("D15", 8),
    PinDef("D14", 9),
    PinDef("D13", 10),
    PinDef("D12", 11),
    PinDef("BAT", None, "pwr"),
    PinDef("5V", None, "pwr"),
    PinDef("GND", None, "gnd"),
]

RIGHT_PINS = [
    PinDef("GND", None, "gnd"),
    PinDef("D0", 1),
    PinDef("D1", 2),
    PinDef("TX", 43),   # D2
    PinDef("RX", 44),   # D3
    PinDef("D4", 42),
    PinDef("D5", 41),
    PinDef("D6", 40),
    PinDef("D7", 39),
    PinDef("D8", 38),
    PinDef("D9", 48),
    PinDef("SDA", 47),  # D10
    PinDef("SCL", 21),  # D11
    PinDef("3V3", None, "pwr"),
    PinDef("3V3", None, "pwr"),
    PinDef("GND", None, "gnd"),
]

# ----- SVG geometrisi (mm, images/board.svg ile birebir) ----- #
SVG_PATH = Path(__file__).resolve().parent.parent / "images" / "board.svg"
BOARD_W = 25.4
BOARD_H = 63.5

# Parlama ve gölge taşabilsin diye kartın çevresinde boşluk bırakılır
MARGIN = 2.5
CANVAS = QRectF(-MARGIN, -MARGIN, BOARD_W + 2 * MARGIN, BOARD_H + 2 * MARGIN)

PIN_PITCH = 2.54
PIN_Y0 = 5.08
PIN_X_LEFT = 1.27
PIN_X_RIGHT = 24.13
PAD_R = 0.85
HOLE_R = 0.45

RGB_CENTER = QPointF(12.7, 30.0)
RESET_CENTER = QPointF(5.1, 57.4)
GPKEY_CENTER = QPointF(20.1, 57.4)
BTN_CAP_R = 1.15
PWR_LED_CENTER = QPointF(23.4, 56.175)

# Pin header yerleşimi: (pin, ped_x, ped_y, sol_taraf_mı)
PIN_LAYOUT = [
    (pin, x, PIN_Y0 + i * PIN_PITCH, is_left)
    for pins, x, is_left in (
        (LEFT_PINS, PIN_X_LEFT, True),
        (RIGHT_PINS, PIN_X_RIGHT, False),
    )
    for i, pin in enumerate(pins)
]


class BoardWidget(QWidget):
    """SVG tabanlı etkileşimli geliştirme kartı."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(220, 480)
        self.setMouseTracking(True)

        self._svg = QSvgRenderer(str(SVG_PATH), self)
        if not self._svg.isValid():
            raise FileNotFoundError(f"Kart SVG'si yüklenemedi: {SVG_PATH}")
        # SVG her karede yeniden çizilmesin diye widget boyutunda önbelleğe alınır
        self._cache: Optional[QPixmap] = None
        self._cache_key = None

        self.on_boot_pressed = None
        self.on_boot_released = None
        self.on_reset_clicked = None

        self._rgb = (0, 0, 0)
        self._powered = True
        self._boot_down = False
        self._reset_down = False

        # GPIO durumları
        self._in_mask = 0
        self._enable_mask = 0

        # Hitbox'lar (mm); buton gövdeleri SVG'deki 3.8 mm kareler
        self._reset_rect = QRectF(3.2, 55.5, 3.8, 3.8)
        self._boot_rect = QRectF(18.2, 55.5, 3.8, 3.8)
        # Pin kutusu ped'i ve silkscreen etiketini kapsar
        self._pin_rects = [
            (
                QRectF(px - 1.3, py - PIN_PITCH / 2, 3.9, PIN_PITCH)
                if is_left
                else QRectF(px - 2.6, py - PIN_PITCH / 2, 3.9, PIN_PITCH),
                pin,
            )
            for pin, px, py, is_left in PIN_LAYOUT
        ]

    def sizeHint(self) -> QSize:
        return QSize(300, int(300 * CANVAS.height() / CANVAS.width()))

    # ----- Dış API ----- #
    def set_rgb(self, r: int, g: int, b: int):
        self._rgb = (max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)))
        self.update()

    def set_powered(self, on: bool):
        self._powered = bool(on)
        self.update()

    def set_gpio_state(self, out_mask: int, enable_mask: int, in_mask: int):
        self._enable_mask = enable_mask
        self._in_mask = in_mask
        self.update()

    def update_pin(self, pin: int, level: int, is_output: bool):
        bit = 1 << pin
        if level:
            self._in_mask |= bit
        else:
            self._in_mask &= ~bit
        if is_output:
            self._enable_mask |= bit
        else:
            self._enable_mask &= ~bit
        self.update()

    # ----- Koordinat dönüşümü (piksel <-> mm) ----- #
    def _transform(self):
        scale = min(self.width() / CANVAS.width(), self.height() / CANVAS.height())
        ox = (self.width() - CANVAS.width() * scale) / 2.0 - CANVAS.x() * scale
        oy = (self.height() - CANVAS.height() * scale) / 2.0 - CANVAS.y() * scale
        return scale, ox, oy

    def _to_virtual(self, pt: QPointF) -> QPointF:
        scale, ox, oy = self._transform()
        return QPointF((pt.x() - ox) / scale, (pt.y() - oy) / scale)

    # ----- Fare etkileşimi ----- #
    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            event.ignore()
            return
        pt = self._to_virtual(event.position())
        if self._boot_rect.contains(pt):
            self._boot_down = True
            if self.on_boot_pressed:
                self.on_boot_pressed()
            self.update()
            return
        if self._reset_rect.contains(pt):
            self._reset_down = True
            self.update()
            return
        # Etkileşimli bir öğeye denk gelmedi: üst pencereye bırak
        # (fiziksel kart modunda kartı sürüklemek için kullanılır).
        event.ignore()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        if self._boot_down:
            self._boot_down = False
            if self.on_boot_released:
                self.on_boot_released()
            self.update()
        if self._reset_down:
            self._reset_down = False
            pt = self._to_virtual(event.position())
            if self._reset_rect.contains(pt) and self.on_reset_clicked:
                self.on_reset_clicked()
            self.update()

    def mouseMoveEvent(self, event):
        pt = self._to_virtual(event.position())
        gpos = event.globalPosition().toPoint()
        if self._boot_rect.contains(pt):
            self.setCursor(Qt.PointingHandCursor)
            QToolTip.showText(gpos, "BUTON / GPKEY (GPIO0) — Basılı tut")
            return
        if self._reset_rect.contains(pt):
            self.setCursor(Qt.PointingHandCursor)
            QToolTip.showText(gpos, "RESET — Kartı yeniden başlat")
            return
        if QRectF(11.7, 29.0, 2.0, 2.0).adjusted(-0.5, -0.5, 0.5, 0.5).contains(pt):
            self.setCursor(Qt.ArrowCursor)
            r, g, b = self._rgb
            QToolTip.showText(gpos, f"RGB LED (GPIO{RGBLED_GPIO}) — R{r} G{g} B{b}")
            return
        for rect, pin in self._pin_rects:
            if rect.contains(pt):
                self.setCursor(Qt.ArrowCursor)
                if pin.gpio is not None:
                    lvl = "HIGH" if (self._in_mask & (1 << pin.gpio)) else "LOW"
                    direction = "OUT" if (self._enable_mask & (1 << pin.gpio)) else "IN"
                    QToolTip.showText(gpos, f"{pin.label} (GPIO{pin.gpio}) — {direction} {lvl}")
                else:
                    QToolTip.showText(gpos, pin.label)
                return
        self.setCursor(Qt.ArrowCursor)
        QToolTip.hideText()

    # ----- Çizim ----- #
    def _board_pixmap(self, scale: float, ox: float, oy: float) -> QPixmap:
        """Gölge + SVG kartını widget boyutunda (HiDPI uyumlu) önbelleğe alır."""
        dpr = self.devicePixelRatioF()
        key = (self.width(), self.height(), dpr)
        if self._cache is not None and self._cache_key == key:
            return self._cache

        pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.transparent)

        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)
        p.translate(ox, oy)
        p.scale(scale, scale)

        # Yumuşak gölge
        p.setPen(Qt.NoPen)
        for i, alpha in enumerate((28, 36, 48)):
            spread = 0.9 - i * 0.3
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(
                QRectF(0.35 - spread, 0.6 - spread, BOARD_W + 2 * spread, BOARD_H + 2 * spread),
                1.5 + spread, 1.5 + spread,
            )

        self._svg.render(p, QRectF(0, 0, BOARD_W, BOARD_H))
        p.end()

        self._cache, self._cache_key = pm, key
        return pm

    def paintEvent(self, event):
        scale, ox, oy = self._transform()

        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._board_pixmap(scale, ox, oy))

        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.translate(ox, oy)
        painter.scale(scale, scale)

        self._draw_pins(painter)
        self._draw_button(painter, RESET_CENTER, self._reset_down)
        self._draw_button(painter, GPKEY_CENTER, self._boot_down)
        self._draw_pwr_led(painter)
        self._draw_rgb_led(painter)

    def _draw_rgb_led(self, p: QPainter):
        r, g, b = self._rgb
        peak = max(r, g, b)
        if peak == 0:
            return  # Söndüğünde SVG'deki WS2812 görünümü olduğu gibi kalır

        cx, cy = RGB_CENTER.x(), RGB_CENTER.y()
        # İnsan gözü LED parlaklığını logaritmik algılar; tonu tam doygunluğa çıkarıp
        # parlaklığı gamma ile ölçekle.
        level = (peak / 255.0) ** 0.45
        k = 255.0 / peak
        vr, vg, vb = int(r * k), int(g * k), int(b * k)

        # PCB üzerine yayılan dış hale
        glow_r = 2.6 + level * 3.4
        halo = QRadialGradient(RGB_CENTER, glow_r)
        halo.setColorAt(0.0, QColor(vr, vg, vb, int(230 * level)))
        halo.setColorAt(0.45, QColor(vr, vg, vb, int(120 * level)))
        halo.setColorAt(1.0, QColor(vr, vg, vb, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(halo))
        p.drawEllipse(RGB_CENTER, glow_r, glow_r)

        # Paket gövdesi LED rengini hafifçe alır
        tint = 0.35 * level
        p.setBrush(QColor(
            int(245 + (vr - 245) * tint),
            int(245 + (vg - 245) * tint),
            int(242 + (vb - 242) * tint),
        ))
        p.setPen(QPen(QColor(255, 255, 255, 200), 0.12))
        p.drawRoundedRect(QRectF(cx - 1.0, cy - 1.0, 2.0, 2.0), 0.15, 0.15)

        # Sıcak/parlak çekirdekli iç lens
        hot = 0.65 * level
        core = QColor(
            int(vr + (255 - vr) * hot),
            int(vg + (255 - vg) * hot),
            int(vb + (255 - vb) * hot),
        )
        lens = QRadialGradient(RGB_CENTER, 0.75)
        lens.setColorAt(0.0, core)
        lens.setColorAt(0.6, QColor(vr, vg, vb))
        lens.setColorAt(1.0, QColor(int(vr * 0.7), int(vg * 0.7), int(vb * 0.7)))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(lens))
        p.drawRoundedRect(QRectF(cx - 0.65, cy - 0.65, 1.3, 1.3), 0.25, 0.25)

        # Gövdeden taşan yumuşak ön parlama (bloom)
        bloom_r = 1.6 + level * 1.4
        bloom = QRadialGradient(RGB_CENTER, bloom_r)
        bloom.setColorAt(0.0, QColor(255, 255, 255, int(120 * level)))
        bloom.setColorAt(0.4, QColor(vr, vg, vb, int(110 * level)))
        bloom.setColorAt(1.0, QColor(vr, vg, vb, 0))
        p.setBrush(QBrush(bloom))
        p.drawEllipse(RGB_CENTER, bloom_r, bloom_r)

    def _draw_button(self, p: QPainter, center: QPointF, pressed: bool):
        if not pressed:
            return  # Serbest durum SVG'de çizili
        # Basılı kapak: biraz küçülür ve vurgulanır
        p.setPen(QPen(QColor("#0ea5e9"), 0.12))
        p.setBrush(QColor("#38bdf8"))
        p.drawEllipse(center, BTN_CAP_R * 0.9, BTN_CAP_R * 0.9)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 60))
        p.drawEllipse(center, BTN_CAP_R * 0.45, BTN_CAP_R * 0.45)

    def _draw_pwr_led(self, p: QPainter):
        if not self._powered:
            return
        c = PWR_LED_CENTER
        glow = QRadialGradient(c, 1.6)
        glow.setColorAt(0.0, QColor(34, 197, 94, 230))
        glow.setColorAt(1.0, QColor(34, 197, 94, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(glow))
        p.drawEllipse(c, 1.6, 1.6)
        p.setBrush(QColor("#86efac"))
        p.drawRect(QRectF(c.x() - 0.28, c.y() - 0.2, 0.56, 0.4))

    def _draw_pins(self, p: QPainter):
        for pin, px, py, _is_left in PIN_LAYOUT:
            if pin.gpio is None:
                continue
            bit = 1 << pin.gpio
            high = bool(self._in_mask & bit)
            is_out = bool(self._enable_mask & bit)
            c = QPointF(px, py)

            if high:
                color = QColor("#22c55e") if is_out else QColor("#4ade80")
                glow = QRadialGradient(c, PAD_R * 2.0)
                glow.setColorAt(0.0, QColor(color.red(), color.green(), color.blue(), 200))
                glow.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 0))
                p.setPen(Qt.NoPen)
                p.setBrush(QBrush(glow))
                p.drawEllipse(c, PAD_R * 2.0, PAD_R * 2.0)
                p.setBrush(color)
                p.setPen(QPen(QColor("#bbf7d0"), 0.08))
                p.drawEllipse(c, HOLE_R, HOLE_R)
            elif is_out:
                # Çıkış olarak ayarlı ama LOW: ince mavi halka
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor("#38bdf8"), 0.14))
                p.drawEllipse(c, HOLE_R + 0.05, HOLE_R + 0.05)
