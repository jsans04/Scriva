"""Utilidades de evidência: PNG com cores certas, captura de tela, cliques."""

import ctypes
import struct
import time
import zlib
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

user32.GetDC.restype = wintypes.HDC
user32.GetDC.argtypes = [wintypes.HWND]
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.BitBlt.argtypes = [
    wintypes.HDC,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HDC,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.DWORD,
]
gdi32.GetDIBits.argtypes = [
    wintypes.HDC,
    wintypes.HBITMAP,
    wintypes.UINT,
    wintypes.UINT,
    ctypes.c_void_p,
    ctypes.c_void_p,
    wintypes.UINT,
]
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wintypes.HDC]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", ctypes.c_long),
        ("biHeight", ctypes.c_long),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", ctypes.c_long),
        ("biYPelsPerMeter", ctypes.c_long),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


def salvar_png_bgra(path, w, h, bgra):
    """BGRA top-down (byte0=B) -> PNG RGB."""
    linhas = []
    for y in range(h):
        b = bgra[y * w * 4 : (y + 1) * w * 4]
        linha = bytearray(w * 3)
        linha[0::3] = b[2::4]
        linha[1::3] = b[1::4]
        linha[2::3] = b[0::4]
        linhas.append(b"\x00" + bytes(linha))
    raw = b"".join(linhas)

    def chunk(tipo, dados):
        c = struct.pack(">I", len(dados)) + tipo + dados
        return c + struct.pack(">I", zlib.crc32(tipo + dados) & 0xFFFFFFFF)

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)))
        f.write(chunk(b"IDAT", zlib.compress(raw, 6)))
        f.write(chunk(b"IEND", b""))


def capturar(x, y, w, h):
    hdc = user32.GetDC(None)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    old = gdi32.SelectObject(mdc, bmp)
    ok = gdi32.BitBlt(mdc, 0, 0, w, h, hdc, x, y, 0x00CC0020 | 0x40000000)
    info = BITMAPINFO()
    info.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    info.bmiHeader.biWidth = w
    info.bmiHeader.biHeight = -h
    info.bmiHeader.biPlanes = 1
    info.bmiHeader.biBitCount = 32
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(info), 0)
    gdi32.SelectObject(mdc, old)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mdc)
    user32.ReleaseDC(None, hdc)
    if not ok:
        raise OSError("BitBlt falhou")
    return buf.raw[: w * h * 4]


def foto(path, x, y, w, h):
    salvar_png_bgra(path, w, h, capturar(x, y, w, h))


def ampliar(bgra, w, h, fator):
    """Vizinho mais próximo, para ampliar detalhes."""
    out = bytearray()
    for y in range(h):
        linha = bytearray()
        base = y * w * 4
        for x in range(w):
            px = bgra[base + x * 4 : base + x * 4 + 4]
            linha += px * fator
        for _ in range(fator):
            out += linha
    return bytes(out), w * fator, h * fator


def encontrar_janela(pid, classe=None):
    res = []
    Proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, lp):
        p = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value == pid:
            nome = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, nome, 256)
            if classe is None or nome.value == classe:
                res.append(hwnd)
        return True

    user32.EnumWindows(Proc(cb), 0)
    return res[0] if res else None


def retangulo(hwnd):
    rc = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rc))
    return rc.left, rc.top, rc.right - rc.left, rc.bottom - rc.top


def trazer_frente(hwnd, topo=True, hwnd_inserir=None):
    """Coloca a janela na frente (topmost) para a captura da tela pegá-la."""
    user32.ShowWindow(hwnd, 5)
    if topo:
        user32.SetWindowPos(
            hwnd, hwnd_inserir or -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040
        )
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.3)


def clicar(hwnd, x, y, espera=0.45):
    """Clique real na janela (coordenadas de cliente) via PostMessage."""
    lp = (int(y) << 16) | (int(x) & 0xFFFF)
    user32.PostMessageW(hwnd, 0x0200, 0, lp)  # move
    user32.PostMessageW(hwnd, 0x0201, 1, lp)  # lbutton down
    time.sleep(0.05)
    user32.PostMessageW(hwnd, 0x0202, 0, lp)  # lbutton up
    time.sleep(espera)


def mover(hwnd, x, y):
    lp = (int(y) << 16) | (int(x) & 0xFFFF)
    user32.PostMessageW(hwnd, 0x0200, 0, lp)
    time.sleep(0.15)

def key_press(vk, hold=0.08):
    """Aperta e solta uma tecla de verdade (keybd_event)."""
    user32.keybd_event(vk, 0, 0, 0)
    time.sleep(hold)
    user32.keybd_event(vk, 0, 2, 0)

