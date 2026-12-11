"""雪夜圣诞 v12 —— 真三维几何渲染的桌面挂件。

与 v11 的差别：圣诞老人、雪橇、驯鹿不再是平面矢量拼贴，而是由曲面网格构成
的三维实体，经透视投影、逐面环绕光照、高光、背面剔除与深度排序绘制在透明
窗口上。绕树飞行是真正的三维圆轨道，机头朝向由轨道切线连续求出，因此不会
出现"强制镜像翻转"。

所有模型在局部坐标里建模：x 向前、y 向上、z 向右。
"""

import math
import random
import sys
from pathlib import Path

from PyQt5.QtCore import Qt, QTimer, QPointF, QRectF
from PyQt5.QtGui import (QImage, QPainter, QColor, QRadialGradient, QBrush,
                         QFont, QPolygonF)
from PyQt5.QtWidgets import QApplication, QWidget, QMenu, QDialog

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
# 下车后的时序：先转身到正前方，再挥手，挥手满 2 秒才提示点击礼物袋。
TURN_DURATION = 520        # 从侧身转向正前方的过渡时长
WAVE_HINT_DELAY = 2000     # 开始挥手后多久才出现“点一下礼物袋”
TURN_STEPS = 10            # 转身插值量化为有限档位（预热用，避免逐帧建网格）
CYCLE_DURATION = (FLIGHT_DURATION + DISEMBARK_DURATION + WALK_DURATION +
                  CELEBRATE_DURATION + BOARD_DURATION + REST_DURATION)
LIGHTS = [(-3, -32), (-16, -13), (16, -3), (-25, 12),
          (1, 9), (26, 23), (-17, 30), (14, 38)]

# 轨道：屏幕上 135 x 74 的椭圆，三维里是一段倾斜的圆，深度决定远近与遮挡。
ORBIT_RX, ORBIT_RY, ORBIT_DZ = 135.0, 74.0, 46.0
PARK_X, PARK_Y, PARK_Z = 0.0, -74.0, 46.0
# 坐姿头部绕这个点转向观众（头部中心）。
HEAD_PIVOT = (-10.6, 19.4, 0.0)
# 坐姿头部的两个朝向：
#   HEAD_TURN_VIEWER  —— 回头看镜头（停车、上车时用，有交流感）
#   HEAD_TURN_FORWARD —— 脸朝车头（飞行时用，像开车一样看行进方向）
# 头原本就朝 +x，所以“朝行进方向”就是不转。
HEAD_TURN_VIEWER = math.pi / 2 - .20
HEAD_TURN_FORWARD = 0.0
# 离场时头从“看镜头”转到“看前方”的过渡时长。
HEAD_TURN_MS = 600.0
# 过渡用多少个预先构建的变体（不能逐帧建网格，否则会卡）。
HEAD_TURN_STEPS = 4

# 模型的脸朝 +x。绕 y 轴旋转时，+x 会映射到屏幕方向 (cos yaw, 0, -sin yaw)：
#   yaw = 0        → 面朝屏幕右侧
#   yaw = pi       → 面朝屏幕左侧（车头朝左，与向左飞离一致）
# 停车保持 yaw = pi：雪橇侧向、车头朝左。圣诞老人的脸不靠整体旋转去修正，
# 而是在建模时把头单独转向观众（见 build_santa_seated）。
PARK_YAW = math.pi
# 挥手时必须精确正对观众：yaw = -pi/2 时脸朝向 (0,0,+1)，
# 就是屏幕正前方。之前这里多减了 0.40（约 23°），于是脸一直微微偏左。
WAVE_YAW = -math.pi / 2
# 走路是向左行进，所以保持侧向。
WALK_YAW = math.pi
STAND_SCALE = 1.32
# 站立姿态只用有限的几帧：步行 4 个相位、挥手幅摆若干档。
# 屏幕上的圣诞老人只有四十多像素高，没必要逐帧重建几何。
WALK_PHASES = 4
# 挥手时手臂保持举起，靠前臂绕肘部钟摆式摆动来表现“挥手”，
# 因此只需要摇摆档位，不再需要多档抬起高度。
WAVE_RAISE = 1.0
SWING_STEPS = 13           # 奇数，保证包含正中位置
SWING_RAD = .62            # 前臂摆动的半角（约 35°）
SWING_SPEED = .0062        # 摆动角速度（周期约 1 秒，比原来自然）
# 驯鹿奔跑：步幅、速度、以及预先构建多少个相位变体。
# 每一档只是一组小网格，缓存成本很低；不能逐帧建。
REINDEER_LEG_SWING = .68   # 大腿前后摆动的半角（约 39°），太小看不出在跑
GAIT_STEPS = 16            # 一个完整步态周期分成 16 档（33ms 下约每 1.5 帧换一档，看不出版顿）
GAIT_SPEED = .0135         # 步频（相位/毫秒），与四腿快步相匹配
# 站立圣诞老人手持礼物袋的局部坐标（袋身中心）与命中框尺寸。
# 命中框不再靠手工偏移，而是把这个点投影到屏幕后再套框，
# 否则换个朝向就会出现“点的地方没有礼物袋”。
BAG_LOCAL = (9.0, 10.6, 8.6)
BAG_HIT = (32.0, 36.0)
# 站立圣诞老人离屏图里的错点：模型原点（脚下）落在画布的这个像素。
SANTA_ANCHOR = (64, 106)

RED = "#c62b3d"
RED_DEEP = "#a8232f"
RED_IN = "#7d1d2a"
CREAM = "#fbf1e0"
SKIN = "#efb894"
BROWN = "#8b6847"
GOLD = "#e8b74f"
NIGHT = "#4a2f22"
EYE = "#2b2020"


# --------------------------------------------------------------------------
# 三维基础
# --------------------------------------------------------------------------

def norm3(v):
    length = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if length < 1e-9:
        return None
    return (v[0] / length, v[1] / length, v[2] / length)


def newell(pts):
    """Newell 法求多边形法线，对四边形与退化三角形都稳定。"""
    nx = ny = nz = 0.0
    count = len(pts)
    for i in range(count):
        x0, y0, z0 = pts[i]
        x1, y1, z1 = pts[(i + 1) % count]
        nx += (y0 - y1) * (z0 + z1)
        ny += (z0 - z1) * (x0 + x1)
        nz += (x0 - x1) * (y0 + y1)
    return norm3((nx, ny, nz))


LIGHT_DIR = norm3((-0.40, 0.74, 0.54))
SPEC_DIR = norm3((-0.26, 0.94, 0.22))
# 网格精度系数：模型在屏幕上很小，降到 0.65 肉眼无差别，多边形数量减半。
LOD = 0.65
# 飞行中的雪橇用更粗的网格（它一直在动，细节根本看不清）。
FLYING_MESH = True


def shade(base, normal, spec=0.0):
    """环绕光照 + 高光。

    环绕项让背光面保留轮廓信息，不至于糊成死黑；高光给金属件和皮革真三维
    的质感。这正是平面拼贴做不到的部分。
    """
    lam = (normal[0] * LIGHT_DIR[0] + normal[1] * LIGHT_DIR[1] +
           normal[2] * LIGHT_DIR[2])
    wrap = max(0.0, min(1.0, (lam + 0.40) / 1.40))
    lit = 0.54 + 0.58 * wrap
    cold = (1.0 - wrap) * 24.0
    r = base.red() * lit + cold * .45
    g = base.green() * lit + cold * .70
    b = base.blue() * lit + cold * 1.45
    if spec > 0.0:
        sp = (normal[0] * SPEC_DIR[0] + normal[1] * SPEC_DIR[1] +
              normal[2] * SPEC_DIR[2])
        if sp > 0.0:
            hi = (sp ** 20) * spec * 215.0
            r += hi
            g += hi * .96
            b += hi * .78
    return QColor(min(255, int(r)), min(255, int(g)), min(255, int(b)))


class Mesh:
    """一组朝外的多边形面。基色与法线保留，便于日后重新光照。"""

    def __init__(self):
        self.faces = []

    def add(self, pts, color, spec=0.0):
        if len(pts) < 3:
            return
        n = newell(pts)
        if n is None:
            return
        base = color if isinstance(color, QColor) else QColor(color)
        self.faces.append((tuple(pts), base, spec, n))

    def quad(self, a, b, c, d, color, spec=0.0):
        self.add((a, b, c, d), color, spec)

    def tri(self, a, b, c, color, spec=0.0):
        self.add((a, b, c), color, spec)

    def rotate_y(self, angle, pivot):
        """绕竖直轴旋转（用于把头部转向观众）；法线同步旋转。"""
        ca, sa = math.cos(angle), math.sin(angle)
        px, py, pz = pivot
        out = []
        for pts, base, spec, n in self.faces:
            moved = []
            for vx, vy, vz in pts:
                dx, dz = vx - px, vz - pz
                moved.append((px + dx * ca + dz * sa, vy,
                              pz - dx * sa + dz * ca))
            nx = n[0] * ca + n[2] * sa
            nz = -n[0] * sa + n[2] * ca
            out.append((tuple(moved), base, spec, (nx, n[1], nz)))
        self.faces = out
        self._baked = None

    def merge(self, other):
        self.faces.extend(other.faces)
        self._baked = None

    def baked(self):
        """渲染用的面表：(顶点, 光照后的颜色, 法线, 重心)。结果会缓存。"""
        cached = getattr(self, "_baked", None)
        if cached is not None:
            return cached
        result = []
        for pts, base, spec, n in self.faces:
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            cz = sum(p[2] for p in pts) / len(pts)
            result.append((pts, shade(base, n, spec), n, (cx, cy, cz)))
        self._baked = result
        return result


def ellipsoid(mesh, center, rx, ry, rz, color, seg=14, ring=9, spec=0.0,
              flatten=None):
    """经纬球面：seg 经线数，ring 纬线数；flatten 可压扁下半球（胡须用）。"""
    # 这些模型在屏幕上只有几十像素高，高精度 tessellation 完全看不出来，
    # 只会把逐帧多边形数量推到几千。按 LOD 降精度，帧率能几乎翻倍。
    seg = max(6, int(seg * LOD))
    ring = max(4, int(ring * LOD))
    cx, cy, cz = center
    rows = []
    for i in range(ring + 1):
        theta = -math.pi / 2 + math.pi * i / ring
        y = math.sin(theta)
        rr = math.cos(theta)
        k = 1.0
        if flatten is not None and y < 0:
            k = flatten
        row = []
        for j in range(seg + 1):
            phi = 2 * math.pi * j / seg
            row.append((cx + rx * rr * math.cos(phi),
                        cy + ry * y * k,
                        cz + rz * rr * math.sin(phi)))
        rows.append(row)
    for i in range(ring):
        low, high = rows[i], rows[i + 1]
        for j in range(seg):
            a, b = low[j], low[j + 1]
            c, d = high[j + 1], high[j]
            if i == 0:
                mesh.tri(a, c, d, color, spec)
            elif i == ring - 1:
                mesh.tri(a, b, c, color, spec)
            else:
                mesh.quad(a, b, c, d, color, spec)


def basis_from_axis(axis):
    ax = norm3(axis)
    if ax is None:
        return (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)
    ref = (0.0, 1.0, 0.0) if abs(ax[1]) < .9 else (1.0, 0.0, 0.0)
    u = norm3((ref[1] * ax[2] - ref[2] * ax[1],
               ref[2] * ax[0] - ref[0] * ax[2],
               ref[0] * ax[1] - ref[1] * ax[0]))
    v = norm3((ax[1] * u[2] - ax[2] * u[1],
               ax[2] * u[0] - ax[0] * u[2],
               ax[0] * u[1] - ax[1] * u[0]))
    return u, v, ax


def capsule(mesh, p0, p1, radius, color, seg=12, taper=1.0, caps=True,
            spec=0.0):
    """两点间的圆柱，两端带半球帽；四肢、滑杆、天线都用它。"""
    seg = max(5, int(seg * LOD))
    u, v, ax = basis_from_axis((p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]))
    ring0, ring1 = [], []
    for j in range(seg):
        phi = 2 * math.pi * j / seg
        du, dv = math.cos(phi), math.sin(phi)
        r1 = radius * taper
        ring0.append((p0[0] + (u[0] * du + v[0] * dv) * radius,
                      p0[1] + (u[1] * du + v[1] * dv) * radius,
                      p0[2] + (u[2] * du + v[2] * dv) * radius))
        ring1.append((p1[0] + (u[0] * du + v[0] * dv) * r1,
                      p1[1] + (u[1] * du + v[1] * dv) * r1,
                      p1[2] + (u[2] * du + v[2] * dv) * r1))
    for j in range(seg):
        k = (j + 1) % seg
        mesh.quad(ring0[j], ring0[k], ring1[k], ring1[j], color, spec)
    if not caps:
        return
    for p, ring_pts, r in ((p0, ring0, radius), (p1, ring1, radius * taper)):
        prev = ring_pts
        sign = -1.0 if p is p0 else 1.0
        for step in (0.42, 0.74, 0.93):
            shrink = math.cos(step * math.pi / 2)
            lift = math.sin(step * math.pi / 2) * r * sign
            loop = []
            for j in range(seg):
                phi = 2 * math.pi * j / seg
                du, dv = math.cos(phi) * shrink, math.sin(phi) * shrink
                loop.append((p[0] + (u[0] * du + v[0] * dv) * r + ax[0] * lift,
                             p[1] + (u[1] * du + v[1] * dv) * r + ax[1] * lift,
                             p[2] + (u[2] * du + v[2] * dv) * r + ax[2] * lift))
            for j in range(seg):
                k = (j + 1) % seg
                mesh.quad(prev[j], prev[k], loop[k], loop[j], color, spec)
            prev = loop
        tip = (p[0] + ax[0] * r * sign, p[1] + ax[1] * r * sign,
               p[2] + ax[2] * r * sign)
        for j in range(seg):
            k = (j + 1) % seg
            mesh.tri(prev[j], prev[k], tip, color, spec)


def box(mesh, center, sx, sy, sz, color, spec=0.0):
    cx, cy, cz = center
    hx, hy, hz = sx / 2, sy / 2, sz / 2
    p = lambda a, b, c: (cx + a * hx, cy + b * hy, cz + c * hz)
    faces = (((1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)),
             ((-1, -1, -1), (-1, -1, 1), (-1, 1, 1), (-1, 1, -1)),
             ((-1, 1, -1), (-1, 1, 1), (1, 1, 1), (1, 1, -1)),
             ((-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1)),
             ((-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)),
             ((-1, -1, -1), (-1, 1, -1), (1, 1, -1), (1, -1, -1)))
    for f in faces:
        mesh.quad(*[p(*v) for v in f], color, spec)


def loft(mesh, stations, color, spec=0.0, cap_start=True, cap_end=True):
    """沿 x 把若干同点数的横截面连成蒙皮。"""
    for a, b in zip(stations, stations[1:]):
        count = len(a)
        for i in range(count):
            k = (i + 1) % count
            mesh.quad(a[i], a[k], b[k], b[i], color, spec)
    if cap_start:
        mesh.add(tuple(reversed(stations[0])), color, spec)
    if cap_end:
        mesh.add(tuple(stations[-1]), color, spec)


def section(x, cy, hw, hh, n=16):
    """y-z 平面上的椭圆横截面；hw 是半宽(z)，hh 是半高(y)。

    注意 hw 直接决定了从侧面看车身的"厚度"：太小就会变成一块扁片，
    这是之前看起来"被压缩"的主要原因。
    """
    pts = []
    for i in range(n):
        phi = 2 * math.pi * i / n
        pts.append((x, cy + hh * math.cos(phi), hw * math.sin(phi)))
    area = 0.0
    for i in range(len(pts)):
        y0, z0 = pts[i][1], pts[i][2]
        y1, z1 = pts[(i + 1) % len(pts)][1], pts[(i + 1) % len(pts)][2]
        area += y0 * z1 - y1 * z0
    if area < 0:
        pts.reverse()
    return pts


def u_section(x, cy, hw, hh, wall=2.2, rim=.55, n=6):
    """U 形横截面：外壁 → 舱沿 → 内壁 → 舱底 → 内壁 → 舱沿 → 外壁。

    之前用闭合椭圆蒙皮，结果车身变成一个实心红蛋，看不出是“容器”。
    真正能坐人的雪橇必须是敞口的，所以这里显式构造内外两层壁。
    """
    # U 形截面点数是椭圆的近两倍，按 LOD 降分段，否则飞行帧会明显变慢。
    n = max(4, int(n * LOD))
    top_y = cy + hh * rim
    ihw, ihh = max(.4, hw - wall), max(.4, hh - wall)
    a_end = math.asin(max(-1.0, min(1.0, (top_y - cy) / hh)))
    ia_end = math.asin(max(-1.0, min(1.0, (top_y - cy) / ihh)))
    pts = []
    # 外侧右壁：从船底到右侧耳边
    for i in range(n + 1):
        a = -math.pi / 2 + (a_end + math.pi / 2) * i / n
        pts.append((x, cy + hh * math.sin(a), hw * math.cos(a)))
    # 舱沿（向内）
    pts.append((x, top_y, ihw))
    # 内侧右壁：从舱沿下到舱底
    for i in range(n + 1):
        a = ia_end - (ia_end + math.pi / 2) * i / n
        pts.append((x, cy + ihh * math.sin(a), ihw * math.cos(a)))
    # 舱底
    pts.append((x, cy - ihh, 0))
    # 内侧左壁
    for i in range(n + 1):
        a = -math.pi / 2 + (ia_end + math.pi / 2) * i / n
        pts.append((x, cy + ihh * math.sin(a), -ihw * math.cos(a)))
    pts.append((x, top_y, -ihw))
    # 外侧左壁：从舱沿下到船底（不重复底点）
    for i in range(n):
        a = a_end - (a_end + math.pi / 2) * (i + 1) / n
        pts.append((x, cy + hh * math.sin(a), -hw * math.cos(a)))
    return pts


# --------------------------------------------------------------------------
# 雪橇
# --------------------------------------------------------------------------

def build_runners(mesh):
    """两条金色滑板 + 前端上翘的卷曲 + 支撑柱。"""
    for z in (-6.4, 6.4):
        capsule(mesh, (-22, -11.2, z), (16, -11.2, z), 1.5, GOLD, seg=9,
                caps=False, spec=.9)
        curl = []
        for i in range(8):
            t = i / 7.0
            curl.append((16 + 7.0 * math.sin(t * 1.45),
                         -11.2 + 11.5 * (1 - math.cos(t * 1.45)), z))
        for a, b in zip(curl, curl[1:]):
            capsule(mesh, a, b, 1.4, GOLD, seg=8, caps=False, spec=.9)
        ellipsoid(mesh, curl[-1], 1.6, 1.6, 1.6, GOLD, seg=8, ring=6, spec=.9)
        capsule(mesh, (-17, -10.7, z), (-17, 2.0, z), 1.15, GOLD, seg=8,
                caps=False, spec=.85)
        capsule(mesh, (5, -10.7, z), (5, -1.4, z), 1.15, GOLD, seg=8,
                caps=False, spec=.85)


def build_sleigh_body(mesh):
    """开放式船体（U 形截面）+ 高靠背，组成真正的三级座舱。

    尺寸：长 ≈ 42、船体高 ≈ 15、舱沿以上靠高背抬到 33，
    从侧面看长高比 ≈ 1.5:1，不再是之前那块拉长的红板。
    """
    hull = ((-21, 2.0, 3.0, 4.0),
            (-18, 1.0, 7.5, 6.0),
            (-13, 0.2, 11.0, 7.2),
            (-6, -0.4, 12.6, 7.6),
            (2, -0.8, 12.8, 7.4),
            (10, -1.0, 11.6, 6.8),
            (16, -0.8, 9.0, 5.6),
            (21, 0.0, 4.0, 3.2))
    stations = [u_section(x, cy, hw, hh) for x, cy, hw, hh in hull]
    loft(mesh, stations, RED, spec=.16, cap_start=True, cap_end=True)
    # 靠背：从船尾向上扫出，提供高度与“雪橇”的轮廓。
    back = ((-21.6, 5.0, 3.4, 3.0),
            (-21.0, 9.0, 8.0, 4.2),
            (-19.6, 13.2, 10.4, 4.2),
            (-18.0, 16.0, 9.8, 3.4),
            (-16.4, 17.2, 7.6, 2.4))
    loft(mesh, [section(x, cy, hw, hh, 16) for x, cy, hw, hh in back],
         RED_DEEP, spec=.12)
    capsule(mesh, (-16.8, 18.2, -8.6), (-16.8, 18.2, 8.6), 1.2, GOLD, seg=9,
            spec=.95)
    # 舱底与座垫：深色凹面让舱内看起来是凹下去的。
    ellipsoid(mesh, (-4, 0.6, 0), 13.0, 1.8, 9.6, RED_IN, seg=16, ring=6)
    ellipsoid(mesh, (-9, 1.6, 0), 7.6, 1.8, 9.0, "#952634", seg=14, ring=6)
    # 舱沿一条金色描边：把“口”的形状说清楚。
    for sign in (-1.0, 1.0):
        pts = [(-19, 4.8, 5.4 * sign), (-13, 4.2, 9.4 * sign),
               (-6, 3.8, 10.6 * sign), (2, 3.4, 10.8 * sign),
               (10, 3.0, 9.8 * sign), (16, 3.2, 7.4 * sign)]
        for a, b in zip(pts, pts[1:]):
            capsule(mesh, a, b, .75, "#e0a83f", seg=7, caps=False, spec=.7)
    # 车辕：从车头伸向驯鹿的两根杆。
    for z in (-7.0, 7.0):
        capsule(mesh, (17, -0.2, z), (33, -0.6, z * .55), 1.1, GOLD, seg=8,
                spec=.85)


def build_santa_seated(mesh, head_turn=HEAD_TURN_VIEWER):
    """坐在雪橇里的圣诞老人：身体侧向握缰，头部转向观众。

    雪橇是侧视的，如果连头一起侧着，观众只能看到一张侧脸；所以头部单独
    建模后绕竖直轴转过来，形成“回头看向镜头”的姿态。
    """
    # 躯干：上半身在舱沿之上，下半身坐进舱内，一眼能分清人和车。
    ellipsoid(mesh, (-11, 10.8, 0), 7.0, 7.6, 6.8, RED, seg=16, ring=10, spec=.16)
    ellipsoid(mesh, (-11, 6.4, 0), 7.1, 1.5, 6.9, NIGHT, seg=16, ring=5)
    box(mesh, (-4.4, 6.4, 6.7), .6, 2.3, 2.5, GOLD, spec=.95)
    # 双臂：肩→肘→手，握住缰绳。
    for z in (-5.8, 5.8):
        shoulder = (-11.0, 13.4, z)
        elbow = (-5.6, 11.0, z * 1.16)
        hand = (1.0, 12.0, z * .68)
        capsule(mesh, shoulder, elbow, 2.2, RED, seg=10, spec=.14)
        capsule(mesh, elbow, hand, 1.9, RED, seg=10, spec=.14)
        ellipsoid(mesh, hand, 2.1, 2.1, 2.1, CREAM, seg=9, ring=6)
    # 双腿：膝盖向前，靴子搭在舱沿。
    for z in (-4.4, 4.4):
        capsule(mesh, (-10, 4.0, z), (3.0, 2.6, z), 2.9, RED, seg=10, spec=.14)
        capsule(mesh, (3.0, 2.6, z), (10.4, 0.2, z), 2.5, RED, seg=10, spec=.14)
        ellipsoid(mesh, (13.8, -1.4, z), 2.8, 2.1, 2.3, NIGHT, seg=10, ring=6)
    # 背后的礼物袋。
    ellipsoid(mesh, (-17.0, 8.6, 4.6), 4.0, 4.6, 3.8, BROWN, seg=12, ring=8)
    ellipsoid(mesh, (-17.0, 12.6, 4.6), 2.1, 1.7, 2.1, "#a37d55", seg=9, ring=5)

    # ---- 头部：单独建模后转向观众 ----
    head = Mesh()
    ellipsoid(head, (-10.6, 19.4, 0), 5.0, 5.0, 4.7, SKIN, seg=16, ring=10,
              spec=.10)
    ellipsoid(head, (-9.4, 16.6, 0), 4.0, 3.0, 4.0, SKIN, seg=13, ring=8)
    ellipsoid(head, (-5.0, 19.8, 0), 1.7, 1.5, 1.6, "#e39a80", seg=10, ring=6,
              spec=.35)
    # 胡须：三节渐细的水滴，向前包住下巴。
    ellipsoid(head, (-8.2, 15.4, 0), 4.0, 2.6, 4.2, CREAM, seg=15, ring=9)
    ellipsoid(head, (-7.6, 12.9, 0), 3.2, 2.1, 3.4, CREAM, seg=14, ring=8)
    ellipsoid(head, (-7.2, 10.9, 0), 2.1, 1.6, 2.3, CREAM, seg=12, ring=7)
    # 眼睛：分散贴在小脸上的扁圆片，不用白眼球。
    # 这个大小下（实际屏幕只有四十多像素高）白眼球会盖过眼珠，看着像
    # “斗鸡眼”；实心深色瞳孔直接读成“在看你”。
    # 沿视线方向（局部 +x）压扁到 0.30，并保证左右严格对称。
    for z in (-2.15, 2.15):
        ellipsoid(head, (-4.75, 20.6, z), .30, .92, .92, EYE, seg=10, ring=8)
        # 高光点贴在瞳孔内上方，制造眼神聚焦感
        ellipsoid(head, (-4.42, 20.95, z - .28), .16, .30, .30, "#ffffff",
                  seg=6, ring=5)
    for z in (-4.4, 4.4):
        ellipsoid(head, (-12.0, 17.4, z), .85, 2.1, .85, CREAM, seg=8, ring=5)
    # 帽檐 / 帽身 / 帽球。
    ellipsoid(head, (-10.6, 23.2, 0), 5.2, 1.15, 5.0, CREAM, seg=16, ring=5)
    cone = [section(-10.6 + t * -6.0, 23.6 + t * 6.4, 5.0 * (1 - t) + .3,
                    1.7 * (1 - t) + .3, 14) for t in (0, .28, .56, .82, 1.0)]
    loft(head, cone, RED, spec=.16)
    ellipsoid(head, (-16.6, 30.4, 0), 1.7, 1.7, 1.7, CREAM, seg=9, ring=6)
    # 脸原本朝 +x（与雪橇同向）。head_turn = HEAD_TURN_VIEWER 时转 90° 正对观众，
    # 读成“回头看向镜头”；head_turn = HEAD_TURN_FORWARD(0) 时保持朝 +x，
    # 也就是看向车头方向——飞行时用这个，否则会一直盯着用户，很诡异。
    head.rotate_y(head_turn, HEAD_PIVOT)
    mesh.merge(head)


def build_reindeer(mesh, ox, oy, oz, size, gait=0.0, leg_phase=0.0):
    """一头可爱的卡通驯鹿，朝 +x（车头方向）。

    gait 为奔跑相位（弧度）；0 时四腿静止。
    对角步：左前与右后同相，右前与左后反相，读起来像小跑。

    造型要点（旧版“糊成一团”就是因为这些都没有）：
      * 头大而圆、吻部短、白底 + 黑瞳的大眼睛，远看也能认出是鹿
      * 身体分“浅色肚底 + 深色背脊”两层，靠色块分区而不是靠细节
      * 脖子上一圈白色围脖，把头和身体视觉上分开
      * 鹿角粗、向外张开、带分叉，比细枝更容易识别
      * 红鼻子——这个尺寸下最省力、最能让观众认出“这是驯鹿”的记号
      * 蹄子深黑、小腿深棕，四条腿彼此分开不粘连
    """
    s = size
    FUR = "#bb8754"          # 主体毛色（比旧版暖、亮）
    FUR_DARK = "#7d5232"     # 背脊、小腿
    FUR_LIGHT = "#f6e0c6"    # 腹部、吻部、围脖
    HOOF = "#3a2a1e"
    ANTLER = "#f2d6a2"       # 比毛色亮很多，所以鹿角能看清

    # 身体轻微起伏，让奔跑不只是腿部动作
    bob = math.sin(gait * 2.0) * .5 * s
    by = oy + bob

    # ---- 躯干：单一实心椭球 ----
    # 旧版用“浅色大球 + 深色小球”嵌套做两层色，两个壳体相交处会在
    # 深度排序里露出一圈一圈的浅色带，看起来像绑了绷带/露肋骨。
    # 这个尺寸下只用一种毛色、靠轮廓和头部特征取胜反而清楚。
    ellipsoid(mesh, (ox, by, oz), 8.0 * s, 6.2 * s, 5.0 * s, FUR,
              seg=16, ring=11)
    # 肚底：不额外加浅色层，直接用身体本身的毛色，避免出现“绑带”。
    # （浅色带在 40px 下读成绷带，而不是肚子。）
    # 小尾巴
    ellipsoid(mesh, (ox - 8.2 * s, by + 1.6 * s, oz), 2.2 * s, 2.4 * s,
              2.2 * s, FUR_LIGHT, seg=12, ring=8)

    # ---- 脖子 ----
    # 不要白色围脖：在这个尺寸下它会被读成“项圈”，而且环面与深度排序
    # 结合会露出断续的条纹。脖子上直接不戴任何装饰最干净。
    capsule(mesh, (ox + 4.6 * s, by + 2.0 * s, oz),
            (ox + 7.4 * s, by + 7.2 * s, oz), 3.2 * s, FUR, seg=12)

    # ---- 头：大而圆，只保留最容易辨认的几块 ----
    hx, hy = ox + 10.2 * s, by + 9.8 * s
    ellipsoid(mesh, (hx, hy, oz), 5.4 * s, 4.8 * s, 4.6 * s, FUR, seg=16, ring=12)
    # 短吻：大一点的浅色圆块，让“脸”和“头”分开
    ellipsoid(mesh, (hx + 3.8 * s, hy - 2.0 * s, oz), 2.9 * s, 2.2 * s,
              2.4 * s, FUR_LIGHT, seg=13, ring=9)
    # 红鼻子：比目光高一点点，是驯鹿最强的识别符号
    ellipsoid(mesh, (hx + 5.8 * s, hy - 1.6 * s, oz), 1.5 * s, 1.3 * s,
              1.5 * s, "#e8402f", seg=12, ring=9, spec=.7)
    # 眼睛：一个大黑圆 + 明显高光。不要白眼球，不要小点，
    # 否则在 40px 尺寸下只会变成一道白缝。
    for z in (-2.1, 2.1):
        ellipsoid(mesh, (hx + 2.0 * s, hy + 1.5 * s, oz + z * s),
                  1.35 * s, 1.55 * s, 1.35 * s, EYE, seg=12, ring=9)
        ellipsoid(mesh, (hx + 2.9 * s, hy + 2.2 * s, oz + (z - .42) * s),
                  .55 * s, .58 * s, .55 * s, "#ffffff", seg=8, ring=7)
    # 耳朵：用浅色、向外后方微微下垂的椭球，
    # 之前用深色楔形从头顶戳出去，远看像鹿角旁边长了尖刺。
    for z in (-1.0, 1.0):
        ellipsoid(mesh, (hx - 2.6 * s, hy + 1.9 * s, oz + z * 4.6 * s),
                  1.5 * s, .85 * s, 1.9 * s, FUR_LIGHT, seg=10, ring=7)

    # ---- 鹿角：加粗、向外张开、带分叉 ----
    for z in (-1.0, 1.0):
        base = (hx - .6 * s, hy + 3.4 * s, oz + z * 1.7 * s)
        mid = (hx - 1.8 * s, hy + 7.2 * s, oz + z * 3.4 * s)
        tip = (hx + .9 * s, hy + 10.0 * s, oz + z * 4.4 * s)
        capsule(mesh, base, mid, .95 * s, ANTLER, seg=8, taper=.85)
        capsule(mesh, mid, tip, .68 * s, ANTLER, seg=8, taper=.6)
        capsule(mesh, mid, (hx + 3.8 * s, hy + 8.8 * s, oz + z * 3.8 * s),
                .5 * s, ANTLER, seg=7, caps=False)
        capsule(mesh, (hx - 1.2 * s, hy + 5.4 * s, oz + z * 2.5 * s),
                (hx - 5.0 * s, hy + 6.6 * s, oz + z * 3.6 * s), .48 * s, ANTLER,
                seg=7, caps=False)

    # ---- 四条腿：只做“大腿 + 蹄”两段，块面少但轮廓清楚 ----
    for dx, dz, diag in ((4.2, -3.8, 0.0), (4.2, 3.8, math.pi),
                         (-5.2, -3.8, math.pi), (-5.2, 3.8, 0.0)):
        a = gait + leg_phase + diag
        swing = math.sin(a) * REINDEER_LEG_SWING
        lift = max(0.0, math.sin(a)) * 1.1 * s
        top = (ox + dx * s, by - 2.6 * s, oz + dz * s)
        lvx, lvy = .9 * s, -9.0 * s
        ct, st = math.cos(swing), math.sin(swing)
        foot = (top[0] + lvx * ct - lvy * st,
                top[1] + lvx * st + lvy * ct + lift, top[2])
        # 整条腿一根粗管，比两段拼接更不容易在远端溃散
        capsule(mesh, top, foot, 1.7 * s, FUR_DARK, seg=12)
        ellipsoid(mesh, (foot[0] + .8 * s, foot[1], foot[2]),
                  2.0 * s, 1.5 * s, 1.8 * s, HOOF, seg=12, ring=9)

    # 缰绳接头
    capsule(mesh, (hx + 2.8 * s, hy + .4 * s, oz),
            (hx + 5.2 * s, hy - .8 * s, oz), .42 * s, GOLD, seg=6, caps=False,
            spec=.8)


def build_rig(seated=True, head_turn=HEAD_TURN_VIEWER, lod=None, with_deer=True,
              gait=0.0):
    """整台雪橇：滑板 + 船体 + 圣诞老人 + （可选）两头驯鹿。

    head_turn 控制坐姿老人的头朝向：看镜头或看行进方向；
    lod 不传时按飞行档位取粗网格；
    with_deer=False 时只建车与人，驯鹿由 deer_group() 单独渲染，
    这样腿的步态可以独立于雪橇本身切换，不必为每个步态重建整只雪橇。
    """
    global LOD
    saved = LOD
    if lod is not None:
        LOD = lod
    elif FLYING_MESH:
        # 飞行时雪橇只有四十多像素高且持续运动，用更粗的网格换取帧率。
        LOD = .55
    try:
        mesh = Mesh()
        build_runners(mesh)
        build_sleigh_body(mesh)
        if seated:
            build_santa_seated(mesh, head_turn)
        if with_deer:
            add_reindeer(mesh, gait)
    finally:
        LOD = saved
    return mesh


def add_reindeer(mesh, gait=0.0):
    """把两头驯鹿叠加到同一个网格里（地面静止图用）。"""
    build_reindeer(mesh, 31.0, 1.0, 0.0, .78, gait)
    build_reindeer(mesh, 46.0, -1.0, 0.0, .70, gait, leg_phase=2.1)


def deer_group(gait=0.0):
    """只包含两头驯鹿的网格，用于飞行时逐帧切换步态相位。

    驯鹿在屏幕上只有五十多像素高，本来应该给更高的网格精度；
    但面数是帧时间的直接成本（LOD 1.0 时一头就有五千多面，两头一起
    直接超出 33ms 预算），所以这里取 0.65：比飞行档位 0.55 细一点，
    视觉上已经足够认出造型，帧时间也回到安全区。
    """
    global LOD
    saved = LOD
    LOD = .65
    try:
        mesh = Mesh()
        add_reindeer(mesh, gait)
    finally:
        LOD = saved
    return mesh


def head_turn_at(t):
    """0 = 回头看镜头，1 = 脸朝车头。"""
    return HEAD_TURN_VIEWER + (HEAD_TURN_FORWARD - HEAD_TURN_VIEWER) * t


def build_standing_santa(step=0.0, wave=0.0, sack=True, swing=0.0):
    """站立/行走的圣诞老人；step 驱动迈步，wave 抬起手臂，swing 摇动前臂。"""
    mesh = Mesh()
    # 腿部摆幅（注意不要与挥手参数 swing 同名，否则会被覆盖）
    leg = math.sin(step) * 2.2
    # 双腿（短而粗，卡通体态）：靴子 → 小腿。
    for z, phase in ((-5.4, 1.0), (5.4, -1.0)):
        capsule(mesh, (0, 13.2, z), (leg * .45 * phase, 6.0, z), 2.8, RED,
                seg=10, spec=.14)
        capsule(mesh, (leg * .45 * phase, 6.0, z), (leg * phase, 2.2, z),
                2.5, RED, seg=10, spec=.14)
        ellipsoid(mesh, (leg * phase + 1.8, 1.4, z), 3.3, 1.9, 2.4, NIGHT,
                  seg=10, ring=6)
    # 躯干（宽桶形）：之前太瘦，屏幕上是细长的一条，看着像被挤窄了。
    ellipsoid(mesh, (0, 20.2, 0), 8.4, 8.0, 8.8, RED, seg=16, ring=10, spec=.16)
    ellipsoid(mesh, (0, 16.8, 0), 8.5, 1.6, 8.9, NIGHT, seg=16, ring=5)
    box(mesh, (8.2, 16.8, 0), .6, 2.4, 2.6, GOLD, spec=.95)
    ellipsoid(mesh, (2.4, 25.4, 0), 3.4, 1.0, 4.4, CREAM, seg=14, ring=5)
    # ---- 头部：脸向前倾、下巴收窄，头部占身高约四分之一 ----
    ellipsoid(mesh, (1.0, 31.0, 0), 5.2, 5.2, 4.8, SKIN, seg=16, ring=10,
              spec=.10)
    ellipsoid(mesh, (2.4, 28.0, 0), 4.0, 3.0, 4.0, SKIN, seg=13, ring=8)
    ellipsoid(mesh, (5.6, 31.4, 0), 1.8, 1.6, 1.7, "#e39a80", seg=10, ring=6,
              spec=.35)
    # 胡须：三节渐细的水滴，向前包住下巴，不拖到胸口。
    ellipsoid(mesh, (2.6, 26.6, 0), 4.2, 2.6, 4.4, CREAM, seg=15, ring=9)
    ellipsoid(mesh, (3.0, 24.4, 0), 3.4, 2.1, 3.6, CREAM, seg=14, ring=8)
    ellipsoid(mesh, (3.2, 22.6, 0), 2.2, 1.6, 2.4, CREAM, seg=12, ring=7)
    # 小胡子、眼睛、高光点。与坐姿保持同一套眼睛做法（实心深色圆片）。
    for z in (-1.95, 1.95):
        ellipsoid(mesh, (4.8, 30.2, z), 1.3, .68, 1.05, CREAM, seg=9, ring=5)
        ellipsoid(mesh, (5.75, 32.6, z), .28, .90, .90, EYE, seg=10, ring=8)
        ellipsoid(mesh, (6.02, 32.95, z - .26), .15, .29, .29, "#ffffff",
                  seg=6, ring=5)
    # 眉毛 / 鬓角。
    for z in (-2.0, 2.0):
        ellipsoid(mesh, (5.2, 34.8, z), 1.0, .40, 1.2, "#f3ead9", seg=8, ring=4)
    for z in (-4.4, 4.4):
        ellipsoid(mesh, (-.2, 28.4, z), .85, 2.1, .85, CREAM, seg=8, ring=5)
    # 帽檐 / 帽身 / 帽球。
    ellipsoid(mesh, (1.0, 35.0, 0), 5.4, 1.2, 5.2, CREAM, seg=16, ring=5)
    cone = [section(1.0 - t * 6.2, 35.4 + t * 6.6, 5.2 * (1 - t) + .3,
                    1.7 * (1 - t) + .3, 14) for t in (0, .28, .56, .82, 1.0)]
    loft(mesh, cone, RED, spec=.16)
    ellipsoid(mesh, (-5.2, 42.2, 0), 1.8, 1.8, 1.8, CREAM, seg=9, ring=6)
    # 左臂：wave=0 自然垂在体侧，wave=1 举到头侧；
    # swing 控制前臂绕肘部的钟摆摆动（-1..1），这才是真正的“挥手”动作。
    sh_h = (0.0, 24.0, -7.6)
    el_down = (-3.0, 19.4, -8.4)
    el_up = (-7.4, 29.0, -9.0)
    hd_down = (-4.2, 15.0, -8.6)
    hd_up = (-9.6, 35.4, -9.2)
    el_h = tuple(a + (b - a) * wave for a, b in zip(el_down, el_up))
    hand_base = tuple(a + (b - a) * wave for a, b in zip(hd_down, hd_up))
    # 把“肩→肘→手”看成两段肢体：上臂固定，前臂绕肘部在 y-z 平面（正对观众时
    # 就是屏幕平面）内摆动。这样手会画出一段圆弧，像真的在招手/摇手，
    # 而不是在几个高度之间弹跳。
    theta = swing * SWING_RAD * wave
    dy = hand_base[1] - el_h[1]
    dz = hand_base[2] - el_h[2]
    ct, st = math.cos(theta), math.sin(theta)
    hd_h = (hand_base[0],
            el_h[1] + dy * ct - dz * st,
            el_h[2] + dy * st + dz * ct)
    capsule(mesh, sh_h, el_h, 2.2, RED, seg=10, spec=.14)
    capsule(mesh, el_h, hd_h, 1.9, RED, seg=10, spec=.14)
    ellipsoid(mesh, hd_h, 2.2, 2.2, 2.2, CREAM, seg=9, ring=6)
    # 提袋的手臂：自然下垂，手正好握住袋颈。
    # 袋颈在 (9.0, 15.4, 8.6)，手必须落在它上面，否则袋子会看起来浮在空中。
    sh_s = (0.0, 24.0, 7.6)
    el_s = (6.0, 21.4, 8.4)
    hd_s = (8.8, 17.6, 8.6)
    capsule(mesh, sh_s, el_s, 2.2, RED, seg=10, spec=.14)
    capsule(mesh, el_s, hd_s, 1.9, RED, seg=10, spec=.14)
    ellipsoid(mesh, hd_s, 2.2, 2.2, 2.2, CREAM, seg=9, ring=6)
    if sack:
        # 袋身、袋颈、系绳都从手的位置向下挂。
        ellipsoid(mesh, (9.0, 10.6, 8.6), 5.6, 6.0, 5.0, BROWN, seg=13, ring=8)
        ellipsoid(mesh, (9.0, 15.4, 8.6), 2.4, 1.8, 2.2, "#a37d55", seg=9, ring=5)
        capsule(mesh, (6.6, 15.0, 8.6), (11.4, 14.6, 8.6), .45, "#d8ba82",
                seg=6, caps=False)
    return mesh


def build_gift():
    """礼物盒：盒体 + 十字丝带 + 蝴蝶结。"""
    mesh = Mesh()
    box(mesh, (0, 0, 0), 25, 21, 19, GOLD, spec=.5)
    box(mesh, (0, 0, 0), 5.4, 21.6, 19.6, "#c82f47")
    box(mesh, (0, 0, 0), 25.6, 21.6, 5.4, "#c82f47")
    box(mesh, (0, 11.2, 0), 27, 3.4, 21, "#d33148")
    for z in (-4.2, 4.2):
        ellipsoid(mesh, (-3.6, 14.6, z), 4.4, 3.4, 1.9, "#d33148", seg=10, ring=6)
        ellipsoid(mesh, (3.6, 14.6, z), 4.4, 3.4, 1.9, "#d33148", seg=10, ring=6)
    ellipsoid(mesh, (0, 14.4, 0), 2.0, 2.0, 2.0, "#b02539", seg=9, ring=6)
    return mesh


# --------------------------------------------------------------------------
# 渲染器
# --------------------------------------------------------------------------

class Renderer:
    """透视投影 + 背面剔除 + 深度排序的软件渲染器。"""

    def __init__(self, cam=620.0):
        self.cam = cam

    def draw(self, painter, mesh, px, py, scale, yaw=0.0, pitch=0.0, roll=0.0,
             opacity=1.0):
        if not mesh.faces:
            return
        cy_, sy_ = math.cos(yaw), math.sin(yaw)
        cp, sp = math.cos(pitch), math.sin(pitch)
        cr, sr = math.cos(roll), math.sin(roll)
        # R = Ry(yaw) * Rz(pitch) * Rx(roll)
        m00, m01, m02 = cy_ * cp, cy_ * -sp * cr + sy_ * sr, cy_ * sp * sr + sy_ * cp
        m10, m11, m12 = sp, cp * cr, -cp * sr
        m20, m21, m22 = -sy_ * cp, sy_ * -sp * cr + cy_ * sr, sy_ * sp * sr + cy_ * cp

        cam = self.cam
        inv = cam / max(scale, 1e-6)
        # 相机在模型局部坐标中的位置：R^T · (0,0,cam)。
        cxl, cyl, czl = m02 * inv, m12 * inv, m22 * inv

        drawn = []
        for verts, color, n, cen in mesh.baked():
            if (n[0] * (cxl - cen[0]) + n[1] * (cyl - cen[1]) +
                    n[2] * (czl - cen[2])) <= 0.0:
                continue
            pts = []
            zsum = 0.0
            for vx, vy, vz in verts:
                wx = m00 * vx + m01 * vy + m02 * vz
                wy = m10 * vx + m11 * vy + m12 * vz
                wz = m20 * vx + m21 * vy + m22 * vz
                denom = cam - wz * scale
                if denom < 70.0:
                    denom = 70.0
                k = cam / denom * scale
                pts.append(QPointF(px + wx * k, py - wy * k))
                zsum += wz
            drawn.append((zsum, pts, color))

        drawn.sort(key=lambda item: item[0])
        painter.setRenderHint(QPainter.Antialiasing, True)
        for _, pts, color in drawn:
            c = color if opacity >= 1.0 else QColor(color)
            if opacity < 1.0:
                c.setAlphaF(max(0.0, min(1.0, opacity)))
            painter.setBrush(QBrush(c))
            painter.setPen(c)
            painter.drawPolygon(QPolygonF(pts))


# --------------------------------------------------------------------------
# 场景
# --------------------------------------------------------------------------

def radial_image(width, height, cx, cy, radius, stops, ellipse_ry=None):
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
    """无边框圆角祝福卡，全部由程序绘制。"""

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
        for inset, alpha in ((17, 7), (15, 12), (13, 18)):
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(25, 30, 32, alpha))
            painter.drawRoundedRect(inset, inset + 3, self.width() - inset * 2,
                                    self.height() - inset * 2 - 3, 20, 20)
        card = QRectF(16, 14, 388, 226)
        painter.setPen(QColor("#ddc794"))
        painter.setBrush(QColor("#fffaf0"))
        painter.drawRoundedRect(card, 17, 17)
        painter.setPen(QColor("#eee3c9"))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(card.adjusted(5, 5, -5, -5), 13, 13)
        painter.setPen(QColor("#bda56f"))
        painter.setFont(QFont("Microsoft YaHei", 17))
        painter.drawText(QRectF(30, 29, 360, 32), Qt.AlignCenter, "❄   ✦   ❄")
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
            if self.button_rect.contains(event.pos()) or \
                    self.close_rect.contains(event.pos()):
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
        self.bag_center = None
        self.gift_started = None
        self.celebrate_started = None
        self.departure_started = None
        self.rng = random.Random(1225)
        self.snow = [[self.rng.uniform(0, WIDTH), self.rng.uniform(0, HEIGHT),
                      self.rng.uniform(.65, 1.9), self.rng.uniform(.4, 1.25),
                      self.rng.uniform(0, math.tau), self.rng.uniform(.5, 1)]
                     for _ in range(78)]

        self.tree_image = self.load_asset("TREE")
        self.make_sprites()

        # 三维模型只构建一次；静止画面与站立姿势另外缓存成图片。
        # 注意三套雪橇的头部朝向不同：
        #   停车图（rig）—— 回头看镜头，有交流感，给静止画面用高一点的精度；
        #   飞行图（rig_head）—— 头朝行进方向，按过渡档位预先建好，
        #                     否则飞行时他会长得像在盯着观众。
        # 停车图与空车图：包含静止的驯鹿（地面不动，腿就该站着）。
        self.rig = build_rig(True, HEAD_TURN_VIEWER, lod=.72)
        self.rig_empty = build_rig(False)
        # 飞行/离场图：不包含驯鹿，因为腿要逐帧换步态，
        # 不可能为每个步态重建整只雪橇。
        self.rig_head = [build_rig(True, head_turn_at(i / (HEAD_TURN_STEPS - 1)),
                                   with_deer=False)
                         for i in range(HEAD_TURN_STEPS)]
        self.rig_fly = build_rig(True, HEAD_TURN_FORWARD, with_deer=False)
        # 驯鹿按步态相位预建：一个周期 GAIT_STEPS 档。
        self.deer_gait = [deer_group(g * math.tau / GAIT_STEPS)
                          for g in range(GAIT_STEPS)]
        self.gift_mesh = build_gift()
        self.renderer = Renderer()
        # 地面阶段雪橇是静止的，按“有/无圣诞老人”各预渲染一张。
        self.rig_images = {}
        # 站立圣诞老人按姿势预渲染成小图，避免逐帧重建两千多面的网格。
        self.pose_images = {}

        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)  # 粗定时器会让 33ms 间隔抖动
        self.timer.timeout.connect(self.tick)
        self.timer.start(FRAME_MS)
        # 所有站立姿势与地面雪橇图在启动时就渲染好，运行期不再重建几何。
        self.warm_poses()
        self.parked_rig_image(True)
        self.parked_rig_image(False)

    @staticmethod
    def load_asset(name):
        path = Path(__file__).with_name(name.lower() + ".png")
        image = QImage(str(path))
        if image.isNull():
            raise RuntimeError(f"找不到透明素材：{path.name}，请与程序放在同一文件夹")
        return image.convertToFormat(QImage.Format_ARGB32_Premultiplied)

    def make_sprites(self):
        self.backdrop = radial_image(WIDTH, HEIGHT, TREE_X, TREE_Y + 8, 150, [
            (0.0, QColor(34, 54, 68, 165)),
            (0.55, QColor(34, 54, 68, 105)),
            (0.85, QColor(34, 54, 68, 35)),
            (1.0, QColor(34, 54, 68, 0)),
        ], ellipse_ry=140)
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
        # 背光、雪光、星芒都是静态的，预合成成一张，每帧只做一次 drawImage。
        self.background = QImage(WIDTH, HEIGHT, QImage.Format_ARGB32_Premultiplied)
        self.background.fill(Qt.transparent)
        bg = QPainter(self.background)
        bg.drawImage(0, 0, self.backdrop)
        bg.drawImage(TREE_X - 115, TREE_Y - 24, self.aura)
        bg.drawImage(TREE_X - 38, TREE_Y - 87, self.star_aura)
        bg.end()

    # ---- 时间轴 ---------------------------------------------------------

    def tick(self):
        from PyQt5.QtCore import QElapsedTimer
        if self.last_tick is None:
            self.last_tick = QElapsedTimer()
            self.last_tick.start()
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

    @staticmethod
    def orbit_progress(u):
        """绕行进度：匀速巡航，末段把角速度平滑归零，稳稳停住。"""
        taper = .80
        if u <= taper:
            return u * 2.0 / (1.0 + taper)
        s = (u - taper) / (1.0 - taper)
        eased = s * s * s - .5 * s * s * s * s
        return (taper + (1.0 - taper) * (s - eased)) * 2.0 / (1.0 + taper)

    @staticmethod
    def lerp_angle(a, b, t):
        diff = (b - a + math.pi) % math.tau - math.pi
        return a + diff * t

    # ---- 三维摆放 -------------------------------------------------------

    def rig_placement(self):
        """返回 (x3, y3, z3, yaw, pitch, roll, scale, opacity)。

        三维坐标：x 向右、y 向上、z 朝向观察者。z<0 表示在树后面。
        """
        if self.departure_started is not None:
            progress = min(1.0, max(0.0, (self.time - self.departure_started)
                                      / DEPARTURE_DURATION))
            smooth = progress * progress * (3 - 2 * progress)
            travel = .35 * progress + .65 * smooth
            # 向左上方飞离，同时把 z 推远，透视会自然缩小。
            x3 = PARK_X - 155.0 * travel
            y3 = PARK_Y + 210.0 * travel
            z3 = PARK_Z - 230.0 * travel
            scale = 1.0 - .74 * travel
            fade = max(0.0, (progress - .5) / .5)
            opacity = 1.0 - fade * fade * (3 - 2 * fade)
            return (x3, y3, z3, PARK_YAW, .18 * travel, 0.0, scale, opacity)

        phase = self.scene_phase()
        if phase == "flight":
            u = max(0.0, min(1.0, self.flight / FLIGHT_DURATION))
            a = -math.pi / 2 + 3 * math.pi * self.orbit_progress(u)
            x3 = ORBIT_RX * math.cos(a)
            y3 = -ORBIT_RY * math.sin(a)
            z3 = ORBIT_DZ * math.sin(a)
            # 切线方向即机头朝向：三维里的连续偏航，不需要镜像翻转。
            tx = -ORBIT_RX * math.sin(a)
            tz = ORBIT_DZ * math.cos(a)
            ty = -ORBIT_RY * math.cos(a)
            yaw = math.atan2(-tz, tx)
            speed = math.hypot(tx, tz) or 1.0
            pitch = max(-.28, min(.28, ty / speed * .62))
            roll = .09 * math.cos(a)
            settle = min(1.0, max(0.0, (u - .80) / .20))
            settle_e = settle * settle * (3 - 2 * settle)
            # 收尾把机头朝向、俯仰和侧倾都归到停车姿态，交接无跳变。
            yaw = self.lerp_angle(yaw, PARK_YAW, settle_e)
            pitch *= (1.0 - settle_e)
            roll *= (1.0 - settle_e)
            return (x3, y3, z3, yaw, pitch, roll, 1.0, 1.0)
        return (PARK_X, PARK_Y, PARK_Z, PARK_YAW, 0.0, 0.0, 1.0, 1.0)

    def rig_mesh(self, seated, phase):
        """挑用哪套雪橇网格：地面回头看镜头，飞行看行进方向。"""
        if not seated:
            return self.rig_empty
        if self.departure_started is not None:
            # 起飞瞬间还坐着回头看镜头，接着在 0.6 秒内把头转向前方，
            # 这样“起飞”和“转头看路”同时发生，不会有一帧硬跳。
            flown = max(0.0, self.time - self.departure_started)
            t = min(1.0, flown / HEAD_TURN_MS)
            t = t * t * (3 - 2 * t)
            idx = int(round(t * (HEAD_TURN_STEPS - 1)))
            return self.rig_head[idx]
        if phase == "board":
            return self.rig            # 上车：回头看镜头
        # 飞行：路面在正前方，眼睛必须看行进方向。
        return self.rig_head[-1]

    def gait_index(self):
        """当前奔跑步态档位。雪橇静止时返回 None（腿应当站着）。"""
        if self.departure_started is not None:
            # 离场：从起飞瞬间开始算，边飞边跑
            moving_ms = max(0.0, self.time - self.departure_started)
        elif self.scene_phase() == "flight":
            moving_ms = self.flight
        else:
            return None
        phase = moving_ms * GAIT_SPEED
        return int(phase / math.tau * GAIT_STEPS) % GAIT_STEPS

    def draw_rig(self, painter, placement=None, seated=None):
        if placement is None:
            placement = self.rig_placement()
        if seated is None:
            seated = self.santa_seated()
        x3, y3, z3, yaw, pitch, roll, scale, opacity = placement
        phase = self.scene_phase()
        mesh = self.rig_mesh(seated, phase)
        sx, sy = TREE_X + x3, (TREE_Y - 7) - y3
        self.renderer.draw(painter, mesh, sx, sy, scale, yaw, pitch, roll,
                           opacity)
        # 驯鹿单独画：它们在大幅运动，腿必须换步态。
        # 只在会长腿的相位里画，否则会与停车图里的静止驯鹿重叠。
        gait = self.gait_index()
        if gait is not None:
            self.renderer.draw(painter, self.deer_gait[gait], sx, sy, scale,
                               yaw, pitch, roll, opacity)

    def santa_seated(self, phase=None):
        """下车后雪橇必须真的空着：只有飞行、上车和离场时 Santa 才在座上。"""
        if self.departure_started is not None:
            return True
        return (phase or self.scene_phase()) in ("flight", "board")

    def parked_rig_image(self, seated):
        """地面阶段雪橇完全静止，渲染一次存成图片，避免每帧重画几千个面。

        这里必须用固定的停车常量，而不是读 rig_placement()：预热发生在
        启动时，那时 flight 还是 0（飞行相位），照搬当前相位会把轨道起点
        烘进“停车图”。
        """
        image = self.rig_images.get(seated)
        if image is None:
            image = QImage(WIDTH, HEIGHT, QImage.Format_ARGB32_Premultiplied)
            image.fill(Qt.transparent)
            p = QPainter(image)
            p.setRenderHint(QPainter.Antialiasing)
            self.renderer.draw(p, self.rig if seated else self.rig_empty,
                               TREE_X + PARK_X, (TREE_Y - 7) - PARK_Y, 1.0,
                               PARK_YAW, 0.0, 0.0, 1.0)
            p.end()
            self.rig_images[seated] = image
        return image

    def draw_parked_rig(self, painter):
        painter.drawImage(0, 0, self.parked_rig_image(self.santa_seated()))

    # ---- 绘制 -----------------------------------------------------------

    def paintEvent(self, _event):
        painter = QPainter(self)
        self.render_scene(painter)
        painter.end()

    def render_scene(self, painter):
        """把整个场景画到任意 painter 上；离屏验证与真实绘制走同一条路径。"""
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        # 背景三层已预合成为一张图。
        painter.drawImage(0, 0, self.background)

        phase = self.scene_phase()
        if phase == "celebrate" and not self.gift_opened:
            self.flight = FLIGHT_DURATION + DISEMBARK_DURATION + WALK_DURATION

        departing = self.departure_started is not None
        flying = phase == "flight" and not departing
        # 只算一次摆放，避免每帧重复求三角函数与相位。
        placement = self.rig_placement()
        behind_tree = flying and placement[2] < 0
        seated = self.santa_seated(phase)

        if behind_tree:
            self.draw_rig(painter, placement, seated)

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

        if not behind_tree:
            # 只有飞行与离场需要逐帧实时渲染；地面阶段直接用缓存的静止图。
            if flying or departing:
                self.draw_rig(painter, placement, seated)
            else:
                self.draw_parked_rig(painter)

        # 地面阶段：下车、走到树下、转身、挥手、回车上座。
        self.bag_rect = QRectF()
        self.gift_rect = QRectF()
        if not departing and phase in ("disembark", "walk", "celebrate"):
            ground = PARK_Y - 30.0
            t = self.flight - FLIGHT_DURATION
            if phase == "disembark":
                progress = min(1.0, t / DISEMBARK_DURATION)
                sx = -22.0 - 28.0 * progress
                sy = ground + 3.0 * progress
            else:
                elapsed = self.flight - FLIGHT_DURATION - DISEMBARK_DURATION
                progress = min(1.0, elapsed / WALK_DURATION)
                sx = -50.0 - 32.0 * progress
                sy = ground

            hint_ready = False
            if phase == "celebrate":
                # celebrate 期间 flight 被钉住，所以必须用独立计时器。
                if self.celebrate_started is None:
                    self.celebrate_started = self.time
                settle = self.time - self.celebrate_started
                # 1) 先转身：从走路的侧向 yaw 平滑过度到正前方。
                turn = min(1.0, max(0.0, settle / TURN_DURATION))
                turn = turn * turn * (3 - 2 * turn)      # ease in/out
                # 量化成有限档位，否则每帧都是新 yaw → 每帧重建网格。
                turn = round(turn * TURN_STEPS) / TURN_STEPS
                yaw = self.lerp_angle(WALK_YAW, WAVE_YAW, turn)
                turned = turn >= 1.0
                # 2) 转正之后才挥手：手臂保持举起，前臂绕肘部做钟摆式摆动。
                waving = turned
                if waving:
                    wave = WAVE_RAISE
                    # 从转完身的那一刻开始计摆动相位，起步自然落在正中，
                    # 不会一跳就开始大幅度摆动。
                    elapsed = settle - TURN_DURATION
                    raw = math.sin(elapsed * SWING_SPEED)
                    # 量化成有限档位供缓存，每档只差约 1 像素，看不出顿挫。
                    idx = int(round((raw + 1) * .5 * (SWING_STEPS - 1)))
                    swing = idx / (SWING_STEPS - 1) * 2 - 1
                else:
                    wave = 0.0
                    swing = 0.0
                step = 0.0
                # 3) 挥手满 2 秒后才允许点击礼物袋。
                hint_ready = settle >= TURN_DURATION + WAVE_HINT_DELAY
            else:
                waving = False
                wave = 0.0
                swing = 0.0
                step = (int(progress * (8 if phase == "walk" else 5)) %
                        WALK_PHASES) * (math.pi / 2)
                yaw = WALK_YAW

            self.draw_standing_santa(painter, sx, sy, step, wave, True, yaw,
                                     swing)
            if hint_ready:
                self.draw_gift_interaction(painter, sx, sy)
            else:
                # 提示未到时不能误点：清掉热区。
                self.bag_rect = QRectF()
                self.gift_rect = QRectF()

        painter.setPen(Qt.NoPen)
        for x, y, radius, _, _, alpha in self.snow:
            if alpha > .72:
                painter.setBrush(QColor(255, 255, 255, round(255 * alpha)))
            else:
                painter.setBrush(QColor(226, 240, 246, round(255 * alpha)))
            painter.drawEllipse(QPointF(x, y), radius, radius)

    def santa_pose_image(self, step, wave, sack, yaw, swing=0.0):
        """站立圣诞老人按姿势预渲染成小图；同一姿势只构建一次几何。"""
        key = (round(step, 2), round(wave, 2), bool(sack), round(yaw, 2),
               round(swing, 3))
        image = self.pose_images.get(key)
        if image is None:
            image = self._render_pose(key)
            self.pose_images[key] = image
        return image

    def _render_pose(self, key):
        step, wave, sack, yaw, swing = key
        image = QImage(132, 132, QImage.Format_ARGB32_Premultiplied)
        image.fill(Qt.transparent)
        p = QPainter(image)
        p.setRenderHint(QPainter.Antialiasing)
        mesh = build_standing_santa(step, wave, sack, swing)
        self.renderer.draw(p, mesh, SANTA_ANCHOR[0], SANTA_ANCHOR[1],
                           STAND_SCALE, yaw, 0.0, 0.0, 1.0)
        p.end()
        return image

    def warm_poses(self):
        """启动时一次性把所有会用到的姿势预渲染好。

        否则第一次走到某个姿势时要临时重建两千多面的网格，那一帧就会卡一下，
        而在实际帧上表现为“掉帧”。注意下车也走同一套相位（只是步频不同），
        所以预热必须覆盖全相位。
        """
        phases = [i * (math.pi / 2) for i in range(WALK_PHASES)]
        # 下车用的是 progress * 0.6 的步频，取整后同样只会落到这几个相位上。
        for sack in (False, True):
            for step in phases:
                key = (round(step, 2), 0.0, sack, round(WALK_YAW, 2), 0.0)
                self.pose_images[key] = self._render_pose(key)
        for i in range(SWING_STEPS):
            swing = i / (SWING_STEPS - 1) * 2 - 1
            key = (0.0, WAVE_RAISE, True, round(WAVE_YAW, 2), round(swing, 3))
            self.pose_images[key] = self._render_pose(key)
        # 转身过渡：从侧向 yaw 到正面 yaw 的每一档都要提前渲染，
        # 否则转身那 0.5 秒里会逐帧新建网格，直接卡成幻灯片。
        for i in range(TURN_STEPS + 1):
            turn = i / TURN_STEPS
            turn = turn * turn * (3 - 2 * turn)
            yaw = self.lerp_angle(WALK_YAW, WAVE_YAW, turn)
            key = (0.0, 0.0, True, round(yaw, 2), 0.0)
            self.pose_images[key] = self._render_pose(key)

    def draw_standing_santa(self, painter, x3, y3, step, wave, sack=True,
                            yaw=WALK_YAW, swing=0.0):
        screen_x = TREE_X + x3
        screen_y = (TREE_Y - 7) - y3
        image = self.santa_pose_image(step, wave, sack, yaw, swing)
        painter.drawImage(QPointF(screen_x - SANTA_ANCHOR[0],
                                  screen_y - SANTA_ANCHOR[1]), image)
        # 命中框跟着礼物袋的实际屏幕位置，而不是写死往右偏。
        bag_x, bag_y = self.standing_point(BAG_LOCAL, x3, y3, yaw)
        self.bag_center = (bag_x, bag_y)
        self.bag_rect = QRectF(bag_x - BAG_HIT[0] / 2, bag_y - BAG_HIT[1] / 2,
                               BAG_HIT[0], BAG_HIT[1])

    def standing_point(self, local, x3, y3, yaw):
        """把站立圣诞老人的局部点投影到窗口像素。

        与 Renderer.draw 同一套公式（pitch = roll = 0），这样命中框和
        实际画出来的礼物袋才能严丝合缝。
        """
        cy_, sy_ = math.cos(yaw), math.sin(yaw)
        lx, ly, lz = local
        wx = cy_ * lx + sy_ * lz
        wz = -sy_ * lx + cy_ * lz
        cam = self.renderer.cam
        k = cam / (cam - wz * STAND_SCALE) * STAND_SCALE
        return (TREE_X + x3 + wx * k, (TREE_Y - 7) - y3 - ly * k)

    def draw_gift_interaction(self, painter, x3, y3):
        base_x = TREE_X + x3
        base_y = (TREE_Y - 7) - y3
        bag_x, bag_y = getattr(self, "bag_center", (base_x, base_y - 40))
        if self.gift_started is None:
            pulse = .5 + .5 * math.sin(self.time * .006)
            painter.save()
            painter.setPen(QColor(255, 231, 164, round(160 + pulse * 90)))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(self.bag_rect, 8, 8)
            painter.setPen(QColor("#fff2c6"))
            painter.setFont(QFont("Microsoft YaHei", 8))
            # 文字紧贴礼物袋上方，不用再猜偏移量。
            painter.drawText(QRectF(bag_x - 54, bag_y - BAG_HIT[1] / 2 - 18,
                                    108, 18), Qt.AlignCenter, "点一下礼物袋")
            painter.restore()
            return
        age = self.time - self.gift_started
        progress = min(1.0, age / 700)
        ease = 1 - (1 - progress) ** 3
        # 礼物从袋口升起，而不是从圣诞老人头顶凭空出现。
        gx = bag_x
        gy = bag_y - 46 * ease
        self.gift_rect = QRectF(gx - 18, gy - 17, 36, 34)
        painter.save()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#f6f0de"))
        painter.setFont(QFont("Microsoft YaHei", 8))
        painter.drawText(QRectF(gx - 52, gy - 36, 104, 18),
                         Qt.AlignCenter, "点击礼物！")
        painter.restore()
        self.renderer.draw(painter, self.gift_mesh, gx, gy, 1.1,
                           math.sin(age * .004) * .3, math.sin(age * .006) * .18,
                           0.0, 1.0)

    # ---- 交互 -----------------------------------------------------------

    def reset_gift(self):
        self.gift_opened = False
        self.gift_started = None
        self.gift_rect = QRectF()
        self.bag_rect = QRectF()
        self.bag_center = None
        self.celebrate_started = None

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self.gift_rect.contains(event.pos()):
                self.gift_rect = QRectF()
                self.gift_opened = True
                greeting = ChristmasGreeting(self)
                greeting.exec_()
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
