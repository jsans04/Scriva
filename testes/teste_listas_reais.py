# -*- coding: utf-8 -*-
"""Listas suspensas (Tecla, Modo, Idioma, Modelo) com MOUSE DE VERDADE.

Regressão do bug em que a lista abria, não deixava escolher outro item e
ficava presa na tela (cliques iam para o wndproc da lista anterior).
Uso: python testes\\teste_listas_reais.py   (salva capturas 30..39 em evidencias/)"""

import ctypes, sys, time
from ctypes import wintypes

sys.path.insert(0, r"C:\Users\jsans\OneDrive\Desktop\Scriva\testes")
import teste_interface as T
import evidencia_util as ev

u = ev.user32
u.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
u.mouse_event.argtypes = [
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.DWORD,
    ctypes.c_size_t,
]


def real_click(x, y, espera=0.55):
    u.SetCursorPos(int(x), int(y))
    time.sleep(0.12)
    u.mouse_event(0x0001, 0, 0, 0, 0)
    time.sleep(0.10)
    u.mouse_event(0x0002, 0, 0, 0, 0)
    time.sleep(0.06)
    u.mouse_event(0x0004, 0, 0, 0, 0)
    time.sleep(espera)


def real_move(x, y, espera=0.25):
    u.SetCursorPos(int(x), int(y))
    time.sleep(0.05)
    u.mouse_event(0x0001, 2, 2, 0, 0)
    time.sleep(espera)


def popups(pid):
    return T.hwnd_filho(pid, "ScrivaPopupLista")


def main():
    T.EV.mkdir(exist_ok=True)
    T.preparar_sandbox()
    p, hwnd, log = T.abrir_app()
    pid = p.pid
    ok = True
    try:
        wx, wy, ww, wh = ev.retangulo(hwnd)

        def cx(x):
            return wx + x

        def cy(y):
            return wy + y

        combo_x = 472
        combos_y = [230, 262, 294, 326]

        # --- 1. abre a lista de tecla com clique real
        real_click(cx(combo_x), cy(combos_y[0]))
        ps = popups(pid)
        print("1) apos clicar no combo Tecla: popups =", len(ps))
        ok &= T.checar(
            len(ps) == 1, "1 lista aberta após clique real no combo Tecla", str(len(ps))
        )
        if not ps:
            raise SystemExit(2)
        px, py, pw, ph = ev.retangulo(ps[0])
        print("   lista em", (px, py, pw, ph))
        T.foto_regiao(
            None, "30-lista-tecla-aberta.png", px - 350, py - 40, pw + 380, ph + 60, 1
        )

        # --- 2. hover em F3 e clique real em F3
        real_move(px + 120, py + 6 + 2 * 30 + 15)
        T.foto_regiao(
            None, "31-lista-tecla-hover-f3.png", px - 8, py - 8, pw + 16, ph + 16, 1
        )
        real_click(px + 120, py + 6 + 2 * 30 + 15, espera=0.7)
        ps = popups(pid)
        print("2) apos clicar em F3: popups =", len(ps))
        ok &= T.checar(len(ps) == 0, "Clicar em F3 fecha a lista", str(len(ps)))
        T.foto_area_janela(hwnd, "32-combo-tecla-f3.png", 22, 208, 716, 148, 1)

        # --- 3. salva e confere no config
        real_click(cx(380), cy(530), espera=0.6)
        cfg = T.ler_json("config.json")
        ok &= T.checar(
            cfg.get("tecla") == "F3",
            "config.json guardou tecla F3",
            str(cfg.get("tecla")),
        )

        # --- 4. reabre e escolhe F5 (segunda abertura em diante!)
        real_click(cx(combo_x), cy(combos_y[0]), espera=0.6)
        ps = popups(pid)
        print("4) segunda abertura: popups =", len(ps))
        ok &= T.checar(
            len(ps) == 1,
            "Segunda abertura da lista abre 1 lista (sem travar)",
            str(len(ps)),
        )
        px, py, pw, ph = ev.retangulo(ps[0]) if ps else (0, 0, 0, 0)
        real_click(px + 120, py + 6 + 4 * 30 + 15, espera=0.7)  # F5
        ok &= T.checar(
            len(popups(pid)) == 0,
            "Clicar em F5 fecha a lista (2ª vez)",
            str(len(popups(pid))),
        )
        T.foto_area_janela(hwnd, "33-combo-tecla-f5.png", 22, 208, 716, 148, 1)

        # --- 5. volta para F2 (3ª abertura) e salva
        real_click(cx(combo_x), cy(combos_y[0]), espera=0.6)
        ps = popups(pid)
        px, py, pw, ph = ev.retangulo(ps[0]) if ps else (0, 0, 0, 0)
        real_click(px + 120, py + 6 + 1 * 30 + 15, espera=0.7)  # F2
        ok &= T.checar(
            len(popups(pid)) == 0,
            "Terceira abertura: escolher F2 fecha a lista",
            str(len(popups(pid))),
        )
        real_click(cx(380), cy(530), espera=0.6)
        ok &= T.checar(
            T.ler_json("config.json").get("tecla") == "F2",
            "Voltou para F2 no config",
            str(T.ler_json("config.json").get("tecla")),
        )

        # --- 6. clicar FORA fecha sem mudar
        real_click(cx(combo_x), cy(combos_y[0]), espera=0.6)
        ps = popups(pid)
        ok &= T.checar(len(ps) == 1, "Lista abriu de novo", str(len(ps)))
        real_click(cx(380), cy(700), espera=0.7)  # fora da lista (cartão do diário)
        ok &= T.checar(
            len(popups(pid)) == 0, "Clicar FORA fecha a lista", str(len(popups(pid)))
        )
        T.foto_area_janela(hwnd, "34-depois-de-clicar-fora.png", 22, 208, 716, 148, 1)

        # --- 7. clicar no próprio combo de novo fecha (não empilha)
        real_click(cx(combo_x), cy(combos_y[0]), espera=0.6)
        n1 = len(popups(pid))
        real_click(cx(combo_x), cy(combos_y[0]), espera=0.7)
        n2 = len(popups(pid))
        print("7) abriu:", n1, "depois de clicar no combo de novo:", n2)
        ok &= T.checar(
            n1 == 1 and n2 == 0,
            "Clicar no combo de novo fecha a lista (não empilha)",
            f"{n1}->{n2}",
        )

        # --- 8. Esc fecha
        real_click(cx(combo_x), cy(combos_y[0]), espera=0.6)
        n1 = len(popups(pid))
        ev.key_press(0x1B, 0.06)
        time.sleep(0.6)
        ok &= T.checar(
            n1 == 1 and len(popups(pid)) == 0,
            "Esc fecha a lista",
            f"{n1}->{len(popups(pid))}",
        )

        # --- 9. teclado: ↓ e Enter escolhem F3
        real_click(cx(combo_x), cy(combos_y[0]), espera=0.6)
        ev.key_press(0x28, 0.05)  # ↓
        time.sleep(0.25)
        ev.key_press(0x0D, 0.05)  # Enter
        time.sleep(0.7)
        ok &= T.checar(
            len(popups(pid)) == 0,
            "Teclado ↓ + Enter escolhe e fecha",
            str(len(popups(pid))),
        )
        T.foto_area_janela(hwnd, "35-combo-tecla-f3-teclado.png", 22, 208, 716, 148, 1)
        # volta para F2 pelo teclado (↑ + Enter)
        real_click(cx(combo_x), cy(combos_y[0]), espera=0.6)
        ev.key_press(0x26, 0.05)
        time.sleep(0.25)
        ev.key_press(0x0D, 0.05)
        time.sleep(0.7)
        ok &= T.checar(
            len(popups(pid)) == 0,
            "Teclado ↑ + Enter volta para F2",
            str(len(popups(pid))),
        )

        # --- 10. combo Modelo (4º): escolhe o segundo modelo e volta
        real_click(cx(combo_x), cy(combos_y[3]), espera=0.6)
        ps = popups(pid)
        ok &= T.checar(len(ps) == 1, "Lista de Modelo de voz abre", str(len(ps)))
        px, py, pw, ph = ev.retangulo(ps[0]) if ps else (0, 0, 0, 0)
        T.foto_regiao(None, "36-lista-modelos.png", px - 8, py - 8, pw + 16, ph + 16, 1)
        real_click(px + 150, py + 6 + 1 * 30 + 15, espera=0.7)  # 2º modelo
        ok &= T.checar(
            len(popups(pid)) == 0,
            "Escolher modelo fecha a lista",
            str(len(popups(pid))),
        )
        T.foto_area_janela(hwnd, "37-combo-modelo-trocado.png", 22, 208, 716, 148, 1)
        real_click(cx(combo_x), cy(combos_y[3]), espera=0.6)
        ps = popups(pid)
        px, py, pw, ph = ev.retangulo(ps[0]) if ps else (0, 0, 0, 0)
        real_click(px + 150, py + 6 + 0 * 30 + 15, espera=0.7)  # 1º modelo de volta
        ok &= T.checar(
            len(popups(pid)) == 0,
            "Voltar ao primeiro modelo fecha a lista",
            str(len(popups(pid))),
        )

        # --- 11. modo e idioma com mouse real
        for idx, item in ((1, 0), (2, 1)):
            real_click(cx(combo_x), cy(combos_y[idx]), espera=0.6)
            ps = popups(pid)
            ok &= T.checar(len(ps) == 1, f"Lista do combo {idx} abre", str(len(ps)))
            px, py, pw, ph = ev.retangulo(ps[0]) if ps else (0, 0, 0, 0)
            real_click(px + 130, py + 6 + item * 30 + 15, espera=0.7)
            ok &= T.checar(
                len(popups(pid)) == 0,
                f"Escolher item do combo {idx} fecha",
                str(len(popups(pid))),
            )
        T.foto_area_janela(hwnd, "38-combos-modo-idioma.png", 22, 208, 716, 148, 1)
        # idioma: escolhe en e volta pt p/ deixar igual ao config
        for item in (1, 0):
            real_click(cx(combo_x), cy(combos_y[2]), espera=0.6)
            ps = popups(pid)
            px, py, pw, ph = ev.retangulo(ps[0]) if ps else (0, 0, 0, 0)
            real_click(px + 130, py + 6 + item * 30 + 15, espera=0.7)
        ok &= T.checar(
            len(popups(pid)) == 0,
            "Sequência final de listas sem sobras",
            str(len(popups(pid))),
        )

        # --- 12. devolve o Modo para "Tocar para ligar/desligar" (item 1) e testa F2
        real_click(cx(combo_x), cy(combos_y[1]), espera=0.6)
        ps = popups(pid)
        px, py, pw, ph = ev.retangulo(ps[0]) if ps else (0, 0, 0, 0)
        real_click(px + 130, py + 6 + 1 * 30 + 15, espera=0.7)
        ok &= T.checar(
            len(popups(pid)) == 0,
            "Modo de volta em Tocar para ligar/desligar",
            str(len(popups(pid))),
        )
        real_click(cx(380), cy(530), espera=0.6)
        ev.trazer_frente(hwnd)
        time.sleep(0.3)
        ev.key_press(0x71, 0.08)
        time.sleep(0.9)
        anims = T.hwnd_filho(pid, "ScrivaAnimacao")
        vis = bool(anims) and bool(u.IsWindowVisible(anims[0]))
        ok &= T.checar(
            vis, "Depois de todas as listas, F2 ainda grava e mostra a pílula"
        )
        ev.key_press(0x71, 0.08)
        time.sleep(1.2)
        ok &= T.checar(
            len(popups(pid)) == 0
            and bool(u.IsWindowVisible(hwnd))
            and not bool(u.IsIconic(hwnd)),
            "App continua normal depois de gravar (janela visível, nenhuma lista presa)",
        )
        T.foto_janela(hwnd, "39-janela-depois-das-listas.png", margem=12)
    finally:
        T.fechar_app(p, log)
    resumo = (
        "\n".join(T.RELATORIO) + "\n\n" + ("TUDO PASSOU" if ok else "TEVE FALHA") + "\n"
    )
    (T.EV / "resultado-listas-reais.txt").write_text(resumo, encoding="utf-8")
    print("RESULTADO:", "TUDO OK" if ok else "TEVE FALHA")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
