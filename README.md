<p align="center">
  <img src="logo/scriva-logo-256.png" alt="Logo do Scriva: um gato branco de olhos azuis com uma coroa desenhada e um lápis na pata" width="180">
</p>

# Scriva — ditado por voz leve

Segure uma tecla, fale, solte: o texto aparece onde o cursor estiver,
em qualquer aplicativo. Tudo acontece **no seu computador** — nenhum
áudio vai para a internet. Feito para rodar leve no Galaxy Book Go
(Snapdragon ARM64, 4 GB de RAM), com as funcionalidades do Hex
(anomalyco/hex), sem o peso dele.

O nome é **Scriva** (de *scribere*, escrever). O logo é o gato de coroa
e lápis na pata: ele aparece no ícone da janela, ao lado do relógio, no
atalho da área de trabalho e no topo da janela do aplicativo.

## Como instalar (uma vez só)

1. Copie esta pasta (`Scriva`) para o computador (ex.: Documentos).
   Os modelos de voz e os binários do motor não vêm no Git: o
   `instalar.bat` baixa o que falta.
2. Clique duas vezes em **`instalar.bat`** e espere.
   Ele baixa sozinho, só nesta primeira vez: o Python embutido oficial
   (~10 MB, fica dentro da pasta — não mexe no sistema nem depende do
   "python" da Microsoft Store), o motor de voz
   [whisper.cpp](https://github.com/ggml-org/whisper.cpp) ARM64, o
   modelo de português (~57 MB) e, se faltar, o **Visual C++ oficial
   da Microsoft** (o motor de voz precisa dele — sem isso aparece o
   erro "MSVCP140.dll não foi encontrado"). Essa parte pode pedir
   permissão de administrador: é o instalador da própria Microsoft,
   clique em **Sim**.

   > **Motor compilado para o seu processador:** a pasta `whisper/` já
   > traz o whisper.cpp compilado para o Snapdragon 7c Gen 2 (ARMv8.2 +
   > dotprod). O binário ARM64 oficial do whisper.cpp trava neste
   > processador (erro 0xC000001D, instrução i8mm que ele não tem —
   > verificado aqui no seu PC). Não substitua os arquivos da pasta
   > `whisper/` pelos baixados do site do whisper.cpp. Se o motor
   > faltar, o instalador baixa a versão x64, que o Windows 11 roda por
   > emulação (funciona, mas transcreve mais devagar).
3. Pronto: aparecem os atalhos **Scriva** e **Scriva CLI** na área de
   trabalho, já com o ícone do gato.

> **Aviso de segurança do Windows:** o `instalar.bat` não tem assinatura
> digital, então o Controle de Aplicativo Inteligente pode bloqueá-lo
> na primeira vez. Nesse caso: botão direito no arquivo →
> **Propriedades** → marque **Desbloquear** → Aplicar → OK, e clique
> duas vezes de novo. É uma vez só. Depois de instalado, os atalhos
> abrem direto pelo Python assinado, sem passar por arquivo `.bat`.

## Como usar

1. Clique no atalho **Scriva**: abre a **janela do Scriva** — preta
   profunda, com cartões em vidro escuro, fios e acentos dourado
   champanhe. No topo ficam o logo do gato, o título e o estado
   (Pronto / Gravando…); abaixo, a instrução da tecla, as configurações
   (tecla, modo, idioma, modelo — mude e clique em **Salvar
   configurações**), o cartão **Animação de gravação**, os **Últimos
   ditados**, o **Diário** e o rodapé. Fechar a janela (X) só minimiza
   para perto do relógio; clique no ícone do gato lá para reabrir, botão
   direito nele (ou **Sair do Scriva** na janela) para encerrar de
   verdade. Se o Scriva já estiver aberto, clicar no atalho de novo só
   traz a janela de volta.
   - **Animação de gravação:** o interruptor **Mostrar animação**
     desligado remove a pílula da tela de vez (ela não aparece nem
     durante a gravação). O seletor **Posição na tela** tem 6 posições
     (superior/inferior × esquerda/centro/direita) e move a pílula de
     verdade, na hora. As duas preferências ficam salvas em
     `config.json` ao clicar em **Salvar configurações**.
   - **Últimos ditados:** cada linha tem a lixeira para excluir só aquele
     ditado; **Limpar tudo** pede confirmação (vira "Confirmar?") antes
     de apagar o histórico. Clique numa linha para copiar o texto;
     passe o mouse por cima e use a roda para ver os mais antigos.
   - **Diário:** escolha o dia no botão de data (Hoje, Ontem, …), dite
     (F2 com o cursor no campo) ou escreva como foi o seu dia e clique
     em **Salvar no diário**. As entradas ficam em `diario.json` na
     pasta do Scriva; as anteriores aparecem logo abaixo — clique numa
     para abrir e editar aquele dia.
   - **Rodapé:** **Minimizar para a bandeja** esconde a janela (o
     ícone continua junto ao relógio) e **Sair do Scriva** encerra.
2. Clique onde quer o texto (WhatsApp, Word, navegador…).
3. **Segure F9, fale, solte.** O texto cola sozinho. Enquanto grava,
   aparece uma pílula animada no topo da tela
   ("Gravando…", com uma bolinha que cresce com a sua voz; depois
   "Transcrevendo…", com uma onda que acompanha o que você falou).
   A animação é desenhada com GDI+ (antialias) e alpha por pixel, a
   ~60 quadros por segundo. Ela também aparece na reunião
   (F10). Para desligar: `"animacao": false` no `config.json`.
   - Prefere tocar? Ponha `"modo": "alternar"` no `config.json`:
     toque F9 para começar, toque de novo para colar.
   - **Ctrl+Alt+V** cola de novo o último ditado.
   - Diga "nova linha" / "novo parágrafo" para quebrar o texto.
4. **Reunião:** toque **F10** para gravar, toque de novo para parar.
   A transcrição com tempos fica em `reunioes/` (só o seu microfone —
   o som dos outros participantes não é gravado).
5. Para sair: botão **Sair do Scriva** na janela, ou clique com o botão
   direito no ícone perto do relógio.

## O que o Scriva faz (igual ao Hex)

| Funcionalidade do Hex | No Scriva |
|---|---|
| Segurar tecla e falar / tocar para ligar-desligar | ✅ `modo: segurar` ou `alternar` |
| Animação na tela enquanto grava | ✅ pílula "Gravando…" (`animacao`, desligável) |
| Janela do aplicativo (estado, ajustes, histórico) | ✅ abre ao iniciar; X minimiza p/ bandeja |
| Texto cola no cursor em qualquer app | ✅ |
| Ctrl+Alt+V recoloca o último ditado | ✅ |
| Histórico pesquisável, 7 dias | ✅ `historico.jsonl` + CLI (texto final, bruto, app, modelo) |
| Saída: substituições, limpezas, scripts próprios, por app | ✅ `config.json` (ver abaixo) |
| Reescrita opcional com OpenCode | ✅ desligada por padrão (`opencode_reescrever`) |
| Vocabulário (nomes que ele deve conhecer) | ✅ `vocabulario` no config |
| Escolha de modelo de voz | ✅ `scriva-cli modelo listar/baixar` (tiny→large-v3-turbo) |
| Reuniões gravadas e transcritas | ✅ F10, só microfone (ver diferenças) |
| Transcrever arquivo de áudio | ✅ `scriva-cli transcrever audio.mp3` |
| CLI (histórico, reuniões, status, config) | ✅ `scriva-cli …` |
| Estatísticas de ditado | ✅ `scriva-cli estatisticas` |
| MCP somente leitura p/ agentes | ✅ `scriva-cli mcp` |
| API local autenticada | ✅ opcional, desligada (`api_local` + `api_token`) |

### Diferenças honestas (o que o Scriva não faz)

Para continuar leve nos 4 GB, ficaram de fora os extras pesados do Hex:
**captura de tela, anotação desenhando na tela, gravação de tela e OCR**
(use a Ferramenta de Captura do Windows, Win+Shift+S); **áudio do sistema
nas reuniões** (o Scriva grava só o microfone, então numa chamada ele ouve
você, não os outros); **modelos Parakeet/Qwen/Cohere e transcrição
enquanto fala** (o Scriva usa Whisper quantizado: transcreve ao soltar a
tecla, em poucos segundos); e **atualização automática**
(para atualizar, substitua os arquivos `.py`).

## Configurações (janela do Scriva, ou `config.json` no Bloco de Notas)

Na janela dá para trocar tecla, modo, idioma e modelo e salvar.
O resto fica no `config.json` (o `config.example.json` do repositório é
só um exemplo com os padrões; copie para `config.json` ou use o que já
veio na pasta instalada):

- `"tecla"` / `"tecla_reuniao"`: `F1`–`F12`, `CTRL_DIREITO`,
  `ALT_DIREITO`, `SHIFT_DIREITO`, `CAPS`, `INSERT`, `SCROLL`, `PAUSE`.
- `"modo"`: `"segurar"` ou `"alternar"`.
- `"idioma"`: `"pt"`, `"en"`, `"auto"` (detecta) etc.
- `"modelo"`: padrão `modelos/ggml-base-q5_1.bin` (equilíbrio).
  `scriva-cli modelo baixar tiny` = mais leve/rápido, erra mais;
  `small` = mais qualidade, mais lento. Depois troque o caminho aqui.
- `"vocabulario"`: `["Carlos Evangelista", "Macapá"]` — nomes próprios.
- `"substituicoes"`: `{"scriva": "Scriva"}` — troca palavra inteira, sempre.
- `"limpezas"`: ligar/desligar marcadores `[música]`, comandos falados,
  vícios de linguagem, palavras repetidas e pontuação.
- `"scripts_saida"`: comandos seus que recebem o texto e devolvem outro
  (ex.: `["python", "meu_script.py"]`). Rodam com as suas permissões,
  sem isolamento — só ponha script em que você confia. O aplicativo em
  foco chega na variável de ambiente `SCRIVA_APP`.
- `"regras_por_app"`: substituições/scripts diferentes por programa,
  ex.: `{"notepad.exe": {"substituicoes": {"oi": "Olá"}}}`.
  Teste sem ditar: `scriva-cli testar "oi scriva" --app notepad.exe`
- `"animacao"`: `true` (padrão) mostra a pílula "Gravando…" na
  tela; `false` desliga (fica só o som e o ícone perto do relógio).
- `"posicao_animacao"`: onde a pílula aparece — `"superior-esquerda"`,
  `"superior-centro"`, `"superior-direita"`, `"inferior-esquerda"`,
  `"inferior-centro"` (padrão) ou `"inferior-direita"`.
- `"historico_dias"`: 7 (padrão), 0 = para sempre, -1 = não guardar.
- `"colar_automatico": false` deixa o texto só para colar com Ctrl+V.
- `"threads"`: núcleos na transcrição (padrão 4).

Tecla/modo/idioma/modelo salvos pela janela valem na hora. Para o
resto do `config.json`, feche e abra o Scriva depois de mudar.
`"janela_ao_abrir": false` faz o Scriva abrir direto na bandeja, sem janela.

## Linha de comando (`scriva-cli`)

```
scriva-cli historico --grep reunião --desde 7d [--app notepad] [--json] [--bruto]
scriva-cli estatisticas
scriva-cli transcrever audio.mp3        (WAV/MP3/FLAC/OGG; outros via ffmpeg, se houver)
scriva-cli reunioes listar | mostrar ultima | buscar palavra
scriva-cli modelo listar | baixar small
scriva-cli testar "texto" --app notepad.exe
scriva-cli status | config | mcp
```

A API local (quando ligada em `config.json` com `api_local` e
`api_token`) usa o cabeçalho `X-Scriva-Token`.

## Logo e ícone

- `scriva.ico` — ícone do aplicativo (16 a 256 px; janela, bandeja e atalhos).
- `logo/scriva-logo.jpg` — arte original do gato (1254 × 1254).
- `logo/scriva-logo-256.png`, `logo/scriva-logo-512.png` — versões para tela e documentação.
- `logo/scriva-logo-88.png` — versão pequena usada no topo da janela.

## Testes

```
python\python.exe testes\test_scriva.py
```

Os testes cobrem limpeza de texto, configuração, histórico, saída por
app, protótipos Win32, nível do microfone, o nome/ícone/logo do Scriva,
a animação de gravação (antialias, raio fracionário, onda fluida,
quadro inteiro e taxa de quadros) e a repaginação premium (posição da
pílula nas 6 posições, persistência de animação/posição, excluir e
limpar histórico, diário em arquivo local, datas em português, textos e
pintura da janela).

Testes de interface com evidência visual (gravam capturas em
`evidencias/`):

```
python\python.exe testes\teste_interface.py    (janela, pílula em 3 posições, excluir, diário, persistência)
python\python.exe testes\teste_listas_reais.py  (combos Tecla/Modo/Idioma/Modelo com mouse de verdade)
python\python.exe testes\teste_real_motor.py   (F2/F10/Ctrl+Alt+V com o Parakeet real e fala sintética)
```

- `scriva_ui.py` — kit de pintura (GDI+ para formas, GDI para texto).
- `testes\teste_interface.py` e `testes\teste_real_motor.py` — roteiros
  que rodam o app numa pasta descartável e salvam as capturas em
  `evidencias/` (janela nova, pílula em várias posições, exclusão de
  ditado, diário salvo, persistência ao reabrir).

## Requisitos e peso

- Windows 10/11 (ARM64 ou x64), microfone, ~150 MB livres em disco.
- Permissão de microfone: Configurações → Privacidade e segurança →
  Microfone → permitir aplicativos da área de trabalho.

## Problemas comuns

- **Nada acontece ao segurar F9** — o Scriva está aberto? Veja o ícone
  do gato perto do relógio. Alguns notebooks exigem Fn+F9; troque a
  tecla no `config.json` (ex.: `CTRL_DIREITO`).
- **Texto errado** — fale mais devagar/perto do microfone, ponha os
  nomes no `vocabulario` ou use o modelo `small`.
- **Não cola em algum programa** — clique no campo de texto antes;
  programa aberto como administrador só aceita colar de outro
  administrador.
- **Instalador falhou** — precisa de internet na primeira vez; rode o
  `instalar.bat` de novo, ele continua de onde parou.
- **A transcrição trava ou dá erro 0xC000001D** — o motor de voz não é
  o compilado para o seu Snapdragon (o oficial usa uma instrução que o
  7c Gen 2 não tem). Copie de novo a pasta `whisper/` inteira do Scriva
  por cima e tente outra vez; não baixe o motor do site do whisper.cpp.
- **"MSVCP140.dll não foi encontrado"** — falta o Visual C++ da
  Microsoft. Rode o `instalar.bat` de novo e aceite a permissão de
  administrador quando ele pedir; ele instala o componente oficial.
- **Windows bloqueou o instalador** — botão direito no `instalar.bat`
  → Propriedades → **Desbloquear** → Aplicar → OK (uma vez só; ver o
  aviso na instalação).

---

Repositório: <https://github.com/jsans04/Scriva> · antes chamado SAN.
