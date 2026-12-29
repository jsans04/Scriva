# -*- coding: utf-8 -*-
"""Roda o Scriva real com o motor Parakeet de verdade e uma fala sintética
no lugar do microfone (mesma ideia do harness da animação). O sandbox usa
junções para a pasta whisper/ e modelos/ reais; nada é copiado.
A colagem é só registrada em colagens.log (não mexe na área de transferência).
"""

import sys
import time
import wave
from pathlib import Path

REAL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REAL))
import scriva  # noqa: E402

sandbox = Path(sys.argv[1])
scriva.BASE = sandbox
scriva.CFG = scriva.carregar_config(sandbox / "config.json")
scriva.CFG["som"] = False
scriva.CFG["colar_automatico"] = False  # não cola em janela nenhuma durante o teste
WAV = Path(__file__).with_name("fala_teste.wav")


def colar_espiao(texto):
    with open(sandbox / "colagens.log", "a", encoding="utf-8") as f:
        f.write(texto.strip() + "\n")


scriva.colar_texto = colar_espiao


class GravadorEnsaio(scriva.Gravador):
    """Mesma interface do Gravador; entrega o WAV em blocos de 100 ms no
    ritmo real, como o driver de áudio faria."""

    def __init__(self, max_segundos):
        super().__init__(max_segundos)
        with wave.open(str(WAV), "rb") as w:
            self._pcm = w.readframes(w.getnframes())

    def _gravar(self):
        self._pronto.set()
        inicio = time.perf_counter()
        k = 0
        while not self._parar.is_set():
            alvo = inicio + (k + 1) * 0.1
            espera = alvo - time.perf_counter()
            if espera > 0:
                self._parar.wait(espera)
            if self._parar.is_set():
                break
            bloco = self._pcm[k * 3200 : (k + 1) * 3200]
            if len(bloco) < 3200:
                bloco += b"\x00" * (3200 - len(bloco))
            self.dados += bloco
            self._medir(bloco)
            k += 1


scriva.Gravador = GravadorEnsaio
sys.exit(scriva.rodar_app())
