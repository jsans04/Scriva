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
from datetime import datetime, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))  # Python embutido tem sys.path restrito

from scriva_core import (
    MODELOS,
    PADRAO,
    POSICOES,
    TECLAS,
    buscar_historico,
    buscar_reunioes,
    carregar_config,
    comando_parakeet,
    comando_whisper,
    data_por_extenso,
    entradas_diario,
    estatisticas_historico,
    excluir_historico,
    ler_diario,
    ler_historico,
    limpar_historico,
    limpar_texto,
    listar_reunioes,
    mensagem_erro_whisper,
    nome_modelo,
    podar_historico,
    posicao_pilula,
    processar_saida,
    registrar_historico,
    rotulo_dia,
    salvar_config,
    salvar_diario,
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
    _proto(gdi32, "SetBkColor", wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)
    _proto(user32, "GetCursorPos", wintypes.BOOL, ctypes.c_void_p)
    _proto(user32, "SetCapture", wintypes.HWND, wintypes.HWND)
    _proto(user32, "ReleaseCapture", wintypes.BOOL)
    _proto(user32, "GetCapture", wintypes.HWND)

    import scriva_ui as UI

    WNDPROC_T = ctypes.WINFUNCTYPE(
        ctypes.c_ssize_t,
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    )

    class WNDCLASS_T(ctypes.Structure):
        _fields_ = [
            ("style", wintypes.UINT),
            ("lpfnWndProc", WNDPROC_T),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HICON),
            ("hCursor", wintypes.HANDLE),
            ("hbrBackground", wintypes.HANDLE),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
        ]

    class PAINTSTRUCT(ctypes.Structure):
        _fields_ = [
            ("hdc", wintypes.HDC),
            ("fErase", wintypes.BOOL),
            ("rcPaint", wintypes.RECT),
            ("fRestore", wintypes.BOOL),
            ("fIncUpdate", wintypes.BOOL),
            ("rgbReserved", ctypes.c_byte * 32),
        ]

    class TRACKMOUSEEVENT(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("hwndTrack", wintypes.HWND),
            ("dwHoverTime", wintypes.DWORD),
        ]

    class MINMAXINFO(ctypes.Structure):
        _fields_ = [
            ("ptReserved", wintypes.POINT),
            ("ptMaxSize", wintypes.POINT),
            ("ptMaxPosition", wintypes.POINT),
            ("ptMinTrackSize", wintypes.POINT),
            ("ptMaxTrackSize", wintypes.POINT),
        ]

    # Lista suspensa: a classe de janela é registrada UMA vez, com um único
    # wndproc permanente que repassa as mensagens para a lista aberta no
    # momento. (Antes cada lista registrava o próprio wndproc; a partir da
    # segunda abertura o Windows mantinha o wndproc velho e os cliques caíam
    # na lista anterior — a lista nova travava e nunca fechava.)
    _POPUP_ATIVO = {"proc": None, "hwnd": None, "callback": None}

    def _wndproc_popup(hwnd, msg, wp, lp):
        alvo = _POPUP_ATIVO["proc"]
        if alvo is not None and hwnd == _POPUP_ATIVO["hwnd"]:
            try:
                return alvo(hwnd, msg, wp, lp)
            except Exception as e:
                aviso(f"Erro na lista suspensa ({e}).")
        return user32.DefWindowProcW(hwnd, msg, wp, lp)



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
# Handle da janela oculta da bandeja (a janela principal posta um pedido de
# balão para cá quando o usuário manda o Scriva para a bandeja).
HWND_BANDEJA = {"hwnd": None}

if WIN:
    _WNDPROC_B = ctypes.WINFUNCTYPE(
        ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
    )

    class _WNDCLASS_B(ctypes.Structure):
        _fields_ = [
            ("style", wintypes.UINT),
            ("lpfnWndProc", _WNDPROC_B),
            ("cbClsExtra", ctypes.c_int),
            ("cbWndExtra", ctypes.c_int),
            ("hInstance", wintypes.HINSTANCE),
            ("hIcon", wintypes.HICON),
            ("hCursor", wintypes.HANDLE),
            ("hbrBackground", wintypes.HANDLE),
            ("lpszMenuName", wintypes.LPCWSTR),
            ("lpszClassName", wintypes.LPCWSTR),
        ]

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("hWnd", wintypes.HWND),
            ("uID", wintypes.UINT),
            ("uFlags", wintypes.UINT),
            ("uCallbackMessage", wintypes.UINT),
            ("hIcon", wintypes.HICON),
            ("szTip", wintypes.WCHAR * 128),
            ("dwState", wintypes.DWORD),
            ("dwStateMask", wintypes.DWORD),
            ("szInfo", wintypes.WCHAR * 256),
            ("uVersion", wintypes.UINT),
            ("szInfoTitle", wintypes.WCHAR * 64),
            ("dwInfoFlags", wintypes.DWORD),
        ]


def bandeja(estado, janela=None):
    try:
        WM_USER = 0x0400
        NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 4
        NIF = 0x1 | 0x2 | 0x4  # MESSAGE | ICON | TIP
        NIF_INFO = 0x10
        NIIF_INFO = 0x1
        try:
            _proto(
                user32,
                "RegisterWindowMessageW",
                wintypes.UINT,
                ctypes.c_wchar_p,
            )
            WM_TAREFAS = user32.RegisterWindowMessageW("TaskbarCreated")
        except Exception:
            WM_TAREFAS = 0
        shell32 = ctypes.windll.shell32
        _proto(
            shell32, "Shell_NotifyIconW", wintypes.BOOL, wintypes.DWORD, ctypes.c_void_p
        )
        ref = {"nid": None}

        def proc(hwnd, msg, wp, lp):
            nid = ref["nid"]
            if msg == WM_USER + 1 and lp in (0x0202, 0x0203) and janela:
                # clique esquerdo (soltar) ou duplo clique: abre a janela
                janela.mostrar()
            elif msg == WM_USER + 1 and lp == 0x0205:  # clique direito: sair
                estado["sair"] = True
                user32.PostQuitMessage(0)
            elif msg == WM_USER + 2 and nid is not None:
                # balão avisando que o Scriva continua ali depois do X
                nid.uFlags = NIF_INFO
                nid.szInfoTitle = "Scriva"
                nid.szInfo = (
                    "O Scriva continua aqui. Clique no gato para abrir de novo."
                )
                nid.dwInfoFlags = NIIF_INFO
                shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))
                nid.uFlags = NIF
                nid.szInfo = ""
                nid.szInfoTitle = ""
                nid.dwInfoFlags = 0
            elif WM_TAREFAS and msg == WM_TAREFAS and nid is not None:
                # o Explorador reiniciou: põe o ícone de volta
                shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))
            return user32.DefWindowProcW(hwnd, msg, wp, lp)

        callback = _WNDPROC_B(proc)
        wc = _WNDCLASS_B(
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
        HWND_BANDEJA["hwnd"] = hwnd
        nid = NOTIFYICONDATAW()
        nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
        nid.hWnd = hwnd
        nid.uID = 1
        nid.uFlags = NIF
        nid.uCallbackMessage = WM_USER + 1
        nid.hIcon = icone_app(user32.GetSystemMetrics(49))
        nid.szTip = "Scriva — clique para abrir; botão direito para sair"
        ref["nid"] = nid
        shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid))
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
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

        # Posição na tela: uma das 6 posições de CFG["posicao_animacao"],
        # recalculada a cada quadro — muda ao vivo quando a janela troca.
        area = RECT()
        user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(area), 0)
        util = (area.left, area.top, area.right, area.bottom)
        pos = {"x": 0, "y": 0, "chave": None}

        def calcular_posicao():
            chave = CFG.get("posicao_animacao", PADRAO["posicao_animacao"])
            nx, ny = posicao_pilula(chave, self.LARGURA, self.ALTURA, util)
            mudou = chave != pos["chave"] or (nx, ny) != (pos["x"], pos["y"])
            pos["x"], pos["y"], pos["chave"] = nx, ny, chave
            return mudou

        calcular_posicao()
        x, y = pos["x"], pos["y"]

        def proc(hwnd, msg, wp, lp):
            if msg == WM_TIMER:
                desejado = self._desejado["texto"]
                if not CFG.get("animacao", True):
                    desejado = None  # animação desligada nas configurações: some
                if desejado != mostrado["texto"]:
                    antes = mostrado["texto"]
                    mostrado["texto"] = desejado
                    if desejado and not antes:
                        # Começa invisível: primeiro quadro pronto, depois aparece
                        estado["nv"] = 0.0
                        estado["ultimo"] = 0.0
                        estado["historico"] = []
                        calcular_posicao()
                        desenhar(time.perf_counter())
                        apresentar()
                        user32.SetWindowPos(
                            hwnd, ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0013
                        )
                        user32.ShowWindow(hwnd, 4)  # SW_SHOWNOACTIVATE
                    elif not desejado:
                        user32.ShowWindow(hwnd, 0)  # SW_HIDE
                if mostrado["texto"]:
                    # A pílula pode ter mudado de posição (seletor na janela)
                    calcular_posicao()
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
            destino = POINT(pos["x"], pos["y"])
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
def _dentro(rect, x, y):
    return rect[0] <= x < rect[0] + rect[2] and rect[1] <= y < rect[1] + rect[3]


class JanelaPrincipal:
    """Janela premium do Scriva: preto profundo, cartões em vidro escuro,
    fios e acentos dourado champanhe. Win32 puro + GDI+ (scriva_ui) em
    thread própria. Fechar (X) minimiza para a bandeja; sair é pelo botão
    Sair do Scriva ou clique direito no ícone da bandeja."""

    LARGURA = 760
    ALTURA_CHEIA = 1038  # histórico com 3 linhas
    ALTURA_CURTA = 1002  # histórico com 2 linhas (telas baixas)

    TECLAS_UI = [f"F{i}" for i in range(1, 13)] + [
        "CTRL_DIREITO",
        "ALT_DIREITO",
        "SHIFT_DIREITO",
        "CAPS",
        "INSERT",
        "SCROLL",
        "PAUSE",
    ]
    MODOS_UI = ["Segurar a tecla e falar", "Tocar para ligar/desligar"]
    IDIOMAS_UI = ["pt (português)", "en (inglês)", "es (espanhol)", "auto (detectar)"]
    NOMES_POS = {
        "superior-esquerda": "superior esquerda",
        "superior-centro": "superior centro",
        "superior-direita": "superior direita",
        "inferior-esquerda": "inferior esquerda",
        "inferior-centro": "inferior centro",
        "inferior-direita": "inferior direita",
    }
    DIAS_DIARIO = 14
    ID_EDIT = 501

    def __init__(self, estado_app, evento_mostrar=None, animacao=None):
        self.estado_app = estado_app
        self.evento_mostrar = evento_mostrar
        self.animacao = animacao
        self._mostrar = bool(CFG.get("janela_ao_abrir", True))
        self._pedido = False  # clique no ícone/atalho: traz a janela para a frente
        self._tid = None

    def iniciar(self):
        threading.Thread(target=self._rodar, daemon=True).start()

    def mostrar(self):
        # Chamado pelo ícone da bandeja: mostra, restaura e traz para a frente
        # mesmo que a janela esteja escondida, minimizada ou atrás de outra.
        self._mostrar = True
        self._pedido = True

    def _rodar(self):
        try:
            self._janela()
        except Exception as e:
            aviso(f"Sem janela principal ({e}); o ditado continua na bandeja.")

    # ------------------------------------------------------------ estado
    def _estado_ui(self):
        """Preenche o estado da interface a partir do config e dos arquivos."""
        self.sel = {
            "tecla": CFG["tecla"],
            "modo": CFG["modo"],
            "idioma": CFG["idioma"],
            "modelo": CFG["modelo"],
        }
        self.pos = CFG.get("posicao_animacao", "inferior-centro")
        if self.pos not in POSICOES:
            self.pos = "inferior-centro"
        self.anim_on = bool(CFG.get("animacao", True))
        self.hover = None
        self.popup_aberto = None
        self.toast = None
        self.confirmar_ate = 0.0
        self.hist = []
        self.hist_scroll = 0
        self.entradas = {}
        self.prev = []
        self.prev_scroll = 0
        self.data_sel = datetime.now().date()
        self.edit = None
        self.edit_foco = False
        self.edit_visivel = False
        self.sup = None
        self._rastreando = False

    def _layout(self):
        W, H = self.LARGURA, self.altura
        L = {}
        L["fechar"] = (W - 44, 3, 40, 34)
        L["min_janela"] = (W - 86, 3, 40, 34)
        L["logo"] = (22, 48, 82, 82)
        L["info"] = (22, 142, 716, 58)
        L["config"] = (22, 208, 716, 148)
        for i in range(4):
            L[f"combo{i}"] = (228, 216 + i * 32, 488, 28)
        L["anim"] = (22, 364, 716, 136)
        L["toggle"] = (292, 399, 62, 36)
        L["pos"] = {}
        for i, nome in enumerate(POSICOES):
            linha, coluna = divmod(i, 3)
            L["pos"][nome] = (404 + coluna * 105, 424 + linha * 35, 97, 29)
        L["salvar"] = (22, 508, 716, 44)
        L["limpar"] = (634, 556, 104, 26)
        n = self.n_hist
        L["hist"] = (22, 586, 716, n * 36)
        y = 586 + n * 36 + 8
        L["diario"] = (22, y, 716, 166)
        L["data"] = (520, y + 10, 196, 28)
        L["campo"] = (38, y + 46, 678, 72)
        L["edit"] = (46, y + 52, 662, 60)
        L["salvar_diario"] = (566, y + 126, 150, 28)
        y += 166 + 8
        L["anteriores"] = (22, y, 716, 90)
        fy = H - 64
        L["min"] = (22, fy, 250, 44)
        L["sair"] = (W - 22 - 250, fy, 250, 44)
        return L

    # -------------------------------------------------------- utilidades
    def _invalidar(self, hwnd):
        user32.InvalidateRect(hwnd, None, False)

    def _toast(self, texto, icone=None, dur=2.2):
        self.toast = {"txt": texto, "ate": time.time() + dur, "icone": icone}

    def _confirmando(self):
        return time.time() < self.confirmar_ate

    def _recarregar_hist(self):
        try:
            self.hist = ler_historico(BASE)
        except Exception:
            self.hist = []
        maximo = max(0, len(self.hist) - self.n_hist)
        self.hist_scroll = min(max(0, self.hist_scroll), maximo)
        try:
            self._visto["hist_mtime"] = os.stat(BASE / "historico.jsonl").st_mtime_ns
        except OSError:
            self._visto["hist_mtime"] = 0

    def _recarregar_diario(self):
        self.entradas = ler_diario(BASE)
        self.prev = entradas_diario(BASE, antes_de=self.data_sel.isoformat(), limite=40)
        self.prev_scroll = min(max(0, self.prev_scroll), max(0, len(self.prev) - 2))

    def _texto_edit(self):
        if not self.edit:
            return ""
        n = int(user32.GetWindowTextLengthW(self.edit))
        if n <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(n + 2)
        user32.GetWindowTextW(self.edit, ctypes.cast(buf, ctypes.c_void_p), n + 2)
        return buf.value

    def _atualizar_edit(self, hwnd=None):
        """Mostra o editor nativo quando há texto ou foco; senão deixa o
        placeholder do desenho aparecer."""
        if not self.edit:
            return
        vazio = not self._texto_edit().strip()
        visivel = (not vazio) or self.edit_foco
        if visivel != self.edit_visivel:
            user32.ShowWindow(self.edit, 5 if visivel else 0)
            self.edit_visivel = visivel

    def _focar_edit(self, hwnd):
        if not self.edit:
            return
        if not self.edit_visivel:
            user32.ShowWindow(self.edit, 5)
            self.edit_visivel = True
        user32.SetFocus(self.edit)
        n = int(user32.GetWindowTextLengthW(self.edit))
        user32.SendMessageW(self.edit, 0x00B1, n, n)  # EM_SETSEL no fim

    def _abrir_dia(self, hwnd, data_iso, focar_campo=False):
        try:
            nova = datetime.strptime(str(data_iso)[:10], "%Y-%m-%d").date()
        except ValueError:
            return
        self.data_sel = nova
        self.prev_scroll = 0
        self._recarregar_diario()
        texto = (self.entradas.get(nova.isoformat()) or {}).get("texto", "")
        if self.edit:
            user32.SetWindowTextW(self.edit, texto)
        if focar_campo:
            self._focar_edit(hwnd)
        self._atualizar_edit(hwnd)
        self._invalidar(hwnd)

    # ------------------------------------------------------------ ações
    def _para_bandeja(self, hwnd):
        self._mostrar = False
        user32.ShowWindow(hwnd, 0)
        self._visto["visivel"] = False
        # avisa pelo balão da bandeja que o Scriva continua aberto ali
        band = HWND_BANDEJA.get("hwnd")
        if band:
            user32.PostMessageW(band, 0x0400 + 2, 0, 0)

    def _salvar_config(self):
        try:
            CFG["tecla"] = self.sel["tecla"]
            CFG["modo"] = self.sel["modo"]
            CFG["idioma"] = self.sel["idioma"]
            CFG["modelo"] = self.sel["modelo"]
            CFG["animacao"] = bool(self.anim_on)
            CFG["posicao_animacao"] = self.pos
            salvar_config(BASE / "config.json", CFG)
            definir_status("Pronto — configurações salvas.")
            self._toast("Configurações salvas", 0xE73E)
        except Exception as e:
            definir_status("Não consegui salvar as configurações.", erro=str(e))

    def _excluir_hist(self, hwnd, indice):
        try:
            if excluir_historico(BASE, indice):
                self._toast("Ditado excluído", 0xE73E)
        except Exception as e:
            definir_status("Não consegui excluir o ditado.", erro=str(e))
        self._recarregar_hist()
        self._invalidar(hwnd)

    def _limpar_hist(self, hwnd):
        if not self.hist:
            return
        if not self._confirmando():
            self.confirmar_ate = time.time() + 4.0
            self._invalidar(hwnd)
            return
        self.confirmar_ate = 0.0
        try:
            limpar_historico(BASE)
            self._toast("Histórico limpo", 0xE73E)
        except Exception as e:
            definir_status("Não consegui limpar o histórico.", erro=str(e))
        self.hist_scroll = 0
        self._recarregar_hist()
        self._invalidar(hwnd)

    def _salvar_no_diario(self, hwnd):
        texto = self._texto_edit().strip()
        if not texto:
            self._toast("Escreva ou dite algo primeiro")
            self._invalidar(hwnd)
            return
        try:
            salvar_diario(BASE, self.data_sel.isoformat(), texto)
            self._recarregar_diario()
            self._toast("Diário salvo", 0xE73E)
            self._invalidar(hwnd)
        except Exception as e:
            definir_status("Não consegui salvar no diário.", erro=str(e))
            self._invalidar(hwnd)

    def _abrir_combo(self, hwnd, i, L):
        if i == 0:
            itens = list(self.TECLAS_UI)
            atual = itens.index(self.sel["tecla"]) if self.sel["tecla"] in itens else 0
        elif i == 1:
            itens = list(self.MODOS_UI)
            atual = 1 if self.sel["modo"] == "alternar" else 0
        elif i == 2:
            itens = list(self.IDIOMAS_UI)
            atual = next(
                (
                    k
                    for k, o in enumerate(itens)
                    if o.split(" ")[0] == self.sel["idioma"]
                ),
                0,
            )
        else:
            itens = [f"{nome_modelo(m)}  ·  {Path(m).name}" for m in self.modelos]
            atual = (
                self.modelos.index(self.sel["modelo"])
                if self.sel["modelo"] in self.modelos
                else 0
            )
        x, y, w, h = L[f"combo{i}"]
        self.popup_aberto = i
        try:
            escolha = self._popup(
                hwnd, (x, y, w, h), itens, atual, largura=w, linha_alt=30, max_vis=8
            )
        finally:
            self.popup_aberto = None
        if escolha is None:
            self._invalidar(hwnd)
            return
        if i == 0:
            self.sel["tecla"] = self.TECLAS_UI[escolha]
        elif i == 1:
            self.sel["modo"] = "alternar" if escolha == 1 else "segurar"
        elif i == 2:
            self.sel["idioma"] = self.IDIOMAS_UI[escolha].split(" ")[0]
        else:
            self.sel["modelo"] = self.modelos[escolha]
        self._invalidar(hwnd)

    def _abrir_data(self, hwnd, L):
        hoje = datetime.now().date()
        datas = [hoje - timedelta(days=k) for k in range(self.DIAS_DIARIO)]
        if self.data_sel not in datas:
            datas.append(self.data_sel)
            datas.sort(reverse=True)
        itens = [rotulo_dia(d, hoje) for d in datas]
        atual = datas.index(self.data_sel)
        rx, ry, rw, rh = L["data"]
        escolha = self._popup(
            hwnd,
            (rx, ry, rw, rh),
            itens,
            atual,
            largura=max(rw, 244),
            linha_alt=30,
            max_vis=8,
        )
        if escolha is not None:
            self._abrir_dia(hwnd, datas[escolha].isoformat())

    def _clicar(self, hwnd, x, y, L):
        if getattr(self, "_em_popup", False):
            return  # lista suspensa aberta: ela mesma trata os cliques
        alvo = self._hit(x, y, L)
        if alvo is None or alvo != "campo":
            if self.edit_foco:
                user32.SetFocus(hwnd)
        if alvo is None:
            return
        if alvo in ("fechar", "min"):
            self._para_bandeja(hwnd)
        elif alvo == "min_janela":
            user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE: vai para a barra de tarefas
        elif alvo.startswith("combo") and alvo[5:].isdigit():
            self._abrir_combo(hwnd, int(alvo[5:]), L)
        elif alvo == "toggle":
            self.anim_on = not self.anim_on
            CFG["animacao"] = self.anim_on
            if not self.anim_on and self.animacao:
                try:
                    self.animacao.esconder()
                except Exception:
                    pass
            self._toast(
                "Animação ligada" if self.anim_on else "Animação desligada",
                0xE73E if self.anim_on else None,
            )
            self._invalidar(hwnd)
        elif alvo.startswith("pos:"):
            self.pos = alvo[4:]
            CFG["posicao_animacao"] = self.pos
            self._invalidar(hwnd)
        elif alvo == "salvar":
            self._salvar_config()
            self._invalidar(hwnd)
        elif alvo == "limpar":
            self._limpar_hist(hwnd)
        elif alvo.startswith("hist_del:"):
            self._excluir_hist(hwnd, int(alvo.split(":")[1]))
        elif alvo.startswith("hist_row:"):
            idx = int(alvo.split(":")[1])
            if 0 <= idx < len(self.hist):
                escrever_clipboard(self.hist[idx].get("texto", ""))
                self._toast("Ditado copiado", 0xE73E)
                self._invalidar(hwnd)
        elif alvo == "data":
            self._abrir_data(hwnd, L)
        elif alvo == "campo":
            self._focar_edit(hwnd)
            self._invalidar(hwnd)
        elif alvo == "salvar_diario":
            self._salvar_no_diario(hwnd)
        elif alvo.startswith("anterior:"):
            self._abrir_dia(hwnd, alvo.split(":", 1)[1])
        elif alvo == "sair":
            self.estado_app["sair"] = True
            user32.ShowWindow(hwnd, 0)
            user32.PostQuitMessage(0)

    def _hit(self, x, y, L):
        for chave in (
            "fechar",
            "min_janela",
            "toggle",
            "salvar",
            "min",
            "sair",
            "data",
            "salvar_diario",
            "campo",
        ):
            if _dentro(L[chave], x, y):
                return chave
        for nome in POSICOES:
            if _dentro(L["pos"][nome], x, y):
                return "pos:" + nome
        for i in range(4):
            if _dentro(L[f"combo{i}"], x, y):
                return f"combo{i}"
        total = len(self.hist)
        if total and _dentro(L["limpar"], x, y):
            return "limpar"
        hx, hy, hw, hh = L["hist"]
        if total and _dentro((hx, hy, hw, hh), x, y):
            linha = int((y - hy) // 36)
            pos = self.hist_scroll + linha
            if 0 <= linha < self.n_hist and pos < total:
                idx = total - 1 - pos
                if _dentro((hx + hw - 42, hy + linha * 36 + 3, 32, 30), x, y):
                    return f"hist_del:{idx}"
                return f"hist_row:{idx}"
        ax, ay, aw, ah = L["anteriores"]
        if self.prev and _dentro((ax, ay + 5, aw, min(2, len(self.prev)) * 40), x, y):
            linha = int((y - (ay + 5)) // 40)
            k = self.prev_scroll + linha
            if 0 <= linha < 2 and 0 <= k < len(self.prev):
                return f"anterior:{self.prev[k][0]}"
        return None

    # ------------------------------------------------------------ pintura
    def _status(self):
        bruto = (ESTADO.get("status") or "Pronto.").strip()
        base = bruto.split("\n")[0].strip()
        erro = (ESTADO.get("erro") or "").strip()
        low = base.lower()
        if low.startswith("gravando reunião"):
            return "Gravando reunião…", UI.CHAMPANHE_CLARO, "gravando"
        if low.startswith("gravando"):
            return "Gravando…", UI.CHAMPANHE_CLARO, "gravando"
        if low.startswith("transcrevendo"):
            return "Transcrevendo…", UI.AMBAR, "transcrevendo"
        if "não consegui" in low or erro:
            return base.rstrip("."), UI.TERRA, "erro"
        if low.startswith("pronto"):
            extra = base[6:].strip(" .—–-")
            return ("Pronto · " + extra if extra else "Pronto"), UI.VERDE, "pronto"
        return base.rstrip("."), UI.VERDE, "pronto"

    def _texto_instrucao(self):
        tecla = self.sel["tecla"]
        if self.sel["modo"] == "alternar":
            l1 = f"Toque {tecla} para começar, toque de novo para colar."
        else:
            l1 = f"Segure {tecla}, fale e solte para colar."
        l2 = f"Reunião: {CFG['tecla_reuniao']}  ·  Ctrl+Alt+V recoloca o último ditado."
        return l1, l2

    def _estado_diario(self):
        texto = self._texto_edit().strip()
        salvo = (
            (self.entradas.get(self.data_sel.isoformat()) or {}).get("texto") or ""
        ).strip()
        if texto and texto == salvo:
            return "Salvo", UI.VERDE, 0xE73E
        if texto and texto != salvo:
            return "Não salvo", UI.CHAMPANHE, None
        return "", UI.SUAVE, None

    def _cartao(self, s, x, y, w, h, raio=12, forte=False):
        s.retangulo(
            x,
            y,
            w,
            h,
            r=raio,
            fill=(255, 246, 232, 25 if forte else 20),
            fill2=(255, 246, 232, 10 if forte else 7),
            angulo=90,
            borda=(217, 184, 120, 84 if forte else 62),
            bw=1.0,
        )
        s.linha(x + 14, y + 1.0, x + w - 14, y + 1.0, (255, 240, 215, 26), 1.0, False)

    def _barras(self, s, cx, cy, cor, alturas, larg=2.4, esp=2.4):
        n = len(alturas)
        total = n * larg + (n - 1) * esp
        x0 = cx - total / 2.0 + larg / 2.0
        for i, a in enumerate(alturas):
            bx = x0 + i * (larg + esp)
            s.linha(bx, cy - a / 2.0, bx, cy + a / 2.0, cor, larg)

    def _bandeira(self, s, x, y, idioma):
        w, h = 18, 11
        if idioma == "pt":
            s.retangulo(x, y, w, h, r=2.5, fill=(1, 150, 64))
            cx, cy_ = x + w / 2.0, y + h / 2.0
            s.poligono(
                [(cx, cy_ - 4.4), (cx + 6.4, cy_), (cx, cy_ + 4.4), (cx - 6.4, cy_)],
                fill=(255, 205, 0),
            )
            s.circulo(cx, cy_, 2.0, fill=(20, 52, 130))
        elif idioma == "en":
            s.retangulo(x, y, w, h, r=2.5, fill=(245, 245, 245))
            for k in (0, 2, 4):
                s.retangulo(x, y + 1.0 + k * 2.0, w, 1.2, fill=(190, 50, 60))
            s.retangulo(x, y, 8.2, 6.0, r=1.2, fill=(36, 54, 120))
        elif idioma == "es":
            s.retangulo(x, y, w, h, r=2.5, fill=(200, 45, 50))
            s.retangulo(x, y + 3.2, w, 4.6, fill=(245, 195, 50))
        else:
            s.circulo(x + w / 2.0, y + h / 2.0, 5.4, borda=(217, 184, 120, 220), bw=1.2)
            s.linha(
                x + w / 2.0 - 5.0,
                y + h / 2.0,
                x + w / 2.0 + 5.0,
                y + h / 2.0,
                (217, 184, 120, 220),
                1.0,
            )
            s.linha(
                x + w / 2.0,
                y + h / 2.0 - 5.2,
                x + w / 2.0,
                y + h / 2.0 + 5.2,
                (217, 184, 120, 220),
                1.0,
            )
            s.retangulo(
                x + w / 2.0 - 2.6,
                y + h / 2.0 - 5.2,
                5.2,
                10.4,
                r=2.6,
                borda=(217, 184, 120, 200),
                bw=1.0,
            )

    def _encurtar(self, s, texto, tw, face, tam, peso, linhas=2):
        texto = " ".join(str(texto or "").split())
        if not texto:
            return ""
        h1, _ = s.medir_bloco("Ág", tw, face, tam, peso)
        h, _ = s.medir_bloco(texto, tw, face, tam, peso)
        if h <= h1 * linhas + 1:
            return texto
        lo, hi = 0, len(texto)
        while lo < hi:
            meio = (lo + hi + 1) // 2
            h, _ = s.medir_bloco(texto[:meio].rstrip() + "…", tw, face, tam, peso)
            if h <= h1 * linhas + 1:
                lo = meio
            else:
                hi = meio - 1
        return texto[:lo].rstrip(" ,.;:") + "…"

    def _p_combo(self, s, i, r):
        x, y, w, h = r
        hov = self.hover == f"combo{i}" or self.popup_aberto == i
        s.retangulo(
            x,
            y,
            w,
            h,
            r=9,
            fill=(38, 34, 28, 255) if hov else (12, 11, 12, 235),
            borda=(228, 200, 142, 175) if hov else (217, 184, 120, 74),
            bw=1.0,
        )
        tx = x + 12
        if i == 0:
            txt = self.sel["tecla"]
        elif i == 1:
            txt = (
                "Tocar para ligar/desligar"
                if self.sel["modo"] == "alternar"
                else "Segurar a tecla e falar"
            )
        elif i == 2:
            idi = self.sel["idioma"]
            self._bandeira(s, tx, y + h / 2.0 - 5.5, idi)
            tx += 27
            txt = next(
                (o for o in self.IDIOMAS_UI if o.split(" ")[0] == idi),
                self.IDIOMAS_UI[0],
            )
        else:
            txt = nome_modelo(self.sel["modelo"])
        s.texto(txt, tx, y, x + w - 36 - tx, h, "Segoe UI", 13.5, (238, 231, 219))
        s.icone(
            0xE70D,
            x + w - 19,
            y + h / 2.0,
            9.5,
            UI.CHAMPANHE_CLARO if hov else UI.SUAVE,
        )

    def _p_toggle(self, s, x, y):
        hov = self.hover == "toggle"
        w, h = 44, 24
        if self.anim_on:
            halos = [(4, (217, 184, 120, 34 if hov else 22))]
            s.retangulo(
                x,
                y,
                w,
                h,
                r=12,
                fill=(246, 222, 168),
                fill2=(170, 132, 74),
                angulo=90,
                borda=(255, 240, 208, 180),
                bw=1.0,
                halos=halos,
            )
            s.circulo(
                x + w - 12,
                y + h / 2.0,
                8.6,
                fill=(255, 249, 238),
                halos=[(1.4, (50, 32, 6, 70))],
            )
        else:
            s.retangulo(
                x,
                y,
                w,
                h,
                r=12,
                fill=(255, 246, 232, 22 if hov else 12),
                borda=(228, 200, 142, 140 if hov else 74),
                bw=1.0,
            )
            s.circulo(x + 12, y + h / 2.0, 8.6, fill=(152, 144, 132))

    def _p_btn_limpar(self, s, r, ativo):
        x, y, w, h = r
        hov = self.hover == "limpar" and ativo
        if not ativo:
            s.retangulo(
                x, y, w, h, r=8, fill=(255, 244, 226, 7), borda=(217, 184, 120, 40)
            )
            s.texto(
                "Limpar tudo",
                x,
                y,
                w,
                h,
                "Segoe UI",
                11.5,
                (112, 104, 94),
                flags=UI.DT_CEN,
            )
            return
        if self._confirmando():
            s.retangulo(
                x, y, w, h, r=8, fill=(226, 128, 107, 56), borda=(240, 164, 142, 180)
            )
            s.texto(
                "Confirmar?",
                x,
                y,
                w,
                h,
                "Segoe UI",
                12,
                (255, 210, 196),
                600,
                flags=UI.DT_CEN,
            )
            return
        s.retangulo(
            x,
            y,
            w,
            h,
            r=8,
            fill=(226, 128, 107, 26 if hov else 8),
            borda=(226, 128, 107, 170 if hov else 60),
        )
        tw = s.largura_texto("Limpar tudo", "Segoe UI", 12)
        ix = x + (w - (11 + 6 + tw)) / 2.0
        s.icone(0xE74D, ix + 5.5, y + h / 2.0, 10.5, UI.TERRA_CLARO)
        s.texto(
            "Limpar tudo",
            ix + 17,
            y,
            tw + 8,
            h,
            "Segoe UI",
            12,
            (255, 208, 192) if hov else (216, 162, 146),
        )

    def _p_linha_hist(self, s, idx, e, x, y, w, linha):
        ry = y + linha * 36
        if linha > 0:
            s.linha(x + 14, ry, x + w - 14, ry, (255, 244, 226, 16), 1.0, False)
        if self.hover == f"hist_row:{idx}":
            s.retangulo(x + 5, ry + 2, w - 10, 32, r=9, fill=(255, 244, 226, 15))
        s.icone(0xE823, x + 24, ry + 18, 11.5, (217, 184, 120, 175))
        quando = (e.get("quando") or "")[:16].replace("T", " ")
        s.texto(quando, x + 36, ry, 122, 36, "Consolas", 11.5, (187, 178, 163))
        tx, tw = x + 156, w - 156 - 48
        texto = self._encurtar(s, e.get("texto") or "", tw, "Segoe UI", 12, 400, 2)
        if texto:
            h_txt, _ = s.medir_bloco(texto, tw, "Segoe UI", 12, 400)
            h1, _ = s.medir_bloco("Ág", tw, "Segoe UI", 12, 400)
            if h_txt <= h1 + 2:
                s.texto(
                    texto,
                    tx,
                    ry,
                    tw,
                    36,
                    "Segoe UI",
                    12,
                    (228, 221, 208),
                    flags=UI.DT_ESQ | UI.DT_PONTA,
                )
            else:
                s.texto(
                    texto,
                    tx,
                    ry + 2,
                    tw,
                    32,
                    "Segoe UI",
                    12,
                    (228, 221, 208),
                    flags=UI.DT_QUEBRA,
                )
        bx, by, bw_, bh_ = x + w - 40, ry + 5, 26, 26
        hov_del = self.hover == f"hist_del:{idx}"
        if hov_del:
            s.retangulo(
                bx,
                by,
                bw_,
                bh_,
                r=8,
                fill=(226, 128, 107, 52),
                borda=(240, 164, 142, 165),
            )
        s.icone(
            0xE74D,
            bx + bw_ / 2.0,
            by + bh_ / 2.0,
            12.5,
            UI.TERRA_CLARO if hov_del else (162, 152, 136),
        )

    def _p_botao_rodape(
        self,
        s,
        r,
        chave,
        glyph,
        texto,
        cor_txt,
        cor_hover,
        borda_hover,
        fundo_hover,
        tam_icone=15,
    ):
        x, y, w, h = r
        hov = self.hover == chave
        s.retangulo(
            x,
            y,
            w,
            h,
            r=11,
            fill=fundo_hover if hov else (255, 244, 226, 10),
            borda=borda_hover if hov else (217, 184, 120, 60),
            bw=1.0,
        )
        tw = s.largura_texto(texto, "Segoe UI", 14)
        ix = x + (w - (tam_icone + 10 + tw)) / 2.0
        s.icone(
            glyph,
            ix + tam_icone / 2.0,
            y + h / 2.0,
            tam_icone,
            cor_hover if hov else cor_txt,
        )
        s.texto(
            texto,
            ix + tam_icone + 10,
            y,
            tw + 8,
            h,
            "Segoe UI",
            14,
            cor_hover if hov else cor_txt,
        )

    def _paint(self, s, L):
        W, H = self.LARGURA, self.altura
        t = time.time()
        # ---- fundo: preto profundo com leve calor champanhe no topo
        s.retangulo(0, 0, W, H, fill=(13, 11, 10), fill2=(6, 6, 7), angulo=90, r=10)
        s.retangulo(
            0,
            0,
            W,
            290,
            fill=(217, 184, 120, 16),
            fill2=(217, 184, 120, 0),
            angulo=90,
            r=10,
        )
        s.retangulo(
            0,
            H - 200,
            W,
            200,
            fill=(217, 184, 120, 0),
            fill2=(217, 184, 120, 9),
            angulo=90,
        )

        # ---- barra de título
        s.imagem("logo", self.logo_path, 13, 10, 20, 20, raio=5)
        s.texto(
            "Scriva — ditado por voz", 40, 0, 360, 40, "Segoe UI", 12.5, (200, 191, 177)
        )
        for chave, glyph, fechar in (
            ("min_janela", 0xE921, False),
            ("fechar", 0xE8BB, True),
        ):
            x, y, w, h = L[chave]
            hov = self.hover == chave
            if hov:
                s.retangulo(
                    x + 2,
                    y + 1,
                    w - 4,
                    h - 2,
                    r=8,
                    fill=(122, 48, 36) if fechar else (255, 245, 230, 26),
                )
            s.icone(
                glyph,
                x + w / 2.0,
                y + h / 2.0,
                9.5,
                UI.MARFIM if hov else (158, 150, 136),
            )

        # ---- cabeçalho: logo, título e status
        lx, ly, lw, lh = L["logo"]
        s.retangulo(
            lx - 3, ly - 3, lw + 6, lh + 6, r=18, halos=[(3, (217, 184, 120, 24))]
        )
        s.imagem("logo", self.logo_path, lx, ly, lw, lh, raio=15)
        s.retangulo(lx, ly, lw, lh, r=15, borda=(228, 198, 140, 195), bw=1.3)
        s.texto("Scriva — ditado por voz", 120, 49, 600, 42, "Georgia", 30, UI.MARFIM)
        st_txt, st_cor, st_tipo = self._status()
        pulso = 0.5 + 0.5 * math.sin(t * 5.2)
        cy = 111
        if st_tipo in ("gravando", "transcrevendo"):
            s.circulo(
                129,
                cy,
                7.6 + 1.4 * pulso,
                fill=(st_cor[0], st_cor[1], st_cor[2], int(30 + 34 * pulso)),
            )
            s.circulo(
                129,
                cy,
                5.6,
                fill=(st_cor[0], st_cor[1], st_cor[2], int(70 + 40 * pulso)),
            )
        s.circulo(
            129,
            cy,
            4.1,
            fill=st_cor,
            halos=[(2.6, (st_cor[0], st_cor[1], st_cor[2], 36))],
        )
        s.texto(st_txt, 142, 99, 570, 24, "Segoe UI", 15, (228, 221, 209))
        if ESTADO.get("erro"):
            s.texto(
                ESTADO["erro"],
                142,
                122,
                576,
                16,
                "Segoe UI",
                11.5,
                UI.TERRA_CLARO,
                flags=UI.DT_TOPO | UI.DT_PONTA,
            )

        # ---- instrução (F2 / F10 / Ctrl+Alt+V)
        x, y, w, h = L["info"]
        self._cartao(s, x, y, w, h)
        s.circulo(
            x + 30,
            y + h / 2.0,
            16,
            fill=(217, 184, 120, 28),
            borda=(228, 198, 140, 96),
            bw=1.0,
        )
        s.icone(0xE720, x + 30, y + h / 2.0, 15, UI.CHAMPANHE_CLARO)
        t1, t2 = self._texto_instrucao()
        s.texto(t1, x + 62, y + 8, w - 80, 22, "Segoe UI", 14.5, (240, 233, 221))
        s.texto(t2, x + 62, y + 30, w - 80, 20, "Segoe UI", 13, UI.SUAVE)

        # ---- configurações
        x, y, w, h = L["config"]
        self._cartao(s, x, y, w, h)
        for i, rotulo in enumerate(
            ("Tecla de ditado:", "Modo:", "Idioma:", "Modelo de voz:")
        ):
            cx, cy_, cw, ch = L[f"combo{i}"]
            s.texto(rotulo, x + 18, cy_, 192, ch, "Segoe UI", 14, (203, 194, 180))
            self._p_combo(s, i, L[f"combo{i}"])

        # ---- animação de gravação
        x, y, w, h = L["anim"]
        self._cartao(s, x, y, w, h)
        s.retangulo(
            x + 16,
            y + 11,
            28,
            28,
            r=8,
            fill=(217, 184, 120, 28),
            borda=(228, 198, 140, 92),
        )
        self._barras(s, x + 30, y + 25, UI.CHAMPANHE_CLARO, (6, 11, 15, 9, 5), 2.2, 2.0)
        s.texto(
            "Animação de gravação", x + 54, y + 11, 300, 28, "Georgia", 17.5, UI.MARFIM
        )
        s.linha(388, y + 12, 388, y + h - 14, (217, 184, 120, 44), 1.0, False)
        s.texto(
            "Mostrar animação", 38, 404, 250, 24, "Segoe UI", 14.5, (240, 233, 221), 600
        )
        self._p_toggle(s, 302, 405)
        s.texto(
            "Desligue para remover a animação da tela",
            38,
            y + 66,
            236,
            40,
            "Segoe UI",
            12.5,
            UI.SUAVE,
            flags=UI.DT_QUEBRA,
        )
        s.texto("Posição na tela", 404, 400, 240, 20, "Segoe UI", 13.5, (198, 189, 174))
        for nome in POSICOES:
            rx, ry, rw, rh = L["pos"][nome]
            sel = nome == self.pos
            hov = self.hover == "pos:" + nome
            if sel:
                s.retangulo(
                    rx,
                    ry,
                    rw,
                    rh,
                    r=9,
                    fill=(217, 184, 120, 46),
                    fill2=(217, 184, 120, 22),
                    angulo=90,
                    borda=(244, 220, 166, 240),
                    bw=1.4,
                    halos=[(2.5, (217, 184, 120, 44))],
                )
                self._barras(
                    s,
                    rx + rw / 2.0,
                    ry + rh / 2.0,
                    UI.CHAMPANHE_CLARO,
                    (4, 9, 13, 8, 5),
                    2.2,
                    2.2,
                )
            else:
                s.retangulo(
                    rx,
                    ry,
                    rw,
                    rh,
                    r=9,
                    fill=(255, 244, 226, 17 if hov else 9),
                    borda=(228, 200, 142, 136) if hov else (217, 184, 120, 56),
                )
                s.circulo(rx + rw / 2.0, ry + rh / 2.0, 2.6, fill=(217, 184, 120, 125))

        # ---- salvar configurações
        x, y, w, h = L["salvar"]
        hov = self.hover == "salvar"
        if hov:
            paradas = [
                (0.0, (172, 134, 80)),
                (0.5, (250, 228, 182)),
                (1.0, (204, 168, 112)),
            ]
            halos = [(7, (217, 184, 120, 24)), (4, (217, 184, 120, 30))]
        else:
            paradas = [
                (0.0, (150, 116, 66)),
                (0.5, (238, 211, 160)),
                (1.0, (186, 150, 96)),
            ]
            halos = [(5, (217, 184, 120, 12)), (2, (217, 184, 120, 20))]
        s.retangulo_grad(
            x,
            y,
            w,
            h,
            12,
            paradas,
            0.0,
            borda=(255, 240, 212, 130),
            bw=1.0,
            halos=halos,
        )
        tw = s.largura_texto("Salvar configurações", "Segoe UI", 15.5, 600)
        ix = x + (w - (15 + 9 + tw)) / 2.0
        s.icone(0xE73E, ix + 7.5, y + h / 2.0, 14, UI.OURO_ESCURO)
        s.texto(
            "Salvar configurações",
            ix + 24,
            y,
            tw + 10,
            h,
            "Segoe UI",
            15.5,
            UI.OURO_ESCURO,
            600,
        )

        # ---- últimos ditados
        total = len(self.hist)
        s.icone(0xE823, 32, 569, 15, UI.CHAMPANHE)
        s.texto("Últimos ditados", 47, 556, 260, 26, "Georgia", 17.5, UI.MARFIM)
        self._p_btn_limpar(s, L["limpar"], total > 0)
        x, y, w, h = L["hist"]
        s.retangulo(
            x,
            y,
            w,
            h,
            r=12,
            fill=(255, 247, 235, 26),
            fill2=(255, 247, 235, 10),
            angulo=90,
            borda=(217, 184, 120, 70),
        )
        s.linha(x + 14, y + 1.0, x + w - 14, y + 1.0, (255, 240, 215, 22), 1.0, False)
        if total == 0:
            s.texto(
                "Nenhum ditado ainda. Toque " + CFG["tecla"] + " e fale.",
                x,
                y,
                w,
                h,
                "Segoe UI",
                13,
                (126, 118, 106),
                flags=UI.DT_CEN,
            )
        else:
            for linha in range(min(self.n_hist, total)):
                pos = self.hist_scroll + linha
                if pos >= total:
                    break
                idx = total - 1 - pos
                self._p_linha_hist(s, idx, self.hist[idx], x, y, w, linha)

        # ---- diário
        x, y, w, h = L["diario"]
        self._cartao(s, x, y, w, h)
        s.retangulo(
            x + 16,
            y + 11,
            28,
            28,
            r=8,
            fill=(217, 184, 120, 28),
            borda=(228, 198, 140, 90),
        )
        s.icone(0xE736, x + 30, y + 25, 15, UI.CHAMPANHE_CLARO)
        s.texto("Diário", x + 54, y + 3, 160, 26, "Georgia", 17.5, UI.MARFIM)
        s.texto(
            "Registre como foi o seu dia",
            x + 54,
            y + 28,
            200,
            18,
            "Segoe UI",
            12,
            UI.SUAVE,
        )
        est_txt, est_cor, est_ic = self._estado_diario()
        if est_txt:
            ex = x + 254
            if est_ic:
                s.icone(est_ic, ex, y + 37, 9.5, est_cor)
                ex += 12
            s.texto(est_txt, ex, y + 28, 120, 18, "Segoe UI", 12, est_cor)
        rx, ry, rw, rh = L["data"]
        hov = self.hover == "data"
        s.retangulo(
            rx,
            ry,
            rw,
            rh,
            r=9,
            fill=(38, 34, 28, 255) if hov else (12, 11, 12, 235),
            borda=(228, 200, 142, 175) if hov else (217, 184, 120, 74),
        )
        s.icone(0xE787, rx + 17, ry + rh / 2.0, 12.5, UI.CHAMPANHE_CLARO)
        s.texto(
            rotulo_dia(self.data_sel, datetime.now()),
            rx + 31,
            ry,
            rw - 52,
            rh,
            "Segoe UI",
            12.5,
            (238, 231, 219),
        )
        s.icone(
            0xE70D,
            rx + rw - 15,
            ry + rh / 2.0,
            9,
            UI.CHAMPANHE_CLARO if hov else UI.SUAVE,
        )
        cx, cy_, cw, ch = L["campo"]
        s.retangulo(
            cx,
            cy_,
            cw,
            ch,
            r=10,
            fill=(11, 10, 9),
            borda=(244, 220, 166, 170) if self.edit_foco else (217, 184, 120, 64),
            bw=1.0,
        )
        if not self.edit_visivel:
            s.texto(
                "Dite ou escreva como foi o seu dia...",
                cx + 12,
                cy_ + 9,
                cw - 24,
                24,
                "Segoe UI",
                14,
                (118, 110, 98),
                flags=UI.DT_TOPO,
            )
        rx, ry, rw, rh = L["salvar_diario"]
        ativo = bool(self._texto_edit().strip())
        hov = self.hover == "salvar_diario" and ativo
        if ativo:
            paradas = (
                [(0.0, (176, 138, 84)), (0.5, (248, 222, 172)), (1.0, (202, 166, 108))]
                if hov
                else [
                    (0.0, (152, 118, 68)),
                    (0.5, (238, 211, 160)),
                    (1.0, (186, 150, 96)),
                ]
            )
            s.retangulo_grad(
                rx,
                ry,
                rw,
                rh,
                9,
                paradas,
                0.0,
                borda=(255, 240, 212, 130),
                bw=1.0,
                halos=[(4, (217, 184, 120, 24)), (2, (217, 184, 120, 22))]
                if hov
                else [(3, (217, 184, 120, 14))],
            )
            cor_txt = UI.OURO_ESCURO
        else:
            s.retangulo(
                rx, ry, rw, rh, r=9, fill=(217, 184, 120, 16), borda=(217, 184, 120, 62)
            )
            cor_txt = (156, 141, 116)
        tw = s.largura_texto("Salvar no diário", "Segoe UI", 12.5, 600)
        ix = rx + (rw - (12 + 7 + tw)) / 2.0
        s.icone(0xE838, ix + 6, ry + rh / 2.0, 12, cor_txt)
        s.texto(
            "Salvar no diário", ix + 19, ry, tw + 8, rh, "Segoe UI", 12.5, cor_txt, 600
        )

        # ---- entradas anteriores do diário
        ax, ay, aw, ah = L["anteriores"]
        total_ant = len(self.prev)
        if total_ant == 0:
            s.texto(
                "As entradas anteriores do diário aparecem aqui.",
                ax,
                ay,
                aw,
                ah - 24,
                "Segoe UI",
                12,
                (112, 104, 92),
                flags=UI.DT_CEN,
            )
        else:
            vis = min(2, total_ant)
            alt = vis * 40 + 10
            self._cartao(s, ax, ay, aw, alt)
            for i in range(vis):
                k = self.prev_scroll + i
                if k >= total_ant:
                    break
                data_iso, item = self.prev[k]
                ry = ay + 5 + i * 40
                hov = self.hover == f"anterior:{data_iso}"
                if i > 0:
                    s.linha(
                        ax + 14, ry, ax + aw - 14, ry, (255, 244, 226, 16), 1.0, False
                    )
                if hov:
                    s.retangulo(
                        ax + 5, ry + 1, aw - 10, 39, r=9, fill=(255, 244, 226, 15)
                    )
                s.icone(0xE787, ax + 26, ry + 20, 13.5, UI.CHAMPANHE)
                try:
                    dia = datetime.strptime(data_iso, "%Y-%m-%d")
                except ValueError:
                    continue
                s.texto(
                    data_por_extenso(dia),
                    ax + 46,
                    ry + 4,
                    460,
                    20,
                    "Georgia",
                    13.5,
                    (236, 212, 168),
                    flags=UI.DT_TOPO,
                )
                resumo = " ".join((item.get("texto") or "").split())
                s.texto(
                    resumo,
                    ax + 46,
                    ry + 23,
                    aw - 100,
                    16,
                    "Segoe UI",
                    12,
                    (172, 164, 150),
                    flags=UI.DT_TOPO | UI.DT_PONTA,
                )
                s.icone(
                    0xE76C,
                    ax + aw - 22,
                    ry + 20,
                    10,
                    UI.CHAMPANHE_CLARO if hov else UI.SUAVE,
                )

        # ---- rodapé
        self._p_botao_rodape(
            s,
            L["min"],
            "min",
            0xE896,
            "Minimizar para a bandeja",
            UI.CHAMPANHE_CLARO,
            UI.MARFIM,
            (228, 200, 142, 150),
            (255, 244, 226, 20),
        )
        self._p_botao_rodape(
            s,
            L["sair"],
            "sair",
            0xF3B1,
            "Sair do Scriva",
            (228, 158, 134),
            (250, 192, 170),
            (226, 128, 107, 160),
            (226, 128, 107, 38),
        )

        # ---- aviso rápido (toast) no vão do rodapé
        if self.toast:
            txt = self.toast["txt"]
            ic = self.toast.get("icone")
            tw = s.largura_texto(txt, "Segoe UI", 12.5, 600)
            wt = tw + 26 + (18 if ic else 0)
            fy = H - 64
            tx0 = (W - wt) / 2.0
            ty0 = fy + 8
            s.retangulo(
                tx0,
                ty0,
                wt,
                28,
                r=14,
                fill=(30, 26, 20),
                borda=(228, 200, 142, 150),
                bw=1.0,
                halos=[(3, (0, 0, 0, 70))],
            )
            tx = tx0 + 13
            if ic:
                s.icone(ic, tx + 5, ty0 + 14, 10.5, UI.CHAMPANHE_CLARO)
                tx += 18
            s.texto(txt, tx, ty0, tw + 8, 28, "Segoe UI", 12.5, UI.MARFIM, 600)

        # ---- fio dourado da moldura
        s.retangulo(0.5, 0.5, W - 1, H - 1, r=10, borda=(217, 184, 120, 122), bw=1.0)

    # ------------------------------------------------------ lista suspensa
    def _popup(
        self, hwnd_pai, ancora, itens, idx_atual, largura=None, linha_alt=30, max_vis=8
    ):
        """Lista suspensa escura com o mesmo acabamento; devolve o índice ou None.

        Enquanto aberta prende o mouse (SetCapture): clicar num item escolhe,
        clicar fora / Esc / trocar de janela fecha sem escolher. Nunca abre
        uma lista por cima da outra."""
        if not itens or getattr(self, "_em_popup", False):
            return None
        x, y, w, h = ancora
        larg = int(largura or max(w, 160))
        n = len(itens)
        vis = int(min(n, max_vis))
        pad = 6
        alt = vis * linha_alt + pad * 2
        area = wintypes.RECT()
        user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(area), 0)
        # âncora vem em coordenadas de cliente; a lista nasce em coordenadas de tela
        rc_pai = wintypes.RECT()
        user32.GetWindowRect(hwnd_pai, ctypes.byref(rc_pai))
        x, y = rc_pai.left + x, rc_pai.top + y
        px, py = int(x), int(y + h + 4)
        if px + larg > area.right - 4:
            px = area.right - 4 - larg
        if px < area.left + 4:
            px = area.left + 4
        if py + alt > area.bottom - 4:
            py = int(y - alt - 4)
        if py < area.top + 4:
            py = area.top + 4
        est = {
            "sel": idx_atual
            if isinstance(idx_atual, int) and 0 <= idx_atual < n
            else 0,
            "topo": 0,
            "hov": -1,
            "fim": False,
            "res": None,
        }
        est["topo"] = (
            max(0, min(est["sel"] - vis + 1, n - vis)) if est["sel"] >= vis else 0
        )
        sup = UI.Superficie(larg, alt)
        ps = PAINTSTRUCT()

        def pintar():
            sup.retangulo(
                0, 0, larg, alt,
                fill=(24, 21, 17), fill2=(16, 14, 13), angulo=90, r=10,
                borda=(228, 200, 142, 160), bw=1.0,
            )
            for i in range(vis):
                k = est["topo"] + i
                if k >= n:
                    break
                ry = pad + i * linha_alt
                if k == est["hov"]:
                    sup.retangulo(5, ry, larg - 10, linha_alt, r=7, fill=(217, 184, 120, 46))
                elif k == est["sel"]:
                    sup.retangulo(5, ry, larg - 10, linha_alt, r=7, fill=(217, 184, 120, 24))
                dest = k in (est["hov"], est["sel"])
                sup.texto(
                    str(itens[k]), 18, ry, larg - 46, linha_alt, "Segoe UI", 13,
                    UI.MARFIM if dest else UI.TEXTO, 600 if k == est["sel"] else 400,
                    flags=UI.DT_ESQ | UI.DT_PONTA,
                )
                if k == est["sel"]:
                    sup.icone(0xE73E, larg - 22, ry + linha_alt / 2.0, 10, UI.CHAMPANHE_CLARO)
            if n > vis:
                sup.retangulo(larg - 9, pad + 3, 3, alt - 2 * pad - 6, r=1.5, fill=(255, 244, 226, 26))
                h_trilho = alt - 2 * pad - 6
                h_cursor = max(16, int(h_trilho * vis / n))
                y_cursor = pad + 3 + int((h_trilho - h_cursor) * est["topo"] / max(1, n - vis))
                sup.retangulo(larg - 9, y_cursor, 3, h_cursor, r=1.5, fill=(217, 184, 120, 190))

        def garantir_visivel():
            if est["sel"] < est["topo"]:
                est["topo"] = est["sel"]
            elif est["sel"] >= est["topo"] + vis:
                est["topo"] = est["sel"] - vis + 1
            est["topo"] = max(0, min(n - vis, est["topo"]))

        def item_em(mx, my):
            """Índice do item sob (mx, my) no cliente da lista, ou -1."""
            if not (0 <= mx < larg - 10):
                return -1
            if not (pad <= my < pad + vis * linha_alt):
                return -1
            k = est["topo"] + int((my - pad) // linha_alt)
            return k if 0 <= k < n else -1

        def proc(ph, pm, pw, pl):
            if pm == 0x000F:  # WM_PAINT
                hdc = user32.BeginPaint(ph, ctypes.byref(ps))
                pintar()
                sup.blit(hdc)
                user32.EndPaint(ph, ctypes.byref(ps))
                return 0
            if pm == 0x0014:  # WM_ERASEBKGND
                return 1
            if pm == 0x0200:  # WM_MOUSEMOVE
                mx = ctypes.c_short(pl & 0xFFFF).value
                my = ctypes.c_short((pl >> 16) & 0xFFFF).value
                nv = item_em(mx, my)
                if nv != est["hov"]:
                    est["hov"] = nv
                    user32.InvalidateRect(ph, None, False)
                return 0
            if pm in (0x0201, 0x0204, 0x0207):  # botão esquerdo/direito/meio apertado
                mx = ctypes.c_short(pl & 0xFFFF).value
                my = ctypes.c_short((pl >> 16) & 0xFFFF).value
                k = item_em(mx, my) if pm == 0x0201 else -1
                est["res"] = k if k >= 0 else None
                est["fim"] = True  # clicou fora da lista: fecha sem escolher
                return 0
            if pm == 0x020A and n > vis:  # WM_MOUSEWHEEL
                delta = ctypes.c_short((pw >> 16) & 0xFFFF).value
                est["topo"] = max(0, min(n - vis, est["topo"] + (-1 if delta > 0 else 1)))
                est["hov"] = -1
                user32.InvalidateRect(ph, None, False)
                return 0
            if pm == 0x0100:  # WM_KEYDOWN
                if pw == 0x1B:  # Esc
                    est["fim"] = True
                elif pw in (0x28, 0x22):  # ↓ / PageDown
                    est["sel"] = min(n - 1, est["sel"] + 1)
                    garantir_visivel()
                    user32.InvalidateRect(ph, None, False)
                elif pw in (0x26, 0x21):  # ↑ / PageUp
                    est["sel"] = max(0, est["sel"] - 1)
                    garantir_visivel()
                    user32.InvalidateRect(ph, None, False)
                elif pw == 0x24:  # Home
                    est["sel"] = 0
                    garantir_visivel()
                    user32.InvalidateRect(ph, None, False)
                elif pw == 0x23:  # End
                    est["sel"] = n - 1
                    garantir_visivel()
                    user32.InvalidateRect(ph, None, False)
                elif pw in (0x0D, 0x20):  # Enter / Espaço
                    est["res"] = est["sel"]
                    est["fim"] = True
                return 0
            if pm == 0x0215:  # WM_CAPTURECHANGED: soltou o mouse -> fecha
                est["fim"] = True
                return 0
            if pm == 0x0006 and (pw & 0xFFFF) == 0:  # WM_ACTIVATE(WA_INACTIVE)
                est["fim"] = True
                return 0
            if pm == 0x0008:  # WM_KILLFOCUS
                est["fim"] = True
                return 0
            if pm == 0x0002:  # WM_DESTROY
                est["fim"] = True
                return 0
            return user32.DefWindowProcW(ph, pm, pw, pl)

        instancia = kernel32.GetModuleHandleW(None)
        if _POPUP_ATIVO["callback"] is None:
            # classe registrada uma única vez, com o despachante permanente
            _POPUP_ATIVO["callback"] = WNDPROC_T(_wndproc_popup)
            wc = WNDCLASS_T(
                0x00020000,
                _POPUP_ATIVO["callback"],
                0,
                0,
                instancia,
                None,
                user32.LoadCursorW(None, ctypes.c_void_p(32512)),
                None,
                None,
                "ScrivaPopupLista",
            )
            user32.RegisterClassW(ctypes.byref(wc))
        self._em_popup = True
        hp = user32.CreateWindowExW(
            0x00000080 | 0x00000008,
            "ScrivaPopupLista",
            "",
            0x80000000,
            px,
            py,
            larg,
            alt,
            hwnd_pai,
            None,
            instancia,
            None,
        )
        if not hp:
            self._em_popup = False
            sup.fechar()
            return None
        _POPUP_ATIVO["proc"] = proc
        _POPUP_ATIVO["hwnd"] = hp
        try:
            user32.SetWindowRgn(
                hp, gdi32.CreateRoundRectRgn(0, 0, larg + 1, alt + 1, 20, 20), True
            )
            user32.ShowWindow(hp, 5)
            user32.SetForegroundWindow(hp)
            user32.SetFocus(hp)
            user32.SetCapture(hp)  # todo clique vai para a lista enquanto ela está aberta
            msg = wintypes.MSG()
            while not est["fim"]:
                r_ = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if r_ <= 0:
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            if user32.GetCapture() == hp:
                user32.ReleaseCapture()
            _POPUP_ATIVO["proc"] = None
            _POPUP_ATIVO["hwnd"] = None
            if user32.IsWindow(hp):
                user32.DestroyWindow(hp)
            self._em_popup = False
            sup.fechar()
            user32.SetForegroundWindow(hwnd_pai)
            self._invalidar(hwnd_pai)
        return est["res"]

    # ------------------------------------------------------------ janela
    def _janela(self):
        WM_COMMAND, WM_CLOSE, WM_DESTROY, WM_TIMER = 0x0111, 0x0010, 0x0002, 0x0113
        WM_PAINT, WM_ERASEBKGND, WM_MOUSEMOVE, WM_LBUTTONDOWN = (
            0x000F,
            0x0014,
            0x0200,
            0x0201,
        )
        WM_MOUSELEAVE, WM_MOUSEWHEEL, WM_SETCURSOR = 0x02A3, 0x020A, 0x0020
        WM_NCCALCSIZE, WM_NCHITTEST, WM_NCLBUTTONDBLCLK = 0x0083, 0x0084, 0x00A3
        WM_GETMINMAXINFO, WM_SYSCOMMAND, WM_CTLCOLOREDIT = 0x0024, 0x0112, 0x0133
        WS_CHILD, WS_VISIBLE, WS_TABSTOP = 0x40000000, 0x10000000, 0x00010000
        _proto(user32, "GetWindowRect", wintypes.BOOL, wintypes.HWND, ctypes.c_void_p)
        _proto(user32, "GetWindowTextLengthW", _I, wintypes.HWND)
        _proto(user32, "IsIconic", wintypes.BOOL, wintypes.HWND)
        _proto(user32, "IsWindow", wintypes.BOOL, wintypes.HWND)
        _proto(user32, "SetFocus", wintypes.HWND, wintypes.HWND)
        _proto(user32, "SetCursor", ctypes.c_void_p, ctypes.c_void_p)
        _proto(user32, "TrackMouseEvent", wintypes.BOOL, ctypes.c_void_p)
        _proto(user32, "DestroyWindow", wintypes.BOOL, wintypes.HWND)
        _proto(user32, "BringWindowToTop", wintypes.BOOL, wintypes.HWND)
        _proto(user32, "CreatePopupMenu", ctypes.c_void_p)
        _proto(user32, "ScreenToClient", wintypes.BOOL, wintypes.HWND, ctypes.c_void_p)
        try:
            dwm = ctypes.WinDLL("dwmapi")
            _proto(
                dwm,
                "DwmSetWindowAttribute",
                ctypes.c_long,
                wintypes.HWND,
                wintypes.DWORD,
                ctypes.c_void_p,
                wintypes.DWORD,
            )
        except OSError:
            dwm = None

        self._estado_ui()
        self._visto = {
            "status": None,
            "seq": -1,
            "hist_mtime": -1,
            "visivel": False,
            "forcar": False,
            "pulsando": False,
        }
        self.logo_path = BASE / "logo" / "scriva-logo-256.png"

        # altura conforme a área útil da tela (3 linhas de histórico cabem?)
        area = wintypes.RECT()
        user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(area), 0)
        util_h = area.bottom - area.top
        self.n_hist = 3 if util_h >= 1046 else 2
        self.altura = self.ALTURA_CHEIA if self.n_hist == 3 else self.ALTURA_CURTA

        modelos = sorted(f"modelos/{p.name}" for p in (BASE / "modelos").glob("*.bin"))
        if CFG["modelo"] not in modelos:
            modelos.insert(0, CFG["modelo"])
        self.modelos = modelos

        instancia = kernel32.GetModuleHandleW(None)
        L = self._layout()

        def proc(hwnd, msg, wp, lp):
            if msg == WM_NCCALCSIZE:
                return 0 if wp else user32.DefWindowProcW(hwnd, msg, wp, lp)
            if msg == WM_NCHITTEST:
                sx = ctypes.c_short(lp & 0xFFFF).value
                sy = ctypes.c_short((lp >> 16) & 0xFFFF).value
                rc = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(rc))
                cx, cy = sx - rc.left, sy - rc.top
                if 0 <= cy < 40:
                    Lc = self._layout()
                    for chave in ("fechar", "min_janela"):
                        if _dentro(Lc[chave], cx, cy):
                            return 1  # HTCLIENT
                    return 2  # HTCAPTION: arrasta a janela
                return 1
            if msg == WM_NCLBUTTONDBLCLK:
                return 0
            if msg == WM_GETMINMAXINFO:
                mmi = ctypes.cast(lp, ctypes.POINTER(MINMAXINFO)).contents
                mmi.ptMaxTrackSize.x = mmi.ptMaxSize.x = self.LARGURA
                mmi.ptMaxTrackSize.y = mmi.ptMaxSize.y = self.altura
                mmi.ptMinTrackSize.x = self.LARGURA
                mmi.ptMinTrackSize.y = self.altura
                mmi.ptMaxPosition.x = mmi.ptMaxPosition.y = 0
                return 0
            if msg == WM_SYSCOMMAND and (wp & 0xFFF0) == 0xF030:  # SC_MAXIMIZE: fixa
                return 0
            if msg == WM_ERASEBKGND:
                return 1
            if msg == WM_PAINT:
                if self.sup is None:
                    return user32.DefWindowProcW(hwnd, msg, wp, lp)
                ps = PAINTSTRUCT()
                hdc = user32.BeginPaint(hwnd, ctypes.byref(ps))
                try:
                    self._paint(self.sup, self._layout())
                    self.sup.blit(hdc)
                finally:
                    user32.EndPaint(hwnd, ctypes.byref(ps))
                return 0
            if msg == WM_CTLCOLOREDIT:
                if self.edit and lp == self.edit:
                    gdi32.SetTextColor(wp, (214 << 16) | (226 << 8) | 233)
                    gdi32.SetBkColor(wp, (9 << 16) | (10 << 8) | 11)
                    return self._brush_edit
                return user32.DefWindowProcW(hwnd, msg, wp, lp)
            if msg == WM_MOUSEMOVE:
                x = ctypes.c_short(lp & 0xFFFF).value
                y = ctypes.c_short((lp >> 16) & 0xFFFF).value
                if not self._rastreando:
                    tme = TRACKMOUSEEVENT(
                        ctypes.sizeof(TRACKMOUSEEVENT), 0x00000002, hwnd, 0
                    )
                    user32.TrackMouseEvent(ctypes.byref(tme))
                    self._rastreando = True
                alvo = self._hit(x, y, self._layout())
                if alvo != self.hover:
                    self.hover = alvo
                    self._invalidar(hwnd)
                return 0
            if msg == WM_MOUSELEAVE:
                self._rastreando = False
                if self.hover is not None:
                    self.hover = None
                    self._invalidar(hwnd)
                return 0
            if msg == WM_LBUTTONDOWN:
                x = ctypes.c_short(lp & 0xFFFF).value
                y = ctypes.c_short((lp >> 16) & 0xFFFF).value
                self._clicar(hwnd, x, y, self._layout())
                return 0
            if msg == WM_MOUSEWHEEL:
                pt = wintypes.POINT(
                    ctypes.c_short(lp & 0xFFFF).value,
                    ctypes.c_short((lp >> 16) & 0xFFFF).value,
                )
                user32.ScreenToClient(hwnd, ctypes.byref(pt))
                delta = ctypes.c_short((wp >> 16) & 0xFFFF).value
                passo = -1 if delta > 0 else 1
                Lc = self._layout()
                if _dentro(Lc["hist"], pt.x, pt.y) and len(self.hist) > self.n_hist:
                    maximo = len(self.hist) - self.n_hist
                    novo = min(maximo, max(0, self.hist_scroll + passo))
                    if novo != self.hist_scroll:
                        self.hist_scroll = novo
                        self._invalidar(hwnd)
                elif self.prev and _dentro(
                    (
                        Lc["anteriores"][0],
                        Lc["anteriores"][1],
                        Lc["anteriores"][2],
                        min(2, len(self.prev)) * 40 + 10,
                    ),
                    pt.x,
                    pt.y,
                ):
                    if len(self.prev) > 2:
                        novo = min(len(self.prev) - 2, max(0, self.prev_scroll + passo))
                        if novo != self.prev_scroll:
                            self.prev_scroll = novo
                            self._invalidar(hwnd)
                return 0
            if msg == WM_SETCURSOR:
                if (lp & 0xFFFF) == 1:  # HTCLIENT
                    pt = wintypes.POINT()
                    user32.GetCursorPos(ctypes.byref(pt))
                    user32.ScreenToClient(hwnd, ctypes.byref(pt))
                    alvo = self._hit(pt.x, pt.y, self._layout())
                    if alvo is not None:
                        user32.SetCursor(
                            user32.LoadCursorW(None, ctypes.c_void_p(32649))
                        )  # mãozinha
                        return 1
                return user32.DefWindowProcW(hwnd, msg, wp, lp)
            if msg == WM_COMMAND:
                id_, cod = wp & 0xFFFF, (wp >> 16) & 0xFFFF
                if self.edit and (lp == self.edit or id_ == self.ID_EDIT):
                    if cod == 0x0100:  # EN_SETFOCUS
                        self.edit_foco = True
                        self._invalidar(hwnd)
                    elif cod == 0x0200:  # EN_KILLFOCUS
                        self.edit_foco = False
                        self._atualizar_edit(hwnd)
                        self._invalidar(hwnd)
                    elif cod == 0x0300:  # EN_CHANGE
                        self._atualizar_edit(hwnd)
                        self._invalidar(hwnd)
                return 0
            if msg == WM_CLOSE:  # X minimiza para a bandeja, não encerra
                self._para_bandeja(hwnd)
                return 0
            if msg == WM_TIMER:
                if (
                    self.evento_mostrar
                    and kernel32.WaitForSingleObject(self.evento_mostrar, 0) == 0
                ):
                    # abriu o atalho de novo (ou o .bat) com o Scriva já rodando
                    self._mostrar = True
                    self._pedido = True
                if self._mostrar and (self._pedido or not self._visto["visivel"]):
                    self._pedido = False
                    user32.ShowWindow(hwnd, 9 if user32.IsIconic(hwnd) else 5)
                    # SetForegroundWindow pode ser recusado se outro app está
                    # na frente; o empurrão de z-order garante a janela visível.
                    if not user32.SetForegroundWindow(hwnd):
                        user32.SetWindowPos(
                            hwnd, ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0013
                        )
                        user32.SetWindowPos(
                            hwnd, ctypes.c_void_p(-2), 0, 0, 0, 0, 0x0013
                        )
                        user32.SetForegroundWindow(hwnd)
                    user32.BringWindowToTop(hwnd)
                    self._visto["visivel"] = True
                    self._invalidar(hwnd)
                mudou = False
                # status do app (gravando / transcrevendo / pronto / erro)
                chave_status = (
                    ESTADO.get("seq"),
                    ESTADO.get("status"),
                    ESTADO.get("erro"),
                )
                if chave_status != self._visto["status"]:
                    self._visto["status"] = chave_status
                    mudou = True
                _, _, tipo = self._status()
                pulsando = tipo in ("gravando", "transcrevendo")
                if pulsando:
                    mudou = True
                # histórico mudou no disco (novo ditado, exclusão externa)
                try:
                    mtime = os.stat(BASE / "historico.jsonl").st_mtime_ns
                except OSError:
                    mtime = 0
                if mtime != self._visto["hist_mtime"]:
                    self._recarregar_hist()
                    mudou = True
                # avisos temporários
                agora = time.time()
                if self.toast and agora >= self.toast["ate"]:
                    self.toast = None
                    mudou = True
                if self.confirmar_ate and agora >= self.confirmar_ate:
                    self.confirmar_ate = 0.0
                    mudou = True
                if mudou:
                    self._invalidar(hwnd)
                return 0
            if msg == WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
            return user32.DefWindowProcW(hwnd, msg, wp, lp)

        self._tid = kernel32.GetCurrentThreadId()
        self._proc = WNDPROC_T(proc)
        wc = WNDCLASS_T(
            0x0001 | 0x0002,  # CS_VREDRAW | CS_HREDRAW
            self._proc,
            0,
            0,
            instancia,
            icone_app(32),
            user32.LoadCursorW(None, ctypes.c_void_p(32512)),
            None,
            None,
            "ScrivaPrincipal",
        )
        user32.RegisterClassW(ctypes.byref(wc))
        w, h = self.LARGURA, self.altura
        x = area.left + max(0, (area.right - area.left - w) // 2)
        y = area.top + max(0, (area.bottom - area.top - h) // 2)
        hwnd = user32.CreateWindowExW(
            0x00040000,  # WS_EX_APPWINDOW: botão na barra de tarefas
            "ScrivaPrincipal",
            "Scriva — ditado por voz",
            0x80000000
            | 0x00040000
            | 0x00020000
            | 0x02000000,  # POPUP | THICKFRAME | MINIMIZEBOX | CLIPCHILDREN
            x,
            y,
            w,
            h,
            None,
            None,
            instancia,
            None,
        )
        if not hwnd:
            raise OSError("CreateWindowExW falhou")
        self._hwnd = hwnd
        user32.SendMessageW(hwnd, 0x0080, 0, icone_app(16))  # WM_SETICON, ICON_SMALL
        if dwm is not None:
            try:  # cantos arredondados e sem faixa de foco no DWM
                pref = ctypes.c_int(2)  # DWMWCP_ROUND
                dwm.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), 4)
            except Exception:
                pass

        self.sup = UI.Superficie(w, h)
        self._brush_edit = gdi32.CreateSolidBrush((9 << 16) | (10 << 8) | 11)
        Le = self._layout()
        ex, ey, ew, eh = Le["edit"]
        self.edit = user32.CreateWindowExW(
            0,
            "EDIT",
            "",
            WS_CHILD
            | WS_TABSTOP
            | 0x0004
            | 0x0040
            | 0x0100
            | 0x1000,  # MULTILINE|AUTOVSCROLL|NOHIDESEL|WANTRETURN
            ex,
            ey,
            ew,
            eh,
            hwnd,
            ctypes.c_void_p(self.ID_EDIT),
            instancia,
            None,
        )
        if self.edit:
            fuente = gdi32.CreateFontW(
                -15, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI"
            )
            user32.SendMessageW(self.edit, 0x0030, fuente, 1)  # WM_SETFONT
            user32.SendMessageW(
                self.edit, 0x00D3, 0x0003, (4 << 16) | 4
            )  # EM_SETMARGINS
            user32.SendMessageW(self.edit, 0x00C5, 4000, 0)  # EM_SETLIMITTEXT

        self._recarregar_hist()
        self._recarregar_diario()
        texto_hoje = (self.entradas.get(self.data_sel.isoformat()) or {}).get(
            "texto", ""
        )
        if self.edit and texto_hoje:
            user32.SetWindowTextW(self.edit, texto_hoje)
        self._atualizar_edit(hwnd)

        user32.SetTimer(hwnd, 1, 200, None)
        if self._mostrar:
            user32.ShowWindow(hwnd, 5)
            user32.SetForegroundWindow(hwnd)
            self._visto["visivel"] = True
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        try:
            if self.sup is not None:
                self.sup.fechar()
            gdi32.DeleteObject(self._brush_edit)
        except Exception:
            pass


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
    animacao = None
    try:
        animacao = Animacao()
        animacao.iniciar()
    except Exception as e:
        aviso(f"Sem animação de gravação ({e}); o ditado continua.")
    janela = JanelaPrincipal(estado, evento_mostrar, animacao)
    janela.iniciar()
    threading.Thread(target=bandeja, args=(estado, janela), daemon=True).start()

    def anim_mostrar(texto, gravador=None):
        # "Mostrar animação" desligado => a pílula nunca aparece na tela
        if animacao and CFG.get("animacao", True):
            animacao.mostrar(texto, gravador)

    def anim_esconder():
        if animacao:
            animacao.esconder()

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
                anim_mostrar("Gravando reunião…", reuniao)
                aviso("Gravando reunião… toque de novo para parar.")
            else:
                gravando_reuniao = False
                definir_status("Pronto.")
                if not gravando:
                    anim_esconder()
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
            anim_mostrar("Gravando…", gravador)
        elif parar:
            gravando = False
            pcm = gravador.parar()
            if len(pcm) >= TAXA // 2:
                aviso("Transcrevendo…")
                definir_status("Transcrevendo…")
                anim_mostrar("Transcrevendo…")
                try:
                    entregar(transcrever_pcm(pcm), app, time.time() - inicio)
                finally:
                    if gravando_reuniao:
                        anim_mostrar("Gravando reunião…", reuniao)
                    else:
                        anim_esconder()
            else:
                definir_status("Gravando reunião…" if gravando_reuniao else "Pronto.")
                if gravando_reuniao:
                    anim_mostrar("Gravando reunião…", reuniao)
                else:
                    anim_esconder()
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
