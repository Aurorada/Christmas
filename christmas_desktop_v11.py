import base64
import math
import random
import sys
from pathlib import Path

from PyQt5.QtCore import Qt, QTimer, QByteArray, QPointF, QRectF
from PyQt5.QtGui import (QImage, QPainter, QColor, QRadialGradient, QBrush, QFont,
                         QFontDatabase, QPainterPath)
from PyQt5.QtWidgets import (QApplication, QWidget, QMenu, QDialog, QVBoxLayout,
                             QLabel, QPushButton, QGraphicsDropShadowEffect)

WIDTH, HEIGHT = 360, 360
TREE_X, TREE_Y = 180, 178
FRAME_MS = 33
FLIGHT_DURATION = 9000
DISEMBARK_DURATION = 1200
WALK_DURATION = 1600
CELEBRATE_DURATION = 4500
BOARD_DURATION = 200
DEPARTURE_DURATION = 4500
REST_DURATION = 0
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


class ChristmasGreeting(QDialog):
    """Frameless rounded greeting card, drawn entirely by the application."""
    def __init__(self, parent):
        super().__init__(parent, Qt.FramelessWindowHint | Qt.Dialog)
        self.setWindowTitle("圣诞祝福")
        self.setModal(True)
        self.setFixedSize(420, 260)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.drag_pos = None
        self.close_rect = QRectF(375, 25, 22, 22)
        self.button_rect = QRectF(145, 196, 130, 36)
        self.button_hover = False
        self.setMouseTracking(True)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        # Soft shadow is painted manually so it follows the rounded card.
        for inset, alpha in ((17, 7), (15, 12), (13, 18)):
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(25, 30, 32, alpha))
            painter.drawRoundedRect(inset, inset + 3, self.width()-inset*2,
                                    self.height()-inset*2-3, 20, 20)
        card = QRectF(16, 14, 388, 226)
        painter.setPen(QColor("#ddc794"))
        painter.setBrush(QColor("#fffaf0"))
        painter.drawRoundedRect(card, 17, 17)
        # Fine inner gold line and subtle festive decorations.
        painter.setPen(QColor("#eee3c9"))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(card.adjusted(5, 5, -5, -5), 13, 13)
        painter.setPen(QColor("#bda56f"))
        painter.setFont(QFont("Microsoft YaHei", 17))
        painter.drawText(QRectF(30, 29, 360, 32), Qt.AlignCenter, "❄   ✦   ❄")
        # A small hand-drawn close icon rather than a native title bar.
        painter.setPen(QColor("#aa9270"))
        painter.drawLine(381, 31, 389, 39)
        painter.drawLine(389, 31, 381, 39)
        title = QFont("Caladea", 27, QFont.Bold)
        title.setItalic(True)
        painter.setFont(title)
        painter.setPen(QColor("#b52238"))
        painter.drawText(QRectF(26, 78, 368, 60), Qt.AlignCenter, "Marry Christmas!")
        painter.setFont(QFont("Microsoft YaHei", 10))
        painter.setPen(QColor("#796952"))
        painter.drawText(QRectF(26, 142, 368, 28), Qt.AlignCenter,
                         "愿每一份心意，都温暖抵达")
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#bd3549" if self.button_hover else "#a92539"))
        painter.drawRoundedRect(self.button_rect, 17, 17)
        painter.setPen(QColor("#fffaf0"))
        painter.setFont(QFont("Microsoft YaHei", 10))
        painter.drawText(self.button_rect, Qt.AlignCenter, "收下祝福")
        painter.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self.button_rect.contains(event.pos()) or self.close_rect.contains(event.pos()):
                self.accept()
                return
            self.drag_pos = event.globalPos() - self.pos()

    def mouseMoveEvent(self, event):
        hover = self.button_rect.contains(event.pos())
        if hover != self.button_hover:
            self.button_hover = hover
            self.update()
        if self.drag_pos is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPos() - self.drag_pos)

    def mouseReleaseEvent(self, _event):
        self.drag_pos = None

    def leaveEvent(self, _event):
        self.button_hover = False
        self.update()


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
        self.last_tick = None
        self.drag_pos = None
        self.gift_opened = False
        self.gift_rect = QRectF()
        self.bag_rect = QRectF()
        self.gift_started = None
        self.departure_started = None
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
        from PyQt5.QtCore import QElapsedTimer
        if self.last_tick is None:
            self.last_tick = QElapsedTimer()
            self.last_tick.start()
        # Use real elapsed time so rendering hiccups don't slow or jump animation.
        dt = min(50, max(1, self.last_tick.restart()))
        if not self.paused:
            self.time += dt
            self.flight += dt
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
        if phase == "celebrate" and not self.gift_opened:
            # Wait for the user's gift interaction instead of leaving too soon.
            self.flight = FLIGHT_DURATION + DISEMBARK_DURATION + WALK_DURATION
        departing = self.departure_started is not None
        angle = math.pi / 2
        if departing:
            progress = min(1.0, max(0.0, (self.time - self.departure_started) / DEPARTURE_DURATION))
            # Smooth, continuous lift-off that starts moving immediately, then
            # climbs clearly up and to the left (the parked sleigh faces left),
            # shrinks, and fades out.
            smooth = progress * progress * (3 - 2 * progress)
            travel = .35 * progress + .65 * smooth
            x = TREE_X - 150 * travel
            y = TREE_Y + 67 - 205 * travel
            depart_scale = .90 * (1.0 - .90 * travel)
            # Keep the sleigh fully opaque while it visibly moves away, then
            # dissolve it over the last part of the flight.
            fade = max(0.0, (progress - .55) / .45)
            depart_opacity = 1.0 - fade * fade * (3 - 2 * fade)
            # Keep the exact parked heading so the sleigh never flips sideways.
            depart_angle = math.pi / 2

        flying = phase == "flight" and not departing
        parked = not flying and not departing
        # The parking position must never overwrite the departure trajectory.
        if not departing:
            if flying:
                angle = -math.pi / 2 + 3 * math.pi * self.flight / FLIGHT_DURATION
                # Decelerate gently during the last half-circle before parking.
                x = TREE_X + math.cos(angle) * 135
                y = TREE_Y - 7 + math.sin(angle) * 74
                front = math.sin(angle) > 0
                if not front:
                    self.draw_santa(painter, x, y, angle, .78 + .12 * math.sin(angle), True,
                                smooth_heading=True)
            else:
                # Exact final orbit position: no independent parking transform.
                x = TREE_X
                y = TREE_Y - 7 + 74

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
            self.draw_santa(painter, x, y, angle, .9 + .12 * math.sin(angle), True,
                            smooth_heading=True)
        elif parked:
            t = self.flight - FLIGHT_DURATION
            # Once Santa steps out, the sleigh stays empty until the next cycle.
            # Keep Santa visibly seated through boarding, rest and the handoff
            # back to the next flight; never flash an empty seat at cycle end.
            seated = phase in ("board", "departing")
            # The parked sleigh has one fixed position for every ground phase.
            park_y = y
            # Inherit the final flight frame exactly, including direction,
            # foreground scale and zero bank. Parking never flips the sleigh.
            self.draw_santa(painter, x, park_y, math.pi / 2, .90, seated,
                            smooth_heading=True)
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
                if phase == "celebrate":
                    self.draw_gift_interaction(painter, santa_x, ground_y)
            else:
                self.bag_rect = QRectF()
                self.gift_rect = QRectF()
        elif departing:
            # No ground interaction is possible while the sleigh flies away.
            self.bag_rect = QRectF()
            self.gift_rect = QRectF()
            painter.save()
            painter.setOpacity(depart_opacity)
            self.draw_santa(painter, x, y, depart_angle, depart_scale,
                            True, smooth_heading=True)
            painter.restore()

        painter.setPen(Qt.NoPen)
        for x, y, radius, _, _, alpha in self.snow:
            if alpha > .72:
                painter.setBrush(QColor(255, 255, 255, round(255 * alpha)))
            else:
                painter.setBrush(QColor(226, 240, 246, round(255 * alpha)))
            painter.drawEllipse(QPointF(x, y), radius, radius)
        painter.end()

    def reset_gift(self):
        self.gift_opened = False
        self.gift_started = None
        self.gift_rect = QRectF()
        self.bag_rect = QRectF()

    def draw_gift_interaction(self, painter, santa_x, ground_y):
        self.bag_rect = QRectF(santa_x + 12, ground_y - 39, 36, 37)
        if self.gift_started is not None:
            age = self.time - self.gift_started
            progress = min(1.0, age / 700)
            ease = 1 - (1 - progress) ** 3
            gx = santa_x + 26
            gy = ground_y - 22 - 57 * ease
            self.gift_rect = QRectF(gx - 14, gy - 12, 30, 28)
            painter.save()
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#f6f0de"))
            painter.setFont(QFont("Microsoft YaHei", 8))
            painter.drawText(QRectF(santa_x - 52, ground_y - 92, 104, 18),
                             Qt.AlignCenter, "点击礼物！")
            painter.translate(gx, gy)
            painter.rotate(math.sin(age * .006) * 5)
            painter.setBrush(QColor("#e8b74f"))
            painter.drawRoundedRect(-13, -10, 26, 23, 3, 3)
            painter.setBrush(QColor("#c82f47"))
            painter.drawRect(-2, -10, 5, 23)
            painter.drawRoundedRect(-15, -13, 30, 5, 2, 2)
            painter.setPen(QColor("#d33148"))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(-9, -19, 9, 8)
            painter.drawEllipse(1, -19, 9, 8)
            painter.restore()
        else:
            self.gift_rect = QRectF()
            painter.save()
            pulse = .5 + .5 * math.sin(self.time * .006)
            painter.setPen(QColor(255, 231, 164, round(160 + pulse * 90)))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(self.bag_rect, 8, 8)
            painter.setPen(QColor("#fff2c6"))
            painter.setFont(QFont("Microsoft YaHei", 8))
            painter.drawText(QRectF(santa_x - 50, ground_y - 94, 108, 18),
                             Qt.AlignCenter, "点一下礼物袋")
            painter.restore()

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
        return "departing"

    def is_departing(self):
        return self.departure_started is not None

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

    def draw_empty_sleigh(self, painter, x, y, angle=math.pi/2, scale=.96,
                          smooth_heading=False):
        """The one shared vector sleigh, optionally with a seated Santa."""
        if smooth_heading:
            # A gentle pseudo-3D yaw: foreshortening has a thick lower bound,
            # while the sleigh's side, seat depth and bank remain visible.
            progress = max(0.0, min(1.0, self.flight / FLIGHT_DURATION))
            heading = max(-1.0, min(1.0, -math.sin(angle)))
            # During the last quarter orbit, ease continuously into the exact
            # parked heading (right-facing), instead of arriving backwards.
            facing = 1.0 if heading >= 0 else -1.0
            horizontal_scale = .58 + .42 * abs(heading)
            bank = 3.5 * math.cos(angle) * abs(heading)
            # Fade the bank before touchdown to keep the parked pose identical.
            bank *= min(1.0, (1.0 - progress) / .15)
            depth = (1.0 - abs(heading)) * facing
        else:
            facing = 1.0
            horizontal_scale = 1.0
            bank = 0.0
            depth = 0.0
        painter.save()
        painter.translate(x, y)
        painter.rotate(bank)
        painter.scale(scale * facing, scale)
        # Thickness transform is kept separate from the left/right facing.
        painter.scale(horizontal_scale, 1.0)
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
        # Extruded body depth: visible even when the sleigh turns side-on.
        if smooth_heading:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor("#672538"))
            painter.drawPolygon(QPointF(-27, -7), QPointF(-27, 2),
                                QPointF(-22, 10), QPointF(-22, 5))
            painter.setBrush(QColor("#793145"))
            painter.drawRoundedRect(-23, -5, 34, 12, 4, 4)
            painter.setPen(QColor("#b88b43"))
            painter.drawLine(-23, 13, 15, 13)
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
            # Side contour, ear and nose give Santa actual facial volume.
            painter.setBrush(QColor("#d6977c"))
            painter.drawEllipse(-14, -25, 3, 5)
            painter.setBrush(QColor("#efb994"))
            painter.drawEllipse(-4, -24, 4, 4)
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

    def draw_santa(self, painter, x, y, angle, scale, seated=True,
                   smooth_heading=False):
        self.current_sleigh_seated = seated
        self.draw_empty_sleigh(painter, x, y, angle, scale, smooth_heading)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self.gift_rect.contains(event.pos()):
                self.gift_rect = QRectF()
                self.gift_opened = True
                greeting = ChristmasGreeting(self)
                greeting.exec_()
                # 用户关闭祝福后，经过短暂返程立即开始独立离场。
                self.flight = CYCLE_DURATION - BOARD_DURATION
                self.departure_started = self.time + BOARD_DURATION
                return
            if self.bag_rect.contains(event.pos()) and self.gift_started is None:
                self.gift_started = self.time
                self.update()
                return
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
            self.departure_started = None
            self.reset_gift()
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
