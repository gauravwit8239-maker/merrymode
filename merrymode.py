"""
MerryMode for Windows  -  Christmas mode for your desktop (snow edition).

Snow that settles on your windows, a snowman roommate, a tree, ziplines,
elf/Santa reminders, snow globe, snowed-in + plow, Santa's Naughty List.
Everything runs locally. Tray icon controls it all.  Hotkey: Ctrl+Alt+G = snow globe.
"""
import sys, os, json, math, random, time, datetime, ctypes, tempfile
from collections import deque
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt, QPointF, QRectF, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QBrush, QPainterPath, QFont

IS_WIN = sys.platform == "win32"
FONT = "Segoe UI"
BIN = 8
BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe",
            "opera_gx.exe", "vivaldi.exe", "arc.exe", "iexplore.exe"}
UNLOCKS = [("top_hat", "a top hat for the snowman"), ("scarf_blue", "a blue scarf"),
           ("beanie", "a beanie for the snowman"), ("glasses", "snowman sunglasses"),
           ("tree_lights", "twinkling tree lights"), ("garland", "a golden garland"),
           ("candy", "candy canes")]
SNOWMAN_LINES = ["Only {n} sleeps till Christmas!", "Brr... I'm a bit cold!", "Have you been nice?",
                 "Ho ho ho!", "Remember to drink water!", "Snow day, anyone?",
                 "Don't touch the carrot.", "I'm snow cool, aren't I?", "Carrots are my love language.",
                 "{n} sleeps to go. I'm counting!", "Stretch your legs a bit!"]
ORN_COLORS = ["#e63946", "#ffd166", "#4cc9f0", "#c77dff", "#ff9f1c", "#80ed99"]
PRESENT_COLORS = ["#e63946", "#2a9d8f", "#4361ee", "#f4a261", "#9d4edd", "#ef476f", "#06d6a0"]

# --------------------------------------------------------------------------- settings
def cfg_path():
    base = os.environ.get("APPDATA") or os.path.expanduser("~/.config")
    d = os.path.join(base, "MerryMode")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "settings.json")

DEFAULTS = dict(
    snow_on=True, amount=220, size=1.0, speed=1.0, wind=0.6, settle=True,
    lights=True, aurora=True, stars=True, snowman=True, tree=True, ziplines=True, plow_auto=True,
    snowed_in=True, snowed_idle=90, snowed_secs=120, snowed_depth=30,
    hat="santa", scarf="red", unlocked=[], ornaments=[], orn_total=0, sm_x=0, tree_x=150,
    reminders=[
        {"on": True, "text": "Drink water", "every": 45, "days": [True] * 7},
        {"on": True, "text": "Rest your eyes", "every": 30, "days": [True] * 7},
    ],
    naughty_on=True, naughty_mode="santa", naughty_allow=10,
    naughty=[{"name": n, "keys": k} for n, k in (
        ("TikTok", ["tiktok"]), ("Instagram", ["instagram"]), ("YouTube", ["youtube"]),
        ("Reddit", ["reddit"]), ("Discord", ["discord"]), ("Steam", ["steam"]))],
    usage={}, autostart=False,
)

class Settings(dict):
    def __init__(self):
        super().__init__(json.loads(json.dumps(DEFAULTS)))
        try:
            with open(cfg_path(), "r", encoding="utf-8") as f:
                self.update(json.load(f))
        except Exception:
            pass
    def save(self):
        try:
            with open(cfg_path(), "w", encoding="utf-8") as f:
                json.dump(self, f, indent=1)
        except Exception:
            pass

# --------------------------------------------------------------------------- win32
FAKE_WINDOWS = [(1, 300, 200, 1100, 700, "Fake A"), (2, 800, 380, 1500, 900, "Fake B"),
                (3, 80, 520, 520, 860, "Fake C")]

if IS_WIN:
    from ctypes import wintypes
    user32, kernel32, dwmapi = ctypes.windll.user32, ctypes.windll.kernel32, ctypes.windll.dwmapi
    _GetLong = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
    _SetLong = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
    _GetLong.restype = ctypes.c_ssize_t; _GetLong.argtypes = [wintypes.HWND, ctypes.c_int]
    _SetLong.restype = ctypes.c_ssize_t; _SetLong.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    user32.GetForegroundWindow.restype = wintypes.HWND
    user32.OpenInputDesktop.restype = wintypes.HANDLE
    user32.OpenInputDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    user32.CloseDesktop.argtypes = [wintypes.HANDLE]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                    ctypes.POINTER(wintypes.DWORD)]
    kernel32.GetTickCount.restype = wintypes.DWORD
    _ENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    SKIP_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
                    "Windows.UI.Core.CoreWindow", "XamlExplorerHostIslandWindow"}

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]
    class SPS(ctypes.Structure):
        _fields_ = [("AC", ctypes.c_ubyte), ("Flag", ctypes.c_ubyte), ("Pct", ctypes.c_ubyte),
                    ("Sys", ctypes.c_ubyte), ("Life", ctypes.c_ulong), ("Full", ctypes.c_ulong)]

    def get_windows(skip_hwnd=0):
        out, cls = [], ctypes.create_unicode_buffer(128)
        def cb(hwnd, lp):
            try:
                if hwnd == skip_hwnd or not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
                    return True
                ex = _GetLong(hwnd, -20)
                if ex & 0x80 or ex & 0x08000000:        # toolwindow / noactivate
                    return True
                cloaked = wintypes.DWORD(0)
                dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)
                if cloaked.value:
                    return True
                n = user32.GetWindowTextLengthW(hwnd)
                if n == 0:
                    return True
                user32.GetClassNameW(hwnd, cls, 128)
                if cls.value in SKIP_CLASSES:
                    return True
                rc = wintypes.RECT()
                if dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rc), ctypes.sizeof(rc)) != 0:
                    user32.GetWindowRect(hwnd, ctypes.byref(rc))
                if rc.right - rc.left < 200 or rc.bottom - rc.top < 100:
                    return True
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                out.append((int(hwnd), rc.left, rc.top, rc.right, rc.bottom, buf.value))
            except Exception:
                pass
            return True
        user32.EnumWindows(_ENUMPROC(cb), 0)
        return out

    def foreground_info():
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return 0, "", ""
        n = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        name = ""
        h = kernel32.OpenProcess(0x1000, False, pid.value)
        if h:
            b2 = ctypes.create_unicode_buffer(520); size = wintypes.DWORD(520)
            if kernel32.QueryFullProcessImageNameW(h, 0, b2, ctypes.byref(size)):
                name = os.path.basename(b2.value).lower()
            kernel32.CloseHandle(h)
        return int(hwnd), buf.value, name

    def foreground_fullscreen(skip_hwnd, sx, sy, sw, sh):
        hwnd = user32.GetForegroundWindow()
        if not hwnd or int(hwnd) == skip_hwnd:
            return False
        cls = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, cls, 128)
        if cls.value in ("Progman", "WorkerW", "Shell_TrayWnd"):
            return False
        rc = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rc))
        return rc.left <= sx and rc.top <= sy and rc.right >= sx + sw and rc.bottom >= sy + sh

    def idle_seconds():
        li = LASTINPUTINFO(); li.cbSize = ctypes.sizeof(li)
        if user32.GetLastInputInfo(ctypes.byref(li)):
            return ((kernel32.GetTickCount() - li.dwTime) & 0xFFFFFFFF) / 1000.0
        return 0.0

    def session_locked():
        h = user32.OpenInputDesktop(0, False, 0x0100)
        if not h:
            return True
        user32.CloseDesktop(h)
        return False

    def on_battery():
        s = SPS()
        return bool(kernel32.GetSystemPowerStatus(ctypes.byref(s))) and s.AC == 0

    def set_clickthrough(hwnd, on):
        ex = _GetLong(hwnd, -20)
        new = (ex | 0x20) if on else (ex & ~0x20)
        new |= 0x80000 | 0x80 | 0x08000000
        if new != ex:
            _SetLong(hwnd, -20, new)

    def close_target(hwnd, browser):
        if browser:
            if user32.GetForegroundWindow() and int(user32.GetForegroundWindow()) == hwnd:
                user32.keybd_event(0x11, 0, 0, 0); user32.keybd_event(0x57, 0, 0, 0)
                user32.keybd_event(0x57, 0, 2, 0); user32.keybd_event(0x11, 0, 2, 0)
        else:
            user32.PostMessageW(hwnd, 0x0010, 0, 0)

    def set_autostart(on):
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run",
                           0, winreg.KEY_SET_VALUE)
        if on:
            if getattr(sys, "frozen", False):
                cmd = '"%s"' % sys.executable
            else:
                cmd = '"%s" "%s"' % (sys.executable.replace("python.exe", "pythonw.exe"), os.path.abspath(__file__))
            winreg.SetValueEx(k, "MerryMode", 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(k, "MerryMode")
            except FileNotFoundError:
                pass
        winreg.CloseKey(k)

    class HotkeyFilter(QtCore.QAbstractNativeEventFilter):
        def __init__(self, cb):
            super().__init__(); self.cb = cb
        def nativeEventFilter(self, eventType, message):
            if eventType in (b"windows_generic_MSG", "windows_generic_MSG"):
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == 0x0312 and msg.wParam == 1:
                    self.cb()
            return False, 0
else:
    def get_windows(skip_hwnd=0): return list(FAKE_WINDOWS)
    def foreground_info(): return 0, "", ""
    def foreground_fullscreen(*a): return False
    def idle_seconds(): return 0.0
    def session_locked(): return False
    def on_battery(): return False
    def set_clickthrough(hwnd, on): pass
    def close_target(hwnd, browser): print("close", hwnd, browser)
    def set_autostart(on): pass

# --------------------------------------------------------------------------- small drawing helpers
def col(h, a=255):
    c = QColor(h); c.setAlpha(a); return c

def poly(p, pts):
    p.drawPolygon(QtGui.QPolygonF([QPointF(a, b) for a, b in pts]))

def star(p, x, y, r, color):
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5; rr = r if i % 2 == 0 else r * 0.45
        pts.append((x + math.cos(a) * rr, y + math.sin(a) * rr))
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(color); poly(p, pts)

def bubble(p, cx, ty, text, W, maxw=230, size=10):
    f = QFont(FONT, size, QFont.Weight.DemiBold); p.setFont(f)
    fm = QtGui.QFontMetrics(f)
    r = fm.boundingRect(QtCore.QRect(0, 0, maxw, 1000), int(Qt.TextFlag.TextWordWrap), text)
    w, h = r.width() + 22, r.height() + 16
    x = max(6, min(W - w - 6, cx - w / 2)); y = ty - h - 12
    p.setPen(QPen(col("#b7c9dd"), 1.2)); p.setBrush(col("#ffffff", 245))
    p.drawRoundedRect(QRectF(x, y, w, h), 10, 10)
    p.setPen(Qt.PenStyle.NoPen)
    poly(p, [(cx - 7, y + h - 0.5), (cx + 7, y + h - 0.5), (cx, y + h + 11)])
    p.setPen(QPen(col("#2b3a4a")))
    p.drawText(QRectF(x + 11, y + 8, w - 22, h - 16), int(Qt.TextFlag.TextWordWrap), text)

def draw_snowman(p, cx, by, s, build, hat, scarf, glasses, t):
    e = lambda v: max(0.0, min(1.0, v))
    b1, b2, b3 = e(build * 3), e(build * 3 - 1), e(build * 3 - 2)
    y1, y2, y3 = by - 34 * s, by - 80 * s, by - 113.5 * s
    p.setPen(QPen(col("#aac3dc"), 1.6 * s)); p.setBrush(col("#fafcff"))
    for (y, r, b) in ((y1, 34, b1), (y2, 25, b2), (y3, 18, b3)):
        if b > 0:
            rr = r * s * (1 - (1 - b) ** 3)
            p.drawEllipse(QPointF(cx, y + (r * s - rr)), rr, rr)
    if build < 1:
        return
    # arms
    p.setPen(QPen(col("#6e4628"), 2.6 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    wv = math.sin(t * 2.2) * 5 * s
    p.drawLine(QPointF(cx - 22 * s, y2 - 2 * s), QPointF(cx - 50 * s, y2 - 14 * s))
    p.drawLine(QPointF(cx - 42 * s, y2 - 10 * s), QPointF(cx - 48 * s, y2 - 22 * s))
    p.drawLine(QPointF(cx + 22 * s, y2 - 2 * s), QPointF(cx + 50 * s, y2 - 18 * s - wv))
    p.drawLine(QPointF(cx + 42 * s, y2 - 14 * s - wv * 0.8), QPointF(cx + 48 * s, y2 - 27 * s - wv))
    # scarf
    yn = y3 + 13.5 * s
    sc = {"red": "#d62828", "green": "#2a9d4a", "blue": "#2f6fdd"}.get(scarf, "#d62828")
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(col(sc))
    p.drawRoundedRect(QRectF(cx - 17 * s, yn - 3 * s, 34 * s, 9 * s), 4 * s, 4 * s)
    poly(p, [(cx + 5 * s, yn + 4 * s), (cx + 14 * s, yn + 4 * s), (cx + 16 * s, yn + 24 * s), (cx + 7 * s, yn + 24 * s)])
    # face
    p.setBrush(col("#222831"))
    if glasses:
        p.drawRoundedRect(QRectF(cx - 12 * s, y3 - 8 * s, 10 * s, 7 * s), 2 * s, 2 * s)
        p.drawRoundedRect(QRectF(cx + 2 * s, y3 - 8 * s, 10 * s, 7 * s), 2 * s, 2 * s)
        p.setPen(QPen(col("#222831"), 1.6 * s)); p.drawLine(QPointF(cx - 2 * s, y3 - 5 * s), QPointF(cx + 2 * s, y3 - 5 * s))
        p.setPen(Qt.PenStyle.NoPen)
    else:
        p.drawEllipse(QPointF(cx - 6 * s, y3 - 4 * s), 2 * s, 2 * s); p.drawEllipse(QPointF(cx + 6 * s, y3 - 4 * s), 2 * s, 2 * s)
    for k in range(5):
        p.drawEllipse(QPointF(cx - 8 * s + k * 4 * s, y3 + 8 * s + (2 - abs(k - 2)) * 1.3 * s), 1.1 * s, 1.1 * s)
    for i in range(3):
        p.drawEllipse(QPointF(cx, y2 - 10 * s + i * 10 * s), 2.2 * s, 2.2 * s)
    p.setBrush(col("#ff8c1a")); poly(p, [(cx, y3 + 1 * s), (cx + 17 * s, y3 + 4 * s), (cx, y3 + 6.5 * s)])
    # hat
    top = y3 - 10 * s
    if hat == "santa":
        p.setBrush(col("#d62828")); poly(p, [(cx - 17 * s, top), (cx + 17 * s, top), (cx + 9 * s, top - 26 * s), (cx + 14 * s, top - 30 * s)])
        p.setBrush(col("#ffffff")); p.drawRoundedRect(QRectF(cx - 19 * s, top - 4 * s, 38 * s, 8 * s), 4 * s, 4 * s)
        p.drawEllipse(QPointF(cx + 14 * s, top - 30 * s), 5 * s, 5 * s)
    elif hat == "top_hat":
        p.setBrush(col("#1d1d22")); p.drawRoundedRect(QRectF(cx - 22 * s, top - 3 * s, 44 * s, 6 * s), 2 * s, 2 * s)
        p.drawRect(QRectF(cx - 13 * s, top - 30 * s, 26 * s, 28 * s))
        p.setBrush(col("#c1121f")); p.drawRect(QRectF(cx - 13 * s, top - 11 * s, 26 * s, 6 * s))
    elif hat == "beanie":
        p.setBrush(col("#2f6fdd")); p.drawChord(QRectF(cx - 17 * s, top - 17 * s, 34 * s, 34 * s), 0, 180 * 16)
        p.setBrush(col("#ffffff")); p.drawRoundedRect(QRectF(cx - 18 * s, top - 4 * s, 36 * s, 7 * s), 3 * s, 3 * s)
        p.drawEllipse(QPointF(cx, top - 18 * s), 5 * s, 5 * s)

TREE_LAYERS = [(-196, -130, 42), (-165, -80, 56), (-125, -26, 70)]
def tree_hit(dx, dy):
    if -26 <= dy <= 0 and abs(dx) < 10:
        return True
    for a, b, hw in TREE_LAYERS:
        if a <= dy <= b and abs(dx) <= hw * (dy - a) / (b - a):
            return True
    return False

_rng = random.Random(7)
TREE_LIGHTS = []
for _ in range(34):
    while True:
        dx, dy = _rng.uniform(-60, 60), _rng.uniform(-185, -32)
        if tree_hit(dx * 0.9, dy):
            TREE_LIGHTS.append((dx * 0.9, dy)); break

def draw_tree(p, tx, gy, cfg, t, orns, bump):
    p.save(); p.translate(tx, gy)
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(col("#6b4423")); p.drawRect(QRectF(-9, -26, 18, 26))
    for i in (2, 1, 0):
        a, b, hw = TREE_LAYERS[i]
        p.setBrush(col(["#1f7a3d", "#23873f", "#2a9d4a"][i]))
        poly(p, [(0, a), (-hw, b), (hw, b)])
    un = cfg["unlocked"]
    if "garland" in un:
        p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(col("#ffd166"), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for a, b, hw in TREE_LAYERS:
            y0 = b - 18; w = hw * (y0 - a) / (b - a) * 0.9
            path = QPainterPath(); path.moveTo(-w, y0); path.quadTo(0, y0 + 20, w, y0); p.drawPath(path)
    if "tree_lights" in un:
        p.setPen(Qt.PenStyle.NoPen)
        cols = ["#ff595e", "#ffca3a", "#8ac926", "#1982c4", "#ff9f1c"]
        for i, (dx, dy) in enumerate(TREE_LIGHTS):
            a = 90 + 165 * (0.5 + 0.5 * math.sin(t * 3 + i * 1.7))
            c = col(cols[i % 5], int(a)); p.setBrush(c); p.drawEllipse(QPointF(dx, dy), 2.6, 2.6)
            c2 = col(cols[i % 5], int(a * 0.3)); p.setBrush(c2); p.drawEllipse(QPointF(dx, dy), 6, 6)
    for dx, dy, ci in orns:
        p.setPen(QPen(col("#ffffff", 150), 1)); p.setBrush(col(ORN_COLORS[ci % 6]))
        p.drawEllipse(QPointF(dx, dy), 6, 6)
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(col("#ffffff", 190)); p.drawEllipse(QPointF(dx - 2, dy - 2), 1.8, 1.8)
        p.setPen(QPen(col("#d4af37"), 1)); p.drawLine(QPointF(dx, dy - 6), QPointF(dx, dy - 9))
    glow = 0.5 + 0.5 * math.sin(t * 2)
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(col("#ffe066", int(40 + 50 * glow))); p.drawEllipse(QPointF(0, -202), 16, 16)
    star(p, 0, -202, 11, col("#ffd60a"))
    if "candy" in un:
        for sx, flip in ((-26, 1), (24, -1)):
            path = QPainterPath(); path.moveTo(sx, 0); path.lineTo(sx, -24); path.quadTo(sx, -35, sx + 9 * flip, -32)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(col("#ffffff"), 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)); p.drawPath(path)
            pen = QPen(col("#e63946"), 4.5, Qt.PenStyle.CustomDashLine); pen.setDashPattern([1.0, 1.4]); p.setPen(pen); p.drawPath(path)
    for (x, y, t0, c) in bump:
        k = (t - t0) / 0.7
        if 0 <= k <= 1:
            p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(col(c, int(230 * (1 - k))), 2.5))
            p.drawEllipse(QPointF(x - tx, y - gy), 6 + 30 * k, 6 + 30 * k)
    p.restore()

def draw_present(p, x, y, c, t, i):
    p.save(); p.translate(x, y); p.rotate(math.sin(t * 3 + i) * 3)
    p.setPen(QPen(col("#000000", 60), 1)); p.setBrush(col(c)); p.drawRoundedRect(QRectF(-12, -22, 24, 22), 2, 2)
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(col("#ffe9a8"))
    p.drawRect(QRectF(-2.5, -22, 5, 22)); p.drawRect(QRectF(-12, -13, 24, 4))
    p.drawEllipse(QPointF(-5, -25), 5, 4); p.drawEllipse(QPointF(5, -25), 5, 4)
    p.restore()

def draw_elf(p, x, y, t, walk=True, text=None, bw=0, font=None, board_h=34):
    sw = math.sin(t * 10) * 4 if walk else 0
    p.setPen(QPen(col("#176b3a"), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(QPointF(x - 4, y - 14), QPointF(x - 4 + sw, y)); p.drawLine(QPointF(x + 4, y - 14), QPointF(x + 4 - sw, y))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(col("#c1121f")); p.drawEllipse(QPointF(x - 4 + sw, y), 4.5, 2.5); p.drawEllipse(QPointF(x + 4 - sw, y), 4.5, 2.5)
    p.setBrush(col("#2a9d4a")); p.drawRoundedRect(QRectF(x - 9, y - 36, 18, 24), 6, 6)
    p.setBrush(col("#5a3a1e")); p.drawRect(QRectF(x - 9, y - 22, 18, 4)); p.setBrush(col("#ffd166")); p.drawRect(QRectF(x - 3, y - 23, 6, 6))
    p.setBrush(col("#ffe0bd")); p.drawEllipse(QPointF(x, y - 44), 9, 9)
    poly(p, [(x - 9, y - 46), (x - 15, y - 50), (x - 8, y - 40)]); poly(p, [(x + 9, y - 46), (x + 15, y - 50), (x + 8, y - 40)])
    p.setBrush(col("#c1121f")); poly(p, [(x - 10, y - 48), (x + 10, y - 48), (x + 6, y - 68), (x + 14, y - 62)])
    p.setBrush(col("#ffffff")); p.drawRoundedRect(QRectF(x - 11, y - 51, 22, 5), 2, 2); p.drawEllipse(QPointF(x + 14, y - 62), 3.5, 3.5)
    p.setBrush(col("#222")); p.drawEllipse(QPointF(x - 3.5, y - 45), 1.3, 1.3); p.drawEllipse(QPointF(x + 3.5, y - 45), 1.3, 1.3)
    p.setPen(QPen(col("#a0522d"), 1.2)); p.drawArc(QRectF(x - 3, y - 44, 6, 5), 200 * 16, 140 * 16)
    if text:
        px = x + 18
        p.setPen(QPen(col("#7a5230"), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(px, y - 4), QPointF(px, y - 80)); p.drawLine(QPointF(x + 8, y - 28), QPointF(px, y - 30))
        r = QRectF(px - bw / 2, y - 80 - board_h, bw, board_h)
        p.setPen(QPen(col("#7a5230"), 2)); p.setBrush(col("#fff4d6")); p.drawRoundedRect(r, 7, 7)
        p.setFont(font); p.setPen(QPen(col("#4a2c14")))
        p.drawText(r.adjusted(8, 0, -8, 0), int(Qt.AlignmentFlag.AlignCenter), text)

def draw_santa(p, x, y, t, text=None, bw=0, font=None):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(col("#c8202c")); p.drawRoundedRect(QRectF(x - 24, y + 14, 48, 52), 14, 14)
    p.drawRoundedRect(QRectF(x - 36, y + 22, 13, 30), 6, 6); p.drawRoundedRect(QRectF(x + 23, y + 22, 13, 30), 6, 6)
    p.setBrush(col("#111")); p.drawRect(QRectF(x - 24, y + 40, 48, 7)); p.setBrush(col("#ffd166")); p.drawRect(QRectF(x - 6, y + 39, 12, 9))
    p.setBrush(col("#fff")); p.drawEllipse(QPointF(x - 30, y + 54), 6, 6); p.drawEllipse(QPointF(x + 30, y + 54), 6, 6)
    p.setBrush(col("#ffe0bd")); p.drawEllipse(QPointF(x, y), 15, 15)
    p.setBrush(col("#fff")); p.drawEllipse(QPointF(x, y + 10), 16, 11); p.drawEllipse(QPointF(x - 6, y + 2), 6, 3.5); p.drawEllipse(QPointF(x + 6, y + 2), 6, 3.5)
    p.setBrush(col("#222")); p.drawEllipse(QPointF(x - 5, y - 4), 1.6, 1.6); p.drawEllipse(QPointF(x + 5, y - 4), 1.6, 1.6)
    p.setBrush(col("#f4978e")); p.drawEllipse(QPointF(x, y), 3, 3)
    p.setBrush(col("#c8202c")); poly(p, [(x - 16, y - 8), (x + 16, y - 8), (x + 4, y - 36), (x + 12, y - 34)])
    p.setBrush(col("#fff")); p.drawRoundedRect(QRectF(x - 18, y - 13, 36, 8), 4, 4); p.drawEllipse(QPointF(x + 12, y - 34), 5, 5)
    if text:
        r = QRectF(x - bw / 2, y + 44, bw, 36)
        p.setPen(QPen(col("#96703c"), 2)); p.setBrush(col("#faf0cd")); p.drawRoundedRect(r, 6, 6)
        p.setBrush(col("#e8d49a")); p.drawEllipse(QPointF(r.left(), r.center().y()), 5, 18); p.drawEllipse(QPointF(r.right(), r.center().y()), 5, 18)
        p.setFont(font); p.setPen(QPen(col("#5a2d14"))); p.drawText(r.adjusted(10, 0, -10, 0), int(Qt.AlignmentFlag.AlignCenter), text)

def draw_penguin(p, x, y, t):
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(col("#1f2933")); p.drawEllipse(QPointF(x, y + 16), 10, 15)
    p.setBrush(col("#fff")); p.drawEllipse(QPointF(x, y + 19), 6.5, 10)
    p.setBrush(col("#1f2933")); p.drawEllipse(QPointF(x, y + 3), 7.5, 7.5)
    p.setBrush(col("#ff9f1c")); poly(p, [(x - 3, y + 4), (x + 3, y + 4), (x, y + 9)])
    p.setBrush(col("#fff")); p.drawEllipse(QPointF(x - 3, y + 1), 1.8, 1.8); p.drawEllipse(QPointF(x + 3, y + 1), 1.8, 1.8)
    p.setBrush(col("#222")); p.drawEllipse(QPointF(x - 3, y + 1), 0.8, 0.8); p.drawEllipse(QPointF(x + 3, y + 1), 0.8, 0.8)
    p.setBrush(col("#c1121f")); poly(p, [(x - 7, y - 1), (x + 7, y - 1), (x, y - 11)])
    p.setBrush(col("#ff9f1c")); p.drawEllipse(QPointF(x - 5, y + 31), 4, 2); p.drawEllipse(QPointF(x + 5, y + 31), 4, 2)

def draw_plow(p, x, y, d, pile, t):
    p.save(); p.translate(x, y); p.scale(d, 1)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(col("#c1121f")); p.drawRoundedRect(QRectF(-22, -22, 44, 14), 4, 4)
    p.setBrush(col("#e8f4ff")); p.drawRoundedRect(QRectF(-8, -33, 18, 13), 3, 3)
    p.setBrush(col("#7fb7e6")); p.drawRect(QRectF(-5, -30, 12, 8))
    p.setBrush(col("#c8202c")); poly(p, [(-8, -33), (10, -33), (5, -46), (9, -48)])
    p.setBrush(col("#fff")); p.drawRoundedRect(QRectF(-9, -36, 20, 5), 2, 2); p.drawEllipse(QPointF(9, -48), 3.5, 3.5)
    p.setBrush(col("#9aa5b1")); poly(p, [(24, -2), (32, -2), (28, -26), (21, -26)])
    p.setBrush(col("#ffe066")); p.drawEllipse(QPointF(20, -15), 2.5, 2.5)
    p.setBrush(col("#222")); 
    for wx in (-12, 12):
        p.drawEllipse(QPointF(wx, -5), 6, 6)
    p.setBrush(col("#ccc"))
    for wx in (-12, 12):
        p.save(); p.translate(wx, -5); p.rotate(t * 300 * d); p.drawRect(QRectF(-1, -4, 2, 8)); p.restore()
    if pile > 0.5:
        p.setBrush(col("#ffffff")); p.setPen(QPen(col("#b7c9dd"), 1))
        r = min(20, 4 + pile * 0.25); p.drawEllipse(QPointF(34, -r * 0.55), r, r * 0.8)
    p.restore()

def draw_deer(p, x, y, t, nose):
    p.setPen(QPen(col("#6b4423"), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    for k, dx in enumerate((-14, -8, 10, 16)):
        sw = math.sin(t * 12 + k * 1.6) * 7
        p.drawLine(QPointF(x + dx, y + 8), QPointF(x + dx - 10 + sw, y + 20 + abs(sw) * 0.3))
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(col("#8d5a2b")); p.drawEllipse(QPointF(x, y), 24, 11)
    p.drawEllipse(QPointF(x - 24, y - 10), 8, 7); p.drawEllipse(QPointF(x + 24, y - 2), 4, 3)
    p.setPen(QPen(col("#5a3a1e"), 2)); p.drawLine(QPointF(x - 26, y - 16), QPointF(x - 30, y - 28)); p.drawLine(QPointF(x - 22, y - 16), QPointF(x - 20, y - 28))
    p.drawLine(QPointF(x - 30, y - 28), QPointF(x - 35, y - 26))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(col("#e63946" if nose else "#3a2412")); p.drawEllipse(QPointF(x - 32, y - 8), 3.2, 3.2)
    if nose:
        p.setBrush(col("#ff4d4d", 70)); p.drawEllipse(QPointF(x - 32, y - 8), 9, 9)

def draw_sleigh(p, x, y, t):
    for k, dx in enumerate((-110, -190)):
        draw_deer(p, x + dx, y + math.sin(t * 7 + k) * 4, t, k == 1)
    p.setPen(QPen(col("#7a5230"), 1.5)); p.drawLine(QPointF(x - 88, y + 4), QPointF(x - 36, y + 8)); p.drawLine(QPointF(x - 168, y + 2), QPointF(x - 88, y + 4))
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(col("#c8202c"))
    poly(p, [(x - 38, y - 4), (x + 36, y - 4), (x + 28, y + 24), (x - 30, y + 24)]); poly(p, [(x - 38, y - 4), (x - 46, y - 16), (x - 36, y - 10)])
    p.setBrush(col("#ffd166")); p.drawRect(QRectF(x - 38, y + 4, 74, 3))
    p.setPen(QPen(col("#d4af37"), 3.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    path = QPainterPath(); path.moveTo(x + 36, y + 31); path.lineTo(x - 40, y + 31); path.quadTo(x - 54, y + 31, x - 50, y + 18); p.drawPath(path)
    p.drawLine(QPointF(x - 24, y + 24), QPointF(x - 24, y + 31)); p.drawLine(QPointF(x + 18, y + 24), QPointF(x + 18, y + 31))
    p.setPen(Qt.PenStyle.NoPen); p.setBrush(col("#8d5a2b")); p.drawEllipse(QPointF(x + 22, y - 12), 13, 13)
    p.setBrush(col("#ffe0bd")); p.drawEllipse(QPointF(x - 4, y - 16), 9, 9)
    p.setBrush(col("#fff")); p.drawEllipse(QPointF(x - 4, y - 10), 9, 6)
    p.setBrush(col("#c8202c")); poly(p, [(x - 13, y - 21), (x + 5, y - 21), (x + 3, y - 38), (x + 10, y - 36)])
    p.setBrush(col("#fff")); p.drawRoundedRect(QRectF(x - 14, y - 24, 20, 5), 2, 2)

# --------------------------------------------------------------------------- simulation objects
class Flake:
    __slots__ = ("x", "y", "py", "r", "ph", "vx", "vy", "skip", "sw")
    def __init__(s):
        s.vx = s.vy = 0.0; s.skip = 0.0; s.sw = 1.0

class Surface:
    __slots__ = ("key", "x", "y", "w", "snow", "vis", "hist", "ground", "maxh")
    def __init__(s, key, x, y, w, ground=False):
        s.key, s.x, s.y, s.w, s.ground = key, x, y, w, ground
        s.maxh = 9 if ground else 14
        n = max(1, int(w // BIN)); s.snow = [0.0] * n; s.vis = [True] * n; s.hist = deque()
    def resize(s, w):
        s.w = w; n = max(1, int(w // BIN))
        if n > len(s.snow):
            s.snow += [0.0] * (n - len(s.snow)); s.vis += [True] * (n - len(s.vis))
        elif n < len(s.snow):
            del s.snow[n:]; del s.vis[n:]

def shaky(vals):
    if max(vals) - min(vals) < 30:
        return False
    rev, last = 0, 0
    for a, b in zip(vals, vals[1:]):
        d = b - a
        if abs(d) < 2:
            continue
        sg = 1 if d > 0 else -1
        if last and sg != last:
            rev += 1
        last = sg
    return rev >= 3

class SurfPlow:
    """Little Santa-hat plow that pushes snow off a window (or the ground)."""
    def __init__(s, key, ltr):
        s.key, s.ltr, s.off, s.pile, s.t = key, ltr, None, 0.0, 0.0
    def update(s, ov, dt):
        sf = ov.surfaces.get(s.key)
        if not sf:
            return False
        s.t += dt
        d = 1 if s.ltr else -1
        if s.off is None:
            s.off = -34.0 if s.ltr else sf.w + 34.0
        s.off += d * (330 if sf.ground else 170) * dt
        bi = int((s.off + d * 20) // BIN)
        for b in range(bi - 2, bi + 3):
            if 0 <= b < len(sf.snow):
                s.pile += sf.snow[b] * 0.12; sf.snow[b] = 0.0
        if (s.ltr and s.off > sf.w + 40) or (not s.ltr and s.off < -40):
            ov.spawn_burst(sf.x + (sf.w if s.ltr else 0), sf.y, int(min(80, s.pile * 0.6)), d)
            return False
        return True
    def draw(s, ov, p):
        sf = ov.surfaces.get(s.key)
        if sf and s.off is not None:
            draw_plow(p, sf.x + s.off, sf.y, 1 if s.ltr else -1, s.pile, s.t)

class CoverPlow:
    """Zig-zags across the screen digging you out of the big snow pile."""
    def __init__(s, ov):
        hm = max(ov.cover)
        s.levels = [hm * 0.66, hm * 0.33, 0.0]; s.i = 0; s.x = -40.0; s.d = 1; s.t = 0.0; s.pile = 0.0
    def update(s, ov, dt):
        s.t += dt; s.x += s.d * 640 * dt
        L = s.levels[s.i]
        for b in range(int(s.x // BIN) - 3, int(s.x // BIN) + 4):
            if 0 <= b < len(ov.cover) and ov.cover[b] > L:
                s.pile = min(40, s.pile + (ov.cover[b] - L) * 0.05); ov.cover[b] = L
        if random.random() < 0.8:
            ov.spawn_burst(s.x + s.d * 30, ov.H - L - 6, 1, s.d)
        if (s.d > 0 and s.x > ov.W + 50) or (s.d < 0 and s.x < -50):
            s.i += 1; s.d = -s.d; s.pile = 0
            if s.i >= len(s.levels):
                ov.cover = [0.0] * len(ov.cover); return False
        return True
    def draw(s, ov, p):
        L = s.levels[min(s.i, len(s.levels) - 1)]
        b = max(0, min(len(ov.cover) - 1, int(s.x // BIN)))
        y = ov.H - min(L, ov.cover[b]) 
        draw_plow(p, s.x, y, s.d, s.pile, s.t)

class Reminder:
    def __init__(s, ov, text, kind):
        s.kind, s.text, s.state, s.age = kind, text, "in", 0.0
        s.font = QFont(FONT, 11, QFont.Weight.Bold)
        fm = QtGui.QFontMetrics(s.font)
        s.bw = max(130, min(320, fm.horizontalAdvance(text) + 30)); s.bh = 34
        if kind == "elf":
            s.x, s.y, s.tx = ov.W + 60.0, ov.ground_y + 2.0, ov.W - 80 - s.bw / 2 - 20
        else:
            s.x, s.y, s.tx, s.ty = ov.W + 120.0, -80.0, ov.W - 120 - s.bw / 2, ov.H * 0.28
    def dismiss(s): s.state = "out"
    def update(s, ov, dt):
        s.age += dt
        if s.age > 300 and s.state != "out":
            s.state = "out"
        if s.kind == "elf":
            if s.state == "in":
                s.x -= 130 * dt
                if s.x <= s.tx: s.x, s.state = s.tx, "wait"
            elif s.state == "out":
                s.x += 160 * dt
                if s.x > ov.W + 120: return False
        else:
            if s.state == "in":
                k = min(1.0, dt * 2.4); s.x += (s.tx - s.x) * k; s.y += (s.ty - s.y) * k
                if abs(s.x - s.tx) < 3: s.state = "wait"
            elif s.state == "out":
                s.x += 280 * dt; s.y -= 150 * dt
                if s.x > ov.W + 160: return False
        return True
    def rect(s, ov):
        if s.kind == "elf":
            px = s.x + 18
            return QRectF(px - s.bw / 2, s.y - 80 - s.bh, s.bw, s.bh + 82).united(QRectF(s.x - 16, s.y - 70, 34, 72))
        by = math.sin(s.age * 2) * 6
        return QRectF(s.x - max(s.bw / 2, 38) - 6, s.y + by - 40, max(s.bw, 76) + 12, 128)
    def draw(s, ov, p):
        if s.kind == "elf":
            draw_elf(p, s.x, s.y, s.age, walk=s.state != "wait", text=s.text, bw=s.bw, font=s.font, board_h=s.bh)
        else:
            draw_santa(p, s.x, s.y + (math.sin(s.age * 2) * 6 if s.state == "wait" else 0), s.age, s.text, s.bw, s.font)

class ZipRider:
    def __init__(s, z, kind):
        s.z, s.kind, s.u, s.dur = z, kind, 0.0, random.uniform(2.6, 3.8)
    def update(s, ov, dt):
        s.u += dt / s.dur
        return s.u < 1 and s.z in ov.zips
    def draw(s, ov, p):
        pts = ov.zip_pts(s.z)
        if not pts: return
        v = s.u ** 1.7
        x, y = ov.bez(pts, v)
        p.setPen(QPen(col("#333"), 1.6)); p.drawLine(QPointF(x - 4, y), QPointF(x - 3, y + 8)); p.drawLine(QPointF(x + 4, y), QPointF(x + 3, y + 8))
        p.save(); p.translate(x, y + 6); p.scale(0.62, 0.62)
        if s.kind == "elf": draw_elf(p, 0, 52, 0, walk=False)
        elif s.kind == "penguin": draw_penguin(p, 0, 4, 0)
        else: draw_santa(p, 0, 12, 0)
        p.restore()

class NaughtyScene:
    def __init__(s, name, hwnd, browser, mode):
        s.name, s.hwnd, s.browser, s.mode, s.t, s.done = name, hwnd, browser, mode, 0.0, False
        s.elves = [(random.uniform(0.0, 0.5), random.uniform(260, 340)) for _ in range(4)]
        s.crystals = [(random.random(), random.random(), random.uniform(10, 38), random.uniform(0, 3)) for _ in range(46)]
    def frost_alpha(s):
        if s.mode != "frost": return 0.0
        return max(0.0, min(1.0, s.t / 0.9, (9.0 - s.t) / 1.2))
    def update(s, ov, dt):
        s.t += dt
        if s.mode == "santa":
            if s.t > 1.7 and not s.done:
                s.done = True; close_target(s.hwnd, s.browser)
            return s.t < 4.4
        return s.t < 9.0
    def draw(s, ov, p):
        W, H = ov.W, ov.H
        if s.mode == "santa":
            u = s.t / 3.8
            sx = W + 260 - (W + 640) * u; sy = H * 0.3 + math.sin(s.t * 3) * 14
            draw_sleigh(p, sx, sy, s.t)
            bubble(p, sx - 40, sy - 44, "Naughty list: %s!" % s.name, W)
            for d, spd in s.elves:
                x = W + 60 - spd * max(0, s.t - d)
                draw_elf(p, x, ov.ground_y + 2, s.t * 1.2, True)
        else:
            a = s.frost_alpha()
            p.fillRect(QRectF(0, 0, W, H), col("#cfe8ff", max(10, int(120 * a))))
            g = QtGui.QRadialGradient(W / 2, H / 2, max(W, H) * 0.62)
            g.setColorAt(0.35, QColor(235, 247, 255, 0)); g.setColorAt(1, QColor(235, 247, 255, int(235 * a)))
            p.fillRect(QRectF(0, 0, W, H), QBrush(g))
            p.setBrush(Qt.BrushStyle.NoBrush)
            for fx, fy, r, ph in s.crystals:
                p.setPen(QPen(col("#ffffff", int(170 * a)), 1.6)); x, y = fx * W, fy * H
                for k in range(6):
                    ang = k * math.pi / 3 + ph
                    p.drawLine(QPointF(x, y), QPointF(x + math.cos(ang) * r, y + math.sin(ang) * r))
            p.setFont(QFont(FONT, 30, QFont.Weight.Bold))
            p.setPen(QPen(col("#2a4766", int(200 * a)))); p.drawText(QRectF(2, 2, W, H), int(Qt.AlignmentFlag.AlignCenter), "Frozen! Time for a break.")
            p.setPen(QPen(col("#ffffff", int(255 * a)))); p.drawText(QRectF(0, 0, W, H), int(Qt.AlignmentFlag.AlignCenter), "Frozen! Time for a break.")

# --------------------------------------------------------------------------- the overlay
class Overlay(QtWidgets.QWidget):
    def __init__(self, cfg):
        super().__init__()
        self.cfg = cfg
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint |
                            Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setMouseTracking(True)
        scr = QtGui.QGuiApplication.primaryScreen()
        self.geo = scr.geometry(); self.dpr = scr.devicePixelRatio()
        self.W, self.H = self.geo.width(), self.geo.height() - 1
        self.setGeometry(self.geo.x(), self.geo.y(), self.W, self.H)
        self.ground_y = scr.availableGeometry().bottom() + 1 - self.geo.y()
        if self.ground_y >= self.H: self.ground_y = self.H - 2
        self.flakes, self.temp, self.actors, self.zips, self.rings = [], [], [], [], []
        self.surfaces = {"ground": Surface("ground", 0, self.ground_y, self.W, True)}
        self.win_order = []
        self.cover = [0.0] * (self.W // BIN + 2)
        self.t = 0.0; self.last = time.time(); self.smooth_acc = 0.0
        self.idle_s = 0.0; self.force_until = 0.0; self.paused = False; self.hidden_auto = False
        self.rem_last, self.naughty_cool, self.tick_n = {}, {}, 0
        self.stars = []; self.next_star = time.time() + 6
        self.next_zip = time.time() + 5; self.next_plow = 0.0
        self.sm = dict(x=cfg["sm_x"] or self.W - 150, y=self.ground_y + 2.0, vy=0.0, attach=None)
        self.sm_build = 0.0; self.sm_say = ("", 0); self.drag = None
        self.msg = ("", 0)
        self.hwnd = int(self.winId())
        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(33)
        self.wtimer = QTimer(self); self.wtimer.timeout.connect(self.refresh_windows); self.wtimer.start(60)
        self.stimer = QTimer(self); self.stimer.timeout.connect(self.slow_tick); self.stimer.start(1000)

    # ---- visibility / click-through
    def showEvent(self, e):
        super().showEvent(e)
        self.hwnd = int(self.winId()); set_clickthrough(self.hwnd, True)

    def frost(self):
        for a in self.actors:
            if isinstance(a, NaughtyScene) and a.mode == "frost": return a
        return None

    # ---- flakes
    def new_flake(self, rand_y=False):
        c = self.cfg; f = Flake()
        f.r = random.uniform(1.2, 3.6) * c["size"]
        f.x = random.uniform(0, self.W); f.y = random.uniform(0, self.H) if rand_y else random.uniform(-40, -4)
        f.py = f.y; f.ph = random.uniform(0, 6.28)
        return f

    def spawn_burst(self, x, y, n, d):
        for _ in range(n):
            if len(self.temp) > 800: return
            f = self.new_flake(); f.x, f.y, f.py = x + random.uniform(-10, 10), y - random.uniform(0, 14), y
            f.vx = d * random.uniform(1, 6); f.vy = random.uniform(-5, -1); f.skip = 0.3
            self.temp.append(f)

    def tumble(self, sf):
        for k, h in enumerate(sf.snow):
            if h < 1: continue
            for _ in range(int(h / (6 if sf.ground else 3)) + 1):
                if len(self.temp) > 800: break
                f = self.new_flake(); f.x = sf.x + k * BIN + random.random() * BIN
                f.y = f.py = sf.y - random.uniform(0, h)
                f.vx = random.uniform(-3, 3); f.vy = random.uniform(-3, 1); f.skip = 0.35
                self.temp.append(f)
            sf.snow[k] = 0.0

    def snow_globe(self):
        for sf in list(self.surfaces.values()): self.tumble(sf)
        if max(self.cover) > 1:
            self.cover = [0.0] * len(self.cover)
        for f in self.flakes:
            f.vx += random.uniform(-9, 9); f.vy -= random.uniform(5, 16); f.sw = 3.0
        for _ in range(300):
            f = self.new_flake(True); f.x = random.uniform(0, self.W); f.y = f.py = random.uniform(self.H * 0.35, self.H)
            f.vx = random.uniform(-10, 10); f.vy = -random.uniform(6, 18); f.sw = 3.0; f.skip = 0.2
            self.temp.append(f)

    def deposit(self, s, b, r):
        a = r * 2.0; n = len(s.snow); m = s.maxh * self.cfg["size"] ** 0.5
        s.snow[b] = min(m, s.snow[b] + a * 0.6)
        if b > 0: s.snow[b - 1] = min(m, s.snow[b - 1] + a * 0.2)
        if b < n - 1: s.snow[b + 1] = min(m, s.snow[b + 1] + a * 0.2)

    def step_flakes(self, dt):
        c = self.cfg; f = dt * 30; t = self.t; W, H = self.W, self.H
        wind = c["wind"] * (math.sin(t * 0.27) * 1.1 + math.sin(t * 0.61 + 1.3) * 0.6)
        surfs = [s for s in self.surfaces.values() if c["settle"] or s.ground]
        damp = 0.96 ** f; sdec = 0.985 ** f; spd = c["speed"]
        if c["snow_on"]:
            want = int(c["amount"])
            for _ in range(min(4, max(0, want - len(self.flakes)))):
                self.flakes.append(self.new_flake(rand_y=True))
            if len(self.flakes) > want: del self.flakes[want:]
        else:
            self.flakes = []
        for lst, temp in ((self.flakes, False), (self.temp, True)):
            keep = []
            for fl in lst:
                fl.ph += 0.05 * f; fl.py = fl.y
                fl.x += (wind * (0.5 + fl.r * 0.25) + math.sin(fl.ph) * 0.5 * fl.sw + fl.vx) * f
                fl.y += ((1.2 + fl.r * 0.45) * spd + fl.vy + (math.cos(fl.ph * 0.8) * 0.4 * (fl.sw - 1))) * f
                fl.vx *= damp; fl.vy *= damp
                if fl.sw > 1: fl.sw = max(1.0, fl.sw * sdec)
                landed = False
                if fl.skip > 0: fl.skip -= dt
                else:
                    for s in surfs:
                        if s.x <= fl.x < s.x + s.w:
                            b = int((fl.x - s.x) / BIN)
                            if b < len(s.snow) and s.vis[b] and fl.py <= s.y - s.snow[b] < fl.y:
                                self.deposit(s, b, fl.r); landed = True; break
                if fl.x < -12: fl.x = W + 10
                elif fl.x > W + 12: fl.x = -10
                if temp:
                    if not landed and fl.y < H + 20: keep.append(fl)
                else:
                    if landed or fl.y > H + 10:
                        fl.y = fl.py = random.uniform(-30, -4); fl.x = random.uniform(0, W)
                    keep.append(fl)
            if temp: self.temp = keep
            else: self.flakes = keep

    # ---- windows
    def refresh_windows(self):
        try:
            self._refresh()
        except Exception as e:
            print("refresh error", e)

    def _refresh(self):
        raw = get_windows(self.hwnd)
        dpr, gx, gy, now = self.dpr, self.geo.x(), self.geo.y(), time.time()
        rects = [(h, l / dpr - gx, t / dpr - gy, r / dpr - gx, b / dpr - gy) for h, l, t, r, b, _ in raw]
        keep, order = {"ground"}, []
        for i, (h, L, T, R, B) in enumerate(rects):
            if T < 8 or L >= self.W - 20 or R <= 20 or T >= self.ground_y - 20: continue
            x0, x1 = max(L, 0), min(R, self.W)
            sf = self.surfaces.get(h)
            if sf is None:
                sf = self.surfaces[h] = Surface(h, x0, T, x1 - x0)
            else:
                sf.x, sf.y = x0, T; sf.resize(x1 - x0)
            hs = sf.hist; hs.append((now, L, T))
            while hs and now - hs[0][0] > 0.8: hs.popleft()
            if len(hs) >= 6 and sum(sf.snow) > 3:
                if shaky([a[1] for a in hs]) or shaky([a[2] for a in hs]):
                    self.tumble(sf); hs.clear()
            covers = [(l2, r2) for (_, l2, t2, r2, b2) in rects[:i] if t2 <= T <= b2]
            for k in range(len(sf.snow)):
                cx = sf.x + k * BIN + BIN / 2
                sf.vis[k] = not any(a <= cx <= b for a, b in covers)
            keep.add(h); order.append(h)
        for k in list(self.surfaces):
            if k not in keep: self.tumble(self.surfaces.pop(k))
        self.win_order = order

    # ---- zip lines
    def zip_pts(self, z):
        a, b = self.surfaces.get(z[0]), self.surfaces.get(z[1])
        if not a or not b: return None
        ax, ay = a.x + a.w * z[2], a.y; bx, by = b.x + b.w * z[3], b.y
        sag = 0.09 * math.hypot(bx - ax, by - ay) + 10
        return (ax, ay, (ax + bx) / 2, (ay + by) / 2 + 2 * sag, bx, by)

    @staticmethod
    def bez(p, v):
        a = (1 - v) ** 2; b = 2 * v * (1 - v); c = v * v
        return a * p[0] + b * p[2] + c * p[4], a * p[1] + b * p[3] + c * p[5]

    def update_zips(self):
        ws = [self.surfaces[k] for k in self.win_order[:3] if k in self.surfaces and self.surfaces[k].w >= 260]
        new = []
        for a, b in zip(ws, ws[1:]):
            fa, fb = (0.85, 0.15) if a.x <= b.x else (0.15, 0.85)
            z = (a.key, b.key, fa, fb)
            pts = (a.x + a.w * fa, a.y, b.x + b.w * fb, b.y)
            if math.hypot(pts[2] - pts[0], pts[3] - pts[1]) >= 180: new.append(z)
        self.zips = new

    # ---- ticking
    def tick(self, dt=None):
        now = time.time()
        if dt is None: dt = min(now - self.last, 0.1)
        self.last = now; self.t += dt
        if not self.isVisible(): return
        try:
            self.step_flakes(dt)
            self.actors = [a for a in self.actors if a.update(self, dt)]
            self.update_cover(dt); self.update_snowman(dt)
            self.smooth_acc += dt
            if self.smooth_acc > 0.25:
                self.smooth_acc = 0
                for s in self.surfaces.values():
                    a = s.snow; n = len(a)
                    if n > 2 and max(a) > 0:
                        s.snow = [a[i] * 0.84 + ((a[i - 1] if i else a[i]) + (a[i + 1] if i < n - 1 else a[i])) * 0.08 for i in range(n)]
            self.rings = [r for r in self.rings if self.t - r[2] < 0.8]
            self.stars = [s for s in self.stars if s[4] < 1.0]
            for s in self.stars: s[4] += dt / 0.9
            pos = QtGui.QCursor.pos(); pt = QPointF(pos.x() - self.geo.x(), pos.y() - self.geo.y())
            inter = self.drag is not None or self.frost() is not None or self.hit(pt) is not None
            set_clickthrough(self.hwnd, not inter)
        except Exception as e:
            import traceback; traceback.print_exc()
        self.update()

    def update_cover(self, dt):
        c = self.cfg
        if any(isinstance(a, CoverPlow) for a in self.actors): return
        forced = time.time() < self.force_until
        idle = 9999 if forced else self.idle_s
        if c["snowed_in"] and idle >= c["snowed_idle"]:
            mh = self.H * c["snowed_depth"] / 100.0
            rate = mh / max(5.0, c["snowed_secs"]) * (10 if forced else 1)
            for i in range(len(self.cover)):
                prof = 0.82 + 0.18 * math.sin(i * 0.09 + 1) + 0.1 * math.sin(i * 0.33)
                self.cover[i] = min(mh * prof, self.cover[i] + rate * prof * dt)
        elif max(self.cover) > 1 and idle < 1.5:
            self.actors.append(CoverPlow(self))

    def sm_surface_y(self):
        return self.ground_y + 2.0

    def update_snowman(self, dt):
        if not self.cfg["snowman"]: self.sm_build = 0; return
        self.sm_build = min(1.0, self.sm_build + dt / 1.1)
        sm = self.sm
        if self.drag: return
        if sm["attach"]:
            sf = self.surfaces.get(sm["attach"][0])
            if sf:
                sm["x"] = sf.x + sm["attach"][1]; sm["y"] = sf.y + 2; sm["vy"] = 0; return
            sm["attach"] = None
        gy = self.sm_surface_y()
        if sm["y"] < gy - 0.5:
            sm["vy"] += 900 * dt; sm["y"] = min(gy, sm["y"] + sm["vy"] * dt)
        else:
            sm["y"], sm["vy"] = gy, 0

    def slow_tick(self):
        try:
            self._slow()
        except Exception:
            import traceback; traceback.print_exc()

    def _slow(self):
        c = self.cfg; now = time.time(); self.tick_n += 1
        self.idle_s = idle_seconds()
        self.hidden_auto = session_locked() or foreground_fullscreen(
            self.hwnd, int(self.geo.x() * self.dpr), int(self.geo.y() * self.dpr),
            int(self.geo.width() * self.dpr), int(self.geo.height() * self.dpr))
        should = not (self.paused or self.hidden_auto)
        if should and not self.isVisible(): self.show()
        elif not should and self.isVisible(): self.hide()
        if not should: return
        self.timer.setInterval(66 if on_battery() else 33)
        if self.tick_n % 2 == 0 and c["ziplines"]: self.update_zips()
        elif not c["ziplines"]: self.zips = []
        # zipline riders
        if self.zips and now > self.next_zip and sum(isinstance(a, ZipRider) for a in self.actors) < 2:
            self.next_zip = now + random.uniform(6, 12)
            self.actors.append(ZipRider(random.choice(self.zips), random.choice(["elf", "penguin", "santa"])))
        # shooting stars
        if c["stars"] and now > self.next_star:
            self.next_star = now + random.uniform(8, 20)
            self.stars.append([random.uniform(0.1, 0.8) * self.W, random.uniform(10, 0.25 * self.H), random.uniform(0.6, 1.0) * 700, random.uniform(0.35, 0.6) * 700, 0.0])
        # auto plows (away for a while)
        if c["plow_auto"] and self.idle_s > 25 and now > self.next_plow and sum(isinstance(a, SurfPlow) for a in self.actors) < 2:
            best = max((s for s in self.surfaces.values() if s.vis and sum(s.snow) > 40), key=lambda s: sum(s.snow), default=None)
            if best:
                self.send_plow(best.key); self.next_plow = now + 10
        self.reminders_tick(); self.naughty_tick()
        if self.tick_n % 30 == 0: c.save()

    def send_plow(self, key=None):
        if key is None:
            cand = [s for s in self.surfaces.values() if not s.ground] or [self.surfaces["ground"]]
            sf = max(cand, key=lambda s: sum(s.snow)) if sum(sum(s.snow) for s in cand) > 5 else self.surfaces["ground"]
            key = sf.key
        if any(isinstance(a, SurfPlow) and a.key == key for a in self.actors): return
        self.actors.append(SurfPlow(key, random.random() < 0.5))

    # ---- reminders
    def fire_reminder(self, text, kind=None):
        if any(isinstance(a, Reminder) for a in self.actors): return
        self.actors.append(Reminder(self, text, kind or random.choice(["elf", "santa"])))

    def reminders_tick(self):
        now = time.time(); wd = datetime.datetime.now().weekday()
        for i, r in enumerate(self.cfg["reminders"]):
            try:
                if not r.get("on") or not r["days"][wd]: continue
                last = self.rem_last.setdefault(i, now)
                if now - last >= max(1, int(r["every"])) * 60:
                    self.rem_last[i] = now; self.fire_reminder(r["text"])
            except Exception:
                pass

    # ---- naughty list
    def naughty_tick(self):
        c = self.cfg
        if not c["naughty_on"] or not IS_WIN or any(isinstance(a, NaughtyScene) for a in self.actors): return
        hwnd, title, proc = foreground_info()
        if not hwnd or hwnd == self.hwnd: return
        tl = title.lower(); browser = proc in BROWSERS; hit = None
        for ent in c["naughty"]:
            for k in ent["keys"]:
                k = k.lower().strip()
                if k and ((browser and k in tl) or (not browser and k in proc)):
                    hit = ent; break
            if hit: break
        if not hit: return
        day = datetime.date.today().isoformat(); u = c["usage"]
        if u.get("day") != day: u.clear(); u["day"] = day
        u[hit["name"]] = u.get(hit["name"], 0) + 1
        now = time.time()
        if now < self.naughty_cool.get(hit["name"], 0): return
        if u[hit["name"]] > c["naughty_allow"] * 60:
            self.naughty_cool[hit["name"]] = now + 25
            self.trigger_naughty(hit["name"], hwnd, browser)

    def trigger_naughty(self, name, hwnd, browser):
        self.actors.append(NaughtyScene(name, hwnd, browser, self.cfg["naughty_mode"]))

    # ---- interaction
    def sm_scale(self): return 1.0
    def sm_rect(self):
        s = self.sm; return QRectF(s["x"] - 52, s["y"] - 140, 104, 142)
    def present_pending(self):
        return max(0, min(self.cfg["orn_total"] // 3, len(UNLOCKS)) - len(self.cfg["unlocked"]))
    def present_pos(self, i): return self.cfg["tree_x"] + 92 + i * 30, self.ground_y + 2
    def tree_base(self): return self.cfg["tree_x"], self.ground_y + 2

    def hit(self, pt):
        c = self.cfg
        for a in reversed(self.actors):
            if isinstance(a, Reminder) and a.state != "out" and a.rect(self).contains(pt): return ("actor", a)
        if c["snowman"] and self.sm_build >= 1 and self.sm_rect().contains(pt): return ("snowman", None)
        if c["tree"]:
            tx, gy = self.tree_base()
            for i in range(self.present_pending()):
                px, py = self.present_pos(i)
                if QRectF(px - 16, py - 36, 32, 36).contains(pt): return ("present", i)
            if tree_hit(pt.x() - tx, pt.y() - gy): return ("tree", None)
        return None

    def mousePressEvent(self, e):
        pt = e.position(); h = self.hit(pt)
        if not h: return
        kind, obj = h
        if kind == "snowman":
            self.drag = dict(dx=pt.x() - self.sm["x"], dy=self.sm["y"] - pt.y(), moved=False, start=pt)
        elif kind == "tree": self.hang_ornament(pt)
        elif kind == "present": self.open_present()
        elif kind == "actor": obj.dismiss()

    def mouseMoveEvent(self, e):
        if self.drag:
            pt = e.position()
            if (pt - self.drag["start"]).manhattanLength() > 5: self.drag["moved"] = True
            if self.drag["moved"]:
                self.sm["x"] = pt.x() - self.drag["dx"]; self.sm["y"] = pt.y() + self.drag["dy"]
                self.sm["attach"] = None; self.sm["vy"] = 0

    def mouseReleaseEvent(self, e):
        if not self.drag: return
        d, self.drag = self.drag, None
        sm = self.sm
        if not d["moved"]: self.speak(); return
        best = None
        for s in self.surfaces.values():
            if s.ground: continue
            if s.x + 12 <= sm["x"] <= s.x + s.w - 12 and abs(sm["y"] - s.y) < 80:
                b = int((sm["x"] - s.x) / BIN)
                if b < len(s.vis) and s.vis[b] and (best is None or abs(sm["y"] - s.y) < abs(sm["y"] - best.y)): best = s
        if best: sm["attach"] = (best.key, sm["x"] - best.x)
        else:
            sm["x"] = max(50, min(self.W - 50, sm["x"])); self.cfg["sm_x"] = sm["x"]; self.cfg.save()

    def speak(self, text=None):
        if text is None:
            today = datetime.date.today(); x = datetime.date(today.year, 12, 25)
            if today > x: x = datetime.date(today.year + 1, 12, 25)
            n = (x - today).days
            text = "It's Christmas! Merry Christmas!" if n == 0 else random.choice(SNOWMAN_LINES).format(n=n)
        self.sm_say = (text, time.time() + 4.5)

    def hang_ornament(self, pt):
        tx, gy = self.tree_base(); c = self.cfg
        ci = random.randrange(6); c["ornaments"].append([pt.x() - tx, pt.y() - gy, ci]); c["orn_total"] += 1
        if len(c["ornaments"]) > 60: c["ornaments"].pop(0)
        self.rings.append((pt.x(), pt.y(), self.t, ORN_COLORS[ci])); c.save()

    def open_present(self):
        c = self.cfg
        for key, label in UNLOCKS:
            if key not in c["unlocked"]:
                c["unlocked"].append(key)
                if key == "top_hat": c["hat"] = "top_hat"
                if key == "beanie": c["hat"] = "beanie"
                if key == "scarf_blue": c["scarf"] = "blue"
                c.save()
                tx, gy = self.tree_base(); self.msg = ("You unlocked %s!" % label, time.time() + 5)
                return

    # ---- painting
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self.cfg; t = self.t
        try:
            if c["aurora"]: self.draw_aurora(p)
            if c["lights"]: self.draw_lights(p)
            if c["stars"]: self.draw_stars(p)
            for s in self.surfaces.values(): self.draw_snow(p, s)
            self.draw_cover(p)
            if c["ziplines"]: self.draw_zips(p)
            if c["tree"]:
                tx, gy = self.tree_base()
                draw_tree(p, tx, gy, c, t, c["ornaments"], self.rings)
                for i in range(self.present_pending()):
                    px, py = self.present_pos(i); draw_present(p, px, py, PRESENT_COLORS[i % 7], t, i)
                if self.msg[1] > time.time(): bubble(p, tx + 40, gy - 215, self.msg[0], self.W)
            if c["snowman"]:
                sm = self.sm
                draw_snowman(p, sm["x"], sm["y"], 1.0, self.sm_build, c["hat"], c["scarf"], "glasses" in c["unlocked"], t)
                if self.sm_say[1] > time.time() and self.sm_build >= 1: bubble(p, sm["x"], sm["y"] - 150, self.sm_say[0], self.W)
            p.setPen(QPen(col("#8fb0d0", 120), 0.8)); p.setBrush(col("#ffffff", 235))
            for fl in self.flakes: p.drawEllipse(QPointF(fl.x, fl.y), fl.r, fl.r)
            for fl in self.temp: p.drawEllipse(QPointF(fl.x, fl.y), fl.r, fl.r)
            for a in self.actors:
                if not isinstance(a, NaughtyScene) or a.mode == "santa": a.draw(self, p)
            for a in self.actors:
                if isinstance(a, NaughtyScene) and a.mode == "frost": a.draw(self, p)
        except Exception:
            import traceback; traceback.print_exc()
        p.end()

    def draw_snow(self, p, s):
        n = len(s.snow)
        if n == 0 or max(s.snow) < 0.5: return
        p.setPen(QPen(col("#c4d6e8"), 1)); p.setBrush(col("#fbfdff", 245))
        i = 0
        while i < n:
            if not s.vis[i] or s.snow[i] < 0.4: i += 1; continue
            j = i
            while j < n and s.vis[j] and s.snow[j] >= 0.4: j += 1
            path = QPainterPath(); path.moveTo(s.x + i * BIN, s.y + 1)
            for k in range(i, j): path.lineTo(s.x + k * BIN + BIN / 2, s.y - s.snow[k])
            path.lineTo(s.x + j * BIN - BIN / 2, s.y + 1); path.closeSubpath()
            p.drawPath(path); i = j

    def draw_cover(self, p):
        if max(self.cover) < 1: return
        path = QPainterPath(); path.moveTo(0, self.H)
        for i, h in enumerate(self.cover): path.lineTo(i * BIN, self.H - h)
        path.lineTo(len(self.cover) * BIN, self.H); path.closeSubpath()
        g = QtGui.QLinearGradient(0, self.H * 0.5, 0, self.H); g.setColorAt(0, QColor(250, 253, 255, 232)); g.setColorAt(1, QColor(228, 240, 252, 240))
        p.setPen(QPen(col("#cfe0f0"), 1.5)); p.setBrush(QBrush(g)); p.drawPath(path)

    def draw_aurora(self, p):
        t, W = self.t, self.W
        for r, g, b, ph, y0, amp in ((60, 255, 170, 0.0, 40, 150), (90, 190, 255, 2.1, 80, 130), (170, 120, 255, 4.0, 60, 110)):
            top = [(x, y0 + math.sin(x * 0.004 + t * 0.25 + ph) * 28 + math.sin(x * 0.011 - t * 0.4 + ph) * 12) for x in range(0, W + 41, 40)]
            path = QPainterPath(); path.moveTo(0, top[0][1])
            for x, y in top: path.lineTo(x, y)
            for x, y in reversed(top): path.lineTo(x, y + amp)
            gr = QtGui.QLinearGradient(0, y0 - 40, 0, y0 + amp + 30)
            gr.setColorAt(0, QColor(r, g, b, 0)); gr.setColorAt(0.4, QColor(r, g, b, int(60 + 28 * math.sin(t * 0.7 + ph)))); gr.setColorAt(1, QColor(r, g, b, 0))
            p.fillPath(path, QBrush(gr))

    def draw_lights(self, p):
        W, t = self.W, self.t; S = 180.0
        cols = ["#ff595e", "#ffca3a", "#8ac926", "#1982c4", "#ff9f1c"]
        wire = QPainterPath(); wire.moveTo(0, 2)
        for x in range(0, W + 6, 6): wire.lineTo(x, 3 + 16 * math.sin(math.pi * (x % S) / S))
        p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(col("#14532d", 230), 2)); p.drawPath(wire)
        p.setPen(Qt.PenStyle.NoPen)
        for i, x in enumerate(range(18, W, 38)):
            y = 3 + 16 * math.sin(math.pi * (x % S) / S) + 5
            a = int(150 + 105 * math.sin(t * 2.2 + i * 1.3)); cc = cols[i % 5]
            p.setBrush(col(cc, int(a * 0.28))); p.drawEllipse(QPointF(x, y + 3), 10, 10)
            p.setBrush(col(cc, a)); p.drawEllipse(QPointF(x, y + 3), 4, 5.5)

    def draw_stars(self, p):
        for x, y, dx, dy, k in self.stars:
            a = math.sin(k * math.pi); hx, hy = x + dx * k, y + dy * k
            g = QtGui.QLinearGradient(hx, hy, hx - dx * 0.25, hy - dy * 0.25)
            g.setColorAt(0, QColor(255, 255, 255, int(255 * a))); g.setColorAt(1, QColor(255, 255, 255, 0))
            p.setPen(QPen(QBrush(g), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(hx, hy), QPointF(hx - dx * 0.25, hy - dy * 0.25))

    def draw_zips(self, p):
        cols = ["#ff595e", "#ffca3a", "#8ac926", "#1982c4", "#ff9f1c"]
        for z in self.zips:
            pts = self.zip_pts(z)
            if not pts: continue
            path = QPainterPath(); path.moveTo(pts[0], pts[1]); path.quadTo(pts[2], pts[3], pts[4], pts[5])
            p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QPen(col("#2b2b2b", 210), 1.8)); p.drawPath(path)
            ln = math.hypot(pts[4] - pts[0], pts[5] - pts[1]); n = max(3, int(ln / 34))
            p.setPen(Qt.PenStyle.NoPen)
            for i in range(1, n):
                v = i / n; x, y = self.bez(pts, v)
                a = int(150 + 105 * math.sin(self.t * 2.4 + i * 1.4)); cc = cols[i % 5]
                p.setBrush(col(cc, int(a * 0.3))); p.drawEllipse(QPointF(x, y + 5), 8, 8)
                p.setBrush(col(cc, a)); p.drawEllipse(QPointF(x, y + 5), 3.2, 4.4)

    def closeEvent(self, e): e.ignore()

# --------------------------------------------------------------------------- settings UI + tray
def make_icon():
    pm = QtGui.QPixmap(64, 64); pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(col("#1d4e89")); p.setPen(Qt.PenStyle.NoPen); p.drawEllipse(2, 2, 60, 60)
    p.setPen(QPen(col("#ffffff"), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    for k in range(3):
        a = k * math.pi / 3; p.drawLine(QPointF(32 + math.cos(a) * 20, 32 + math.sin(a) * 20), QPointF(32 - math.cos(a) * 20, 32 - math.sin(a) * 20))
    p.end(); return QtGui.QIcon(pm)

class SettingsDialog(QtWidgets.QDialog):
    def __init__(self, ov):
        super().__init__()
        self.ov, self.cfg = ov, ov.cfg
        self.setWindowTitle("MerryMode settings"); self.setWindowIcon(make_icon()); self.resize(640, 480)
        tabs = QtWidgets.QTabWidget(); lay = QtWidgets.QVBoxLayout(self); lay.addWidget(tabs)
        # snow
        w = QtWidgets.QWidget(); f = QtWidgets.QFormLayout(w)
        for label, key, lo, hi, div in (("How much falls", "amount", 0, 600, 1), ("Flake size", "size", 50, 250, 100),
                                        ("Fall speed", "speed", 30, 250, 100), ("Wind gustiness", "wind", 0, 300, 100)):
            sl = QtWidgets.QSlider(Qt.Orientation.Horizontal); sl.setRange(lo, hi); sl.setValue(int(self.cfg[key] * div))
            sl.valueChanged.connect(lambda v, k=key, d=div: self.setv(k, v / d if d > 1 else v)); f.addRow(label, sl)
        f.addRow(self.chk("Snow falls", "snow_on")); f.addRow(self.chk("Snow piles up on top of windows", "settle"))
        f.addRow(self.chk("Little plow clears windows when you're away", "plow_auto"))
        tabs.addTab(w, "Snow")
        # scenery
        w = QtWidgets.QWidget(); f = QtWidgets.QFormLayout(w)
        for label, key in (("Twinkling string lights", "lights"), ("Northern lights (aurora)", "aurora"), ("Shooting stars", "stars"),
                           ("Snowman roommate", "snowman"), ("Christmas tree", "tree"), ("Ziplines between windows", "ziplines")):
            f.addRow(self.chk(label, key))
        hat = QtWidgets.QComboBox(); hats = [("Santa hat", "santa"), ("No hat", "none")]
        if "top_hat" in self.cfg["unlocked"]: hats.append(("Top hat", "top_hat"))
        if "beanie" in self.cfg["unlocked"]: hats.append(("Beanie", "beanie"))
        for n, v in hats: hat.addItem(n, v)
        hat.setCurrentIndex(max(0, [v for _, v in hats].index(self.cfg["hat"]) if self.cfg["hat"] in [v for _, v in hats] else 0))
        hat.currentIndexChanged.connect(lambda i: self.setv("hat", hat.itemData(i))); f.addRow("Snowman hat", hat)
        sc = QtWidgets.QComboBox(); scs = [("Red", "red"), ("Green", "green")] + ([("Blue", "blue")] if "scarf_blue" in self.cfg["unlocked"] else [])
        for n, v in scs: sc.addItem(n, v)
        sc.setCurrentIndex(max(0, [v for _, v in scs].index(self.cfg["scarf"]) if self.cfg["scarf"] in [v for _, v in scs] else 0))
        sc.currentIndexChanged.connect(lambda i: self.setv("scarf", sc.itemData(i))); f.addRow("Snowman scarf", sc)
        f.addRow(QtWidgets.QLabel("Click the tree to hang ornaments. Every 3 ornaments a present appears: click it to unlock decorations."))
        tabs.addTab(w, "Scenery")
        # snowed in
        w = QtWidgets.QWidget(); f = QtWidgets.QFormLayout(w)
        f.addRow(self.chk("Get snowed in when I'm away", "snowed_in"))
        for label, key, lo, hi, suf in (("Start after idle for", "snowed_idle", 10, 1800, " s"), ("Takes this long to pile up", "snowed_secs", 10, 1800, " s"), ("How deep (% of screen)", "snowed_depth", 5, 80, " %")):
            sp = QtWidgets.QSpinBox(); sp.setRange(lo, hi); sp.setSuffix(suf); sp.setValue(int(self.cfg[key])); sp.valueChanged.connect(lambda v, k=key: self.setv(k, v)); f.addRow(label, sp)
        tabs.addTab(w, "Snowed in")
        # reminders
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
        self.tbl = QtWidgets.QTableWidget(0, 10); self.tbl.setHorizontalHeaderLabels(["On", "Reminder", "Every (min)", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
        self.tbl.horizontalHeader().setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self._fill = False; self.fill_table(); self.tbl.itemChanged.connect(lambda _: self.collect()); v.addWidget(self.tbl)
        hb = QtWidgets.QHBoxLayout()
        for label, fn in (("Add", self.add_row), ("Remove", self.del_row), ("Test selected", self.test_row)):
            b = QtWidgets.QPushButton(label); b.clicked.connect(fn); hb.addWidget(b)
        v.addLayout(hb); tabs.addTab(w, "Reminders")
        # naughty
        w = QtWidgets.QWidget(); f = QtWidgets.QFormLayout(w)
        f.addRow(self.chk("Santa's Naughty List is on", "naughty_on"))
        mode = QtWidgets.QComboBox(); mode.addItem("Santa closes it", "santa"); mode.addItem("Freeze the screen with frost", "frost")
        mode.setCurrentIndex(0 if self.cfg["naughty_mode"] == "santa" else 1); mode.currentIndexChanged.connect(lambda i: self.setv("naughty_mode", mode.itemData(i))); f.addRow("When time's up", mode)
        al = QtWidgets.QSpinBox(); al.setRange(0, 600); al.setSuffix(" min/day (0 = instant)"); al.setValue(int(self.cfg["naughty_allow"])); al.valueChanged.connect(lambda v: self.setv("naughty_allow", v)); f.addRow("Daily allowance", al)
        self.nl = QtWidgets.QPlainTextEdit("\n".join("%s: %s" % (e["name"], ", ".join(e["keys"])) for e in self.cfg["naughty"]))
        self.nl.textChanged.connect(self.parse_naughty); f.addRow(QtWidgets.QLabel("One per line  -  Name: words to look for.\nBrowsers: matched on the tab title (Santa closes just the tab).\nOther apps: matched on the app's file name (e.g. steam, discord)."))
        f.addRow(self.nl); tabs.addTab(w, "Naughty List")
        # general
        w = QtWidgets.QWidget(); f = QtWidgets.QFormLayout(w)
        a = QtWidgets.QCheckBox("Start MerryMode when Windows starts"); a.setChecked(bool(self.cfg["autostart"])); a.toggled.connect(self.autostart); f.addRow(a)
        f.addRow(QtWidgets.QLabel("Snow globe shortcut: Ctrl + Alt + G\nSnow hides itself during full-screen apps and when the PC is locked.\nEverything stays on your computer. Nothing is sent anywhere."))
        tabs.addTab(w, "General")

    def autostart(self, on):
        try: set_autostart(on)
        except Exception as e: print(e)
        self.setv("autostart", on)

    def setv(self, k, v): self.cfg[k] = v; self.cfg.save()
    def chk(self, label, key):
        c = QtWidgets.QCheckBox(label); c.setChecked(bool(self.cfg[key])); c.toggled.connect(lambda v, k=key: self.setv(k, v)); return c

    def fill_table(self):
        self._fill = True; t = self.tbl; t.setRowCount(0)
        for r in self.cfg["reminders"]:
            row = t.rowCount(); t.insertRow(row)
            def ck(on):
                it = QtWidgets.QTableWidgetItem(); it.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
                it.setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked); return it
            t.setItem(row, 0, ck(r["on"])); t.setItem(row, 1, QtWidgets.QTableWidgetItem(r["text"])); t.setItem(row, 2, QtWidgets.QTableWidgetItem(str(r["every"])))
            for d in range(7): t.setItem(row, 3 + d, ck(r["days"][d]))
        self._fill = False

    def collect(self):
        if self._fill: return
        out = []
        for row in range(self.tbl.rowCount()):
            g = lambda c: self.tbl.item(row, c)
            try: every = max(1, int(g(2).text()))
            except Exception: every = 30
            out.append({"on": g(0).checkState() == Qt.CheckState.Checked, "text": g(1).text() or "Hello!", "every": every,
                        "days": [g(3 + d).checkState() == Qt.CheckState.Checked for d in range(7)]})
        self.cfg["reminders"] = out; self.cfg.save()

    def add_row(self):
        self.cfg["reminders"].append({"on": True, "text": "Stretch!", "every": 60, "days": [True] * 7}); self.fill_table(); self.cfg.save()
    def del_row(self):
        r = self.tbl.currentRow()
        if r >= 0: self.cfg["reminders"].pop(r); self.fill_table(); self.cfg.save()
    def test_row(self):
        r = self.tbl.currentRow()
        if r >= 0: self.ov.fire_reminder(self.cfg["reminders"][r]["text"])

    def parse_naughty(self):
        out = []
        for line in self.nl.toPlainText().splitlines():
            if ":" in line:
                n, k = line.split(":", 1); keys = [x.strip() for x in k.split(",") if x.strip()]
                if n.strip() and keys: out.append({"name": n.strip(), "keys": keys})
        self.cfg["naughty"] = out; self.cfg.save()

class Tray:
    def __init__(self, app, ov):
        self.app, self.ov, self.cfg = app, ov, ov.cfg; self.dlg = None
        self.tray = QtWidgets.QSystemTrayIcon(make_icon()); self.tray.setToolTip("MerryMode")
        m = QtWidgets.QMenu(); self.menu = m
        for label, key in (("Snow", "snow_on"), ("Snow settles on windows", "settle"), ("Snowman", "snowman"), ("Tree", "tree"),
                           ("Ziplines", "ziplines"), ("String lights", "lights"), ("Aurora", "aurora"), ("Shooting stars", "stars"),
                           ("Santa's Naughty List", "naughty_on")):
            a = m.addAction(label); a.setCheckable(True); a.setChecked(bool(self.cfg[key]))
            a.toggled.connect(lambda v, k=key: (self.cfg.__setitem__(k, v), self.cfg.save()))
        m.addSeparator()
        m.addAction("Snow globe  (Ctrl+Alt+G)", ov.snow_globe)
        m.addAction("Send the plow", lambda: ov.send_plow())
        m.addAction("Get snowed in (preview)", lambda: setattr(ov, "force_until", time.time() + 6))
        m.addAction("Snowman: say something", lambda: ov.speak())
        m.addAction("Reminder test", lambda: ov.fire_reminder("Drink water!"))
        m.addSeparator()
        self.pa = m.addAction("Pause everything"); self.pa.setCheckable(True); self.pa.toggled.connect(self.pause)
        m.addAction("Settings...", self.settings)
        m.addAction("Quit MerryMode", self.quit)
        self.tray.setContextMenu(m); self.tray.activated.connect(lambda r: self.settings() if r == QtWidgets.QSystemTrayIcon.ActivationReason.DoubleClick else None)
        self.tray.show()
    def pause(self, on):
        self.ov.paused = on
        if on: self.ov.hide()
        else: self.ov.show()
    def settings(self):
        if self.dlg is None or not self.dlg.isVisible(): self.dlg = SettingsDialog(self.ov)
        self.dlg.show(); self.dlg.raise_(); self.dlg.activateWindow()
    def quit(self):
        self.cfg.save()
        if IS_WIN: user32.UnregisterHotKey(None, 1)
        self.tray.hide(); self.app.quit()

def main():
    app = QtWidgets.QApplication(sys.argv); app.setQuitOnLastWindowClosed(False); app.setApplicationName("MerryMode")
    lock = QtCore.QLockFile(os.path.join(tempfile.gettempdir(), "merrymode.lock"))
    if not lock.tryLock(100): return 0
    cfg = Settings(); ov = Overlay(cfg); ov.show(); tray = Tray(app, ov)
    if IS_WIN:
        hk = HotkeyFilter(ov.snow_globe); app.installNativeEventFilter(hk)
        user32.RegisterHotKey(None, 1, 0x1 | 0x2 | 0x4000, ord("G"))
    ov.speak("Merry Christmas! Click me.")
    tray.tray.showMessage("MerryMode", "Snow is falling! Right-click the tray icon for options.", QtWidgets.QSystemTrayIcon.MessageIcon.Information, 4000)
    rc = app.exec(); cfg.save(); return rc

if __name__ == "__main__":
    sys.exit(main())
