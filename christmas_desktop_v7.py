"""无边框透明桌面圣诞树 — Qt 稳定版（Windows / macOS / Linux）。

依赖：pip install PyQt5
运行：python christmas_desktop_v7.py
左键拖动，右键菜单可暂停或退出。
"""
import base64
import math
import random
import sys
from pathlib import Path

from PyQt5.QtCore import Qt, QTimer, QByteArray, QPointF
from PyQt5.QtGui import (QImage, QPainter, QColor, QRadialGradient, QBrush)
from PyQt5.QtWidgets import QApplication, QWidget, QMenu

WIDTH, HEIGHT = 360, 360
TREE_X, TREE_Y = 180, 178
FRAME_MS = 33
FLIGHT_DURATION = 9000
DISEMBARK_DURATION = 1200
WALK_DURATION = 1600
CELEBRATE_DURATION = 4500
BOARD_DURATION = 900
REST_DURATION = 2200
CYCLE_DURATION = (FLIGHT_DURATION + DISEMBARK_DURATION + WALK_DURATION +
                  CELEBRATE_DURATION + BOARD_DURATION + REST_DURATION)
LIGHTS = [(-3, -32), (-16, -13), (16, -3), (-25, 12),
          (1, 9), (26, 23), (-17, 30), (14, 38)]


def radial_image(width, height, cx, cy, radius, stops, ellipse_ry=None):
    """Pre-rendered soft radial sprite; edges are fully transparent."""
    image = QImage(width, height, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    gradient = QRadialGradient(cx, cy, radius)
    for position, color in stops:
        gradient.setColorAt(position, color)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QBrush(gradient))
    if ellipse_ry is None:
        painter.drawEllipse(QPointF(cx, cy), radius, radius)
    else:
        painter.drawEllipse(QPointF(cx, cy), radius, ellipse_ry)
    painter.end()
    return image


class ChristmasWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("雪夜圣诞")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAutoFillBackground(False)
        self.resize(WIDTH, HEIGHT)
        self.move(90, 90)

        self.paused = False
        self.time = 0
        self.flight = 0
        self.drag_pos = None
        self.rng = random.Random(1225)
        self.snow = [[self.rng.uniform(0, WIDTH), self.rng.uniform(0, HEIGHT),
                      self.rng.uniform(.65, 1.9), self.rng.uniform(.4, 1.25),
                      self.rng.uniform(0, math.tau), self.rng.uniform(.5, 1)]
                     for _ in range(78)]

        self.tree_image = self.load_asset("TREE")
        self.santa_image = None  # Santa and sleigh are now fully vector-drawn.
        self.current_sleigh_seated = True
        self.make_sprites()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(FRAME_MS)

    @staticmethod
    def load_asset(name):
        path = Path(__file__).with_name(name.lower() + ".png")
        image = QImage(str(path))
        if image.isNull():
            raise RuntimeError(f"找不到透明素材：{path.name}，请与程序放在同一文件夹")
        return image.convertToFormat(QImage.Format_ARGB32_Premultiplied)

    def make_sprites(self):
        # Dim blue-gray haze, feathered to zero alpha before the window edge.
        self.backdrop = radial_image(WIDTH, HEIGHT, TREE_X, TREE_Y + 8, 150, [
            (0.0, QColor(34, 54, 68, 165)),
            (0.55, QColor(34, 54, 68, 105)),
            (0.85, QColor(34, 54, 68, 35)),
            (1.0, QColor(34, 54, 68, 0)),
        ], ellipse_ry=140)
        # Cyan snow glow around the lower tree, like the reference picture.
        self.aura = radial_image(230, 150, 115, 75, 100, [
            (0.0, QColor(158, 214, 222, 130)),
            (0.5, QColor(126, 193, 204, 75)),
            (1.0, QColor(126, 193, 204, 0)),
        ], ellipse_ry=58)
        self.star_aura = radial_image(76, 76, 38, 38, 34, [
            (0.0, QColor(255, 224, 140, 200)),
            (0.4, QColor(255, 217, 112, 110)),
            (1.0, QColor(255, 217, 112, 0)),
        ])
        self.glow_sprites = []
        for power in (.35, .55, .75, 1.0):
            self.glow_sprites.append(radial_image(32, 32, 16, 16, 15, [
                (0.0, QColor(255, 205, 110, round(150 * power))),
                (0.35, QColor(255, 196, 85, round(80 * power))),
                (1.0, QColor(255, 196, 85, 0)),
            ]))

    def tick(self):
        if not self.paused:
            self.time += FRAME_MS
            self.flight = (self.flight + FRAME_MS) % CYCLE_DURATION
            for flake in self.snow:
                flake[1] += flake[3]
                flake[0] += .16 * math.sin(self.time / 800 + flake[4])
                if flake[1] > HEIGHT + 3:
                    flake[1] = -3
                    flake[0] = self.rng.uniform(0, WIDTH)
                if flake[0] < 0:
                    flake[0] = WIDTH
                elif flake[0] > WIDTH:
                    flake[0] = 0
        self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawImage(0, 0, self.backdrop)
        painter.drawImage(TREE_X - 115, TREE_Y - 24, self.aura)
        painter.drawImage(TREE_X - 38, TREE_Y - 87, self.star_aura)

        phase = self.scene_phase()
        flying = phase == "flight"
        parked = not flying
        if flying:
            angle = -math.pi / 2 + 3 * math.pi * self.flight / FLIGHT_DURATION
            # Decelerate gently during the last half-circle before parking.
            x = TREE_X + math.cos(angle) * 135
            y = TREE_Y - 7 + math.sin(angle) * 74
            front = math.sin(angle) > 0
            if not front:
                self.draw_santa(painter, x, y, angle, .78 + .12 * math.sin(angle), True)
        else:
            x, y = TREE_X + 80, TREE_Y + 62

        painter.drawImage(TREE_X - 70, TREE_Y - 70, self.tree_image)

        for i, (lx, ly) in enumerate(LIGHTS):
            pulse = .5 + .5 * math.sin(self.time * .002 + i * 1.37)
            level = min(3, int(pulse * 4))
            painter.drawImage(round(TREE_X + lx - 16), round(TREE_Y + ly - 16),
                              self.glow_sprites[level])
            r = .8 + pulse * .45
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 240, 181))
            painter.drawEllipse(QPointF(TREE_X + lx, TREE_Y + ly), r, r)

        if flying and front:
            self.draw_santa(painter, x, y, angle, .9 + .12 * math.sin(angle), True)
        elif parked:
            t = self.flight - FLIGHT_DURATION
            # Once Santa steps out, the sleigh stays empty until the next cycle.
            # Keep Santa visibly seated through boarding, rest and the handoff
            # back to the next flight; never flash an empty seat at cycle end.
            seated = phase in ("board", "rest")
            # The parked sleigh has one fixed position for every ground phase.
            park_y = y
            self.draw_santa(painter, x, park_y, math.pi / 2, .96, seated)
            if phase == "disembark":
                progress = min(1.0, t / DISEMBARK_DURATION)
                self.draw_walking_santa(painter, x - 20 - 30 * progress,
                                        y + 22 + 10 * progress, False)
            elif phase in ("walk", "celebrate"):
                elapsed = self.flight - FLIGHT_DURATION - DISEMBARK_DURATION
                progress = min(1.0, elapsed / WALK_DURATION)
                santa_x = x - 50 - 35 * progress
                ground_y = y + 32
                if phase == "walk":
                    ground_y -= 8 * math.sin(progress * math.pi)
                self.draw_walking_santa(painter, santa_x, ground_y,
                                        phase == "celebrate")

        painter.setPen(Qt.NoPen)
        for x, y, radius, _, _, alpha in self.snow:
            if alpha > .72:
                painter.setBrush(QColor(255, 255, 255, round(255 * alpha)))
            else:
                painter.setBrush(QColor(226, 240, 246, round(255 * alpha)))
            painter.drawEllipse(QPointF(x, y), radius, radius)
        painter.end()

    def scene_phase(self):
        t = self.flight
        if t < FLIGHT_DURATION:
            return "flight"
        t -= FLIGHT_DURATION
        if t < DISEMBARK_DURATION:
            return "disembark"
        t -= DISEMBARK_DURATION
        if t < WALK_DURATION:
            return "walk"
        t -= WALK_DURATION
        if t < CELEBRATE_DURATION:
            return "celebrate"
        t -= CELEBRATE_DURATION
        if t < BOARD_DURATION:
            return "board"
        return "rest"

    def draw_walking_santa(self, painter, x, ground_y, celebrate):
        """Standing Santa with a real sack, distinct from the seated sleigh sprite."""
        bob = math.sin(self.time * .006) * 1.2 if celebrate else 0
        wave = math.sin(self.time * .008) * .3 if celebrate else 0
        painter.save()
        painter.translate(x, ground_y + bob)
        painter.setRenderHint(QPainter.Antialiasing)
        # Boots and short legs.
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#302b2b"))
        painter.drawEllipse(-12, -5, 11, 6)
        painter.drawEllipse(3, -5, 11, 6)
        painter.setBrush(QColor("#a51f36"))
        painter.drawRoundedRect(-8, -13, 5, 10, 2, 2)
        painter.drawRoundedRect(4, -13, 5, 10, 2, 2)
        # Soft red coat with cream trim and belt.
        painter.setBrush(QColor("#cf3546"))
        painter.drawRoundedRect(-14, -43, 28, 33, 10, 8)
        painter.setBrush(QColor("#fff3df"))
        painter.drawRoundedRect(-15, -16, 30, 6, 3, 3)
        painter.drawRoundedRect(-3, -42, 6, 27, 3, 3)
        painter.setBrush(QColor("#403333"))
        painter.drawRect(-14, -25, 28, 5)
        painter.setBrush(QColor("#e5b950"))
        painter.drawRoundedRect(-3, -26, 7, 7, 1, 1)
        # Face, nose and a flowing beard.
        painter.setBrush(QColor("#efb994"))
        painter.drawEllipse(-9, -57, 18, 18)
        painter.drawEllipse(5, -49, 5, 5)
        painter.setBrush(QColor("#fff7e9"))
        painter.drawEllipse(-9, -46, 18, 13)
        painter.drawEllipse(-5, -38, 10, 7)
        # Bright, readable eyes, eyebrows, cheeks and a smiling mouth.
        painter.setBrush(QColor("#392a2b"))
        painter.drawEllipse(-5, -52, 3, 4)
        painter.drawEllipse(3, -52, 3, 4)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(-4, -52, 1, 1)
        painter.drawEllipse(4, -52, 1, 1)
        painter.setPen(QColor("#f9f2e5"))
        painter.drawLine(-6, -55, -2, -55)
        painter.drawLine(2, -55, 6, -55)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#e99387"))
        painter.drawEllipse(-8, -47, 4, 3)
        painter.drawEllipse(5, -47, 4, 3)
        painter.setPen(QColor("#8b4b45"))
        painter.drawArc(-2, -47, 5, 4, 200 * 16, 140 * 16)
        # Floppy hat.
        painter.setBrush(QColor("#d72e43"))
        path = [(-10, -55), (-6, -68), (5, -65), (12, -58), (7, -57), (8, -54)]
        painter.drawPolygon(*[QPointF(px, py) for px, py in path])
        painter.setBrush(QColor("#fff5e6"))
        painter.drawRoundedRect(-11, -58, 21, 5, 2.5, 2.5)
        painter.drawEllipse(8, -61, 6, 6)
        # Waving left arm.
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#c92c41"))
        painter.save()
        painter.translate(-10, -37)
        painter.rotate(-25 + wave * 30)
        painter.drawRoundedRect(-13, -4, 17, 8, 4, 4)
        painter.setBrush(QColor("#fff4e4"))
        painter.drawEllipse(-17, -5, 7, 9)
        painter.restore()
        # Right arm and a bulging toy sack held by its gathered neck.
        painter.setBrush(QColor("#c92c41"))
        painter.drawRoundedRect(8, -38, 14, 8, 4, 4)
        painter.setBrush(QColor("#fff4e4"))
        painter.drawEllipse(18, -39, 7, 8)
        painter.setBrush(QColor("#8b6847"))
        painter.drawEllipse(17, -28, 23, 27)
        painter.drawEllipse(20, -34, 10, 10)
        painter.setPen(QColor("#d8ba82"))
        painter.setBrush(Qt.NoBrush)
        painter.drawLine(20, -27, 31, -27)
        painter.restore()

    def draw_empty_sleigh(self, painter, x, y, angle=math.pi/2, scale=.96):
        """The one shared vector sleigh, optionally with a seated Santa."""
        direction = 1 if math.sin(angle) < 0 else -1
        painter.save()
        painter.translate(x, y)
        painter.rotate(-5 * direction * math.cos(angle))
        painter.scale(scale * direction, scale)
        painter.setRenderHint(QPainter.Antialiasing)
        # Two small reindeer remain harnessed to the parked sleigh.
        for rx, ry, size in ((35, -9, .72), (53, -13, .68)):
            painter.save()
            painter.translate(rx, ry)
            painter.scale(size, size)
            painter.setPen(QColor("#654432"))
            painter.setBrush(Qt.NoBrush)
            painter.drawLine(-7, 3, -9, 10)
            painter.drawLine(-9, 10, -6, 12)
            painter.drawLine(3, 3, 5, 10)
            painter.drawLine(5, 10, 8, 11)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#9b6942"))
            painter.drawEllipse(-10, -5, 19, 10)
            painter.drawRoundedRect(3, -11, 8, 13, 3, 3)
            painter.setBrush(QColor("#b27a4c"))
            painter.drawEllipse(6, -14, 10, 7)
            painter.setBrush(QColor("#ec554b"))
            painter.drawEllipse(13, -12, 4, 4)
            painter.setPen(QColor("#d9bc8e"))
            painter.drawLine(9, -13, 7, -19)
            painter.drawLine(7, -18, 4, -20)
            painter.drawLine(10, -13, 14, -19)
            painter.drawLine(13, -18, 16, -20)
            painter.restore()
        painter.setPen(QColor("#cba85e"))
        painter.setBrush(Qt.NoBrush)
        painter.drawLine(-3, -3, 52, -7)
        # Golden runners.
        painter.setPen(QColor("#e9ba52"))
        painter.drawLine(-27, 10, 17, 10)
        painter.drawLine(-17, 5, -17, 10)
        painter.drawLine(9, 5, 9, 10)
        # Curved red sleigh body with a plainly visible empty seat.
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#b6263e"))
        body = [(-27, -7), (-20, 1), (10, -3), (16, -12), (20, -12),
                (19, 1), (12, 6), (-9, 9), (-22, 5)]
        painter.drawPolygon(*[QPointF(px, py) for px, py in body])
        painter.setBrush(QColor("#7d2334"))
        painter.drawRoundedRect(-17, -6, 27, 7, 3, 3)
        if self.current_sleigh_seated:
            # Same seated character in flight, disembark and boarding.
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#8b6847"))
            painter.drawEllipse(-25, -17, 14, 16)
            painter.setBrush(QColor("#d23849"))
            painter.drawRoundedRect(-17, -19, 17, 21, 7, 7)
            painter.setBrush(QColor("#fff5e5"))
            painter.drawRoundedRect(-18, -4, 20, 5, 2, 2)
            painter.setBrush(QColor("#efb994"))
            painter.drawEllipse(-14, -29, 12, 13)
            painter.drawEllipse(-4, -23, 4, 4)
            painter.setBrush(QColor("#fff7e9"))
            painter.drawEllipse(-14, -21, 13, 11)
            painter.setBrush(QColor("#392a2b"))
            painter.drawEllipse(-6, -25, 2, 2)
            painter.setBrush(QColor("#d72e43"))
            painter.drawPolygon(QPointF(-15, -27), QPointF(-10, -40), QPointF(1, -28))
            painter.setBrush(QColor("#fff5e6"))
            painter.drawRoundedRect(-15, -29, 15, 4, 2, 2)
            painter.drawEllipse(-1, -32, 5, 5)
            painter.setBrush(QColor("#c92c41"))
            painter.drawRoundedRect(-4, -17, 14, 6, 3, 3)
            painter.setBrush(QColor("#fff4e4"))
            painter.drawEllipse(7, -21, 6, 7)
        painter.setPen(QColor("#e4b653"))
        painter.drawLine(-25, -6, -20, 1)
        painter.drawLine(-20, 1, 9, -2)
        painter.restore()

    def draw_santa(self, painter, x, y, angle, scale, seated=True):
        self.current_sleigh_seated = seated
        self.draw_empty_sleigh(painter, x, y, angle, scale)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag_pos = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if self.drag_pos is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPos() - self.drag_pos)
            event.accept()

    def mouseReleaseEvent(self, _event):
        self.drag_pos = None

    def mouseDoubleClickEvent(self, event):
        # Keep animation running; double-click must not accidentally pause it.
        self.mousePressEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        pause_action = menu.addAction("暂停 / 继续")
        fly_action = menu.addAction("立即圣诞飞行")
        menu.addSeparator()
        quit_action = menu.addAction("退出")
        chosen = menu.exec_(event.globalPos())
        if chosen == pause_action:
            self.paused = not self.paused
        elif chosen == fly_action:
            self.flight = 0
            self.paused = False
        elif chosen == quit_action:
            QApplication.quit()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    widget = ChristmasWidget()
    widget.show()
    sys.exit(app.exec_())

# ASSET_TREE_BASE64 = '__TREE__'
# ASSET_SANTA_BASE64 = '__SANTA__'
