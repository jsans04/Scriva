import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scriva_core import carregar_config, comando_whisper, limpar_texto, registrar_historico


class TestLimpeza(unittest.TestCase):
    def test_capitaliza_e_pontua(self):
        self.assertEqual(
            limpar_texto("  olá mundo . tudo bem ? "), "Olá mundo. Tudo bem?"
        )

    def test_remove_marcadores(self):
        self.assertEqual(limpar_texto("[música] bom dia (risos)"), "Bom dia")

    def test_comandos_falados(self):
        self.assertEqual(
            limpar_texto("primeira linha nova linha segunda"), "Primeira linha\nsegunda"
        )

    def test_vazio(self):
        self.assertEqual(limpar_texto(""), "")
        self.assertEqual(limpar_texto("   "), "")


class TestConfig(unittest.TestCase):
    def test_padrao_sem_arquivo(self):
        cfg = carregar_config(Path("/nao/existe.json"))
        self.assertEqual(cfg["tecla"], "F9")
        self.assertEqual(cfg["idioma"], "pt")

    def test_tecla_invalida_volta_ao_padrao_e_limita_threads(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.json"
            p.write_text(json.dumps({"tecla": "XYZ", "threads": 99}))
            cfg = carregar_config(p)
            self.assertEqual(cfg["tecla"], "F9")
            self.assertEqual(cfg["threads"], 8)


class TestOutros(unittest.TestCase):
    def test_comando_whisper(self):
        cmd = comando_whisper("whisper-cli.exe", "m.bin", "a.wav", "pt", 4)
        self.assertIn("-l", cmd)
        self.assertEqual(cmd[cmd.index("-l") + 1], "pt")
        self.assertIn("--no-timestamps", cmd)
        # Beam 5, não o guloso 1/1 que cortava palavras curtas.
        self.assertEqual(cmd[cmd.index("--beam-size") + 1], "5")
        self.assertEqual(cmd[cmd.index("--best-of") + 1], "5")

    def test_comando_parakeet_e_segmentos(self):
        from scriva_core import comando_parakeet, segmentos_parakeet

        cmd = comando_parakeet("parakeet-cli.exe", "p.bin", "a.wav", 8)
        self.assertIn("-np", cmd)
        self.assertNotIn("-l", cmd)  # idioma é autodetectado
        cmd2 = comando_parakeet("p.exe", "p.bin", "a.wav", 8, segmentos=True)
        self.assertIn("--print-segments", cmd2)
        texto = segmentos_parakeet(
            'ruido\nSegment 0: [0 -> 1101] "Bom dia, Senhor San."\noutro'
        )
        self.assertIn("Bom dia, Senhor San.", texto)
        self.assertIn("11.01", texto)

    def test_historico(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "historico.txt"
            registrar_historico(p, "Olá", datetime(2026, 12, 29, 3, 0, 0))
            self.assertEqual(
                p.read_text(encoding="utf-8"), "[2026-12-29 03:00:00] Olá\n"
            )


class TestSaidaEHistorico(unittest.TestCase):
    def test_substituicoes_e_por_app(self):
        from scriva_core import PADRAO, processar_saida

        cfg = dict(
            PADRAO,
            substituicoes={"san": "SAN"},
            regras_por_app={"notepad.exe": {"substituicoes": {"oi": "Olá"}}},
        )
        self.assertEqual(
            processar_saida("oi san", cfg, "notepad.exe Sem título"), "Olá SAN"
        )
        self.assertEqual(processar_saida("oi san", cfg, "chrome.exe"), "Oi SAN")

    def test_script_saida(self):
        import sys as _s
        from scriva_core import PADRAO, processar_saida

        cfg = dict(
            PADRAO,
            scripts_saida=[
                [_s.executable, "-c", "import sys;print(sys.stdin.read().upper())"]
            ],
        )
        self.assertEqual(processar_saida("bom dia", cfg), "BOM DIA")

    def test_historico_busca_e_poda(self):
        from datetime import datetime, timedelta
        from scriva_core import (
            buscar_historico,
            estatisticas_historico,
            podar_historico,
            registrar_historico,
        )

        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            agora = datetime(2026, 12, 29, 12, 0)
            registrar_historico(
                base / "historico.jsonl",
                "Reunião amanhã",
                quando=agora,
                app="notepad.exe",
                segundos=30,
            )
            registrar_historico(
                base / "historico.jsonl",
                "Velho demais",
                quando=agora - timedelta(days=10),
            )
            self.assertEqual(len(buscar_historico(base, grep="reunião")), 1)
            self.assertEqual(podar_historico(base, 7, agora), 1)
            self.assertEqual(estatisticas_historico(base)["ditados"], 1)

    def test_vocabulario_no_comando(self):
        cmd = comando_whisper(
            "w.exe", "m.bin", "a.wav", "pt", 4, vocabulario=["Carlos Evangelista"]
        )
        self.assertIn("--prompt", cmd)

    def test_modo_alternar(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.json"
            p.write_text(json.dumps({"modo": "alternar"}))
            self.assertEqual(carregar_config(p)["modo"], "alternar")


class TestV2(unittest.TestCase):
    def test_salvar_config_roundtrip(self):
        from scriva_core import PADRAO, salvar_config

        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "config.json"
            cfg = dict(PADRAO, tecla="F8", modo="alternar", idioma="en")
            salvar_config(p, cfg)
            lido = carregar_config(p)
            self.assertEqual(
                (lido["tecla"], lido["modo"], lido["idioma"]), ("F8", "alternar", "en")
            )
            self.assertTrue(lido["janela_ao_abrir"])

    def test_erro_msvcp140_vira_mensagem_clara(self):
        from scriva_core import mensagem_erro_whisper

        for codigo, err in [(-1073741515, ""), (1, "MSVCP140.dll missing")]:
            msg = mensagem_erro_whisper(codigo, err)
            self.assertIn("Visual C++", msg)
            self.assertIn("instalar.bat", msg)
        self.assertIn("detalhe", mensagem_erro_whisper(1, "detalhe"))
        msg = mensagem_erro_whisper(-1073741795, "")
        self.assertIn("processador", msg)


@unittest.skipUnless(sys.platform == "win32", "só Windows")
class TestPrototiposWin32(unittest.TestCase):
    def test_handles_64bits_declarados(self):
        # Sem argtypes/restype o ctypes assume int 32 bits e handles
        # acima de 2 GB estouram (bug real visto no Galaxy Book Go).
        import scriva

        for nome in ("DefWindowProcW", "CreateWindowExW", "SetWindowRgn", "BeginPaint"):
            func = getattr(scriva.user32, nome)
            self.assertIsNotNone(func.argtypes, nome)
            self.assertIsNotNone(func.restype, nome)
        self.assertIsNotNone(scriva.user32.DefWindowProcW.restype)
        for nome in ("GlobalAlloc", "GlobalLock", "OpenProcess", "CreateEventW"):
            func = getattr(scriva.kernel32, nome)
            self.assertIsNotNone(func.argtypes, nome)
            self.assertIsNotNone(func.restype, nome)
        self.assertIsNotNone(scriva.winmm.waveInOpen.argtypes)

    def test_nivel_mic_sincronizado(self):
        # Silêncio: nível fica ~0. Som alto: sobe. Voltou o silêncio:
        # cai rápido (a animação acompanha a fala, sem andar sozinha).
        import scriva

        g = scriva.Gravador(5)
        silencio = b"\x00\x00" * 800
        forte = b"\x00\x40" * 800  # int16 ~16384
        g._medir(silencio)
        self.assertLess(g.nivel, 0.05)
        g._medir(forte)
        self.assertGreater(g.nivel, 0.5)
        for _ in range(6):
            g._medir(silencio)
        self.assertLess(g.nivel, 0.1)


@unittest.skipUnless(sys.platform == "win32", "só Windows")
class TestAnimacao(unittest.TestCase):
    """Regressões da animação de gravação (o defeito era: serrilhado de GDI +
    transparência por chave de cor, repintura direta sem buffer, bolinha em
    degraus de 2 px e onda deslocando colunas inteiras)."""

    @classmethod
    def setUpClass(cls):
        import scriva

        cls.mod = scriva
        cls.W = scriva.Animacao.LARGURA
        cls.H = scriva.Animacao.ALTURA
        cls.q = scriva.QuadroAnimacao(cls.W, cls.H)

    @classmethod
    def tearDownClass(cls):
        cls.q.fechar()

    def px(self, x, y):
        raw = self.q.buf.raw
        i = (y * self.W + x) * 4
        return raw[i], raw[i + 1], raw[i + 2], raw[i + 3]

    def test_alpha_por_pixel_com_borda_suave(self):
        self.q.limpar()
        raw = self.q.buf.raw
        self.assertEqual(self.px(self.W // 2, self.H // 2)[3], 255)  # dentro: opaco
        self.assertEqual(self.px(0, 0)[3], 0)  # canto de fora: transparente
        # o canto arredondado tem alpha intermediário (não é chave de cor 0/255)
        parciais = sum(1 for a in raw[3::4] if 0 < a < 255)
        self.assertGreater(parciais, 20)
        # BGRA pré-multiplicado: nenhum canal passa do alpha
        for i in range(0, len(raw), 4):
            a = raw[i + 3]
            self.assertLessEqual(raw[i], a)
            self.assertLessEqual(raw[i + 1], a)
            self.assertLessEqual(raw[i + 2], a)

    def test_bolinha_raio_fracionario_sem_degraus(self):
        # 61 raios de 3,0 a 9,0 em passos de 0,1 px devem dar 61 níveis
        # diferentes de brilho (antes: r = 3 + int(7*nv) dava só 8 níveis,
        # diâmetros ímpares saltando de 2 em 2 px).
        somas = []
        for passo in range(61):
            self.q.limpar()
            self.q.bolinha(88.0, 18.0, 3.0 + passo * 0.1)
            raw = self.q.buf.raw
            somas.append(sum(raw[((y * self.W + 88) * 4) + 2] for y in range(self.H)))
        for a, b in zip(somas, somas[1:]):
            self.assertLessEqual(a, b)
        self.assertGreaterEqual(len(set(somas)), 58)
        maior_salto = max(b - a for a, b in zip(somas, somas[1:]))
        self.assertLess(maior_salto, (somas[-1] - somas[0]) * 0.08)

    def test_onda_fluida_sem_quadro_pela_metade(self):
        import math

        q = self.q
        agora = 100.0
        hist = [
            (
                agora - (2.0 - k / 64.0),
                min(1.0, max(0.0, 0.45 + 0.35 * math.sin(k * 0.35))),
            )
            for k in range(128)
        ]
        q.limpar()
        base = q.buf.raw
        quadros = []
        for k in range(20):
            t = agora + k / 64.0
            hist.append((t, 0.45 + 0.35 * math.sin((128 + k) * 0.35)))
            q.limpar()
            q.onda(t, hist)
            raw = q.buf.raw
            claros = sum(
                1
                for i in range(0, len(raw), 4)
                if raw[i] > 170 and raw[i + 1] > 170 and raw[i + 2] > 170
            )
            lums = sum(raw[i] + raw[i + 1] + raw[i + 2] for i in range(0, len(raw), 4))
            quadros.append((raw, claros, lums))
        # quadro "pela metade" (só o preenchimento, sem os traços) tinha
        # claros perto de zero e brilho total despencando; aqui não acontece
        for raw, claros, lums in quadros:
            self.assertGreater(claros, 200)
            self.assertLess(claros, 800)
            self.assertGreater(lums, 600000)
            self.assertEqual(raw[:3], base[:3])  # a pílula não treme
        # rola de um quadro para o outro (movimento contínuo, não em saltos)
        for (antes, _, _), (depois, _, _) in zip(quadros, quadros[1:]):
            mudados = sum(
                1
                for i in range(0, len(antes), 4)
                if abs(depois[i + 2] - antes[i + 2]) > 3
            )
            self.assertGreater(mudados, 10)

    def test_taxa_de_quadros_e_transparencia(self):
        import inspect

        mod = self.mod
        self.assertLessEqual(mod.Animacao.INTERVALO_MS, 16)  # ~60 quadros/s
        fonte = inspect.getsource(mod.Animacao)
        self.assertIn("UpdateLayeredWindow", fonte)
        self.assertNotIn("SetLayeredWindowAttributes", fonte)


@unittest.skipUnless(sys.platform == "win32", "só Windows")
class TestMarca(unittest.TestCase):
    """O app se chama Scriva e usa o gato como logo/ícone."""

    def test_icone_e_logo_existem_e_carregam(self):
        import scriva

        self.assertEqual(scriva.CAMINHO_ICONE.name, "scriva.ico")
        self.assertTrue(scriva.CAMINHO_ICONE.exists())
        self.assertTrue(bool(scriva.icone_app(32)))
        self.assertTrue(bool(scriva.carregar_logo()))
        for nome in ("scriva-logo.jpg", "scriva-logo-88.png", "scriva-logo-256.png"):
            self.assertTrue((scriva.BASE / "logo" / nome).exists(), nome)

    def test_nome_scriva_na_interface(self):
        import inspect

        import scriva

        fonte = inspect.getsource(scriva)
        for texto in (
            "Scriva — ditado por voz",
            "Sair do Scriva",
            "ScrivaPrincipal",
            "ScrivaAnimacao",
            "ScrivaBandeja",
            "Scriva_Ditado_Leve",
            "X-Scriva-Token",
        ):
            self.assertIn(texto, fonte)
        self.assertNotIn('"SANPrincipal"', fonte)
        self.assertNotIn('"SANAnimacao"', fonte)


if __name__ == "__main__":
    unittest.main()
