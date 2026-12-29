# -*- coding: utf-8 -*-
"""Prova de ponta a ponta com o motor de voz REAL (Parakeet TDT 0.6B):

- F2: grava, mostra a pílula na posição escolhida, transcreve a fala sintética,
  registra no histórico e chama a colagem;
- F10: grava reunião, a pílula aparece e o arquivo .md é salvo em reunioes/;
- Ctrl+Alt+V: recoloca o último ditado (chamada de colagem registrada).

Roda em pasta descartável com junções para whisper/ e modelos/ (nada é
copiado nem alterado no projeto). Uso: python testes\\teste_real_motor.py
"""

import ctypes
import json
import shutil
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

AQUI = Path(__file__).resolve().parent
PROJ = AQUI.parent
try:
    sys.stdout.reconfigure(errors="replace")
except Exception:
    pass
sys.path.insert(0, str(AQUI))
import evidencia_util as ev  # noqa: E402

PY = PROJ / "python" / "python.exe"
HARNESS = AQUI / "harness_motor.py"
EV = PROJ / "evidencias"
TMP = Path(tempfile.gettempdir()) / "opencode"
SB = TMP / "scriva_sandbox_motor"
LOG = TMP / "scriva_sandbox_motor.log"
user32 = ev.user32
F2, F10 = 0x71, 0x79
FALHAS, RELATORIO = [], []


def checar(cond, passo, detalhe=""):
    linha = f"[{'PASSOU' if cond else 'FALHOU'}] {passo}" + (
        f" — {detalhe}" if detalhe else ""
    )
    print(linha, flush=True)
    RELATORIO.append(linha)
    if not cond:
        FALHAS.append(linha)


def preparar():
    if SB.exists():
        shutil.rmtree(SB)
    (SB / "logo").mkdir(parents=True)
    for nome in ("scriva-logo-256.png", "scriva-logo-88.png"):
        shutil.copy2(PROJ / "logo" / nome, SB / "logo" / nome)
    for pasta in ("whisper", "modelos"):
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(SB / pasta), str(PROJ / pasta)],
            check=True,
            capture_output=True,
        )
    cfg = {
        "tecla": "F2",
        "modo": "alternar",
        "tecla_reuniao": "F10",
        "idioma": "pt",
        "modelo": "modelos/ggml-parakeet-tdt-0.6b-v3-q8_0.bin",
        "threads": 8,
        "som": False,
        "animacao": True,
        "posicao_animacao": "superior-centro",
        "janela_ao_abrir": True,
        "historico": True,
        "historico_dias": 0,
        "colar_automatico": False,
        "vocabulario": ["Senhor San"],
    }
    (SB / "config.json").write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def hist():
    arq = SB / "historico.jsonl"
    if not arq.exists():
        return []
    return [
        json.loads(l) for l in arq.read_text(encoding="utf-8").splitlines() if l.strip()
    ]


def colagens():
    arq = SB / "colagens.log"
    return arq.read_text(encoding="utf-8").splitlines() if arq.exists() else []


def main():
    EV.mkdir(exist_ok=True)
    preparar()
    log = open(LOG, "w", encoding="utf-8")
    p = subprocess.Popen(
        [str(PY), str(HARNESS), str(SB)], stdout=log, stderr=subprocess.STDOUT
    )
    try:
        hwnd = None
        for _ in range(80):
            time.sleep(0.25)
            hwnd = ev.encontrar_janela(p.pid, "ScrivaPrincipal")
            if hwnd:
                break
        if not hwnd:
            raise RuntimeError("janela não abriu")
        time.sleep(1.2)
        ev.trazer_frente(hwnd)

        # ------------------------------------------------------------ F2 real
        ev.key_press(F2, 0.08)
        time.sleep(2.6)
        anims = [h for h in _topo(p.pid) if h[0] == "ScrivaAnimacao"]
        checar(
            bool(anims) and anims[0][2] and anims[0][1][:2] == ((1920 - 176) // 2, 24),
            "F2: pílula 'Gravando…' aparece em superior-centro com o motor real",
            f"{anims[0][1] if anims else None}",
        )
        wx, wy, ww, wh = ev.retangulo(hwnd)
        ev.foto(str(EV / "29-f2-gravando-motor-real.png"), wx, wy, ww, 145)
        time.sleep(4.2)
        ev.key_press(F2, 0.08)  # para e transcreve de verdade
        t0 = time.time()
        while time.time() - t0 < 75 and len(hist()) < 1:
            time.sleep(0.5)
        h = hist()
        texto = h[0]["texto"] if h else ""
        checar(
            bool(h) and len(texto) > 10,
            "F2: Parakeet real transcreveu e gravou no histórico",
            repr(texto),
        )
        checar(
            bool(colagens()) and colagens()[0] == texto,
            "F2: ditado pronto dispara a colagem do texto",
            repr(colagens()[:1]),
        )
        time.sleep(0.6)
        ev.trazer_frente(hwnd)
        time.sleep(0.4)
        ev.foto(
            str(EV / "30-ditado-real-na-janela.png"),
            wx - 8,
            max(0, wy - 8),
            ww + 16,
            wh + 16,
        )

        # --------------------------------------------------- Ctrl+Alt+V real
        antes = len(colagens())
        for vk, flags in [
            (0x11, 0),
            (0x12, 0),
            (0x56, 0),
            (0x56, 2),
            (0x12, 2),
            (0x11, 2),
        ]:
            user32.keybd_event(vk, 0, flags, 0)
            time.sleep(0.06)
        time.sleep(0.8)
        depois = colagens()
        checar(
            len(depois) > antes and depois[-1] == texto,
            "Ctrl+Alt+V recoloca o último ditado (mesmo texto de novo)",
            f"{antes} -> {len(depois)} colagens",
        )

        # ----------------------------------------------------------- F10 real
        ev.trazer_frente(hwnd)
        ev.key_press(F10, 0.08)
        time.sleep(1.4)
        anims = [h for h in _topo(p.pid) if h[0] == "ScrivaAnimacao"]
        checar(bool(anims) and anims[0][2], "F10: reunião começa e a pílula aparece")
        ev.foto(str(EV / "31-f10-reuniao-gravando.png"), wx, wy, ww, 145)
        time.sleep(2.2)
        ev.key_press(F10, 0.08)
        pasta = SB / "reunioes"
        t0 = time.time()
        arqs = []
        while time.time() - t0 < 75:
            arqs = sorted(pasta.glob("*.md")) if pasta.exists() else []
            if arqs:
                break
            time.sleep(0.5)
        conteudo = arqs[0].read_text(encoding="utf-8") if arqs else ""
        checar(
            bool(arqs) and conteudo.startswith("# Reunião"),
            "F10: reunião é transcrita e salva em reunioes/*.md com o motor real",
            f"{arqs[0].name if arqs else 'nenhum arquivo'}",
        )
        if conteudo:
            print(
                "    reunião:",
                conteudo.replace("\n", " | ")[:160].encode("ascii", "replace").decode(),
            )
        time.sleep(1.0)
        ev.trazer_frente(hwnd)
        time.sleep(0.4)
        ev.foto(
            str(EV / "32-janela-depois-de-tudo.png"),
            wx - 8,
            max(0, wy - 8),
            ww + 16,
            wh + 16,
        )
    except Exception as e:
        import traceback

        traceback.print_exc()
        checar(False, "Execução do teste com motor real", repr(e))
    finally:
        try:
            p.terminate()
            p.wait(timeout=4)
        except Exception:
            try:
                p.kill()
            except Exception:
                pass
        log.close()
    resumo = (
        "\n".join(RELATORIO)
        + f"\n\n{'TUDO PASSOU' if not FALHAS else 'FALHAS: ' + str(len(FALHAS))}\n"
    )
    (EV / "resultado-motor-real.txt").write_text(resumo, encoding="utf-8")
    log_txt = LOG.read_text(encoding="utf-8", errors="replace")
    if "Traceback" in log_txt:
        print("LOG com erro:\n", log_txt[-1200:].encode("ascii", "replace").decode())
    print("\n" + ("TUDO PASSOU" if not FALHAS else f"{len(FALHAS)} FALHA(S)"))
    return 0 if not FALHAS else 1


def _topo(pid):
    res = []
    Proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(h, lp):
        pp = wintypes.DWORD()
        user32.GetWindowThreadProcessId(h, ctypes.byref(pp))
        if pp.value == pid:
            nome = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(h, nome, 128)
            res.append((nome.value, ev.retangulo(h), bool(user32.IsWindowVisible(h))))
        return True

    user32.EnumWindows(Proc(cb), 0)
    return res


if __name__ == "__main__":
    sys.exit(main())
