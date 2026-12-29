"""Kit de pintura da janela premium do Scriva.

Formas com GDI+ (cantos arredondados, gradientes, brilho e transparência com
antialias) e texto com GDI (ClearType) na mesma superfície 32 bits fora da
tela — o quadro pronto é copiado de uma vez para a janela, sem piscar.
Só biblioteca padrão do Windows (ctypes).
"""

import ctypes
from ctypes import wintypes

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

_I, _U, _F, _V = ctypes.c_int, ctypes.c_uint, ctypes.c_float, ctypes.c_void_p


def _proto(lib, nome, restype, *argtypes):
    fn = getattr(lib, nome)
    fn.restype = restype
    fn.argtypes = list(argtypes)
    return fn


# ------------------------------------------------------------------- GDI
ProtoDC = _proto(gdi32, "CreateCompatibleDC", _V, _V)
ProtoDIBSection = _proto(
    gdi32,
    "CreateDIBSection",
    _V,
    _V,
    _V,
    _U,
    ctypes.POINTER(_V),
    _V,
    wintypes.DWORD,
)
ProtoSelect = _proto(gdi32, "SelectObject", _V, _V, _V)
ProtoDeleteObject = _proto(gdi32, "DeleteObject", wintypes.BOOL, _V)
ProtoDeleteDC = _proto(gdi32, "DeleteDC", wintypes.BOOL, _V)
ProtoBitBlt = _proto(
    gdi32, "BitBlt", wintypes.BOOL, _V, _I, _I, _I, _I, _V, _I, _I, wintypes.DWORD
)
GetDC = _proto(user32, "GetDC", _V, _V)
ReleaseDC = _proto(user32, "ReleaseDC", _I, _V, _V)
SetBkMode = _proto(gdi32, "SetBkMode", _I, _V, _I)
SetTextColor = _proto(gdi32, "SetTextColor", wintypes.DWORD, _V, wintypes.DWORD)
CreateFontW = _proto(gdi32, "CreateFontW", _V, *([_I] * 13), ctypes.c_wchar_p)
DrawTextW = _proto(user32, "DrawTextW", _I, _V, ctypes.c_wchar_p, _I, _V, _U)
GetTextExtentPoint32W = _proto(
    gdi32,
    "GetTextExtentPoint32W",
    wintypes.BOOL,
    _V,
    ctypes.c_wchar_p,
    _I,
    ctypes.POINTER(wintypes.SIZE),
)

# ------------------------------------------------------------------- GDI+
GP = ctypes.WinDLL("gdiplus")
_gp_fn = {}


def gp(nome, restype=None, *argtypes):
    fn = _gp_fn.get(nome)
    if fn is None:
        if restype is None:
            raise KeyError(nome)
        fn = _proto(GP, nome, restype, *argtypes)
        _gp_fn[nome] = fn
    return fn


class _INICIO(ctypes.Structure):
    _fields_ = [
        ("GdiplusVersion", ctypes.c_uint32),
        ("DebugEventCallback", _V),
        ("SuppressBackgroundThread", _I),
        ("SuppressExternalCodecs", _I),
    ]


class _RECTF(ctypes.Structure):
    _fields_ = [("X", _F), ("Y", _F), ("Width", _F), ("Height", _F)]


class _BITMAPINFOHEADER(ctypes.Structure):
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


class _BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", _BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


_ST = ctypes.c_size_t
_gp_fn["GdiplusStartup"] = _proto(
    GP, "GdiplusStartup", _I, ctypes.POINTER(_ST), ctypes.POINTER(_INICIO), _V
)
_gp_fn["GdiplusShutdown"] = _proto(GP, "GdiplusShutdown", None, _ST)
_gp_fn["GdipCreateFromHDC"] = _proto(
    GP, "GdipCreateFromHDC", _I, _V, ctypes.POINTER(_V)
)
_gp_fn["GdipDeleteGraphics"] = _proto(GP, "GdipDeleteGraphics", _I, _V)
_gp_fn["GdipFlush"] = _proto(GP, "GdipFlush", _I, _V, _I)
_gp_fn["GdipGraphicsClear"] = _proto(GP, "GdipGraphicsClear", _I, _V, _U)
for _n, _v in (
    ("GdipSetSmoothingMode", 4),
    ("GdipSetPixelOffsetMode", 4),
    ("GdipSetCompositingQuality", 2),
    ("GdipSetInterpolationMode", 7),
):
    _gp_fn[_n] = _proto(GP, _n, _I, _V, _I)
_gp_fn["GdipCreateSolidFill"] = _proto(
    GP, "GdipCreateSolidFill", _I, _U, ctypes.POINTER(_V)
)
_gp_fn["GdipCreateLineBrushFromRectWithAngle"] = _proto(
    GP,
    "GdipCreateLineBrushFromRectWithAngle",
    _I,
    ctypes.POINTER(_RECTF),
    _U,
    _U,
    _F,
    _I,
    _I,
    ctypes.POINTER(_V),
)
_gp_fn["GdipDeleteBrush"] = _proto(GP, "GdipDeleteBrush", _I, _V)
_gp_fn["GdipCreatePen1"] = _proto(
    GP, "GdipCreatePen1", _I, _U, _F, _I, ctypes.POINTER(_V)
)
_gp_fn["GdipDeletePen"] = _proto(GP, "GdipDeletePen", _I, _V)
_gp_fn["GdipSetPenLineJoin"] = _proto(GP, "GdipSetPenLineJoin", _I, _V, _I)
_gp_fn["GdipSetPenStartCap"] = _proto(GP, "GdipSetPenStartCap", _I, _V, _I)
_gp_fn["GdipSetPenEndCap"] = _proto(GP, "GdipSetPenEndCap", _I, _V, _I)
_gp_fn["GdipCreatePath"] = _proto(GP, "GdipCreatePath", _I, _I, ctypes.POINTER(_V))
_gp_fn["GdipDeletePath"] = _proto(GP, "GdipDeletePath", _I, _V)
_gp_fn["GdipAddPathArc"] = _proto(GP, "GdipAddPathArc", _I, _V, *([_F] * 6))
_gp_fn["GdipAddPathLine"] = _proto(GP, "GdipAddPathLine", _I, _V, *([_F] * 4))
_gp_fn["GdipAddPathEllipse"] = _proto(GP, "GdipAddPathEllipse", _I, _V, *([_F] * 4))
_gp_fn["GdipClosePathFigure"] = _proto(GP, "GdipClosePathFigure", _I, _V)
_gp_fn["GdipFillPath"] = _proto(GP, "GdipFillPath", _I, _V, _V, _V)
_gp_fn["GdipDrawPath"] = _proto(GP, "GdipDrawPath", _I, _V, _V, _V)
_gp_fn["GdipSetClipPath"] = _proto(GP, "GdipSetClipPath", _I, _V, _V, _I)
_gp_fn["GdipResetClip"] = _proto(GP, "GdipResetClip", _I, _V)
_gp_fn["GdipDrawLine"] = _proto(GP, "GdipDrawLine", _I, _V, _V, *([_F] * 4))
_gp_fn["GdipDrawEllipse"] = _proto(GP, "GdipDrawEllipse", _I, _V, _V, *([_F] * 4))
_gp_fn["GdipFillEllipse"] = _proto(GP, "GdipFillEllipse", _I, _V, _V, *([_F] * 4))
_gp_fn["GdipDrawArc"] = _proto(GP, "GdipDrawArc", _I, _V, _V, *([_F] * 6))
_gp_fn["GdipFillRectangle"] = _proto(GP, "GdipFillRectangle", _I, _V, _V, *([_F] * 4))
_gp_fn["GdipCreateBitmapFromFile"] = _proto(
    GP, "GdipCreateBitmapFromFile", _I, ctypes.c_wchar_p, ctypes.POINTER(_V)
)
_gp_fn["GdipDisposeImage"] = _proto(GP, "GdipDisposeImage", _I, _V)
_gp_fn["GdipDrawImageRectI"] = _proto(GP, "GdipDrawImageRectI", _I, _V, _V, *([_I] * 4))
_gp_fn["GdipSetLineBlend"] = _proto(
    GP, "GdipSetLineBlend", _I, _V, ctypes.POINTER(_U), ctypes.POINTER(_F), _I
)
SetBkColor = _proto(gdi32, "SetBkColor", wintypes.DWORD, _V, wintypes.DWORD)

# ------------------------------------------------------------------ cores
CHAMPANHE = (217, 184, 120)
CHAMPANHE_CLARO = (243, 217, 160)
CHAMPANHE_FOSCO = (168, 132, 74)
MARFIM = (245, 238, 226)
TEXTO = (233, 226, 214)
SUAVE = (176, 168, 154)
APAGADO = (118, 111, 101)
VERDE = (79, 214, 139)
AMBAR = (236, 190, 112)
TERRA = (226, 128, 107)
TERRA_CLARO = (240, 164, 142)
PERIGO_FUNDO = (120, 46, 34)
OURO_ESCURO = (26, 19, 8)


def rgba(cor, a=255):
    """(r, g, b[, a]) -> ARGB inteiro do GDI+."""
    return (
        ((int(a) & 0xFF) << 24)
        | ((cor[0] & 0xFF) << 16)
        | ((cor[1] & 0xFF) << 8)
        | (cor[2] & 0xFF)
    )


# ----------------------------------------------------------- texto (flags)
DT_ESQ = 0x0800 | 0x0020 | 0x0004  # noprefix | singleline | vcenter
DT_DIR = DT_ESQ | 0x0002
DT_CEN = DT_ESQ | 0x0001
DT_QUEBRA = 0x0800 | 0x0010 | 0x2000  # noprefix | wordbreak | editcontrol
DT_TOPO = 0x0800 | 0x0020  # singleline, sem vcenter
DT_CALC = 0x0400
DT_PONTA = 0x8000  # end ellipsis (juntar com DT_ESQ / DT_TOPO)
DT_MEIO = 0x4000  # path ellipsis


class Superficie:
    """DC de memória 32 bits + Graphics GDI+ + fontes GDI em cache."""

    def __init__(self, largura, altura):
        self.largura, self.altura = int(largura), int(altura)
        self._dc_tela = GetDC(None)
        self.hdc = ProtoDC(self._dc_tela)
        info = _BITMAPINFO()
        info.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        info.bmiHeader.biWidth = self.largura
        info.bmiHeader.biHeight = -self.altura
        info.bmiHeader.biPlanes = 1
        info.bmiHeader.biBitCount = 32
        info.bmiHeader.biCompression = 0
        self.bits = _V()
        self.hbmp = ProtoDIBSection(
            self.hdc, ctypes.byref(info), 0, ctypes.byref(self.bits), None, 0
        )
        if not self.hbmp:
            raise OSError("CreateDIBSection falhou")
        ProtoSelect(self.hdc, self.hbmp)
        self._token = _ST()
        ini = _INICIO(1, None, 0, 0)
        if (
            gp("GdiplusStartup")(ctypes.byref(self._token), ctypes.byref(ini), None)
            != 0
        ):
            raise OSError("GdiplusStartup falhou")
        self.g = _V()
        if gp("GdipCreateFromHDC")(self.hdc, ctypes.byref(self.g)) != 0:
            raise OSError("GdipCreateFromHDC falhou")
        for nome, valor in (
            ("GdipSetSmoothingMode", 4),  # antialias
            ("GdipSetPixelOffsetMode", 4),  # meio pixel: bordas de 1 px nítidas
            ("GdipSetCompositingQuality", 0),  # mistura alfa normal (sem correção gama)
            ("GdipSetInterpolationMode", 7),
        ):
            gp(nome)(self.g, valor)
        self._fontes = {}
        self._imgs = {}
        self._fonte_atual = None

    # ------------------------------------------------------------ saída
    def blit(self, hdc_destino, x=0, y=0):
        ProtoBitBlt(
            hdc_destino, x, y, self.largura, self.altura, self.hdc, 0, 0, 0x00CC0020
        )

    def bgra(self):
        """Cópia dos pixels (BGRA top-down) p/ testes."""
        return ctypes.string_at(self.bits, self.largura * self.altura * 4)

    def fechar(self):
        if getattr(self, "_fechado", False):
            return
        self._fechado = True
        try:
            gp("GdipDeleteGraphics")(self.g)
            for img in self._imgs.values():
                gp("GdipDisposeImage")(img)
            for f in self._fontes.values():
                ProtoDeleteObject(f)
            gp("GdiplusShutdown")(self._token)
            ProtoDeleteObject(self.hbmp)
            ProtoDeleteDC(self.hdc)
            ReleaseDC(None, self._dc_tela)
        except Exception:
            pass

    # ------------------------------------------------------- primitivas
    def _path_rrect(self, x, y, w, h, r):
        path = _V()
        gp("GdipCreatePath")(0, ctypes.byref(path))
        r = max(0.0, min(float(r), w / 2.0, h / 2.0))
        if r < 0.05:
            gp("GdipAddPathLine")(path, x, y, x + w, y)
            gp("GdipAddPathLine")(path, x + w, y, x + w, y + h)
            gp("GdipAddPathLine")(path, x + w, y + h, x, y + h)
            gp("GdipAddPathLine")(path, x, y + h, x, y)
            gp("GdipClosePathFigure")(path)
            return path
        d = 2.0 * r
        gp("GdipAddPathArc")(path, x, y, d, d, 180.0, 90.0)
        gp("GdipAddPathArc")(path, x + w - d, y, d, d, 270.0, 90.0)
        gp("GdipAddPathArc")(path, x + w - d, y + h - d, d, d, 0.0, 90.0)
        gp("GdipAddPathArc")(path, x, y + h - d, d, d, 90.0, 90.0)
        gp("GdipClosePathFigure")(path)
        return path

    def _preencher(self, path, x, y, w, h, fill, fill2=None, angulo=90.0):
        brush = _V()
        if fill2 is None:
            gp("GdipCreateSolidFill")(
                rgba(fill, fill[3] if len(fill) > 3 else 255), ctypes.byref(brush)
            )
        else:
            rf = _RECTF(x, y, max(w, 0.01), max(h, 0.01))
            a1 = fill[3] if len(fill) > 3 else 255
            a2 = fill2[3] if len(fill2) > 3 else 255
            gp("GdipCreateLineBrushFromRectWithAngle")(
                ctypes.byref(rf),
                rgba(fill, a1),
                rgba(fill2, a2),
                float(angulo),
                0,
                0,  # WrapModeTile (o retângulo do pincel cobre exatamente a forma)
                ctypes.byref(brush),
            )
        gp("GdipFillPath")(self.g, brush, path)
        gp("GdipDeleteBrush")(brush)

    def _contornar(self, path, cor, largura=1.0):
        pen = _V()
        a = cor[3] if len(cor) > 3 else 255
        gp("GdipCreatePen1")(rgba(cor, a), float(largura), 0, ctypes.byref(pen))
        gp("GdipSetPenLineJoin")(pen, 2)
        gp("GdipDrawPath")(self.g, pen, path)
        gp("GdipDeletePen")(pen)

    def retangulo(
        self,
        x,
        y,
        w,
        h,
        fill=None,
        fill2=None,
        angulo=90.0,
        borda=None,
        bw=1.0,
        r=0.0,
        halos=(),
    ):
        """Retângulo arredondado (r=0 = reto). halos: [(expandir, cor)] atrás."""
        for expandir, cor in halos:
            hp = self._path_rrect(
                x - expandir,
                y - expandir,
                w + 2 * expandir,
                h + 2 * expandir,
                max(0.0, r + expandir),
            )
            self._preencher(
                hp, x - expandir, y - expandir, w + 2 * expandir, h + 2 * expandir, cor
            )
            gp("GdipDeletePath")(hp)
        path = self._path_rrect(x, y, w, h, r)
        if fill is not None or fill2 is not None:
            self._preencher(path, x, y, w, h, fill, fill2, angulo)
        if borda is not None and bw > 0:
            self._contornar(path, borda, bw)
        gp("GdipDeletePath")(path)

    def retangulo_grad(
        self, x, y, w, h, r, paradas, angulo=0.0, borda=None, bw=1.0, halos=()
    ):
        """Retângulo arredondado com gradiente de várias paradas [(pos, cor)]."""
        for expandir, cor in halos:
            hp = self._path_rrect(
                x - expandir,
                y - expandir,
                w + 2 * expandir,
                h + 2 * expandir,
                max(0.0, r + expandir),
            )
            self._preencher(
                hp, x - expandir, y - expandir, w + 2 * expandir, h + 2 * expandir, cor
            )
            gp("GdipDeletePath")(hp)
        path = self._path_rrect(x, y, w, h, r)
        gp("GdipSetClipPath")(self.g, path, 0)
        n = len(paradas)
        horizontal = abs(float(angulo)) < 45.0
        for i in range(n - 1):
            f0, c0 = paradas[i]
            f1, c1 = paradas[i + 1]
            if horizontal:
                sx, sy, sw, sh = x + w * f0, y, w * (f1 - f0), h
            else:
                sx, sy, sw, sh = x, y + h * f0, w, h * (f1 - f0)
            rf = _RECTF(sx, sy, max(sw, 0.01), max(sh, 0.01))
            brush = _V()
            gp("GdipCreateLineBrushFromRectWithAngle")(
                ctypes.byref(rf),
                rgba(c0, c0[3] if len(c0) > 3 else 255),
                rgba(c1, c1[3] if len(c1) > 3 else 255),
                float(angulo),
                0,
                0,  # WrapModeTile
                ctypes.byref(brush),
            )
            # meio pixel de sobra no eixo do gradiente: sem emenda entre as faixas
            folga_w = 0.6 if horizontal else 0.0
            folga_h = 0.0 if horizontal else 0.6
            gp("GdipFillRectangle")(
                self.g,
                brush,
                float(sx),
                float(sy),
                float(sw) + folga_w,
                float(sh) + folga_h,
            )
            gp("GdipDeleteBrush")(brush)
        gp("GdipResetClip")(self.g)
        if borda is not None and bw > 0:
            self._contornar(path, borda, bw)
        gp("GdipDeletePath")(path)

    def poligono(self, pontos, fill=None, borda=None, bw=1.0):
        path = _V()
        gp("GdipCreatePath")(0, ctypes.byref(path))
        px, py = pontos[0]
        for x, y in pontos[1:]:
            gp("GdipAddPathLine")(path, float(px), float(py), float(x), float(y))
            px, py = x, y
        gp("GdipClosePathFigure")(path)
        if fill is not None:
            brush = _V()
            gp("GdipCreateSolidFill")(
                rgba(fill, fill[3] if len(fill) > 3 else 255), ctypes.byref(brush)
            )
            gp("GdipFillPath")(self.g, brush, path)
            gp("GdipDeleteBrush")(brush)
        if borda is not None:
            self._contornar(path, borda, bw)
        gp("GdipDeletePath")(path)

    def medir_bloco(self, txt, w, face="Segoe UI", tam=14, peso=400, flags=DT_QUEBRA):
        """Altura (e largura) que um texto ocupa quebrando em 'w' px."""
        if not txt:
            return 0, 0
        self._preparar(face, tam, (255, 255, 255), peso, False)
        rc = wintypes.RECT(0, 0, int(w), 0)
        DrawTextW(
            self.hdc, str(txt), len(str(txt)), ctypes.byref(rc), int(flags) | DT_CALC
        )
        return rc.bottom - rc.top, rc.right - rc.left

    def largura_texto(self, txt, face="Segoe UI", tam=14, peso=400, italico=False):
        return self.medir(txt, face, tam, peso, italico)[0]

    def circulo(self, cx, cy, r, fill=None, borda=None, bw=1.0, halos=()):
        for expandir, cor in halos:
            brush = _V()
            gp("GdipCreateSolidFill")(
                rgba(cor, cor[3] if len(cor) > 3 else 255), ctypes.byref(brush)
            )
            rr = r + expandir
            gp("GdipFillEllipse")(self.g, brush, cx - rr, cy - rr, 2 * rr, 2 * rr)
            gp("GdipDeleteBrush")(brush)
        if fill is not None:
            brush = _V()
            gp("GdipCreateSolidFill")(
                rgba(fill, fill[3] if len(fill) > 3 else 255), ctypes.byref(brush)
            )
            gp("GdipFillEllipse")(self.g, brush, cx - r, cy - r, 2 * r, 2 * r)
            gp("GdipDeleteBrush")(brush)
        if borda is not None:
            pen = _V()
            gp("GdipCreatePen1")(
                rgba(borda, borda[3] if len(borda) > 3 else 255),
                float(bw),
                0,
                ctypes.byref(pen),
            )
            gp("GdipDrawEllipse")(self.g, pen, cx - r, cy - r, 2 * r, 2 * r)
            gp("GdipDeletePen")(pen)

    def linha(self, x1, y1, x2, y2, cor, larg=1.0, arredondada=True):
        pen = _V()
        gp("GdipCreatePen1")(
            rgba(cor, cor[3] if len(cor) > 3 else 255),
            float(larg),
            0,
            ctypes.byref(pen),
        )
        if arredondada:
            gp("GdipSetPenStartCap")(pen, 2)
            gp("GdipSetPenEndCap")(pen, 2)
        gp("GdipDrawLine")(self.g, pen, float(x1), float(y1), float(x2), float(y2))
        gp("GdipDeletePen")(pen)

    def arco(self, x, y, w, h, inicio, fim, cor, larg=1.5):
        pen = _V()
        gp("GdipCreatePen1")(
            rgba(cor, cor[3] if len(cor) > 3 else 255),
            float(larg),
            0,
            ctypes.byref(pen),
        )
        gp("GdipSetPenStartCap")(pen, 2)
        gp("GdipSetPenEndCap")(pen, 2)
        gp("GdipDrawArc")(
            self.g,
            pen,
            float(x),
            float(y),
            float(w),
            float(h),
            float(inicio),
            float(fim),
        )
        gp("GdipDeletePen")(pen)

    def retangulo_reto(self, x, y, w, h, cor):
        brush = _V()
        gp("GdipCreateSolidFill")(
            rgba(cor, cor[3] if len(cor) > 3 else 255), ctypes.byref(brush)
        )
        gp("GdipFillRectangle")(self.g, brush, float(x), float(y), float(w), float(h))
        gp("GdipDeleteBrush")(brush)

    # ------------------------------------------------------------ imagens
    def imagem(self, chave, caminho, x, y, w, h, raio=0.0):
        img = self._imgs.get(chave)
        if img is None:
            p = _V()
            if (
                gp("GdipCreateBitmapFromFile")(str(caminho), ctypes.byref(p)) != 0
                or not p.value
            ):
                return False
            img = p
            self._imgs[chave] = img
        if raio > 0:
            path = self._path_rrect(x, y, w, h, raio)
            gp("GdipSetClipPath")(self.g, path, 0)
            gp("GdipDrawImageRectI")(self.g, img, int(x), int(y), int(w), int(h))
            gp("GdipResetClip")(self.g)
            gp("GdipDeletePath")(path)
        else:
            gp("GdipDrawImageRectI")(self.g, img, int(x), int(y), int(w), int(h))
        return True

    # ------------------------------------------------------------- texto
    def _fonte(self, face, tam, peso=400, italico=False, qualidade=5):
        chave = (face, int(tam), int(peso), bool(italico), qualidade)
        f = self._fontes.get(chave)
        if f is None:
            f = CreateFontW(
                -int(round(tam)),
                0,
                0,
                0,
                int(peso),
                1 if italico else 0,
                0,
                0,
                1,
                0,
                0,
                qualidade,
                0,
                face,
            )
            self._fontes[chave] = f
        return f

    def _preparar(self, face, tam, cor, peso, italico, qualidade=5):
        f = self._fonte(face, tam, peso, italico, qualidade)
        if f != self._fonte_atual:
            ProtoSelect(self.hdc, f)
            self._fonte_atual = f
        gp("GdipFlush")(self.g, 0)
        SetBkMode(self.hdc, 1)  # transparente
        SetTextColor(self.hdc, (cor[2] << 16) | (cor[1] << 8) | cor[0])

    def medir(self, txt, face="Segoe UI", tam=14, peso=400, italico=False):
        self._preparar(face, tam, (255, 255, 255), peso, italico)
        sz = wintypes.SIZE()
        GetTextExtentPoint32W(self.hdc, txt, len(txt), ctypes.byref(sz))
        return sz.cx, sz.cy

    def texto(
        self,
        txt,
        x,
        y,
        w,
        h,
        face="Segoe UI",
        tam=14,
        cor=TEXTO,
        peso=400,
        italico=False,
        flags=DT_ESQ,
    ):
        if txt is None or txt == "":
            return 0
        self._preparar(face, tam, cor, peso, italico)
        rc = wintypes.RECT(int(x), int(y), int(x + w), int(y + h))
        return DrawTextW(self.hdc, str(txt), len(str(txt)), ctypes.byref(rc), flags)

    def texto_px(
        self,
        txt,
        x,
        y,
        face="Segoe UI",
        tam=14,
        cor=TEXTO,
        peso=400,
        italico=False,
        flags=DT_TOPO,
        w=4000,
        h=80,
    ):
        """Texto posicionado pelo canto (topo-esquerdo), sem caixa visível."""
        return self.texto(txt, x, y, w, h, face, tam, cor, peso, italico, flags)

    def icone(self, codigo, cx, cy, tam, cor, face="Segoe MDL2 Assets"):
        """Glifo centralizado em (cx, cy); tam ≈ altura visual do ícone."""
        self._preparar(face, tam, cor, 400, False, qualidade=4)
        lado = int(tam * 2.2) | 1
        rc = wintypes.RECT(
            int(cx - lado), int(cy - lado), int(cx + lado), int(cy + lado)
        )
        DrawTextW(
            self.hdc,
            chr(codigo) if isinstance(codigo, int) else codigo,
            1,
            ctypes.byref(rc),
            0x0800 | 0x0020 | 0x0001 | 0x0004 | 0x0100,
        )

    def medir_icone(self, codigo, tam, face="Segoe MDL2 Assets"):
        self._preparar(face, tam, (255, 255, 255), 400, False, qualidade=4)
        sz = wintypes.SIZE()
        txt = chr(codigo) if isinstance(codigo, int) else codigo
        GetTextExtentPoint32W(self.hdc, txt, len(txt), ctypes.byref(sz))
        return sz.cx, sz.cy
