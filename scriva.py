#!/usr/bin/env python3
"""Scriva — ditado por voz local e leve para Windows (ARM64 e x64).

Mesmo comportamento do Hex: segure (ou toque) a tecla, fale, e o texto
cola onde o cursor estiver. Histórico pesquisável, vocabulário,
substituições, scripts de saída por aplicativo, reuniões (microfone),
transcrição de arquivo, CLI, MCP e API local opcional.
Só biblioteca padrão do Python + whisper.cpp. Nenhum áudio sai do PC.
Implementação original.
"""

import argparse
import array
import ctypes
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import wave
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))  # Python embutido tem sys.path restrito

from scriva_core import (
    MODELOS,
    TECLAS,
    buscar_historico,
    buscar_reunioes,
    carregar_config,
    comando_parakeet,
    comando_whisper,
    estatisticas_historico,
    listar_reunioes,
    limpar_texto,
    mensagem_erro_whisper,
    podar_historico,
    processar_saida,
    registrar_historico,
    salvar_config,
    segmentos_parakeet,
)

CFG = carregar_config(BASE / "config.json")
TAXA = 16000
WIN = sys.platform == "win32"
if WIN:
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    winmm = ctypes.windll.winmm
    gdi32 = ctypes.windll.gdi32

    # Protótipos 64 bits: sem argtypes/restype, o ctypes assume int de
    # 32 bits e qualquer handle/ponteiro acima de 2 GB estoura com
    # OverflowError (acontecia com as janelas e a animação neste PC).
    def _proto(lib, nome, restype, *argtypes):
        func = getattr(lib, nome)
        func.restype = restype
        func.argtypes = list(argtypes)
        return func

    _H, _I, _U = wintypes.HWND, ctypes.c_int, wintypes.UINT
    _WP, _LP = wintypes.WPARAM, wintypes.LPARAM
    _proto(user32, "DefWindowProcW", ctypes.c_ssize_t, _H, _U, _WP, _LP)
    _proto(
        user32,
        "CreateWindowExW",
        _H,
        wintypes.DWORD,
        ctypes.c_wchar_p,
        ctypes.c_wchar_p,
        wintypes.DWORD,
        _I,
        _I,
        _I,
        _I,
        _H,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
    )
    _proto(user32, "RegisterClassW", wintypes.ATOM, ctypes.c_void_p)
    _proto(user32, "GetMessageW", wintypes.BOOL, ctypes.c_void_p, _H, _U, _U)
    _proto(user32, "TranslateMessage", wintypes.BOOL, ctypes.c_void_p)
    _proto(user32, "DispatchMessageW", _LP, ctypes.c_void_p)
    _proto(user32, "PostQuitMessage", None, _I)
    _proto(user32, "PostThreadMessageW", wintypes.BOOL, wintypes.DWORD, _U, _WP, _LP)
    _proto(user32, "SetTimer", _WP, _H, _WP, _U, ctypes.c_void_p)
    _proto(user32, "ShowWindow", wintypes.BOOL, _H, _I)
    _proto(user32, "SetForegroundWindow", wintypes.BOOL, _H)
    _proto(user32, "SetWindowPos", wintypes.BOOL, _H, _H, _I, _I, _I, _I, _U)
    _proto(user32, "InvalidateRect", wintypes.BOOL, _H, ctypes.c_void_p, wintypes.BOOL)
    _proto(user32, "BeginPaint", ctypes.c_void_p, _H, ctypes.c_void_p)
    _proto(user32, "EndPaint", wintypes.BOOL, _H, ctypes.c_void_p)
    _proto(
        user32,
        "DrawTextW",
        _I,
        ctypes.c_void_p,
        ctypes.c_wchar_p,
        _I,
        ctypes.c_void_p,
        _U,
    )
    _proto(user32, "SetWindowTextW", wintypes.BOOL, _H, ctypes.c_wchar_p)
    _proto(user32, "GetWindowTextW", _I, _H, ctypes.c_void_p, _I)
    _proto(user32, "SendMessageW", _LP, _H, _U, _WP, _LP)
    _proto(user32, "LoadIconW", ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
    _proto(user32, "LoadCursorW", ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
    _proto(user32, "SystemParametersInfoW", wintypes.BOOL, _U, _U, ctypes.c_void_p, _U)
    _proto(
        user32,
        "SetLayeredWindowAttributes",
        wintypes.BOOL,
        _H,
        wintypes.DWORD,
        ctypes.c_byte,
        wintypes.DWORD,
    )
    _proto(user32, "SetWindowRgn", _I, _H, ctypes.c_void_p, wintypes.BOOL)
    _proto(user32, "GetForegroundWindow", _H)
    _proto(gdi32, "CreateSolidBrush", ctypes.c_void_p, wintypes.DWORD)
    _proto(gdi32, "CreatePen", ctypes.c_void_p, _I, _I, wintypes.DWORD)
    _proto(gdi32, "CreateFontW", ctypes.c_void_p, *([_I] * 13), ctypes.c_wchar_p)
    _proto(gdi32, "SelectObject", ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
    _proto(gdi32, "GetStockObject", ctypes.c_void_p, _I)
    _proto(gdi32, "CreateRoundRectRgn", ctypes.c_void_p, *([_I] * 6))
    _proto(gdi32, "RoundRect", wintypes.BOOL, ctypes.c_void_p, *([_I] * 6))
    _proto(gdi32, "Polyline", wintypes.BOOL, ctypes.c_void_p, ctypes.c_void_p, _I)
    _proto(gdi32, "Polygon", wintypes.BOOL, ctypes.c_void_p, ctypes.c_void_p, _I)
    _proto(gdi32, "Ellipse", wintypes.BOOL, ctypes.c_void_p, *([_I] * 4))
    _proto(
        gdi32,
        "MoveToEx",
        wintypes.BOOL,
        ctypes.c_void_p,
        _I,
        _I,
        ctypes.c_void_p,
    )
    _proto(gdi32, "LineTo", wintypes.BOOL, ctypes.c_void_p, _I, _I)
    _proto(gdi32, "SetBkMode", _I, ctypes.c_void_p, _I)
    _proto(gdi32, "SetTextColor", wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)
    _proto(kernel32, "GetModuleHandleW", ctypes.c_void_p, ctypes.c_wchar_p)
    _proto(kernel32, "GetCurrentThreadId", wintypes.DWORD)
    # Área de transferência / processos / eventos: sem estes protótipos o
    # handle vinha truncado (int 32 bits) e o Scriva morria ao colar o texto.
    _proto(kernel32, "GlobalAlloc", ctypes.c_void_p, wintypes.UINT, ctypes.c_size_t)
    _proto(kernel32, "GlobalLock", ctypes.c_void_p, ctypes.c_void_p)
    _proto(kernel32, "GlobalUnlock", wintypes.BOOL, ctypes.c_void_p)
    _proto(kernel32, "GlobalFree", ctypes.c_void_p, ctypes.c_void_p)
    _proto(
        kernel32,
        "OpenProcess",
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.BOOL,
        wintypes.DWORD,
    )
    _proto(
        kernel32,
        "QueryFullProcessImageNameW",
        wintypes.BOOL,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.c_wchar_p,
        ctypes.POINTER(wintypes.DWORD),
    )
    _proto(kernel32, "CloseHandle", wintypes.BOOL, ctypes.c_void_p)
    _proto(
        kernel32,
        "CreateMutexW",
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.BOOL,
        ctypes.c_wchar_p,
    )
    _proto(
        kernel32,
        "CreateEventW",
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.BOOL,
        wintypes.BOOL,
        ctypes.c_wchar_p,
    )
    _proto(kernel32, "SetEvent", wintypes.BOOL, ctypes.c_void_p)
    _proto(
        kernel32, "WaitForSingleObject", wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD
    )
    _proto(kernel32, "GetLastError", wintypes.DWORD)
    _proto(user32, "OpenClipboard", wintypes.BOOL, _H)
    _proto(user32, "CloseClipboard", wintypes.BOOL)
    _proto(user32, "EmptyClipboard", wintypes.BOOL)
    _proto(user32, "GetClipboardData", ctypes.c_void_p, _U)
    _proto(user32, "SetClipboardData", ctypes.c_void_p, _U, ctypes.c_void_p)
    _proto(user32, "GetAsyncKeyState", ctypes.c_short, _I)
    _proto(
        user32,
        "keybd_event",
        None,
        ctypes.c_ubyte,
        ctypes.c_ubyte,
        wintypes.DWORD,
        ctypes.c_size_t,
    )
    _proto(
        user32,
        "GetWindowThreadProcessId",
        wintypes.DWORD,
        _H,
        ctypes.POINTER(wintypes.DWORD),
    )
    _proto(user32, "MessageBoxW", _I, _H, ctypes.c_wchar_p, ctypes.c_wchar_p, _U)
    _proto(
        winmm,
        "PlaySoundW",
        wintypes.BOOL,
        ctypes.c_wchar_p,
        ctypes.c_void_p,
        wintypes.DWORD,
    )
    _proto(
        winmm,
        "waveInOpen",
        _U,
        ctypes.c_void_p,
        _U,
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.c_size_t,
        _U,
    )
    _proto(winmm, "waveInPrepareHeader", _U, ctypes.c_void_p, ctypes.c_void_p, _U)
    _proto(winmm, "waveInAddBuffer", _U, ctypes.c_void_p, ctypes.c_void_p, _U)
    _proto(winmm, "waveInUnprepareHeader", _U, ctypes.c_void_p, ctypes.c_void_p, _U)
    _proto(winmm, "waveInStart", _U, ctypes.c_void_p)
    _proto(winmm, "waveInStop", _U, ctypes.c_void_p)
    _proto(winmm, "waveInReset", _U, ctypes.c_void_p)
    _proto(winmm, "waveInClose", _U, ctypes.c_void_p)
    # Animação: superfície fora da tela com alpha por pixel (UpdateLayeredWindow).
    _proto(user32, "GetDC", ctypes.c_void_p, _H)
    _proto(user32, "ReleaseDC", _I, _H, ctypes.c_void_p)
    _proto(
        user32,
        "LoadImageW",
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_wchar_p,
        _U,
        _I,
        _I,
        _U,
    )
    _proto(user32, "GetSystemMetrics", _I, _I)
    _proto(
        user32,
        "UpdateLayeredWindow",
        wintypes.BOOL,
        _H,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
    )
    _proto(gdi32, "CreateCompatibleDC", ctypes.c_void_p, ctypes.c_void_p)
    _proto(
        gdi32,
        "CreateDIBSection",
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        _U,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p,
        wintypes.DWORD,
    )
    _proto(gdi32, "DeleteObject", wintypes.BOOL, ctypes.c_void_p)
    _proto(gdi32, "DeleteDC", wintypes.BOOL, ctypes.c_void_p)


def aviso(msg):
    print(f"[Scriva] {msg}", flush=True)


CAMINHO_ICONE = BASE / "scriva.ico"


def icone_app(tamanho=0):
    """Ícone do Scriva (o gato) para janela e bandeja; cai no padrão se faltar."""
    if not WIN:
        return None
    if CAMINHO_ICONE.exists():
        # LR_LOADFROMFILE (+ LR_DEFAULTSIZE quando tamanho == 0)
        bandeira = 0x0010 | (0x0040 if not tamanho else 0)
        h = user32.LoadImageW(None, str(CAMINHO_ICONE), 1, tamanho, tamanho, bandeira)
        if h:
            return h
    return user32.LoadIconW(None, ctypes.c_void_p(32512))


# Estado visível na janela principal (thread-safe o bastante p/ textos).
ESTADO = {"status": "Pronto.", "erro": "", "seq": 0, "erro_transcricao": False}


def definir_status(status, erro=""):
    ESTADO["status"] = status
    ESTADO["erro"] = erro
    ESTADO["seq"] += 1


_alerta_mostrado = set()


def _alerta(msg):
    """Caixa de mensagem (pythonw não tem console p/ ver o aviso)."""
    if not WIN or msg in _alerta_mostrado:
        return
    _alerta_mostrado.add(msg)
    threading.Thread(
        target=lambda: user32.MessageBoxW(None, msg, "Scriva", 0x10 | 0x40000),
        daemon=True,
    ).start()


# ------------------------------------------------------------------ gravação
if WIN:

    class WAVEFORMATEX(ctypes.Structure):
        _fields_ = [
            ("wFormatTag", wintypes.WORD),
            ("nChannels", wintypes.WORD),
            ("nSamplesPerSec", wintypes.DWORD),
            ("nAvgBytesPerSec", wintypes.DWORD),
            ("nBlockAlign", wintypes.WORD),
            ("wBitsPerSample", wintypes.WORD),
            ("cbSize", wintypes.WORD),
        ]

    class WAVEHDR(ctypes.Structure):
        _fields_ = [
            ("lpData", ctypes.c_char_p),
            ("dwBufferLength", wintypes.DWORD),
            ("dwBytesRecorded", wintypes.DWORD),
            ("dwUser", ctypes.c_void_p),
            ("dwFlags", wintypes.DWORD),
            ("dwLoops", wintypes.DWORD),
            ("lpNext", ctypes.c_void_p),
            ("reserved", ctypes.c_void_p),
        ]


class Gravador:
    """Microfone padrão via winmm (waveIn), sem dependências."""

    def __init__(self, max_segundos):
        self.max_segundos = max_segundos
        self.dados = bytearray()
        self._parar = threading.Event()
        self._pronto = threading.Event()  # microfone aberto e gravando
        self._thread = None
        self.erro = ""
        self.nivel = 0.0  # 0..1, p/ animação acompanhar a voz

    def iniciar(self):
        self.dados = bytearray()
        self.erro = ""
        self.nivel = 0.0
        self._parar.clear()
        self._pronto.clear()
        self._thread = threading.Thread(target=self._gravar, daemon=True)
        self._thread.start()
        # Espera o microfone abrir: o "ding" só toca depois disto, então
        # quem fala logo que ouve o sinal não perde o começo da frase.
        self._pronto.wait(timeout=2)

    def parar(self):
        self._parar.set()
        if self._thread:
            self._thread.join(timeout=3)
        self.nivel = 0.0
        return bytes(self.dados)

    def _medir(self, pcm):
        """Nível RMS do bloco (amostrado, barato) suavizado p/ animação."""
        amostras = array.array("h")
        amostras.frombytes(pcm[: len(pcm) // 2 * 2])
        if not amostras:
            # manteve o nível anterior quando não há dados
            return
        passo = max(1, len(amostras) // 40)  # 40 amostras por medição
        soma = sum(s * s for s in amostras[::passo])
        rms = math.sqrt(soma / len(amostras[::passo])) / 32768
        alvo = min(1.0, rms * 5)  # mais sensível: voz baixa já sobe o nível
        # Sem memória antiga: o nível segue o áudio instantaneamente
        self.nivel = alvo

    def _gravar(self):
        fmt = WAVEFORMATEX(1, 1, TAXA, TAXA * 2, 2, 16, 0)
        handle = wintypes.HANDLE()
        if (
            winmm.waveInOpen(
                ctypes.byref(handle), 0xFFFFFFFF, ctypes.byref(fmt), 0, 0, 0
            )
            != 0
        ):
            self.erro = (
                "Não consegui abrir o microfone. Veja Configurações "
                "> Privacidade e segurança > Microfone."
            )
            aviso(self.erro)
            self._pronto.set()
            return
        # Blocos de 100 ms (1600 bytes): o nível do microfone é medido
        # 10x por segundo, então a animação acompanha a fala de verdade
        # (antes era 1 bloco de 1 segundo — a barrinha andava atrasada).
        blocos = []
        for _ in range(6):
            buf = ctypes.create_string_buffer(1600)
            hdr = WAVEHDR(
                ctypes.cast(buf, ctypes.c_char_p), 1600, 0, None, 0, 0, None, None
            )
            winmm.waveInPrepareHeader(handle, ctypes.byref(hdr), ctypes.sizeof(hdr))
            winmm.waveInAddBuffer(handle, ctypes.byref(hdr), ctypes.sizeof(hdr))
            blocos.append((buf, hdr))
        winmm.waveInStart(handle)
        self._pronto.set()
        limite = TAXA * 2 * int(self.max_segundos)
        try:
            while not self._parar.is_set() and len(self.dados) < limite:
                time.sleep(0.02)
                for buf, hdr in blocos:
                    if hdr.dwFlags & 0x1:
                        bloco = buf.raw[: hdr.dwBytesRecorded]
                        self.dados += bloco
                        self._medir(bloco)
                        hdr.dwFlags &= ~0x1
                        hdr.dwBytesRecorded = 0
                        winmm.waveInAddBuffer(
                            handle, ctypes.byref(hdr), ctypes.sizeof(hdr)
                        )
        finally:
            winmm.waveInStop(handle)
            winmm.waveInReset(handle)
            for buf, hdr in blocos:
                if hdr.dwFlags & 0x1 and hdr.dwBytesRecorded:
                    self.dados += buf.raw[: hdr.dwBytesRecorded]
                winmm.waveInUnprepareHeader(
                    handle, ctypes.byref(hdr), ctypes.sizeof(hdr)
                )
            winmm.waveInClose(handle)


def salvar_wav(caminho, pcm):
    with wave.open(caminho, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TAXA)
        w.writeframes(pcm)


# ------------------------------------------------------- app em foco / colar
def app_em_foco():
    if not WIN:
        return ""
    try:
        hwnd = user32.GetForegroundWindow()
        titulo = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, titulo, 256)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        nome = ""
        h = kernel32.OpenProcess(0x1000, False, pid.value)  # QUERY_LIMITED
        if h:
            buf = ctypes.create_unicode_buffer(512)
            tam = wintypes.DWORD(512)
            if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(tam)):
                nome = Path(buf.value).name
            kernel32.CloseHandle(h)
        return f"{nome} {titulo.value}".strip()
    except Exception:
        return ""


CF_UNICODETEXT = 13


def ler_clipboard():
    if not user32.OpenClipboard(None):
        return None
    try:
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return None
        p = kernel32.GlobalLock(h)
        texto = ctypes.wstring_at(p) if p else None
        kernel32.GlobalUnlock(h)
        return texto
    finally:
        user32.CloseClipboard()


def escrever_clipboard(texto):
    dados = (texto + "\0").encode("utf-16-le")
    h = kernel32.GlobalAlloc(0x0002, len(dados))
    if not h:
        return False
    p = kernel32.GlobalLock(h)
    if not p:
        kernel32.GlobalFree(h)
        return False
    ctypes.memmove(p, dados, len(dados))
    kernel32.GlobalUnlock(h)
    if not user32.OpenClipboard(None):
        return False
    try:
        user32.EmptyClipboard()
        return bool(user32.SetClipboardData(CF_UNICODETEXT, h))
    finally:
        user32.CloseClipboard()


def colar_ctrl_v():
    for vk, flags in [(0x11, 0), (0x56, 0), (0x56, 2), (0x11, 2)]:
        user32.keybd_event(vk, 0, flags, 0)
        time.sleep(0.03)


def colar_texto(texto):
    anterior = ler_clipboard() if CFG["restaurar_area_transferencia"] else None
    if escrever_clipboard(texto) and CFG["colar_automatico"]:
        time.sleep(0.05)
        colar_ctrl_v()
        if anterior is not None:
            time.sleep(0.4)
            escrever_clipboard(anterior)


# ------------------------------------------------------------------- bandeja
def bandeja(estado, janela=None):
    try:
        WM_USER, NIF = 0x0400, 0x1 | 0x2 | 0x4
        WNDPROC = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t,
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        )

        def proc(hwnd, msg, wp, lp):
            if msg == WM_USER + 1 and lp == 0x0202 and janela:  # clique esquerdo
                janela.mostrar()
            if msg == WM_USER + 1 and lp == 0x0205:  # clique direito: sair
                estado["sair"] = True
                user32.PostQuitMessage(0)
            return user32.DefWindowProcW(hwnd, msg, wp, lp)

        class WNDCLASS(ctypes.Structure):
            _fields_ = [
                ("style", wintypes.UINT),
                ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE),
                ("hbrBackground", wintypes.HANDLE),
                ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR),
            ]

        class NOTIFYICONDATA(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("hWnd", wintypes.HWND),
                ("uID", wintypes.UINT),
                ("uFlags", wintypes.UINT),
                ("uCallbackMessage", wintypes.UINT),
                ("hIcon", wintypes.HICON),
                ("szTip", wintypes.WCHAR * 128),
            ]

        callback = WNDPROC(proc)
        wc = WNDCLASS(
            0,
            callback,
            0,
            0,
            kernel32.GetModuleHandleW(None),
            None,
            None,
            None,
            None,
            "ScrivaBandeja",
        )
        user32.RegisterClassW(ctypes.byref(wc))
        hwnd = user32.CreateWindowExW(
            0, "ScrivaBandeja", "Scriva", 0, 0, 0, 0, 0, None, None, wc.hInstance, None
        )
        nid = NOTIFYICONDATA(
            ctypes.sizeof(NOTIFYICONDATA),
            hwnd,
            1,
            NIF,
            WM_USER + 1,
            icone_app(user32.GetSystemMetrics(49)),
            "Scriva — clique para abrir; botão direito para sair",
        )
        shell32 = ctypes.windll.shell32
        _proto(
            shell32, "Shell_NotifyIconW", wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p
        )
        shell32.Shell_NotifyIconW(0, ctypes.byref(nid))
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        shell32.Shell_NotifyIconW(2, ctypes.byref(nid))
    except Exception as e:
        aviso(f"Sem ícone na bandeja ({e}); o ditado continua.")


# ------------------------------------------------------ janelinha de gravação
_GDIPLUS = {}


def _gdiplus_api():
    """Carrega gdiplus.dll e declara os protótipos (só quando a animação roda)."""
    api = _GDIPLUS.get("api")
    if api is not None:
        return api
    gp = ctypes.WinDLL("gdiplus")

    class INICIO(ctypes.Structure):
        _fields_ = [
            ("GdiplusVersion", ctypes.c_uint32),
            ("DebugEventCallback", ctypes.c_void_p),
            ("SuppressBackgroundThread", ctypes.c_int),
            ("SuppressExternalCodecs", ctypes.c_int),
        ]

    class PONTO_F(ctypes.Structure):
        _fields_ = [("X", ctypes.c_float), ("Y", ctypes.c_float)]

    cv = ctypes.c_void_p
    ci = ctypes.c_int
    cu = ctypes.c_uint
    cf = ctypes.c_float
    assinaturas = {
        "GdiplusStartup": (
            ci,
            [ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(INICIO), cv],
        ),
        "GdiplusShutdown": (None, [ctypes.c_size_t]),
        "GdipCreateBitmapFromScan0": (ci, [ci, ci, ci, ci, cv, ctypes.POINTER(cv)]),
        "GdipGetImageGraphicsContext": (ci, [cv, ctypes.POINTER(cv)]),
        "GdipDeleteGraphics": (ci, [cv]),
        "GdipDisposeImage": (ci, [cv]),
        "GdipCreateBitmapFromFile": (ci, [ctypes.c_wchar_p, ctypes.POINTER(cv)]),
        "GdipCreateHBITMAPFromBitmap": (ci, [cv, ctypes.POINTER(cv), cu]),
        "GdipGraphicsClear": (ci, [cv, cu]),
        "GdipSetSmoothingMode": (ci, [cv, ci]),
        "GdipSetCompositingQuality": (ci, [cv, ci]),
        "GdipSetPixelOffsetMode": (ci, [cv, ci]),
        "GdipCreateSolidFill": (ci, [cu, ctypes.POINTER(cv)]),
        "GdipFillEllipse": (ci, [cv, cv, cf, cf, cf, cf]),
        "GdipFillRectangle": (ci, [cv, cv, cf, cf, cf, cf]),
        "GdipDeleteBrush": (ci, [cv]),
        "GdipCreatePen1": (ci, [cu, cf, ci, ctypes.POINTER(cv)]),
        "GdipSetPenLineJoin": (ci, [cv, ci]),
        "GdipSetPenStartCap": (ci, [cv, ci]),
        "GdipSetPenEndCap": (ci, [cv, ci]),
        "GdipDrawLines": (ci, [cv, cv, ctypes.POINTER(PONTO_F), ci]),
        "GdipFillPolygon": (ci, [cv, cv, ctypes.POINTER(PONTO_F), ci, ci]),
        "GdipDeletePen": (ci, [cv]),
    }
    for nome, (ret, args) in assinaturas.items():
        fn = getattr(gp, nome)
        fn.restype = ret
        fn.argtypes = args
    api = {"gp": gp, "INICIO": INICIO, "PONTO_F": PONTO_F}
    _GDIPLUS["api"] = api
    return api


def carregar_logo():
    """HBITMAP do logo (logo/scriva-logo-88.png) para a janela; None se faltar."""
    caminho = BASE / "logo" / "scriva-logo-88.png"
    if not caminho.exists():
        return None
    try:
        api = _gdiplus_api()
        gp = api["gp"]
        token = ctypes.c_size_t()
        inicio = api["INICIO"](1, None, 0, 0)
        if gp.GdiplusStartup(ctypes.byref(token), ctypes.byref(inicio), None) != 0:
            return None
        try:
            bmp = ctypes.c_void_p()
            if gp.GdipCreateBitmapFromFile(str(caminho), ctypes.byref(bmp)) != 0:
                return None
            hbmp = ctypes.c_void_p()
            st = gp.GdipCreateHBITMAPFromBitmap(bmp, ctypes.byref(hbmp), 0)
            gp.GdipDisposeImage(bmp)
            return hbmp.value if st == 0 else None
        finally:
            gp.GdiplusShutdown(token)
    except Exception:
        return None


class QuadroAnimacao:
    """Desenha cada quadro da pílula com GDI+ (antialias nativo) num bitmap
    32 bits pré-multiplicado, fora da tela.

    O quadro pronto é entregue inteiro de uma só vez com UpdateLayeredWindow
    (ULW_ALPHA): sem serrilhado, sem piscada e sem repintura pela metade.
    """

    FUNDO = (10, 11, 14)
    ANEL_ESCURO = (52, 58, 72)
    ANEL_MEDIO = (130, 140, 158)
    NUCLEO = (240, 244, 250)
    ONDA_FUNDO = (38, 42, 52)
    ONDA_LARGA = (52, 58, 72)
    ONDA_MEDIA = (120, 130, 148)
    ONDA_FINA = (238, 242, 248)

    X0, X1 = 8.0, 168.0  # extensão horizontal da onda
    VELOCIDADE = 110.0  # px/s: a trilha da voz rola da direita para a esquerda
    MEMORIA = 2.0  # s de histórico de nível que a onda consegue mostrar
    AMOSTRAS = 1  # pontos por pixel: um ponto por coluna, junções arredondadas

    def __init__(self, largura, altura):
        api = _gdiplus_api()
        self._gp = api["gp"]
        self._ponto = api["PONTO_F"]
        self.largura, self.altura = largura, altura
        self.tamanho = largura * altura * 4
        self._token = ctypes.c_size_t()
        self._bmp = ctypes.c_void_p()
        self._g = ctypes.c_void_p()
        self._pinceis = {}
        self._canetas = []
        self._aberto = False
        inicio = api["INICIO"](1, None, 0, 0)
        st = self._gp.GdiplusStartup(
            ctypes.byref(self._token), ctypes.byref(inicio), None
        )
        if st != 0:
            raise OSError(f"GdiplusStartup falhou ({st})")
        try:
            self.buf = ctypes.create_string_buffer(self.tamanho)
            st = self._gp.GdipCreateBitmapFromScan0(
                largura,
                altura,
                largura * 4,
                0x000E200B,  # PixelFormat32bppPARGB (alpha pré-multiplicado)
                self.buf,
                ctypes.byref(self._bmp),
            )
            if st != 0:
                raise OSError(f"GdipCreateBitmapFromScan0 falhou ({st})")
            st = self._gp.GdipGetImageGraphicsContext(self._bmp, ctypes.byref(self._g))
            if st != 0:
                raise OSError(f"GdipGetImageGraphicsContext falhou ({st})")
            self._aberto = True
            # antialias de verdade + composição de alta qualidade
            for fn, valor in (
                (self._gp.GdipSetSmoothingMode, 4),  # SmoothingModeAntiAlias
                (self._gp.GdipSetCompositingQuality, 2),  # HighQuality
                (self._gp.GdipSetPixelOffsetMode, 4),  # Half
            ):
                st = fn(self._g, valor)
                if st != 0:
                    raise OSError(f"configuração do GDI+ falhou ({st})")
            # canetas dos três traços da onda (ponta e junção arredondadas)
            for larg, cor in (
                (5.0, self.ONDA_LARGA),
                (3.0, self.ONDA_MEDIA),
                (1.0, self.ONDA_FINA),
            ):
                caneta = ctypes.c_void_p()
                st = self._gp.GdipCreatePen1(
                    self._argb(*cor), larg, 0, ctypes.byref(caneta)
                )
                if st != 0:
                    raise OSError(f"GdipCreatePen1 falhou ({st})")
                self._canetas.append(caneta)
                self._gp.GdipSetPenLineJoin(caneta, 2)  # Round
                self._gp.GdipSetPenStartCap(caneta, 2)
                self._gp.GdipSetPenEndCap(caneta, 2)
            # amostras fixas da onda (x e fases não mudam; só o y de cada ponto)
            amostras = self.AMOSTRAS
            n = int((self.X1 - self.X0) * amostras)
            self._n = n
            self._env = []
            self._idade = []
            self._fase_cima = []
            self._fase_baixo = []
            xs = []
            for k in range(n):
                xc = self.X0 + (k + 0.5) / amostras
                xs.append(xc)
                u = (xc - self.X0) / (self.X1 - self.X0)
                self._env.append(math.sin(math.pi * u) ** 0.8)
                self._idade.append((self.X1 - xc) / self.VELOCIDADE)
                self._fase_cima.append(2.0 * math.pi * (xc - self.X0) / 63.0)
                self._fase_baixo.append(2.0 * math.pi * (xc - self.X0) / 41.0)
            P = self._ponto
            self._pts_cima = (P * n)(*[P(x, 18.0) for x in xs])
            self._pts_baixo = (P * n)(*[P(x, 18.0) for x in xs])
            poli = (P * (2 * n))()
            for k in range(n):
                poli[k] = P(xs[k], 18.0)
                poli[2 * n - 1 - k] = P(xs[k], 18.0)
            self._pts_poli = poli
        except Exception:
            self.fechar()
            raise

    @staticmethod
    def _argb(r, g, b, a=255):
        return (a << 24) | (r << 16) | (g << 8) | b

    def _pincel(self, cor, alfa=255):
        chave = (cor, alfa)
        pincel = self._pinceis.get(chave)
        if pincel is None:
            pincel = ctypes.c_void_p()
            st = self._gp.GdipCreateSolidFill(
                self._argb(cor[0], cor[1], cor[2], alfa), ctypes.byref(pincel)
            )
            if st != 0:
                raise OSError(f"GdipCreateSolidFill falhou ({st})")
            self._pinceis[chave] = pincel
        return pincel

    def limpar(self):
        """Fundo transparente + pílula escura de cantos arredondados (GDI+)."""
        gp = self._gp
        gp.GdipGraphicsClear(self._g, 0)
        pincel = self._pincel(self.FUNDO)
        W = float(self.largura)
        H = float(self.altura)
        gp.GdipFillRectangle(self._g, pincel, H / 2.0, 0.0, W - H, H)
        gp.GdipFillEllipse(self._g, pincel, 0.0, 0.0, H, H)
        gp.GdipFillEllipse(self._g, pincel, W - H, 0.0, H, H)

    def bolinha(self, cx, cy, raio):
        """Bolinha de gravação: três discos concêntricos, raio fracionário."""
        for extra, cor in (
            (6.0, self.ANEL_ESCURO),
            (3.0, self.ANEL_MEDIO),
            (0.0, self.NUCLEO),
        ):
            rr = raio + extra
            self._gp.GdipFillEllipse(
                self._g, self._pincel(cor), cx - rr, cy - rr, 2.0 * rr, 2.0 * rr
            )

    def onda(self, agora, historico):
        """Onda de transcrição: duas senoides com o envelope da voz, rolando
        continuamente. 'historico' é uma lista de (tempo, nível) em ordem."""
        n = self._n
        meio = (self.altura + 1) / 2.0  # meia linha inteira: traço de 1 px nítido
        hist = historico
        m = len(hist)
        j = 0
        pts_c = self._pts_cima
        pts_b = self._pts_baixo
        pts_p = self._pts_poli
        for k in range(n):
            tq = agora - self._idade[k]
            if m == 0 or tq <= hist[0][0]:
                nivel = hist[0][1] if m else 0.0
            else:
                while j + 1 < m and hist[j + 1][0] <= tq:
                    j += 1
                if j + 1 >= m:
                    nivel = hist[-1][1]
                else:
                    ta, va = hist[j]
                    tb, vb = hist[j + 1]
                    if tb > ta:
                        nivel = va + (vb - va) * (tq - ta) / (tb - ta)
                    else:
                        nivel = vb
            if nivel < 0.0:
                nivel = 0.0
            elif nivel > 1.0:
                nivel = 1.0
            amp = (1.5 + 13.0 * nivel) * self._env[k]
            yc = meio + amp * math.sin(self._fase_cima[k] + agora * 1.2)
            yb = meio + amp * 0.8 * math.sin(self._fase_baixo[k] - agora * 1.7 + 1.3)
            pts_c[k].Y = yc
            pts_b[k].Y = yb
            pts_p[k].Y = yc
            pts_p[2 * n - 1 - k].Y = yb
        gp = self._gp
        gp.GdipFillPolygon(self._g, self._pincel(self.ONDA_FUNDO), pts_p, 2 * n, 0)
        for caneta in self._canetas:
            gp.GdipDrawLines(self._g, caneta, pts_c, n)
            gp.GdipDrawLines(self._g, caneta, pts_b, n)

    def fechar(self):
        gp = getattr(self, "_gp", None)
        if gp is None:
            return
        if self._aberto:
            for caneta in self._canetas:
                gp.GdipDeletePen(caneta)
            for pincel in self._pinceis.values():
                gp.GdipDeleteBrush(pincel)
            gp.GdipDeleteGraphics(self._g)
            gp.GdipDisposeImage(self._bmp)
            gp.GdiplusShutdown(self._token)
            self._aberto = False


class Animacao:
    """Pílula escura animada (tipo a do Hex) enquanto grava/transcreve.

    Win32 puro via ctypes, em thread própria com message loop: nunca
    trava o loop de teclas, não rouba foco e cliques atravessam.
    Cada quadro é montado fora da tela com antialias e alpha por pixel e
    entregue inteiro de uma vez (UpdateLayeredWindow), a ~60 quadros/s
    pelo relógio real: sem serrilhado, sem piscada e sem tremor.
    Se qualquer coisa falhar, o ditado continua sem ela.
    Desligar: "animacao": false no config.json.
    """

    LARGURA, ALTURA = 176, 36
    INTERVALO_MS = 15  # ~64 Hz no tick padrão do Windows (15,6 ms)
    CENTRO_X, CENTRO_Y = LARGURA / 2.0, ALTURA / 2.0
    RAIO_MIN, RAIO_MAX = 3.0, 10.0
    TAU_SUBIDA, TAU_DESCIDA = 0.045, 0.11  # s: sobe rápido, desce macio

    def __init__(self):
        self._desejado = {"texto": None, "gravador": None}
        self._tid = None

    def iniciar(self):
        threading.Thread(target=self._rodar, daemon=True).start()

    def mostrar(self, texto, gravador=None):
        self._desejado = {"texto": texto, "gravador": gravador}

    def esconder(self):
        self._desejado = {"texto": None, "gravador": None}

    def parar(self):
        self.esconder()
        if self._tid:
            user32.PostThreadMessageW(self._tid, 0x0012, 0, 0)  # WM_QUIT

    def _rodar(self):
        try:
            self._janela()
        except Exception as e:
            aviso(f"Sem animação de gravação ({e}); o ditado continua.")

    def _janela(self):
        WM_TIMER, WM_DESTROY = 0x0113, 0x0002

        class RECT(ctypes.Structure):
            _fields_ = [
                ("left", ctypes.c_long),
                ("top", ctypes.c_long),
                ("right", ctypes.c_long),
                ("bottom", ctypes.c_long),
            ]

        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        class SIZE(ctypes.Structure):
            _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]

        class BLENDFUNCTION(ctypes.Structure):
            _fields_ = [
                ("BlendOp", ctypes.c_ubyte),
                ("BlendFlags", ctypes.c_ubyte),
                ("SourceConstantAlpha", ctypes.c_ubyte),
                ("AlphaFormat", ctypes.c_ubyte),
            ]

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
            _fields_ = [
                ("bmiHeader", BITMAPINFOHEADER),
                ("bmiColors", wintypes.DWORD * 3),
            ]

        WNDPROC = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t,
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        )

        class WNDCLASS(ctypes.Structure):
            _fields_ = [
                ("style", wintypes.UINT),
                ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE),
                ("hbrBackground", wintypes.HANDLE),
                ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR),
            ]

        quadro = QuadroAnimacao(self.LARGURA, self.ALTURA)
        mostrado = {"texto": None}
        estado = {"nv": 0.0, "ultimo": 0.0, "historico": []}
        hwnd_ref = {}

        def desenhar(agora):
            """Atualiza nível e desenha o quadro inteiro no buffer (sem tocar na tela)."""
            dt = agora - estado["ultimo"]
            estado["ultimo"] = agora
            if dt <= 0.0 or dt > 0.12:
                dt = 1.0 / 60.0
            gravador = self._desejado["gravador"]
            if gravador is not None:
                alvo = gravador.nivel
            else:
                # Transcrevendo: respiração suave enquanto o modelo trabalha
                alvo = 0.4 + 0.25 * math.sin(agora * 3.0)
            alvo = min(1.0, max(0.0, alvo))
            # Trilha da onda: nível cru com carimbo de tempo; rola pelo relógio
            hist = estado["historico"]
            hist.append((agora, alvo))
            limite = agora - QuadroAnimacao.MEMORIA
            while hist and hist[0][0] < limite:
                del hist[0]
            # Suavização por tempo (independe da taxa de quadros)
            if alvo > estado["nv"]:
                tau = self.TAU_SUBIDA
            else:
                tau = self.TAU_DESCIDA
            estado["nv"] += (alvo - estado["nv"]) * (1.0 - math.exp(-dt / tau))
            nv = min(1.0, max(0.0, estado["nv"]))
            quadro.limpar()
            if gravador is not None:
                raio = self.RAIO_MIN + (self.RAIO_MAX - self.RAIO_MIN) * nv
                quadro.bolinha(self.CENTRO_X, self.CENTRO_Y, raio)
            else:
                quadro.onda(agora, hist)

        # Posição: topo central da área útil (perto da webcam/microfone da tampa)
        area = RECT()
        user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(area), 0)
        x = area.left + (area.right - area.left - self.LARGURA) // 2
        y = area.top + 24

        def proc(hwnd, msg, wp, lp):
            if msg == WM_TIMER:
                desejado = self._desejado["texto"]
                if desejado != mostrado["texto"]:
                    antes = mostrado["texto"]
                    mostrado["texto"] = desejado
                    if desejado and not antes:
                        # Começa invisível: primeiro quadro pronto, depois aparece
                        estado["nv"] = 0.0
                        estado["ultimo"] = 0.0
                        estado["historico"] = []
                        desenhar(time.perf_counter())
                        apresentar()
                        user32.SetWindowPos(
                            hwnd, ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0013
                        )
                        user32.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE
                    elif not desejado:
                        user32.ShowWindow(hwnd, 0)  # SW_HIDE
                if mostrado["texto"]:
                    desenhar(time.perf_counter())
                    apresentar()
                return 0
            if msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
            return user32.DefWindowProcW(hwnd, msg, wp, lp)

        self._tid = kernel32.GetCurrentThreadId()
        callback = WNDPROC(proc)
        instancia = kernel32.GetModuleHandleW(None)
        wc = WNDCLASS(
            0, callback, 0, 0, instancia, None, None, None, None, "ScrivaAnimacao"
        )
        user32.RegisterClassW(ctypes.byref(wc))
        ex = (
            0x00000008 | 0x00000080 | 0x08000000 | 0x00000020 | 0x00080000
        )  # topmost|toolwindow|noactivate|transparent|layered
        hwnd = user32.CreateWindowExW(
            ex,
            "ScrivaAnimacao",
            "Scriva",
            0x80000000,
            x,
            y,  # WS_POPUP
            self.LARGURA,
            self.ALTURA,
            None,
            None,
            instancia,
            None,
        )
        if not hwnd:
            raise OSError("CreateWindowExW falhou")
        hwnd_ref["hwnd"] = hwnd

        # Superfície 32 bits fora da tela (DIB top-down) + DC de memória
        hdc_tela = user32.GetDC(None)
        hdc_mem = gdi32.CreateCompatibleDC(hdc_tela)
        cab = BITMAPINFO()
        cab.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        cab.bmiHeader.biWidth = self.LARGURA
        cab.bmiHeader.biHeight = -self.ALTURA
        cab.bmiHeader.biPlanes = 1
        cab.bmiHeader.biBitCount = 32
        cab.bmiHeader.biCompression = 0  # BI_RGB
        bits = ctypes.c_void_p()
        hbmp = gdi32.CreateDIBSection(
            hdc_mem, ctypes.byref(cab), 0, ctypes.byref(bits), None, 0
        )
        if not hbmp:
            raise OSError("CreateDIBSection falhou")
        gdi32.SelectObject(hdc_mem, hbmp)

        def apresentar():
            """Entrega o quadro inteiro ao compositor (alpha por pixel, atômico)."""
            ctypes.memmove(bits.value, quadro.buf, quadro.tamanho)
            destino = POINT(x, y)
            tam = SIZE(self.LARGURA, self.ALTURA)
            origem = POINT(0, 0)
            mistura = BLENDFUNCTION(0, 0, 255, 1)  # AC_SRC_OVER + AC_SRC_ALPHA
            return bool(
                user32.UpdateLayeredWindow(
                    hwnd,
                    None,
                    ctypes.byref(destino),
                    ctypes.byref(tam),
                    hdc_mem,
                    ctypes.byref(origem),
                    0,
                    ctypes.byref(mistura),
                    0x02,  # ULW_ALPHA
                )
            )

        # Falha já no começo (ex.: UpdateLayeredWindow indisponível) => aviso
        quadro.limpar()
        if not apresentar():
            raise OSError(f"UpdateLayeredWindow falhou ({ctypes.get_last_error()})")
        user32.SetTimer(hwnd, 1, self.INTERVALO_MS, None)
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(hdc_mem)
        user32.ReleaseDC(None, hdc_tela)
        quadro.fechar()


# --------------------------------------------------------- janela principal
class JanelaPrincipal:
    """Janela visível do Scriva (tipo a do Hex): estado, configurações
    simples e histórico recente. Win32 puro, thread própria.
    Fechar (X) só minimiza para a bandeja; sair é pelo botão Sair
    ou clique direito no ícone da bandeja."""

    LARGURA, ALTURA = 560, 620
    ID_SALVAR, ID_MINIMIZAR, ID_SAIR = 101, 102, 103
    ID_TECLA, ID_MODO, ID_IDIOMA, ID_MODELO = 201, 202, 203, 204

    def __init__(self, estado_app, evento_mostrar=None):
        self.estado_app = estado_app
        self.evento_mostrar = evento_mostrar
        self._mostrar = bool(CFG.get("janela_ao_abrir", True))
        self._tid = None

    def iniciar(self):
        threading.Thread(target=self._rodar, daemon=True).start()

    def mostrar(self):
        self._mostrar = True

    def _rodar(self):
        try:
            self._janela()
        except Exception as e:
            aviso(f"Sem janela principal ({e}); o ditado continua na bandeja.")

    def _janela(self):
        gdi32 = ctypes.windll.gdi32
        WM_COMMAND, WM_CLOSE, WM_DESTROY, WM_TIMER = 0x0111, 0x0010, 0x0002, 0x0113
        WS_CHILD, WS_VISIBLE, WS_TABSTOP = 0x40000000, 0x10000000, 0x00010000
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.DefWindowProcW.restype = ctypes.c_ssize_t
        user32.SendMessageW.restype = ctypes.c_ssize_t
        user32.SendMessageW.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]
        gdi32.CreateFontW.restype = wintypes.HANDLE

        class RECT(ctypes.Structure):
            _fields_ = [
                ("left", ctypes.c_long),
                ("top", ctypes.c_long),
                ("right", ctypes.c_long),
                ("bottom", ctypes.c_long),
            ]

        WNDPROC = ctypes.WINFUNCTYPE(
            ctypes.c_ssize_t,
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        )

        class WNDCLASS(ctypes.Structure):
            _fields_ = [
                ("style", wintypes.UINT),
                ("lpfnWndProc", WNDPROC),
                ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int),
                ("hInstance", wintypes.HINSTANCE),
                ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE),
                ("hbrBackground", wintypes.HANDLE),
                ("lpszMenuName", wintypes.LPCWSTR),
                ("lpszClassName", wintypes.LPCWSTR),
            ]

        instancia = kernel32.GetModuleHandleW(None)
        fonte = gdi32.CreateFontW(-16, 0, 0, 0, 400, 0, 0, 0, 0, 0, 0, 0, 0, "Segoe UI")
        fonte_titulo = gdi32.CreateFontW(
            -26, 0, 0, 0, 700, 0, 0, 0, 0, 0, 0, 0, 0, "Segoe UI"
        )
        controles = {}
        combos = {}  # id -> (hwnd, [valores])
        visto = {"status": None, "seq": -1, "info": None, "visivel": False}

        def enviar(hwnd, msg, wp=0, lp=0):
            if isinstance(lp, str):
                # O buffer precisa viver até a chamada voltar: apontar
                # para um temporário liberado lia lixo (caixinhas com
                # texto embaralhado na janela).
                buf = ctypes.create_unicode_buffer(lp)
                return user32.SendMessageW(
                    hwnd, msg, wp, ctypes.cast(buf, ctypes.c_void_p).value
                )
            return user32.SendMessageW(hwnd, msg, wp, lp or 0)

        def criar(classe, texto, x, y, larg, alt, estilo, id_=0, pai=None):
            hwnd = user32.CreateWindowExW(
                0,
                classe,
                texto,
                WS_CHILD | WS_VISIBLE | estilo,
                x,
                y,
                larg,
                alt,
                pai,
                ctypes.c_void_p(id_),
                instancia,
                None,
            )
            if hwnd:
                enviar(hwnd, 0x0030, fonte, 1)  # WM_SETFONT
            return hwnd

        def combo(id_, rotulo, y, valores, atual, pai):
            criar("STATIC", rotulo, 24, y + 3, 150, 22, 0, pai=pai)
            hwnd = criar(
                "COMBOBOX",
                "",
                180,
                y,
                330,
                200,
                WS_TABSTOP | 0x0003 | 0x0200 | 0x0040,
                id_,
                pai,
            )  # lista suspensa
            for v in valores:
                enviar(hwnd, 0x0143, 0, v)  # CB_ADDSTRING
            indice = valores.index(atual) if atual in valores else 0
            enviar(hwnd, 0x014E, indice)  # CB_SETCURSEL
            combos[id_] = (hwnd, valores)
            return hwnd

        def valor_combo(id_):
            hwnd, valores = combos[id_]
            indice = enviar(hwnd, 0x0147)  # CB_GETCURSEL
            return valores[indice] if 0 <= indice < len(valores) else valores[0]

        def info_texto():
            if CFG["modo"] == "alternar":
                uso = f"Toque {CFG['tecla']} para começar, toque de novo para colar."
            else:
                uso = f"Segure {CFG['tecla']}, fale e solte para colar."
            return (
                f"{uso}\nReunião: {CFG['tecla_reuniao']}  •  "
                "Ctrl+Alt+V recoloca o último ditado."
            )

        def atualizar_historico():
            linhas = []
            for e in buscar_historico(BASE, limite=12):
                quando = (e.get("quando") or "")[:16].replace("T", " ")
                linhas.append(f"[{quando}] {e.get('texto', '')}")
            texto = "\r\n".join(linhas) or "Nenhum ditado ainda."
            user32.SetWindowTextW(controles["historico"], texto)

        def salvar():
            try:
                CFG["tecla"] = valor_combo(self.ID_TECLA)
                CFG["modo"] = (
                    "alternar"
                    if valor_combo(self.ID_MODO).startswith("Tocar")
                    else "segurar"
                )
                CFG["idioma"] = valor_combo(self.ID_IDIOMA).split(" ")[0]
                CFG["modelo"] = valor_combo(self.ID_MODELO)
                salvar_config(BASE / "config.json", CFG)
                definir_status("Pronto — configurações salvas.")
            except Exception as e:
                definir_status("Não consegui salvar as configurações.", erro=str(e))

        def proc(hwnd, msg, wp, lp):
            if msg == WM_COMMAND:
                id_ = wp & 0xFFFF
                if id_ == self.ID_SALVAR:
                    salvar()
                elif id_ == self.ID_MINIMIZAR:
                    self._mostrar = False
                    user32.ShowWindow(hwnd, 0)  # SW_HIDE (fica na bandeja)
                    visto["visivel"] = False
                elif id_ == self.ID_SAIR:
                    self.estado_app["sair"] = True
                    user32.PostQuitMessage(0)
                return 0
            if msg == WM_CLOSE:  # X minimiza para a bandeja, não encerra
                self._mostrar = False
                user32.ShowWindow(hwnd, 0)
                visto["visivel"] = False
                return 0
            if msg == WM_TIMER:
                if (
                    self.evento_mostrar
                    and kernel32.WaitForSingleObject(self.evento_mostrar, 0) == 0
                ):
                    self._mostrar = True
                if self._mostrar and not visto["visivel"]:
                    user32.ShowWindow(hwnd, 5)  # SW_SHOW
                    user32.SetForegroundWindow(hwnd)
                    visto["visivel"] = True
                status = ESTADO["status"] + (
                    f"\n{ESTADO['erro']}" if ESTADO["erro"] else ""
                )
                if status != visto["status"]:
                    visto["status"] = status
                    user32.SetWindowTextW(controles["status"], status)
                if info_texto() != visto["info"]:
                    visto["info"] = info_texto()
                    user32.SetWindowTextW(controles["info"], visto["info"])
                if ESTADO["seq"] != visto["seq"]:
                    visto["seq"] = ESTADO["seq"]
                    atualizar_historico()
                return 0
            if msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
            return user32.DefWindowProcW(hwnd, msg, wp, lp)

        self._tid = kernel32.GetCurrentThreadId()
        callback = WNDPROC(proc)
        wc = WNDCLASS(
            0,
            callback,
            0,
            0,
            instancia,
            icone_app(32),
            user32.LoadCursorW(None, ctypes.c_void_p(32512)),
            ctypes.c_void_p(16),  # COLOR_WINDOW+1
            None,
            "ScrivaPrincipal",
        )
        user32.RegisterClassW(ctypes.byref(wc))
        area = RECT()
        user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(area), 0)
        x = area.left + max(0, (area.right - area.left - self.LARGURA) // 2)
        y = area.top + max(0, (area.bottom - area.top - self.ALTURA) // 2)
        hwnd = user32.CreateWindowExW(
            0,
            "ScrivaPrincipal",
            "Scriva — ditado por voz",
            0x00CF0000,
            x,
            y,
            self.LARGURA,
            self.ALTURA,  # WS_OVERLAPPEDWINDOW
            None,
            None,
            instancia,
            None,
        )
        if not hwnd:
            raise OSError("CreateWindowExW falhou")
        user32.SendMessageW(hwnd, 0x0080, 0, icone_app(16))  # WM_SETICON, ICON_SMALL

        # Logo do app (o gato) no canto superior esquerdo
        try:
            hbmp_logo = carregar_logo()
            if hbmp_logo:
                logo = criar("STATIC", "", 24, 16, 88, 88, 0x0000000E, 0, hwnd)
                enviar(logo, 0x0172, 0, hbmp_logo)  # STM_SETIMAGE
        except Exception:
            pass

        titulo = criar(
            "STATIC", "Scriva — ditado por voz", 124, 16, 412, 34, 0, pai=hwnd
        )
        enviar(titulo, 0x0030, fonte_titulo, 1)
        controles["status"] = criar(
            "STATIC", ESTADO["status"], 124, 50, 412, 42, 0, pai=hwnd
        )
        controles["info"] = criar("STATIC", info_texto(), 124, 96, 412, 48, 0, pai=hwnd)
        combo(
            self.ID_TECLA,
            "Tecla de ditado:",
            156,
            [f"F{i}" for i in range(1, 13)]
            + [
                "CTRL_DIREITO",
                "ALT_DIREITO",
                "SHIFT_DIREITO",
                "CAPS",
                "INSERT",
                "SCROLL",
                "PAUSE",
            ],
            CFG["tecla"],
            hwnd,
        )
        combo(
            self.ID_MODO,
            "Modo:",
            192,
            ["Segurar a tecla e falar", "Tocar para ligar/desligar"],
            (
                "Tocar para ligar/desligar"
                if CFG["modo"] == "alternar"
                else "Segurar a tecla e falar"
            ),
            hwnd,
        )
        idiomas = ["pt (português)", "en (inglês)", "es (espanhol)", "auto (detectar)"]
        combo(
            self.ID_IDIOMA,
            "Idioma:",
            228,
            idiomas,
            next((i for i in idiomas if i.split(" ")[0] == CFG["idioma"]), idiomas[0]),
            hwnd,
        )
        modelos = sorted(f"modelos/{p.name}" for p in (BASE / "modelos").glob("*.bin"))
        if CFG["modelo"] not in modelos:
            modelos.insert(0, CFG["modelo"])
        combo(self.ID_MODELO, "Modelo de voz:", 264, modelos, CFG["modelo"], hwnd)
        criar(
            "BUTTON",
            "Salvar configurações",
            180,
            304,
            330,
            34,
            WS_TABSTOP,
            self.ID_SALVAR,
            hwnd,
        )
        criar("STATIC", "Últimos ditados:", 24, 352, 300, 22, 0, pai=hwnd)
        controles["historico"] = criar(
            "EDIT",
            "",
            24,
            378,
            512,
            140,
            0x0004 | 0x0040 | 0x0800 | 0x00200000 | 0x00800000,
            pai=hwnd,
        )
        # ES_MULTILINE|ES_READONLY|WS_VSCROLL|WS_BORDER
        criar(
            "BUTTON",
            "Minimizar para a bandeja",
            24,
            532,
            250,
            36,
            WS_TABSTOP,
            self.ID_MINIMIZAR,
            hwnd,
        )
        criar(
            "BUTTON",
            "Sair do Scriva",
            286,
            532,
            250,
            36,
            WS_TABSTOP,
            self.ID_SAIR,
            hwnd,
        )
        atualizar_historico()
        user32.SetTimer(hwnd, 1, 400, None)
        if self._mostrar:
            user32.ShowWindow(hwnd, 5)
            user32.SetForegroundWindow(hwnd)
            visto["visivel"] = True
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))


# ----------------------------------------------------------------- transcrever
def _whisper(arquivo, timestamps=False):
    modelo = BASE / CFG["modelo"]
    parakeet = "parakeet" in modelo.name.lower()
    exe = (
        BASE
        / "whisper"
        / (
            ("parakeet-cli.exe" if WIN else "parakeet-cli")
            if parakeet
            else ("whisper-cli.exe" if WIN else "whisper-cli")
        )
    )
    if not exe.exists() or not modelo.exists():
        msg = "Falta o motor ou o modelo. Rode o instalar.bat primeiro."
        aviso(msg)
        definir_status("Não consegui transcrever.", erro=msg)
        ESTADO["erro_transcricao"] = True
        return ""
    if parakeet:
        cmd = comando_parakeet(
            str(exe),
            str(modelo),
            str(arquivo),
            CFG["threads"],
            segmentos=timestamps,
        )
    else:
        cmd = comando_whisper(
            str(exe),
            str(modelo),
            str(arquivo),
            CFG["idioma"],
            CFG["threads"],
            CFG["vocabulario"],
            timestamps,
        )
    try:
        r = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=0x08000000 if WIN else 0,
        )
    except OSError as e:
        r = None
        msg = mensagem_erro_whisper(0, str(e))
    if r is None or r.returncode != 0:
        if r is not None:
            msg = mensagem_erro_whisper(r.returncode, r.stderr)
        aviso(msg)
        definir_status("Não consegui transcrever.", erro=msg)
        ESTADO["erro_transcricao"] = True
        _alerta(msg)
        return ""
    if parakeet and timestamps:
        return segmentos_parakeet(r.stderr)
    return r.stdout


def transcrever_pcm(pcm):
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "fala.wav")
        salvar_wav(wav, pcm)
        return _whisper(wav)


def transcrever_arquivo(caminho):
    """WAV/MP3/FLAC/OGG direto; outros formatos via ffmpeg, se instalado."""
    caminho = Path(caminho)
    if caminho.suffix.lower() in (".wav", ".mp3", ".flac", ".ogg"):
        return limpar_texto(_whisper(caminho))
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        aviso(
            "Formato precisa do ffmpeg (não encontrado). Converta para "
            "WAV/MP3 ou instale o ffmpeg."
        )
        return ""
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "audio.wav")
        r = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-i",
                str(caminho),
                "-ar",
                "16000",
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                wav,
            ],
            capture_output=True,
            text=True,
        )
        if r.returncode != 0:
            aviso("ffmpeg não conseguiu ler o arquivo.")
            return ""
        return limpar_texto(_whisper(wav))


# --------------------------------------------------------------------- ditado
ULTIMO = {"texto": ""}


def entregar(bruto, app, segundos):
    texto = processar_saida(bruto, CFG, app)
    if not texto:
        if ESTADO.pop("erro_transcricao", False):
            return  # o erro já foi mostrado (ex.: MSVCP140 faltando)
        aviso("Não entendi nada — fale mais perto do microfone.")
        definir_status(
            "Pronto. (Não entendi o último ditado — fale mais perto do microfone.)"
        )
        return
    aviso(f"“{texto}”")
    ULTIMO["texto"] = texto
    if CFG["historico"] and CFG["historico_dias"] >= 0:
        try:
            registrar_historico(
                BASE / "historico.jsonl",
                texto,
                bruto=limpar_texto(bruto),
                app=app,
                modelo=Path(CFG["modelo"]).name,
                segundos=segundos,
            )
            podar_historico(BASE, CFG["historico_dias"])
        except OSError:
            pass
    colar_texto(texto)
    definir_status("Pronto.")


def _som():
    if CFG["som"]:
        winmm.PlaySoundW("SystemAsterisk", None, 0x00010001)


def _apertada(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def rodar_app():
    if not WIN:
        print("O Scriva roda no Windows. (Aqui, use a CLI: scriva.py --help)")
        return 1
    kernel32.CreateMutexW.restype = wintypes.HANDLE
    kernel32.CreateEventW.restype = wintypes.HANDLE
    evento_mostrar = kernel32.CreateEventW(None, False, False, "Scriva_Mostrar_Janela")
    kernel32.CreateMutexW(None, False, "Scriva_Ditado_Leve")
    if kernel32.GetLastError() == 183:
        # já aberto: pede para a instância atual mostrar a janela
        if evento_mostrar:
            kernel32.SetEvent(evento_mostrar)
        aviso("O Scriva já está aberto — mostrando a janela dele.")
        return 0
    if CFG["api_local"]:
        threading.Thread(target=api_local, daemon=True).start()
    estado = {"sair": False}
    janela = JanelaPrincipal(estado, evento_mostrar)
    janela.iniciar()
    threading.Thread(target=bandeja, args=(estado, janela), daemon=True).start()
    animacao = Animacao() if CFG.get("animacao", True) else None
    if animacao:
        animacao.iniciar()
    vk = vk_reuniao = None  # lidos do CFG a cada volta (janela pode trocar)
    gravador = Gravador(CFG["max_segundos"])
    reuniao = Gravador(4 * 3600)
    gravando = gravando_reuniao = False
    inicio = 0.0
    app = ""
    anterior = {"recolar": False}
    if CFG["modo"] == "alternar":
        aviso(
            f"Pronto. Toque {CFG['tecla']} para começar, toque de novo "
            "para colar. Ctrl+Alt+V recoloca o último ditado."
        )
    else:
        aviso(
            f"Pronto. Segure {CFG['tecla']}, fale e solte para colar. "
            "Ctrl+Alt+V recoloca o último ditado."
        )
    aviso(
        f"Reunião (só microfone): toque {CFG['tecla_reuniao']} para "
        "gravar/parar. Clique direito no ícone da bandeja para sair."
    )
    definir_status("Pronto.")
    while not estado["sair"]:
        vk, vk_reuniao = TECLAS[CFG["tecla"]], TECLAS[CFG["tecla_reuniao"]]
        anterior.setdefault(vk, False)
        anterior.setdefault(vk_reuniao, False)
        # recolocar último ditado: Ctrl+Alt+V
        recolar = _apertada(0x11) and _apertada(0x12) and _apertada(0x56)
        if recolar and not anterior["recolar"] and ULTIMO["texto"]:
            colar_texto(ULTIMO["texto"])
        anterior["recolar"] = recolar
        # reunião: tocar para ligar/desligar
        if _apertada(vk_reuniao) and not anterior[vk_reuniao]:
            if not gravando_reuniao:
                gravando_reuniao = True
                reuniao.iniciar()
                _som()
                definir_status("Gravando reunião…")
                if animacao:
                    animacao.mostrar("Gravando reunião…", reuniao)
                aviso("Gravando reunião… toque de novo para parar.")
            else:
                gravando_reuniao = False
                definir_status("Pronto.")
                if animacao and not gravando:
                    animacao.esconder()
                pcm = reuniao.parar()
                threading.Thread(
                    target=_salvar_reuniao, args=(pcm,), daemon=True
                ).start()
        anterior[vk_reuniao] = _apertada(vk_reuniao)
        # ditado
        apertada = _apertada(vk)
        comecar = apertada and (
            not gravando
            if CFG["modo"] == "segurar"
            else not anterior[vk] and not gravando
        )
        parar = (
            not apertada and gravando
            if CFG["modo"] == "segurar"
            else apertada and not anterior[vk] and gravando
        )
        if comecar:
            gravando = True
            inicio = time.time()
            app = app_em_foco()
            gravador.iniciar()
            _som()
            definir_status("Gravando…")
            if animacao:
                animacao.mostrar("Gravando…", gravador)
        elif parar:
            gravando = False
            pcm = gravador.parar()
            if len(pcm) >= TAXA // 2:
                aviso("Transcrevendo…")
                definir_status("Transcrevendo…")
                if animacao:
                    animacao.mostrar("Transcrevendo…")
                try:
                    entregar(transcrever_pcm(pcm), app, time.time() - inicio)
                finally:
                    if animacao:
                        if gravando_reuniao:
                            animacao.mostrar("Gravando reunião…", reuniao)
                        else:
                            animacao.esconder()
            else:
                definir_status("Gravando reunião…" if gravando_reuniao else "Pronto.")
                if animacao:
                    if gravando_reuniao:
                        animacao.mostrar("Gravando reunião…", reuniao)
                    else:
                        animacao.esconder()
        anterior[vk] = apertada
        time.sleep(0.03)
    if animacao:
        animacao.parar()
    aviso("Scriva encerrado.")
    return 0


def _salvar_reuniao(pcm):
    if len(pcm) < TAXA:
        aviso("Reunião curta demais, nada salvo.")
        return
    aviso("Transcrevendo a reunião…")
    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "reuniao.wav")
        salvar_wav(wav, pcm)
        bruto = _whisper(wav, timestamps=True)
    pasta = BASE / "reunioes"
    pasta.mkdir(exist_ok=True)
    agora = datetime.now()
    arq = pasta / f"reuniao-{agora:%Y-%m-%d-%H%M%S}.md"
    arq.write_text(
        f"# Reunião {agora:%d/%m/%Y %H:%M}\n\n"
        f"(só microfone — o som dos outros participantes não é "
        f"gravado)\n\n{bruto.strip()}\n",
        encoding="utf-8",
    )
    aviso(f"Reunião salva em reunioes/{arq.name}")


# ------------------------------------------------------------------ API local
def api_local():
    """API HTTP local autenticada (opcional, desligada por padrão).
    POST /transcrever com o WAV no corpo e cabeçalho X-Scriva-Token."""
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            if (
                self.path != "/transcrever"
                or not CFG["api_token"]
                or self.headers.get("X-Scriva-Token") != CFG["api_token"]
            ):
                self.send_response(401)
                self.end_headers()
                return
            dados = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            with tempfile.TemporaryDirectory() as tmp:
                wav = os.path.join(tmp, "audio.wav")
                Path(wav).write_bytes(dados)
                texto = limpar_texto(_whisper(wav))
            corpo = json.dumps({"texto": texto}, ensure_ascii=False).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

    aviso(f"API local em http://127.0.0.1:{CFG['api_porta']}/transcrever")
    HTTPServer(("127.0.0.1", int(CFG["api_porta"])), H).serve_forever()


# ------------------------------------------------------------------------ MCP
def mcp():
    """Servidor MCP (stdio) somente leitura: reuniões e histórico."""
    ferramentas = [
        {
            "name": "list_meetings",
            "description": "Reuniões gravadas, recentes primeiro",
            "inputSchema": {"type": "object", "properties": {}},
        },
        {
            "name": "search_transcripts",
            "description": "Busca em reuniões e histórico",
            "inputSchema": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
        {
            "name": "get_transcript",
            "description": "Texto de uma reunião pelo nome do arquivo",
            "inputSchema": {
                "type": "object",
                "properties": {"arquivo": {"type": "string"}},
                "required": ["arquivo"],
            },
        },
    ]

    def responder(id_, resultado):
        print(
            json.dumps({"jsonrpc": "2.0", "id": id_, "result": resultado}), flush=True
        )

    for linha in sys.stdin:
        try:
            req = json.loads(linha)
        except ValueError:
            continue
        metodo, id_ = req.get("method"), req.get("id")
        if metodo == "initialize":
            responder(
                id_,
                {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "scriva", "version": "2.0"},
                },
            )
        elif metodo == "tools/list":
            responder(id_, {"tools": ferramentas})
        elif metodo == "tools/call":
            nome = req["params"]["name"]
            args = req["params"].get("arguments") or {}
            if nome == "list_meetings":
                texto = "\n".join(p.name for p in listar_reunioes(BASE)) or "nenhuma"
            elif nome == "search_transcripts":
                q = args.get("query", "")
                partes = [
                    f"{r['arquivo']}: {r['trecho']}" for r in buscar_reunioes(BASE, q)
                ]
                partes += [
                    e["texto"] for e in buscar_historico(BASE, grep=q, limite=20)
                ]
                texto = "\n".join(partes) or "nada encontrado"
            elif nome == "get_transcript":
                arq = BASE / "reunioes" / Path(args.get("arquivo", "")).name
                texto = arq.read_text(encoding="utf-8") if arq.exists() else "não achei"
            else:
                texto = "ferramenta desconhecida"
            responder(id_, {"content": [{"type": "text", "text": texto}]})
    return 0


# ------------------------------------------------------------------------ CLI
def cli(argv):
    p = argparse.ArgumentParser(prog="scriva", description="Scriva — ditado leve")
    sub = p.add_subparsers(dest="cmd")
    h = sub.add_parser("historico", help="histórico pesquisável")
    h.add_argument("--grep", default="")
    h.add_argument("--app", default="")
    h.add_argument("--desde", default="", help="7d, 36h, hoje, 2026-12-29")
    h.add_argument("--limite", type=int, default=50)
    h.add_argument("--bruto", action="store_true")
    h.add_argument("--json", action="store_true")
    sub.add_parser("estatisticas")
    t = sub.add_parser("transcrever", help="transcreve um arquivo de áudio")
    t.add_argument("arquivo")
    r = sub.add_parser("reunioes")
    r.add_argument("acao", nargs="?", default="listar")
    r.add_argument("termo", nargs="?", default="")
    sub.add_parser("status")
    sub.add_parser("config")
    te = sub.add_parser("testar", help="testa a pipeline de saída num texto")
    te.add_argument("texto")
    te.add_argument("--app", default="")
    mo = sub.add_parser("modelo")
    mo.add_argument("acao", choices=["listar", "baixar"])
    mo.add_argument("nome", nargs="?", default="base")
    sub.add_parser("mcp")
    a = p.parse_args(argv)
    if not a.cmd:
        return rodar_app()
    if a.cmd == "historico":
        entradas = buscar_historico(BASE, a.grep, a.app, a.desde, a.limite)
        if a.json:
            print(json.dumps(entradas, ensure_ascii=False, indent=1))
        for e in entradas:
            print(f"[{e['quando']}] ({e.get('app') or '-'}) {e['texto']}")
            if a.bruto:
                print(f"    bruto: {e.get('bruto', '')}")
    elif a.cmd == "estatisticas":
        print(json.dumps(estatisticas_historico(BASE), ensure_ascii=False))
    elif a.cmd == "transcrever":
        print(transcrever_arquivo(a.arquivo))
    elif a.cmd == "reunioes":
        if a.acao == "buscar":
            for r_ in buscar_reunioes(BASE, a.termo):
                print(f"{r_['arquivo']}: {r_['trecho']}")
        elif a.acao == "mostrar":
            arqs = listar_reunioes(BASE)
            alvo = (
                arqs[0]
                if a.termo in ("", "ultima") and arqs
                else BASE / "reunioes" / Path(a.termo).name
            )
            print(alvo.read_text(encoding="utf-8") if alvo.exists() else "não achei")
        else:
            print(
                "\n".join(p_.name for p_ in listar_reunioes(BASE)) or "nenhuma reunião"
            )
    elif a.cmd == "status":
        print(
            f"Scriva: tecla {CFG['tecla']} ({CFG['modo']}), idioma "
            f"{CFG['idioma']}, modelo {CFG['modelo']}, "
            f"motor {'OK' if (BASE / 'whisper').exists() else 'FALTA instalar'}"
        )
    elif a.cmd == "config":
        print(json.dumps(CFG, ensure_ascii=False, indent=1))
    elif a.cmd == "testar":
        print(processar_saida(a.texto, CFG, a.app))
    elif a.cmd == "modelo":
        if a.acao == "listar":
            for nome, (arq, mb) in MODELOS.items():
                tem = "instalado" if (BASE / "modelos" / arq).exists() else f"~{mb} MB"
                print(f"{nome}: {arq} ({tem})")
        else:
            arq, mb = MODELOS[a.nome]
            destino = BASE / "modelos" / arq
            destino.parent.mkdir(exist_ok=True)
            print(f"Baixando {arq} (~{mb} MB)…")
            urllib.request.urlretrieve(
                f"https://huggingface.co/ggerganov/whisper.cpp/resolve/main/{arq}",
                destino,
            )
            print(f'Pronto. Ponha "modelo": "modelos/{arq}" no config.json')
    elif a.cmd == "mcp":
        return mcp()
    return 0


if __name__ == "__main__":
    raise SystemExit(cli(sys.argv[1:]))
