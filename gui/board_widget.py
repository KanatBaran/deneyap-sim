"""
Etkileşimli vektörel Deneyap Kart v2 Type-C (ESP32-S3) görsel bileşeni.

Tamamen özgün, telifsiz QPainter vektör çizimidir:
  - Üstte ESP32-S3 modülü ve anten bölgesi
  - Ortada parlayan (glow) dahili WS2812 RGB LED (RGBLED / GPIO46) ve IMU çipi
  - Altta USB Type-C portu, tıklanabilir RESET ve BOOT (GPKEY / GPIO0) butonları
  - Sol ve sağda 16'şar pin header (canlı HIGH/LOW göstergesi)
"""

# ----- IMPORTS ----- #
from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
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

# Sanal koordinat uzayı (orantılı ölçeklenir)
BOARD_W = 240.0
BOARD_H = 540.0
CANVAS_W = 340.0
CANVAS_H = 580.0
BOARD_X = (CANVAS_W - BOARD_W) / 2.0
BOARD_Y = 20.0

# Pin header yerleşimi: (pin, ped_x, ped_y, sol_taraf_mı)
PIN_LAYOUT = [
    (pin, x, BOARD_Y + 46.0 + i * 22.0, is_left)
    for pins, x, is_left in (
        (LEFT_PINS, BOARD_X + 10, True),
        (RIGHT_PINS, BOARD_X + BOARD_W - 10, False),
    )
    for i, pin in enumerate(pins)
]


class BoardWidget(QWidget):
    """Etkileşimli vektörel geliştirme kartı."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(300, 500)
        self.setMouseTracking(True)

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

        # Hitbox'lar (sanal koordinatta); pin kutusu ped'in dış tarafına doğru uzanır
        self._reset_rect = QRectF(BOARD_X + 26, BOARD_Y + BOARD_H - 54, 34, 34)
        self._boot_rect = QRectF(BOARD_X + BOARD_W - 60, BOARD_Y + BOARD_H - 54, 34, 34)
        self._pin_rects = [
            (QRectF(px - 34 if is_left else px - 10, py - 9, 44, 18), pin)
            for pin, px, py, is_left in PIN_LAYOUT
        ]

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

    # ----- Koordinat dönüşümü ----- #
    def _transform(self):
        sx = self.width() / CANVAS_W
        sy = self.height() / CANVAS_H
        scale = min(sx, sy)
        ox = (self.width() - CANVAS_W * scale) / 2.0
        oy = (self.height() - CANVAS_H * scale) / 2.0
        return scale, ox, oy

    def _to_virtual(self, pt: QPointF) -> QPointF:
        scale, ox, oy = self._transform()
        return QPointF((pt.x() - ox) / scale, (pt.y() - oy) / scale)

    # ----- Fare etkileşimi ----- #
    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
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
        if self._boot_rect.contains(pt):
            self.setCursor(Qt.PointingHandCursor)
            QToolTip.showText(event.globalPosition().toPoint(), "BOOT / GPKEY (GPIO0) — Basılı tut")
            return
        if self._reset_rect.contains(pt):
            self.setCursor(Qt.PointingHandCursor)
            QToolTip.showText(event.globalPosition().toPoint(), "RESET — Kartı yeniden başlat")
            return
        for rect, pin in self._pin_rects:
            if rect.contains(pt):
                self.setCursor(Qt.ArrowCursor)
                if pin.gpio is not None:
                    lvl = "HIGH" if (self._in_mask & (1 << pin.gpio)) else "LOW"
                    direction = "OUT" if (self._enable_mask & (1 << pin.gpio)) else "IN"
                    QToolTip.showText(
                        event.globalPosition().toPoint(),
                        f"{pin.label} (GPIO{pin.gpio}) — {direction} {lvl}",
                    )
                else:
                    QToolTip.showText(event.globalPosition().toPoint(), pin.label)
                return
        self.setCursor(Qt.ArrowCursor)

    # ----- Çizim ----- #
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        scale, ox, oy = self._transform()
        painter.translate(ox, oy)
        painter.scale(scale, scale)

        self._draw_pcb(painter)
        self._draw_esp32_module(painter)
        self._draw_connectors(painter)
        self._draw_imu_chip(painter)
        self._draw_rgb_led(painter)
        self._draw_usb_c(painter)
        self._draw_button(painter, self._reset_rect, "RESET", self._reset_down)
        self._draw_button(painter, self._boot_rect, "BOOT", self._boot_down)
        self._draw_pwr_led(painter)
        self._draw_pins(painter)

    def _draw_pcb(self, p: QPainter):
        # Gölge
        shadow = QRectF(BOARD_X + 4, BOARD_Y + 6, BOARD_W, BOARD_H)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 110))
        p.drawRoundedRect(shadow, 10, 10)

        # Kırmızı PCB gövdesi + 4 köşe çentiği
        body = QPainterPath()
        body.addRoundedRect(QRectF(BOARD_X, BOARD_Y, BOARD_W, BOARD_H), 10, 10)

        notch_r = 9.0
        for nx, ny in (
            (BOARD_X, BOARD_Y + 24),
            (BOARD_X + BOARD_W, BOARD_Y + 24),
            (BOARD_X, BOARD_Y + BOARD_H - 22),
            (BOARD_X + BOARD_W, BOARD_Y + BOARD_H - 22),
        ):
            notch = QPainterPath()
            notch.addEllipse(QPointF(nx, ny), notch_r, notch_r)
            body = body.subtracted(notch)

        grad = QLinearGradient(BOARD_X, BOARD_Y, BOARD_X + BOARD_W, BOARD_Y + BOARD_H)
        grad.setColorAt(0.0, QColor("#b91c22"))
        grad.setColorAt(0.5, QColor("#9f151b"))
        grad.setColorAt(1.0, QColor("#7e1015"))
        p.setBrush(QBrush(grad))
        p.setPen(QPen(QColor("#d93b42"), 1.5))
        p.drawPath(body)

        # Özgün silkscreen yazısı (telifsiz)
        p.setPen(QColor(255, 255, 255, 190))
        f = QFont("Monospace", 8, QFont.Bold)
        p.setFont(f)
        p.drawText(
            QRectF(BOARD_X + 24, BOARD_Y + 230, 86, 20),
            Qt.AlignLeft | Qt.AlignVCenter,
            "DENEYAP-SIM",
        )
        f_small = QFont("Monospace", 6)
        p.setFont(f_small)
        p.setPen(QColor(255, 255, 255, 130))
        p.drawText(
            QRectF(BOARD_X + 24, BOARD_Y + 246, 95, 14),
            Qt.AlignLeft | Qt.AlignVCenter,
            "ESP32-S3 v2",
        )

    def _draw_esp32_module(self, p: QPainter):
        mx = BOARD_X + 42
        my = BOARD_Y + 2
        mw = BOARD_W - 84
        mh = 198

        # Siyah PCB taban + üst anten alanı
        p.setPen(QPen(QColor("#22262e"), 1))
        p.setBrush(QColor("#181b20"))
        p.drawRoundedRect(QRectF(mx, my, mw, mh), 4, 4)

        # Anten kıvrımı (dekoratif bakır/altın iz)
        p.setPen(QPen(QColor("#3a404c"), 2))
        p.drawLine(QPointF(mx + 14, my + 24), QPointF(mx + 14, my + 12))
        p.drawLine(QPointF(mx + 14, my + 12), QPointF(mx + mw - 14, my + 12))
        p.drawLine(QPointF(mx + mw - 14, my + 12), QPointF(mx + mw - 14, my + 28))

        # Metalik RF kalkanı
        shield = QRectF(mx + 6, my + 48, mw - 12, mh - 56)
        sg = QLinearGradient(shield.topLeft(), shield.bottomRight())
        sg.setColorAt(0.0, QColor("#cfd4dc"))
        sg.setColorAt(0.5, QColor("#aeb5bf"))
        sg.setColorAt(1.0, QColor("#8f97a3"))
        p.setBrush(QBrush(sg))
        p.setPen(QPen(QColor("#69707a"), 1.2))
        p.drawRoundedRect(shield, 3, 3)

        # Kalkan yazısı
        p.setPen(QColor("#2c323b"))
        p.setFont(QFont("Sans Serif", 10, QFont.Bold))
        p.drawText(shield.adjusted(0, -14, 0, 0), Qt.AlignCenter, "ESP32-S3")
        p.setFont(QFont("Monospace", 7))
        p.drawText(shield.adjusted(0, 14, 0, 0), Qt.AlignCenter, "WROOM-1 · QEMU")

    def _draw_imu_chip(self, p: QPainter):
        rect = QRectF(BOARD_X + BOARD_W - 70, BOARD_Y + 228, 22, 22)
        p.setPen(QPen(QColor("#444"), 1))
        p.setBrush(QColor("#1a1d22"))
        p.drawRoundedRect(rect, 2, 2)

        p.setPen(QColor(255, 255, 255, 190))
        p.setFont(QFont("Monospace", 6, QFont.Bold))
        p.drawText(QRectF(rect.x() - 4, rect.y() - 13, 30, 12), Qt.AlignCenter, "IMU")

    def _draw_rgb_led(self, p: QPainter):
        cx = BOARD_X + BOARD_W / 2.0
        cy = BOARD_Y + 236.0
        r, g, b = self._rgb
        peak = max(r, g, b)

        # Etiket
        p.setPen(QColor(255, 255, 255, 210))
        p.setFont(QFont("Monospace", 7, QFont.Bold))
        p.drawText(QRectF(cx - 20, cy - 26, 40, 13), Qt.AlignCenter, "RGB")

        # İnsan gözü LED parlaklığını logaritmik algılar (örn. 100/255 gerçekte oldukça parlaktır).
        # Rengi canlı tutmak için tonu tam doygunluğa (vr, vg, vb) çıkarıp parlaklığı gamma ile ölçekle.
        level = (peak / 255.0) ** 0.45 if peak > 0 else 0.0
        if peak > 0:
            scale = 255.0 / peak
            vr, vg, vb = int(r * scale), int(g * scale), int(b * scale)

            # Dış hale (PCB üzerine yayılan ışık)
            glow_r = 28.0 + level * 38.0
            halo = QRadialGradient(QPointF(cx, cy), glow_r)
            halo.setColorAt(0.0, QColor(vr, vg, vb, int(235 * level)))
            halo.setColorAt(0.45, QColor(vr, vg, vb, int(135 * level)))
            halo.setColorAt(1.0, QColor(vr, vg, vb, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(halo))
            p.drawEllipse(QPointF(cx, cy), glow_r, glow_r)

        # 5050 beyaz SMD gövde (yanarken hafifçe LED rengini alır)
        body = QRectF(cx - 12, cy - 12, 24, 24)
        if peak > 0:
            tint = 0.25 * level
            body_color = QColor(
                int(238 + (vr - 238) * tint),
                int(241 + (vg - 241) * tint),
                int(245 + (vb - 245) * tint),
            )
        else:
            body_color = QColor("#eef1f5")
        p.setPen(QPen(QColor("#d0d4dc"), 1.2))
        p.setBrush(body_color)
        p.drawRoundedRect(body, 3, 3)

        # İç LED lensi (ortası sıcak/parlak çekirdekli)
        if peak > 0:
            hot = 0.65 * level
            core = QColor(
                int(vr + (255 - vr) * hot),
                int(vg + (255 - vg) * hot),
                int(vb + (255 - vb) * hot),
            )
            rim_k = 0.55 + 0.45 * level
            rim = QColor(int(vr * rim_k), int(vg * rim_k), int(vb * rim_k))
            lens = QRadialGradient(QPointF(cx, cy), 8.5)
            lens.setColorAt(0.0, core)
            lens.setColorAt(0.55, QColor(vr, vg, vb))
            lens.setColorAt(1.0, rim)
            p.setPen(QPen(QColor(vr, vg, vb, 180), 0.9))
            p.setBrush(QBrush(lens))
        else:
            p.setPen(QPen(QColor("#9aa2ae"), 0.8))
            p.setBrush(QColor("#c5cbd4"))
        p.drawEllipse(QPointF(cx, cy), 8.0, 8.0)

        # Gövde kenarına taşan yumuşak ön parlama (bloom)
        if peak > 0:
            bloom_r = 16.0 + level * 14.0
            bloom = QRadialGradient(QPointF(cx, cy), bloom_r)
            bloom.setColorAt(0.0, QColor(255, 255, 255, int(110 * level)))
            bloom.setColorAt(0.4, QColor(vr, vg, vb, int(125 * level)))
            bloom.setColorAt(1.0, QColor(vr, vg, vb, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(bloom))
            p.drawEllipse(QPointF(cx, cy), bloom_r, bloom_r)

    def _draw_connectors(self, p: QPainter):
        # Sol alt: JST-PH batarya konnektörü (beyaz)
        bat = QRectF(BOARD_X + 2, BOARD_Y + 382, 42, 54)
        p.setPen(QPen(QColor("#c8ccd2"), 1.2))
        p.setBrush(QColor("#edeae1"))
        p.drawRoundedRect(bat, 3, 3)
        p.setBrush(QColor("#d4d0c5"))
        p.drawRect(QRectF(bat.x() + 4, bat.y() + 10, 12, 34))

        # Sağ alt: I2C / Qwiic JST-SH konnektörü (beyaz)
        i2c = QRectF(BOARD_X + BOARD_W - 36, BOARD_Y + 392, 34, 44)
        p.setPen(QPen(QColor("#c8ccd2"), 1.2))
        p.setBrush(QColor("#edeae1"))
        p.drawRoundedRect(i2c, 2, 2)
        p.setBrush(QColor("#d4d0c5"))
        p.drawRect(QRectF(i2c.right() - 10, i2c.y() + 8, 8, 28))

    def _draw_usb_c(self, p: QPainter):
        ux = BOARD_X + (BOARD_W - 64) / 2.0
        uy = BOARD_Y + BOARD_H - 48
        rect = QRectF(ux, uy, 64, 58)
        ug = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.top())
        ug.setColorAt(0.0, QColor("#8e959f"))
        ug.setColorAt(0.5, QColor("#d5dbe3"))
        ug.setColorAt(1.0, QColor("#8e959f"))
        p.setBrush(QBrush(ug))
        p.setPen(QPen(QColor("#59606b"), 1.4))
        p.drawRoundedRect(rect, 6, 6)

        # Alt ağız çizgisi
        p.setBrush(QColor("#1e2228"))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(ux + 10, uy + 46, 44, 8), 3, 3)

    def _draw_button(self, p: QPainter, rect: QRectF, label: str, pressed: bool):
        # Etiket
        p.setPen(QColor(255, 255, 255, 210))
        p.setFont(QFont("Monospace", 7, QFont.Bold))
        p.drawText(QRectF(rect.x() - 6, rect.y() - 15, rect.width() + 12, 13), Qt.AlignCenter, label)

        # Metalik çerçeve
        p.setPen(QPen(QColor("#6e7580"), 1.2))
        p.setBrush(QColor("#c8ced6") if not pressed else QColor("#98a0ac"))
        p.drawRoundedRect(rect, 4, 4)

        # Beyaz/vurgulu basma kapağı
        cap_r = 9.5 if not pressed else 8.5
        cap_color = QColor("#38bdf8") if pressed else QColor("#f3f5f8")
        p.setPen(QPen(QColor("#7e8794"), 1.0))
        p.setBrush(cap_color)
        p.drawEllipse(rect.center(), cap_r, cap_r)

    def _draw_pwr_led(self, p: QPainter):
        cx = BOARD_X + BOARD_W - 18
        cy = BOARD_Y + BOARD_H - 74
        p.setPen(QColor(255, 255, 255, 190))
        p.setFont(QFont("Monospace", 6, QFont.Bold))
        p.drawText(QRectF(cx - 14, cy + 5, 28, 12), Qt.AlignCenter, "PWR")

        if self._powered:
            rad = QRadialGradient(QPointF(cx, cy), 10)
            rad.setColorAt(0.0, QColor(34, 197, 94, 220))
            rad.setColorAt(1.0, QColor(34, 197, 94, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(rad))
            p.drawEllipse(QPointF(cx, cy), 10, 10)
            p.setBrush(QColor("#22c55e"))
        else:
            p.setBrush(QColor("#3f4550"))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(cx, cy), 3.5, 3.5)

    def _draw_pins(self, p: QPainter):
        p.setFont(QFont("Monospace", 7, QFont.Bold))
        for pin, px, py, is_left in PIN_LAYOUT:
            self._draw_single_pin(p, px, py, pin, is_left)

    def _draw_single_pin(self, p: QPainter, px: float, py: float, pin: PinDef, is_left: bool):
        # Altın/gümüş lehim pedi
        p.setPen(QPen(QColor("#d4af37"), 1.4))
        p.setBrush(QColor("#2c3038"))
        p.drawEllipse(QPointF(px, py), 5.0, 5.0)

        # Canlı durum göstergesi (pinin dış tarafında)
        dot_x = px - 20 if is_left else px + 20
        if pin.gpio is not None:
            bit = 1 << pin.gpio
            high = bool(self._in_mask & bit)
            is_out = bool(self._enable_mask & bit)

            if high:
                color = QColor("#22c55e") if is_out else QColor("#4ade80")
            else:
                color = QColor("#334155")

            p.setPen(QPen(QColor("#64748b"), 0.8))
            p.setBrush(color)
            p.drawEllipse(QPointF(dot_x, py), 4.2, 4.2)
        else:
            color = QColor("#ef4444") if pin.kind == "pwr" else QColor("#64748b")
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            p.drawEllipse(QPointF(dot_x, py), 3.0, 3.0)

        # Pin etiketi (dış kenarda okunaklı)
        p.setPen(QColor("#e2e8f0"))
        if is_left:
            p.drawText(QRectF(dot_x - 36, py - 8, 28, 16), Qt.AlignRight | Qt.AlignVCenter, pin.label)
        else:
            p.drawText(QRectF(dot_x + 8, py - 8, 32, 16), Qt.AlignLeft | Qt.AlignVCenter, pin.label)
