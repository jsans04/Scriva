# -*- coding: utf-8 -*-
"""Roda o Scriva real (scriva.rodar_app) apontando para uma pasta de dados
de teste (sandbox), sem tocar no config.json, histórico nem diário de verdade.
A transcrição e a colagem são substituídas por um stub para o teste de
interface não depender do microfone nem mexer na área de transferência.
"""

import sys
from pathlib import Path

REAL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REAL))
import scriva  # noqa: E402

sandbox = Path(sys.argv[1])
scriva.BASE = sandbox
scriva.CFG = scriva.carregar_config(sandbox / "config.json")
scriva.CFG["som"] = False
scriva.transcrever_pcm = lambda pcm: "Teste de voz do Scriva."  # stub do motor
scriva.colar_texto = lambda texto: None  # não mexe na área de transferência
sys.exit(scriva.rodar_app())
