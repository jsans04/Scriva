"""Núcleo puro do Scriva (sem Windows): config, limpeza, saída, histórico,
reuniões e busca. Testável em qualquer sistema. Implementação original,
inspirada no comportamento do Hex (anomalyco/hex, MIT)."""

import json
import os
import re
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

PADRAO = {
    "tecla": "F9",  # ditado
    "modo": "segurar",  # "segurar" ou "alternar" (tocar p/ ligar/desligar)
    "tecla_reuniao": "F10",  # tocar p/ gravar reunião (só microfone)
    "idioma": "pt",  # "auto" detecta
    "modelo": "modelos/ggml-base-q5_1.bin",
    "threads": 4,
    "colar_automatico": True,
    "restaurar_area_transferencia": True,
    "historico": True,
    "historico_dias": 7,  # 0 = para sempre, -1 = não guardar
    "max_segundos": 120,
    "som": True,
    "animacao": True,  # janelinha "Gravando…" na tela (false desliga)
    "posicao_animacao": "inferior-centro",  # onde a pílula aparece na tela
    "janela_ao_abrir": True,  # mostra a janela principal ao abrir o Scriva
    "vocabulario": [],  # nomes que o Scriva deve conhecer
    "substituicoes": {},  # {"scriva": "Scriva", ...} palavra inteira
    "limpezas": {
        "marcadores": True,
        "comandos_falados": True,
        "vicios": False,
        "repetidas": True,
        "pontuacao": True,
    },
    "scripts_saida": [],  # comandos: recebem texto no stdin, devolvem no stdout
    "regras_por_app": {},  # {"notepad.exe": {"substituicoes": {...}, "scripts_saida": [...]}}
    "opencode_reescrever": False,  # opcional, desligado (pesa/depende do OpenCode)
    "opencode_comando": "opencode",
    "api_local": False,  # API HTTP local autenticada (desligada)
    "api_porta": 8765,
    "api_token": "",
}

TECLAS = {
    **{f"F{i}": 0x6F + i for i in range(1, 13)},
    "CTRL_DIREITO": 0xA3,
    "ALT_DIREITO": 0xA5,
    "SHIFT_DIREITO": 0xA1,
    "CAPS": 0x14,
    "INSERT": 0x2D,
    "SCROLL": 0x91,
    "PAUSE": 0x13,
}

MODELOS = {  # nome -> (arquivo, MB aprox.) baixáveis do Hugging Face
    "tiny": ("ggml-tiny-q5_1.bin", 31),
    "base": ("ggml-base-q5_1.bin", 57),
    "small": ("ggml-small-q5_1.bin", 181),
    "medium": ("ggml-medium-q5_0.bin", 514),
    "large-v3-turbo": ("ggml-large-v3-turbo-q5_0.bin", 547),
}

_LIXO = [
    r"\[(?:música|musica|risos|aplausos|silêncio|silencio|inaudível|inaudivel)[^\]]*\]",
    r"\((?:música|musica|risos|aplausos|silêncio|silencio)[^)]*\)",
    r"^\s*[-–—]\s*",
]
_COMANDOS = [
    (r"\bnovo parágrafo\b|\bnovo paragrafo\b", "\n\n"),
    (r"\bnova linha\b|\bquebra de linha\b", "\n"),
]
_VICIOS = r"\b(?:éé+|hmm+|uhm+|tipo assim|né)\b[,\s]*"


def limpar_texto(texto, limpezas=None):
    if not texto:
        return ""
    lim = dict(PADRAO["limpezas"])
    lim.update(limpezas or {})
    t = texto.replace("\r\n", "\n")
    if lim.get("marcadores"):
        for p in _LIXO:
            t = re.sub(p, " ", t, flags=re.I)
    if lim.get("comandos_falados"):
        for p, troca in _COMANDOS:
            t = re.sub(p, troca, t, flags=re.I)
    if lim.get("vicios"):
        t = re.sub(_VICIOS, "", t, flags=re.I)
    if lim.get("repetidas"):
        t = re.sub(r"\b(\w+)(\s+\1\b)+", r"\1", t, flags=re.I)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r" *\n *", "\n", t)
    if lim.get("pontuacao"):
        t = re.sub(r"\s+([,.;:!?%])", r"\1", t)
        t = re.sub(
            r"([.!?])\s+([a-zà-ÿ])", lambda m: m.group(1) + " " + m.group(2).upper(), t
        )
    t = t.strip()
    return t[:1].upper() + t[1:] if t[:1].islower() else t


def aplicar_substituicoes(texto, substituicoes):
    for de, para in (substituicoes or {}).items():
        if de:
            texto = re.sub(
                rf"(?<!\w){re.escape(de)}(?!\w)", str(para), texto, flags=re.I
            )
    return texto


def regras_do_app(cfg, app):
    """Mescla regras gerais com as do app em foco (nome do .exe ou título)."""
    regras = {
        "substituicoes": dict(cfg.get("substituicoes") or {}),
        "scripts_saida": list(cfg.get("scripts_saida") or []),
        "limpezas": dict(cfg.get("limpezas") or {}),
    }
    alvo = (app or "").lower()
    for nome, extra in (cfg.get("regras_por_app") or {}).items():
        if nome.lower() in alvo and isinstance(extra, dict):
            regras["substituicoes"].update(extra.get("substituicoes") or {})
            regras["scripts_saida"] += list(extra.get("scripts_saida") or [])
            regras["limpezas"].update(extra.get("limpezas") or {})
    return regras


def rodar_scripts(texto, scripts, app="", timeout=15):
    """Scripts do usuário: stdin=texto, stdout=novo texto. Falha mantém o texto.
    ATENÇÃO: rodam com as permissões do usuário, sem isolamento (igual ao Hex)."""
    for cmd in scripts or []:
        try:
            env = dict(os.environ, SCRIVA_APP=app or "")
            r = subprocess.run(
                cmd,
                shell=isinstance(cmd, str),
                input=texto,
                capture_output=True,
                text=True,
                timeout=timeout,
                env=env,
                encoding="utf-8",
                errors="replace",
            )
            if r.returncode == 0 and r.stdout.strip():
                texto = r.stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            pass
    return texto


def processar_saida(bruto, cfg, app="", rodar_externos=True):
    """Pipeline de saída do Scriva: limpeza -> substituições -> scripts -> OpenCode."""
    regras = regras_do_app(cfg, app)
    texto = limpar_texto(bruto, regras["limpezas"])
    texto = aplicar_substituicoes(texto, regras["substituicoes"])
    if rodar_externos and texto:
        texto = rodar_scripts(texto, regras["scripts_saida"], app)
        if cfg.get("opencode_reescrever"):
            texto = _reescrever_opencode(texto, cfg)
    return texto


def _reescrever_opencode(texto, cfg):
    try:
        prompt = (
            "Reescreva o ditado abaixo corrigindo pontuação e clareza, "
            "sem mudar o sentido. Responda só com o texto final:\n" + texto
        )
        r = subprocess.run(
            [cfg.get("opencode_comando") or "opencode", "run", prompt],
            capture_output=True,
            text=True,
            timeout=60,
            encoding="utf-8",
            errors="replace",
        )
        saida = (r.stdout or "").strip()
        return saida if r.returncode == 0 and saida else texto
    except (OSError, subprocess.TimeoutExpired):
        return texto


POSICOES = (
    "superior-esquerda",
    "superior-centro",
    "superior-direita",
    "inferior-esquerda",
    "inferior-centro",
    "inferior-direita",
)  # 6 posições da pílula de gravação (linha x coluna)


def posicao_pilula(posicao, largura, altura, area, margem=24):
    """Canto superior esquerdo da pílula dentro da área útil da tela.
    area = (esquerda, topo, direita, base)."""
    esq, topo, dir_, base = area
    partes = str(posicao or "").split("-")
    if len(partes) != 2 or posicao not in POSICOES:
        partes = PADRAO["posicao_animacao"].split("-")
    linha, coluna = partes
    x = {
        "esquerda": esq + margem,
        "centro": esq + (dir_ - esq - largura) // 2,
        "direita": dir_ - largura - margem,
    }[coluna]
    y = {
        "superior": topo + margem,
        "inferior": base - altura - margem,
    }[linha]
    return int(x), int(y)


MESES = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)


def data_por_extenso(dia):
    """date/datetime -> '29 de dezembro de 2026'."""
    return f"{dia.day} de {MESES[dia.month - 1]} de {dia.year}"


def rotulo_dia(dia, hoje=None):
    """Rótulo curto do seletor de data do diário."""
    hoje = hoje or datetime.now()
    hoje = hoje.date() if hasattr(hoje, "date") else hoje
    dia = dia.date() if hasattr(dia, "date") else dia
    if dia == hoje:
        return f"Hoje, {dia.day} de {MESES[dia.month - 1]}"
    if (hoje - dia).days == 1:
        return f"Ontem, {dia.day} de {MESES[dia.month - 1]}"
    if dia.year == hoje.year:
        return f"{dia.day} de {MESES[dia.month - 1]}"
    return f"{dia.day} de {MESES[dia.month - 1]} de {dia.year}"


def nome_modelo(caminho):
    """Nome amigável do modelo de voz para a janela."""
    nome = Path(str(caminho or "")).name.lower()
    if "parakeet" in nome:
        return "Parakeet TDT 0.6B"
    if "qwen3-asr" in nome or "qwen3_asr" in nome:
        return "Qwen3-ASR 0.6B"
    if "large-v3-turbo" in nome:
        return "Whisper Large v3 Turbo"
    for tam in ("tiny", "base", "small", "medium"):
        if f"ggml-{tam}" in nome:
            return f"Whisper {tam.capitalize()}"
    return Path(str(caminho or "")).stem or "Modelo"


def carregar_config(caminho):
    cfg = dict(PADRAO)
    try:
        dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
        if isinstance(dados, dict):
            cfg.update({k: v for k, v in dados.items() if k in PADRAO})
    except (OSError, ValueError):
        pass
    for chave in ("tecla", "tecla_reuniao"):
        cfg[chave] = str(cfg[chave]).upper()
        if cfg[chave] not in TECLAS:
            cfg[chave] = PADRAO[chave]
    cfg["modo"] = (
        "alternar" if str(cfg["modo"]).lower().startswith("alt") else "segurar"
    )
    cfg["threads"] = max(1, min(8, int(cfg["threads"] or 4)))
    cfg["max_segundos"] = max(5, min(3600, int(cfg["max_segundos"] or 120)))
    cfg["historico_dias"] = int(cfg["historico_dias"])
    if not isinstance(cfg["vocabulario"], list):
        cfg["vocabulario"] = []
    cfg["animacao"] = bool(cfg["animacao"])
    if cfg["posicao_animacao"] not in POSICOES:
        cfg["posicao_animacao"] = PADRAO["posicao_animacao"]
    return cfg


def salvar_config(caminho, cfg):
    """Grava só as chaves conhecidas, legível, sem apagar o resto à toa."""
    dados = {k: cfg.get(k, PADRAO[k]) for k in PADRAO}
    Path(caminho).write_text(
        json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return dados


def mensagem_erro_whisper(codigo, stderr=""):
    """Traduz a falha do motor de voz (ex.: MSVCP140.dll faltando)."""
    texto = (stderr or "").lower()
    # 0xC000001D = STATUS_ILLEGAL_INSTRUCTION: binário oficial ARM64 do
    # whisper.cpp usa i8mm, que o Snapdragon 7c Gen 2 não tem.
    if codigo in (-1073741795, 3221225501):
        return (
            "Este motor de voz usa uma instrução que o seu processador "
            "não tem. O Scriva traz o motor compilado para o Snapdragon "
            "(pasta whisper); não substitua pelos arquivos baixados do "
            "site do whisper.cpp antes de conferir."
        )
    # 0xC0000135 = STATUS_DLL_NOT_FOUND (com sinal, vira negativo no Python)
    if codigo in (-1073741515, 3221225781) or any(
        d in texto for d in ("msvcp140", "vcruntime140", "dll")
    ):
        return (
            "Falta um componente da Microsoft (Visual C++) que o motor "
            "de voz precisa. Rode o instalar.bat de novo — ele instala "
            "esse componente oficial da Microsoft — e tente outra vez."
        )
    detalhe = (stderr or "").strip()[-300:]
    return f"Erro na transcrição{f': {detalhe}' if detalhe else '.'}"


def comando_whisper(
    exe, modelo, arquivo, idioma, threads, vocabulario=None, timestamps=False
):
    cmd = [
        exe,
        "-m",
        modelo,
        "-f",
        arquivo,
        "-l",
        idioma or "auto",
        "-t",
        str(threads),
        "--beam-size",
        "5",
        "--best-of",
        "5",
        "-np",
    ]
    if not timestamps:
        cmd += ["--no-timestamps", "-nt"]
    if vocabulario:
        cmd += ["--prompt", ", ".join(str(v) for v in vocabulario)[:400]]
    return cmd


def comando_parakeet(exe, modelo, arquivo, threads, segmentos=False):
    """Parakeet TDT v3: detecta o idioma sozinho (sem -l) e já pontua.
    A transcrição sai só no stdout; o resto vai para o stderr."""
    cmd = [exe, "-m", modelo, "-f", arquivo, "-t", str(threads)]
    cmd += ["--print-segments"] if segmentos else ["-np"]
    return cmd


def segmentos_parakeet(stderr):
    """Converte 'Segment 0: [0 -> 1101] \"texto\"' (unidades de 10 ms, do
    stderr do parakeet-cli) em linhas com tempo, p/ as reuniões."""
    saida = []
    for linha in (stderr or "").splitlines():
        m = re.match(r'Segment \d+: \[(\d+) -> (\d+)\] "(.*)"\s*$', linha.strip())
        if m:
            t0, t1, texto = int(m.group(1)), int(m.group(2)), m.group(3)
            saida.append(f"[{t0 / 100:8.2f} -> {t1 / 100:8.2f}] {texto}")
    return "\n".join(saida)


# ------------------------------------------------------------------ histórico
def _arquivo_historico(base):
    return Path(base) / "historico.jsonl"


def registrar_historico(
    caminho, texto, quando=None, bruto="", app="", modelo="", segundos=0
):
    """Compatível com a v1 (historico.txt) e com o novo historico.jsonl."""
    quando = quando or datetime.now()
    caminho = Path(caminho)
    if caminho.suffix == ".jsonl":
        entrada = {
            "quando": quando.isoformat(timespec="seconds"),
            "texto": texto,
            "bruto": bruto or texto,
            "app": app,
            "modelo": modelo,
            "segundos": round(float(segundos), 1),
        }
        with open(caminho, "a", encoding="utf-8") as f:
            f.write(json.dumps(entrada, ensure_ascii=False) + "\n")
        return entrada
    with open(caminho, "a", encoding="utf-8") as f:
        f.write(f"[{quando:%Y-%m-%d %H:%M:%S}] {texto}\n")


def ler_historico(base):
    arq = _arquivo_historico(base)
    entradas = []
    try:
        for linha in arq.read_text(encoding="utf-8").splitlines():
            try:
                entradas.append(json.loads(linha))
            except ValueError:
                pass
    except OSError:
        pass
    return entradas


def podar_historico(base, dias, agora=None):
    if dias <= 0:  # 0 = para sempre; -1 = não guardar (nada a podar)
        return 0
    agora = agora or datetime.now()
    limite = agora - timedelta(days=dias)
    entradas = ler_historico(base)
    mantidas = []
    for e in entradas:
        try:
            if datetime.fromisoformat(e["quando"]) >= limite:
                mantidas.append(e)
        except (KeyError, ValueError):
            mantidas.append(e)
    if len(mantidas) != len(entradas):
        _arquivo_historico(base).write_text(
            "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in mantidas),
            encoding="utf-8",
        )
    return len(entradas) - len(mantidas)


def _quando_desde(valor, agora=None):
    agora = agora or datetime.now()
    if not valor:
        return None
    m = re.fullmatch(r"(\d+)([hdw])", str(valor).lower())
    if m:
        n = int(m.group(1))
        return (
            agora
            - {
                "h": timedelta(hours=n),
                "d": timedelta(days=n),
                "w": timedelta(weeks=n),
            }[m.group(2)]
        )
    if valor == "hoje":
        return agora.replace(hour=0, minute=0, second=0, microsecond=0)
    try:
        return datetime.fromisoformat(str(valor))
    except ValueError:
        return None


def buscar_historico(base, grep="", app="", desde="", limite=50, agora=None):
    inicio = _quando_desde(desde, agora)
    achadas = []
    for e in reversed(ler_historico(base)):
        if inicio:
            try:
                if datetime.fromisoformat(e["quando"]) < inicio:
                    continue
            except (KeyError, ValueError):
                pass
        if app and app.lower() not in (e.get("app") or "").lower():
            continue
        if (
            grep
            and grep.lower()
            not in ((e.get("texto") or "") + " " + (e.get("bruto") or "")).lower()
        ):
            continue
        achadas.append(e)
        if len(achadas) >= limite:
            break
    return achadas


def estatisticas_historico(base, desde=""):
    entradas = buscar_historico(base, desde=desde, limite=100000)
    palavras = sum(len((e.get("texto") or "").split()) for e in entradas)
    segundos = sum(float(e.get("segundos") or 0) for e in entradas)
    return {
        "ditados": len(entradas),
        "palavras": palavras,
        "segundos_falados": round(segundos),
        "palavras_por_minuto": round(palavras / (segundos / 60)) if segundos else 0,
    }


def _gravar_historico(base, entradas):
    arq = _arquivo_historico(base)
    texto = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entradas)
    tmp = arq.with_suffix(".jsonl.tmp")
    tmp.write_text(texto, encoding="utf-8")
    os.replace(tmp, arq)


def excluir_historico(base, indice):
    """Exclui a entrada de índice 'indice' (ordem do arquivo, 0 = mais antiga)."""
    entradas = ler_historico(base)
    try:
        indice = int(indice)
    except (TypeError, ValueError):
        return False
    if not 0 <= indice < len(entradas):
        return False
    del entradas[indice]
    _gravar_historico(base, entradas)
    return True


def limpar_historico(base):
    """Apaga todos os ditados do histórico; devolve quantos havia."""
    entradas = ler_historico(base)
    _gravar_historico(base, [])
    return len(entradas)


# -------------------------------------------------------------------- diário
def _arquivo_diario(base):
    return Path(base) / "diario.json"


def ler_diario(base):
    """{'AAAA-MM-DD': {'texto': '...', 'atualizado': 'iso'}}"""
    try:
        dados = json.loads(Path(_arquivo_diario(base)).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(dados, dict):
        return {}
    saida = {}
    for data, item in dados.items():
        if isinstance(item, dict) and str(item.get("texto") or "").strip():
            saida[str(data)[:10]] = {
                "texto": str(item["texto"]).strip(),
                "atualizado": str(item.get("atualizado") or ""),
            }
        elif isinstance(item, str) and item.strip():
            saida[str(data)[:10]] = {"texto": item.strip(), "atualizado": ""}
    return saida


def salvar_diario(base, data, texto, agora=None):
    """Grava (ou atualiza) a entrada do dia em diario.json. Texto vazio remove
    a entrada e devolve None."""
    try:
        data = datetime.fromisoformat(str(data)).strftime("%Y-%m-%d")
    except ValueError:
        raise ValueError("data inválida do diário")
    diario = ler_diario(base)
    texto = (texto or "").replace("\r\n", "\n").strip()
    if not texto:
        diario.pop(data, None)
        entrada = None
    else:
        agora = agora or datetime.now()
        entrada = {
            "texto": texto,
            "atualizado": agora.isoformat(timespec="seconds"),
        }
        diario[data] = entrada
    arq = _arquivo_diario(base)
    tmp = arq.with_suffix(".json.tmp")
    tmp.write_text(
        json.dumps(diario, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp, arq)
    return entrada


def entradas_diario(base, antes_de=None, limite=60):
    """Entradas do diário da mais recente para a mais antiga.
    antes_de (AAAA-MM-DD) limita às datas anteriores a ela."""
    diario = ler_diario(base)
    chaves = sorted(diario, reverse=True)
    if antes_de:
        chaves = [k for k in chaves if k < str(antes_de)[:10]]
    return [(k, diario[k]) for k in chaves[: max(0, int(limite))]]


# ------------------------------------------------------------------ reuniões
def listar_reunioes(base):
    pasta = Path(base) / "reunioes"
    if not pasta.exists():
        return []
    return sorted((p for p in pasta.glob("*.md")), reverse=True)


def buscar_reunioes(base, termo):
    achadas = []
    for p in listar_reunioes(base):
        try:
            texto = p.read_text(encoding="utf-8")
        except OSError:
            continue
        if termo.lower() in texto.lower():
            trecho = next(
                (l for l in texto.splitlines() if termo.lower() in l.lower()), ""
            )
            achadas.append({"arquivo": p.name, "trecho": trecho.strip()})
    return achadas
