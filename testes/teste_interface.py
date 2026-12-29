# -*- coding: utf-8 -*-
"""Teste de interface do Scriva premium com evidência visual.

Roda o aplicativo de verdade (testes/harness_interface.py) sobre uma pasta
de dados descartável, interage por mensagens de janela reais (cliques,
teclas, F2) e salva capturas em evidencias/. No fim, imprime PASSOU/FALHOU
para cada verificação e grava evidencias/resultado-testes.txt.

Uso:  python testes\\teste_interface.py
"""

import ctypes
import json
import shutil
import subprocess
import sys
import time
import tempfile
from ctypes import wintypes
from datetime import datetime, timedelta
from pathlib import Path

AQUI = Path(__file__).resolve().parent
PROJ = AQUI.parent
try:  # console cp1252 do Windows não tem alguns símbolos; não pode derrubar o teste
    sys.stdout.reconfigure(errors="replace")
except Exception:
    pass
sys.path.insert(0, str(AQUI))
import evidencia_util as ev  # noqa: E402

PY = PROJ / "python" / "python.exe"
HARNESS = AQUI / "harness_interface.py"
EV = PROJ / "evidencias"
TMP = Path(tempfile.gettempdir()) / "opencode"
SB = TMP / "scriva_sandbox_ui"
LOG = TMP / "scriva_sandbox_ui.log"

user32 = ev.user32
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.SendMessageW.restype = ctypes.c_ssize_t
user32.SendMessageW.argtypes = [
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
]
user32.PostMessageW.argtypes = [
    wintypes.HWND,
    wintypes.UINT,
    wintypes.WPARAM,
    wintypes.LPARAM,
]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = [wintypes.HWND, ctypes.c_void_p, ctypes.c_int]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.c_void_p]

# ------------------------------------------------------------- layout (espelho)
W, H = 760, 1038
Y0_DIARIO = 702
POS = {
    "superior-esquerda": (452, 438),
    "superior-centro": (557, 438),
    "superior-direita": (662, 438),
    "inferior-esquerda": (452, 473),
    "inferior-centro": (557, 473),
    "inferior-direita": (662, 473),
}
TOGGLE = (323, 417)
SALVAR = (380, 530)
LIMPAR = (686, 569)
TRASH0 = (711, 604)
COMBO_IDIOMA = (472, 294)
CAMPO = (380, Y0_DIARIO + 82)
SALVAR_DIARIO = (641, Y0_DIARIO + 140)
MIN_BANDEJA = (147, 996)
SAIR = (613, 996)
FECHAR = (738, 20)
MIN_JANELA = (696, 20)
BOTAO_DATA = (618, Y0_DIARIO + 24)

FALHAS = []
RELATORIO = []


def checar(cond, passo, detalhe=""):
    marca = "PASSOU" if cond else "FALHOU"
    linha = f"[{marca}] {passo}" + (f" — {detalhe}" if detalhe else "")
    print(linha, flush=True)
    RELATORIO.append(linha)
    if not cond:
        FALHAS.append(linha)
    return cond


def preparar_sandbox():
    if SB.exists():
        shutil.rmtree(SB)
    (SB / "logo").mkdir(parents=True)
    (SB / "modelos").mkdir()
    for nome in ("scriva-logo-256.png", "scriva-logo-88.png"):
        shutil.copy2(PROJ / "logo" / nome, SB / "logo" / nome)
    for nome in ("ggml-parakeet-tdt-0.6b-v3-q8_0.bin", "ggml-base-q5_1.bin"):
        (SB / "modelos" / nome).write_bytes(b"")
    cfg = {
        "tecla": "F2",
        "modo": "alternar",
        "tecla_reuniao": "F10",
        "idioma": "pt",
        "modelo": "modelos/ggml-parakeet-tdt-0.6b-v3-q8_0.bin",
        "threads": 8,
        "som": False,
        "animacao": True,
        "posicao_animacao": "inferior-centro",
        "janela_ao_abrir": True,
        "historico": True,
        "historico_dias": 7,
        "vocabulario": ["Senhor San"],
    }
    (SB / "config.json").write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    hist = [
        {
            "quando": "2026-12-29T12:01:33",
            "texto": "E como ficou totalmente off, eu nem fiz questão também.",
            "app": "WhatsApp",
            "modelo": "p",
            "segundos": 9.0,
        },
        {
            "quando": "2026-12-29T12:09:48",
            "texto": "O telefone dele queimou.",
            "app": "WhatsApp",
            "modelo": "p",
            "segundos": 4.0,
        },
        {
            "quando": "2026-12-29T12:12:42",
            "texto": "Disponha, ele já está indo. Acho que ele vai esperar no mesmo lugar que ele esperava antes.",
            "app": "WhatsApp",
            "modelo": "p",
            "segundos": 12.0,
        },
        {
            "quando": "2026-12-29T14:45:16",
            "texto": "Eu não estou respondendo, pois estou ocupado.",
            "app": "WhatsApp",
            "modelo": "p",
            "segundos": 7.0,
        },
    ]
    (SB / "historico.jsonl").write_text(
        "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in hist),
        encoding="utf-8",
    )
    diario = {
        "2026-12-26": {
            "texto": "Sábado tranquilo em família, almoço demorado e uma caminhada no fim da tarde.",
            "atualizado": "2026-12-26T20:10:00",
        },
        "2026-12-28": {
            "texto": "Hoje foi um dia produtivo. Consegui finalizar o projeto e ainda tive tempo para descansar à noite.",
            "atualizado": "2026-12-28T21:30:00",
        },
    }
    (SB / "diario.json").write_text(
        json.dumps(diario, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def abrir_app():
    log = open(LOG, "w", encoding="utf-8")
    p = subprocess.Popen(
        [str(PY), str(HARNESS), str(SB)], stdout=log, stderr=subprocess.STDOUT
    )
    hwnd = None
    for _ in range(80):
        time.sleep(0.25)
        hwnd = ev.encontrar_janela(p.pid, "ScrivaPrincipal")
        if hwnd:
            break
    if not hwnd:
        time.sleep(0.5)
        log.flush()
        print(
            "LOG:",
            LOG.read_text(encoding="utf-8", errors="replace")
            .encode("ascii", "replace")
            .decode(),
        )
        raise RuntimeError("janela principal não abriu")
    time.sleep(1.0)
    ev.trazer_frente(hwnd)
    return p, hwnd, log


def fechar_app(p, log=None):
    try:
        p.terminate()
        p.wait(timeout=4)
    except Exception:
        try:
            p.kill()
        except Exception:
            pass
    if log:
        log.close()


def hwnd_filho(pid, classe):
    res = []
    Proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(h, lp):
        p = wintypes.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid:
            nome = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(h, nome, 128)
            if nome.value == classe:
                res.append(h)
        return True

    user32.EnumWindows(Proc(cb), 0)
    return res


def edit_da_janela(hwnd):
    res = []
    Proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(h, lp):
        nome = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(h, nome, 128)
        if nome.value == "Edit":
            res.append(h)
        return True

    user32.EnumChildWindows(hwnd, Proc(cb), 0)
    return res[0] if res else None


def texto_do_edit(edit):
    # WM_GETTEXTLENGTH / WM_GETTEXT são mensagens de sistema: o Windows
    # empacota a leitura entre processos (GetWindowText não lê controle alheio).
    n = int(user32.SendMessageW(edit, 0x000E, 0, 0))
    if n <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(n + 2)
    user32.SendMessageW(edit, 0x000D, n + 1, ctypes.cast(buf, ctypes.c_void_p).value)
    return buf.value


def digitar(edit, texto):
    for ch in texto:
        user32.SendMessageW(edit, 0x0102, ord(ch), 1)  # WM_CHAR
    time.sleep(0.2)


def foto_janela(hwnd, nome, margem=10, ampliar=1, topo=None, altura=None, largura=None):
    x, y, w, h = ev.retangulo(hwnd)
    px = max(0, x - margem)
    py = max(0, y - margem)
    pw = w + 2 * margem - (px - (x - margem))
    ph = h + 2 * margem - (py - (y - margem))
    bgra = ev.capturar(px, py, pw, ph)
    if ampliar > 1:
        bgra, pw, ph = ev.ampliar(bgra, pw, ph, ampliar)
    ev.salvar_png_bgra(str(EV / nome), pw, ph, bgra)


def foto_regiao(rel, nome, x, y, w, h, ampliar=1):
    bgra = ev.capturar(x, y, w, h)
    if ampliar > 1:
        bgra, w, h = ev.ampliar(bgra, w, h, ampliar)
    ev.salvar_png_bgra(str(EV / nome), w, h, bgra)


def foto_area_janela(hwnd, nome, ax, ay, aw, ah, ampliar=1):
    x, y, _, _ = ev.retangulo(hwnd)
    foto_regiao(None, nome, x + ax, y + ay, aw, ah, ampliar)


def ler_json(nome):
    return json.loads((SB / nome).read_text(encoding="utf-8"))


def linhas_hist():
    arq = SB / "historico.jsonl"
    if not arq.exists():
        return []
    return [
        json.loads(l) for l in arq.read_text(encoding="utf-8").splitlines() if l.strip()
    ]


def main():
    EV.mkdir(exist_ok=True)
    hoje = datetime.now().date()
    hoje_iso = hoje.isoformat()
    preparar_sandbox()
    p, hwnd, log = abrir_app()
    pid = p.pid
    testes_ok = True
    try:
        wx, wy, ww, wh = ev.retangulo(hwnd)
        print("janela:", wx, wy, ww, wh, flush=True)

        # ---------------------------------------------------------- 1. visual
        time.sleep(0.4)
        foto_janela(hwnd, "01-janela-principal.png", margem=12)
        foto_regiao(None, "02-detalhe-topo.png", wx, wy, W, 352, 2)
        foto_regiao(None, "03-detalhe-animacao.png", wx, wy + 358, W, 142, 2)
        foto_regiao(None, "04-detalhe-diario.png", wx, wy + 700, W, 262, 2)
        checar(
            (ww, wh) == (760, 1038),
            "Janela nova abre em 760x1038 com o layout completo",
            f"{ww}x{wh} em ({wx},{wy})",
        )

        # ------------------------------------------------- 2. lista suspensa
        ev.clicar(hwnd, *COMBO_IDIOMA, espera=0.6)
        popups = hwnd_filho(pid, "ScrivaPopupLista")
        if checar(bool(popups), "Clicar no combo Idioma abre a lista suspensa escura"):
            px_, py_, pw_, ph_ = ev.retangulo(popups[0])
            foto_regiao(
                None, "05-lista-idiomas.png", px_ - 8, py_ - 8, pw_ + 16, ph_ + 16, 2
            )
            # escolhe "en (inglês)" = segundo item (índice 1)
            ev.clicar(popups[0], 60, 6 + 30 + 15, espera=0.5)
            time.sleep(0.3)
            foto_area_janela(hwnd, "06-combo-idioma-ingles.png", 22, 208, 716, 148, 2)
            # escolhe de volta pt (primeiro item) usando o teclado
            ev.clicar(hwnd, *COMBO_IDIOMA, espera=0.6)
            popups = hwnd_filho(pid, "ScrivaPopupLista")
            if popups:
                user32.PostMessageW(popups[0], 0x0100, 0x26, 0)  # ↑
                time.sleep(0.2)
                user32.PostMessageW(popups[0], 0x0100, 0x0D, 0)  # Enter
                time.sleep(0.5)
            checar(
                not hwnd_filho(pid, "ScrivaPopupLista"),
                "Lista suspensa fecha ao escolher (mouse e teclado)",
            )

        # ------------------------------------------- 3. diário: digitar e salvar
        texto_diario = "Hoje ditei o diário pelo Scriva e ficou guardado."
        ev.clicar(hwnd, *CAMPO, espera=0.5)
        edit = edit_da_janela(hwnd)
        if checar(
            bool(edit) and bool(user32.IsWindowVisible(edit)),
            "Clicar no campo do Diário abre o editor para digitar/ditar",
        ):
            digitar(edit, texto_diario)
            time.sleep(0.4)
            foto_area_janela(
                hwnd, "07-diario-digitando.png", 22, Y0_DIARIO, 716, 166, 2
            )
            ev.mover(hwnd, *SALVAR_DIARIO)
            time.sleep(0.3)
            ev.clicar(hwnd, *SALVAR_DIARIO, espera=0.6)
            diario = ler_json("diario.json")
            salvo = (diario.get(hoje_iso) or {}).get("texto")
            checar(
                salvo == texto_diario,
                "Salvar no diário grava a entrada de hoje em diario.json",
                repr(salvo),
            )
            foto_area_janela(hwnd, "08-diario-salvo.png", 22, Y0_DIARIO, 716, 256, 2)
            foto_janela(hwnd, "09-janela-com-diario-salvo.png", margem=12)
        else:
            testes_ok = False

        # ------------------------- 3b. seletor de data e entradas anteriores
        ev.clicar(hwnd, *BOTAO_DATA, espera=0.7)
        pops = hwnd_filho(pid, "ScrivaPopupLista")
        if checar(bool(pops), "Botão de data abre o seletor com os últimos dias"):
            px_, py_, pw_, ph_ = ev.retangulo(pops[0])
            foto_regiao(
                None, "23-seletor-de-data.png", px_ - 8, py_ - 8, pw_ + 16, ph_ + 16, 2
            )
            ev.clicar(pops[0], 70, 6 + 30 + 15, espera=0.6)  # "Ontem, 28 de dezembro"
            time.sleep(0.4)
            edit = edit_da_janela(hwnd)
            texto_ontem = texto_do_edit(edit) if edit else ""
            checar(
                texto_ontem.startswith("Hoje foi um dia produtivo"),
                "Escolher Ontem no seletor carrega a entrada de 28 de dezembro",
                repr(texto_ontem[:36]),
            )
            foto_area_janela(
                hwnd, "24-diario-em-outro-dia.png", 22, Y0_DIARIO, 716, 256, 2
            )
            ev.clicar(hwnd, 380, 901, espera=0.6)  # primeira entrada anterior (26/12)
            texto_26 = texto_do_edit(edit_da_janela(hwnd)) if edit else ""
            checar(
                texto_26.startswith("Sábado tranquilo"),
                "Clicar numa entrada anterior abre o dia dela no editor",
                repr(texto_26[:30]),
            )
            ev.clicar(hwnd, *BOTAO_DATA, espera=0.7)
            pops = hwnd_filho(pid, "ScrivaPopupLista")
            if pops:
                ev.clicar(pops[0], 70, 6 + 15, espera=0.6)  # "Hoje, 29 de dezembro"
            time.sleep(0.4)
            texto_hoje = texto_do_edit(edit_da_janela(hwnd))
            checar(
                texto_hoje == texto_diario,
                "Voltar para Hoje recarrega a entrada de hoje no editor",
                repr(texto_hoje[:36]),
            )
            foto_area_janela(
                hwnd, "25-diario-hoje-de-novo.png", 22, Y0_DIARIO, 716, 256, 2
            )
        # tira o foco do editor antes dos próximos passos
        ev.clicar(hwnd, 60, 240, espera=0.3)
        time.sleep(0.3)

        # --------------------------------------- 4. excluir um ditado (lixeira)
        antes = linhas_hist()
        ev.clicar(hwnd, *TRASH0, espera=0.6)
        depois = linhas_hist()
        checar(
            len(antes) == 4
            and len(depois) == 3
            and all("14:45" not in e["quando"] for e in depois)
            and not any("Eu não estou respondendo" in e["texto"] for e in depois),
            "Lixeira do 1º item exclui só aquele ditado do histórico",
            f"{len(antes)} -> {len(depois)} entradas; ficou: {[e['texto'][:22] for e in depois]}",
        )
        foto_area_janela(hwnd, "10-ditado-excluido.png", 0, 540, W, 175, 2)

        # ------------------------------------------- 5. limpar tudo (2 cliques)
        ev.clicar(hwnd, *LIMPAR, espera=0.5)
        foto_area_janela(hwnd, "11-limpar-tudo-confirmar.png", 420, 548, 330, 44, 2)
        checar(len(linhas_hist()) == 3, "1º clique em Limpar tudo só pede confirmação")
        ev.clicar(hwnd, *LIMPAR, espera=0.6)
        checar(len(linhas_hist()) == 0, "2º clique em Limpar tudo apaga o histórico")
        time.sleep(0.4)
        foto_area_janela(hwnd, "12-historico-vazio.png", 0, 540, W, 158, 2)

        # -------------------------- 6. pílula: posição, movimento ao vivo e F2
        ev.trazer_frente(hwnd)
        ev.clicar(hwnd, *POS["superior-esquerda"], espera=0.4)
        time.sleep(0.4)
        foto_area_janela(hwnd, "13-posicao-superior-esquerda.png", 22, 358, 716, 142, 2)
        # tira o foco do editor clicando num ponto neutro do cartão de config
        ev.clicar(hwnd, 130, 224, espera=0.2)
        time.sleep(0.3)
        ev.key_press(0x71, 0.08)  # F2: começa a gravar
        time.sleep(1.1)
        anims = hwnd_filho(pid, "ScrivaAnimacao")
        vis = bool(anims) and bool(user32.IsWindowVisible(anims[0]))
        rc = ev.retangulo(anims[0]) if anims else None
        checar(
            vis and rc == (24, 24, 176, 36),
            "F2 grava e a pílula aparece em superior-esquerda (24,24)",
            f"rect={rc}",
        )
        ev.foto(str(EV / "14-pilula-superior-esquerda-tela.png"), 0, 0, 1920, 1080)
        foto_regiao(None, "14b-pilula-superior-esquerda-zoom.png", 0, 0, 520, 110, 2)
        # muda para inferior-direita com a pílula NA TELA: ela reposiciona na hora
        ev.clicar(hwnd, *POS["inferior-direita"], espera=0.6)
        time.sleep(0.4)
        rc2 = ev.retangulo(anims[0]) if anims else None
        checar(
            vis and rc2 == (1920 - 176 - 24, 1048 - 36 - 24, 176, 36),
            "Trocar para inferior-direita move a pílula de verdade com ela visível",
            f"rect={rc2}",
        )
        ev.foto(str(EV / "15-pilula-inferior-direita-tela.png"), 0, 0, 1920, 1080)
        foto_regiao(
            None,
            "15b-pilula-inferior-direita-zoom.png",
            1920 - 320,
            1048 - 110,
            320,
            110,
            2,
        )
        # terceira posição: superior-centro
        ev.clicar(hwnd, *POS["superior-centro"], espera=0.6)
        time.sleep(0.4)
        rc3 = ev.retangulo(anims[0]) if anims else None
        checar(
            rc3 == ((1920 - 176) // 2, 24, 176, 36),
            "Trocar para superior-centro move a pílula para o topo central",
            f"rect={rc3}",
        )
        ev.foto(str(EV / "16-pilula-superior-centro-tela.png"), 0, 0, 1920, 1080)
        foto_regiao(
            None,
            "16b-pilula-superior-centro-zoom.png",
            (1920 - 176) // 2 - 80,
            0,
            176 + 160,
            100,
            2,
        )
        # para de gravar: transcreve (stub), cola (stub) e entra no histórico
        ev.key_press(0x71, 0.08)
        time.sleep(1.3)
        hist = linhas_hist()
        checar(
            len(hist) == 1 and hist[0]["texto"] == "Teste de voz do Scriva.",
            "Soltar o F2 transcreve e registra o novo ditado no histórico",
            repr(hist[-1]["texto"] if hist else None),
        )
        ev.trazer_frente(hwnd)
        time.sleep(0.5)
        foto_janela(hwnd, "17-novo-ditado-na-janela.png", margem=12)
        foto_area_janela(hwnd, "17b-ultimos-ditados-novo.png", 0, 540, W, 160, 2)

        # --------------------------------------- 7. desligar a animação de vez
        ev.clicar(hwnd, *TOGGLE, espera=0.6)
        foto_area_janela(hwnd, "18-animacao-desligada.png", 22, 358, 716, 190, 2)
        cfg = ler_json("config.json")
        ev.key_press(0x71, 0.08)  # F2 com a animação desligada
        time.sleep(1.1)
        anims = hwnd_filho(pid, "ScrivaAnimacao")
        vis_off = bool(anims) and bool(user32.IsWindowVisible(anims[0]))
        checar(
            not vis_off, "Com Mostrar animação desligada, a pílula NÃO aparece no F2"
        )
        ev.foto(str(EV / "19-f2-sem-pilula-tela.png"), 0, 0, 1920, 1080)
        foto_regiao(
            None,
            "19b-topo-sem-pilula-zoom.png",
            (1920 - 176) // 2 - 80,
            0,
            176 + 160,
            100,
            2,
        )
        ev.key_press(0x71, 0.08)
        time.sleep(1.3)
        checar(
            len(linhas_hist()) == 2,
            "Mesmo sem animação, o F2 grava e transcreve normalmente",
            f"{len(linhas_hist())} ditados",
        )
        vis_depois = bool(anims) and bool(user32.IsWindowVisible(anims[0]))
        checar(
            not vis_depois,
            "A pílula continua invisível depois de parar (animação segue desligada)",
        )

        # ---------------------------------------- 8. salvar configurações
        ev.clicar(hwnd, *POS["inferior-centro"], espera=0.4)
        ev.mover(hwnd, *SALVAR)
        time.sleep(0.3)
        ev.clicar(hwnd, *SALVAR, espera=0.7)
        cfg = ler_json("config.json")
        checar(
            cfg.get("animacao") is False
            and cfg.get("posicao_animacao") == "inferior-centro",
            "Salvar configurações persiste animação desligada e posição em config.json",
            f"animacao={cfg.get('animacao')} posicao={cfg.get('posicao_animacao')}",
        )
        ev.trazer_frente(hwnd)
        time.sleep(0.4)
        foto_janela(hwnd, "20-configuracoes-salvas.png", margem=12)
        foto_area_janela(hwnd, "20b-salvo-detalhe.png", 0, 0, W, 560, 1)

        # ---------------------------------------- 9. reabrir: preferências ficam
        fechar_app(p, log)
        time.sleep(0.8)
        p, hwnd, log = abrir_app()
        pid = p.pid
        foto_janela(hwnd, "21-reaberto-preferencias.png", margem=12)
        edit = edit_da_janela(hwnd)
        txt_edit = texto_do_edit(edit) if edit else ""
        checar(
            txt_edit == texto_diario,
            "Ao reabrir, o Diário de hoje volta preenchido com a entrada salva",
            repr(txt_edit[:40]),
        )
        checar(
            ler_json("config.json").get("animacao") is False
            and ler_json("config.json").get("posicao_animacao") == "inferior-centro",
            "Ao reabrir, config.json mantém animação desligada e posição inferior-centro",
        )
        wx, wy, ww, wh = ev.retangulo(hwnd)
        # estado visual do seletor e do interruptor (pixels: célula selecionada e botão)
        # conferência funcional: F2 continua sem pílula após reabrir
        ev.trazer_frente(hwnd)
        ev.key_press(0x71, 0.08)
        time.sleep(1.1)
        anims = hwnd_filho(pid, "ScrivaAnimacao")
        vis = bool(anims) and bool(user32.IsWindowVisible(anims[0]))
        checar(
            not vis,
            "Depois de reabrir, a animação continua desligada no F2 (preferência persistiu)",
        )
        ev.key_press(0x71, 0.08)
        time.sleep(1.3)
        checar(
            len(linhas_hist()) == 3,
            "Depois de reabrir, F2 segue ditando e gravando no histórico",
        )

        # -------- 10. bandeja: X esconde; o ícone do gato (ou o atalho) reabre
        bands = hwnd_filho(pid, "ScrivaBandeja")
        checar(
            bool(bands),
            "Janela oculta da bandeja existe (ícone do gato perto do relógio)",
        )
        bh = bands[0] if bands else 0
        ev.trazer_frente(hwnd)
        ev.clicar(hwnd, *FECHAR, espera=0.6)  # X: vai para a bandeja
        checar(
            not user32.IsWindowVisible(hwnd),
            "X manda para a bandeja (a janela some, o app continua rodando)",
        )
        if bh:
            user32.PostMessageW(bh, 0x0401, 1, 0x0202)  # clique esquerdo no ícone
        time.sleep(0.9)
        checar(
            bool(user32.IsWindowVisible(hwnd)) and not user32.IsIconic(hwnd),
            "Clique no ícone da bandeja reabre a janela principal (X -> bandeja -> volta)",
        )
        ev.trazer_frente(hwnd)
        time.sleep(0.4)
        foto_janela(hwnd, "22-de-volta-da-bandeja.png", margem=12)
        # com a janela minimizada para a barra de tarefas, o ícone também restaura
        ev.clicar(hwnd, *MIN_JANELA, espera=0.6)
        checar(bool(user32.IsIconic(hwnd)), "Botão — minimiza para a barra de tarefas")
        if bh:
            user32.PostMessageW(bh, 0x0401, 1, 0x0202)
        time.sleep(0.9)
        checar(
            bool(user32.IsWindowVisible(hwnd)) and not user32.IsIconic(hwnd),
            "Com a janela minimizada, o ícone da bandeja restaura a janela",
        )
        # abrir o atalho de novo (2ª instância) também traz a janela de volta
        ev.trazer_frente(hwnd)
        ev.clicar(hwnd, *MIN_BANDEJA, espera=0.6)
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenEventW.restype = ctypes.c_void_p
        k32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, ctypes.c_wchar_p]
        k32.SetEvent.argtypes = [ctypes.c_void_p]
        evt = k32.OpenEventW(0x0002, False, "Scriva_Mostrar_Janela")
        if evt:
            k32.SetEvent(evt)
        time.sleep(0.9)
        checar(
            bool(user32.IsWindowVisible(hwnd)),
            "Abrir o atalho de novo (2ª instância) traz a janela de volta",
        )
        ev.trazer_frente(hwnd)
        time.sleep(0.4)
        foto_janela(hwnd, "22b-de-volta-pelo-atalho.png", margem=12)

    except Exception as e:
        import traceback

        traceback.print_exc()
        RELATORIO.append(f"[ERRO] {e!r}")
        FALHAS.append(repr(e))
    finally:
        fechar_app(p, log)
    # o teste de Sair fica por último, pois encerra o app
    if not FALHAS:
        try:
            p, hwnd, log = abrir_app()
            ev.clicar(hwnd, *SAIR, espera=0.8)
            try:
                codigo = p.wait(timeout=6)
            except subprocess.TimeoutExpired:
                codigo = None
            checar(
                codigo is not None,
                "Botão Sair do Scriva encerra o aplicativo de verdade",
                f"código={codigo}",
            )
            log.close()
        except Exception as e:
            checar(
                False, "Botão Sair do Scriva encerra o aplicativo de verdade", repr(e)
            )
            try:
                p.kill()
            except Exception:
                pass
    resumo = (
        "\n".join(RELATORIO)
        + f"\n\n{'TUDO PASSOU' if not FALHAS else 'FALHAS: ' + str(len(FALHAS))}\n"
    )
    (EV / "resultado-testes.txt").write_text(resumo, encoding="utf-8")
    print("\n" + ("TUDO PASSOU" if not FALHAS else f"{len(FALHAS)} FALHA(S)"))
    print("Evidências em:", EV)
    return 0 if not FALHAS else 1


if __name__ == "__main__":
    sys.exit(main())
