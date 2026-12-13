"""
"Fiziksel kart" modu.

Simülatör arayüzünün tamamı (üst çubuk, mod rozeti, Flash Yükle butonu, pencere
çerçevesi) gizlenir; masaüstünde yalnızca şeffaf arka plan üzerinde kartın kendisi
kalır. Böylece ekranda gerçekten fiziksel bir kart duruyormuş hissi verilir.

Kontroller:
  - Kartın boş bir yerinden sürükle  -> kartı taşı
  - Ctrl + fare tekerleği           -> kartı büyüt / küçült
  - Esc veya sağ tık menüsü         -> normal moda dön
"""

# ----- IMPORTS ----- #
from PySide6.QtCore import QPointF, QSize, Qt, Signal
from PySide6.QtGui import QAction, QColor, QIcon, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import QMenu, QVBoxLayout, QWidget

from gui.board_widget import CANVAS
# ----- ./IMPORTS ----- #

MENU_STYLESHEET = """
QMenu {
    background-color: #161b24;
    color: #e2e8f0;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 4px;
}
QMenu::item { padding: 6px 18px; border-radius: 4px; }
QMenu::item:selected { background-color: #2c3648; }
QMenu::separator { height: 1px; background: #334155; margin: 4px 6px; }
"""


def make_eye_icon(size: int = 64, color: str = "#e2e8f0") -> QIcon:
    """Harici dosya gerektirmeden QPainter ile çizilmiş göz ikonu."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    s = size / 24.0  # 24x24 tasarım ızgarası
    p.scale(s, s)

    # Badem şeklinde göz kapağı
    lid = QPainterPath()
    lid.moveTo(2.0, 12.0)
    lid.quadTo(12.0, 2.5, 22.0, 12.0)
    lid.quadTo(12.0, 21.5, 2.0, 12.0)
    lid.closeSubpath()
    p.setPen(QPen(QColor(color), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    p.drawPath(lid)

    # İris + göz bebeği + parıltı
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(QPointF(12.0, 12.0), 3.6, 3.6)
    p.setBrush(QColor("#0f1218"))
    p.drawEllipse(QPointF(12.0, 12.0), 1.5, 1.5)
    p.setBrush(QColor(color))
    p.drawEllipse(QPointF(13.2, 10.8), 0.7, 0.7)
    p.end()
    return QIcon(pm)


class PhysicalBoardWindow(QWidget):
    """Çerçevesiz, arka planı şeffaf, yalnızca kartı gösteren pencere."""

    exit_requested = Signal()   # Normal moda dön
    quit_requested = Signal()   # Uygulamayı kapat

    def __init__(self):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.setWindowTitle("Deneyap Kart")
        self.setWindowIcon(make_eye_icon())
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAutoFillBackground(False)

        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._board = None
        self._drag_offset = None
        self._closing_from_app = False

        QShortcut(QKeySequence(Qt.Key_Escape), self, activated=self.exit_requested.emit)

    # ----- Kart yerleştirme ----- #
    def attach_board(self, board: QWidget, global_rect):
        """Kart widget'ını bu pencereye taşır; kartın ekrandaki yerini korur."""
        self._board = board
        self._lay.addWidget(board)
        # Pencereyi kartın en-boy oranına oturt: etrafında tıklanabilir boş alan kalmasın
        h = max(board.minimumHeight(), global_rect.height())
        w = round(h * CANVAS.width() / CANVAS.height())
        cx = global_rect.center().x()
        self.setGeometry(cx - w // 2, global_rect.top(), w, h)
        board.show()

    def detach_board(self) -> QWidget:
        board, self._board = self._board, None
        if board is not None:
            self._lay.removeWidget(board)
        return board

    # ----- Taşıma ----- #
    # BoardWidget, buton/pin dışındaki tıklamaları yok sayar; olay buraya ulaşır.
    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        handle = self.windowHandle()
        # Wayland'de manuel taşıma çalışmaz; pencere yöneticisine devret.
        if handle is not None and handle.startSystemMove():
            return
        self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None

    # ----- Ctrl + tekerlek ile ölçekleme ----- #
    def wheelEvent(self, event):
        if not (event.modifiers() & Qt.ControlModifier):
            return
        factor = 1.1 if event.angleDelta().y() > 0 else 1 / 1.1
        geo = self.geometry()
        min_h = self._board.minimumHeight() if self._board else 300
        h = int(max(min_h, min(geo.height() * factor, 3000)))
        w = round(h * CANVAS.width() / CANVAS.height())
        c = geo.center()
        self.setGeometry(c.x() - w // 2, c.y() - h // 2, w, h)

    # ----- Sağ tık menüsü ----- #
    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.setStyleSheet(MENU_STYLESHEET)

        back = QAction(make_eye_icon(), "Simülatör arayüzüne dön  (Esc)", menu)
        back.triggered.connect(self.exit_requested.emit)
        menu.addAction(back)

        on_top = QAction("Her zaman üstte", menu, checkable=True)
        on_top.setChecked(bool(self.windowFlags() & Qt.WindowStaysOnTopHint))
        on_top.toggled.connect(self._set_on_top)
        menu.addAction(on_top)

        menu.addSeparator()
        quit_act = QAction("Kapat", menu)
        quit_act.triggered.connect(self.quit_requested.emit)
        menu.addAction(quit_act)

        menu.exec(event.globalPos())

    def _set_on_top(self, on: bool):
        geo = self.geometry()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
        self.setGeometry(geo)
        self.show()  # Bayrak değişince pencere yeniden oluşturulur

    def sizeHint(self) -> QSize:
        return QSize(300, round(300 * CANVAS.height() / CANVAS.width()))

    # Alt+F4 vb. ile kapatılırsa uygulama da kapansın (ana pencere gizli durumda).
    def close_from_app(self):
        self._closing_from_app = True
        self.close()

    def closeEvent(self, event):
        if not self._closing_from_app:
            event.ignore()
            self.quit_requested.emit()
            return
        event.accept()
