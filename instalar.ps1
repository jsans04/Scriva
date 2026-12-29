# Instalador do Scriva - baixa so o necessario, uma unica vez, sem presumir
# nada instalado (o "python" do PATH pode ser so o atalho da Microsoft Store):
#   1) Python embutido oficial (ARM64/x64) dentro da pasta .\python
#   2) whisper.cpp ARM64/x64               3) modelo base q5_1 (~57 MB)
#   4) Visual C++ oficial da Microsoft (o whisper precisa do MSVCP140.dll)
# Atalhos apontam direto para o Python assinado (sem .bat no caminho).
# Tudo fica registrado em instalar.log, inclusive erros.
# (ASCII puro de proposito: o PowerShell 5.1 le .ps1 sem BOM como ANSI
#  e acentos/travessoes podem quebrar a leitura do script.)
$ErrorActionPreference = 'Stop'
$base = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $base
$log = Join-Path $base 'instalar.log'
try { Start-Transcript -Path $log -Append | Out-Null } catch { }
$avisos = @()

function Etapa($nome, $bloco, $critica) {
    try {
        & $bloco
        return $true
    } catch {
        $msg = "ERRO na etapa '$nome': " + ($_ | Out-String)
        Write-Host $msg -ForegroundColor Red
        if ($critica) { throw }
        $script:avisos += $nome
        return $false
    }
}

try {
Write-Host "=== Instalando o Scriva (ditado por voz leve) ===" -ForegroundColor Cyan
Write-Host "Registro desta instalacao: $log"
$arch = $env:PROCESSOR_ARCHITECTURE

# 1) Python embutido (nao instala nada no sistema, nao usa o PATH)
Etapa 'Python embutido' {
    if (-not (Test-Path 'python\python.exe')) {
        $pyArch = if ($arch -eq 'ARM64') { 'arm64' } else { 'amd64' }
        $pyUrl = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-$pyArch.zip"
        Write-Host "Baixando o Python embutido ($pyArch, ~10 MB)..."
        Invoke-WebRequest $pyUrl -OutFile 'python.zip' -UseBasicParsing
        Expand-Archive 'python.zip' -DestinationPath 'python' -Force
        Remove-Item 'python.zip' -ErrorAction SilentlyContinue
        # deixa o Python embutido enxergar a pasta do Scriva (scriva_core.py)
        $pth = Get-ChildItem 'python\python*._pth' | Select-Object -First 1
        if ($pth -and -not (Select-String -Path $pth.FullName -SimpleMatch '..' -Quiet)) {
            Add-Content $pth.FullName '..'
        }
    }
    & '.\python\python.exe' --version
    Write-Host "Python: OK (embutido, na pasta do Scriva)"
} $true | Out-Null

# 2) whisper.cpp. A pasta whisper/ do Scriva ja traz o motor compilado para
#    ARMv8.2+dotprod (Snapdragon 7c Gen 2): o binario ARM64 oficial do
#    whisper.cpp usa a instrucao i8mm, que esse processador nao tem, e
#    trava com erro 0xC000001D (verificado neste PC). Se o motor faltar,
#    baixe o x64: o Windows 11 roda ele por emulacao (mais lento, mas
#    funciona em qualquer ARM64) em vez do ARM64 oficial que trava aqui.
Etapa 'Motor de voz (whisper.cpp)' {
    New-Item -ItemType Directory -Force whisper, modelos | Out-Null
    if (-not (Test-Path 'whisper\whisper-cli.exe')) {
        $asset = 'whisper-bin-x64.zip'
        if ($arch -eq 'ARM64') {
            Write-Host "Motor nativo nao encontrado na pasta: baixando o x64 (roda por emulacao neste ARM64; mais lento que o motor que ja vem na pasta whisper do Scriva)."
        }
        Write-Host "Baixando o motor de voz ($asset)..."
        # versao fixa com binario ARM64 (as releases v1.9.x nao trazem
        # esse asset e a API do GitHub tem limite de consultas)
        $url = "https://github.com/ggml-org/whisper.cpp/releases/download/b5907/$asset"
        Invoke-WebRequest $url -OutFile 'whisper.zip' -UseBasicParsing
        Expand-Archive 'whisper.zip' -DestinationPath 'whisper_tmp' -Force
        Get-ChildItem 'whisper_tmp' -Recurse -Include '*.exe', '*.dll' | ForEach-Object {
            Copy-Item $_.FullName "whisper\$($_.Name)" -Force }
        Remove-Item 'whisper.zip', 'whisper_tmp' -Recurse -Force -ErrorAction SilentlyContinue
    }
    Write-Host "Motor de voz: OK"
} $true | Out-Null

# 3) Modelo pequeno em portugues (base quantizado, ~57 MB)
Etapa 'Modelo de voz' {
    New-Item -ItemType Directory -Force modelos | Out-Null
    $modelo = 'modelos\ggml-base-q5_1.bin'
    if (-not (Test-Path $modelo) -or (Get-Item $modelo).Length -lt 1000000) {
        Write-Host "Baixando o modelo de voz em portugues (~57 MB, so desta vez)..."
        Invoke-WebRequest 'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base-q5_1.bin' -OutFile $modelo -UseBasicParsing
    }
    Write-Host "Modelo: OK"
} $true | Out-Null

# 4) Visual C++ da Microsoft (MSVCP140.dll / VCRUNTIME140.dll)
# O whisper-cli.exe depende dele; sem isso o Windows mostra
# "MSVCP140.dll nao foi encontrado". Baixamos o redistribuivel oficial
# assinado da Microsoft (aka.ms) e instalamos - pode pedir permissao
# de administrador (UAC): e o instalador da propria Microsoft.
# Se falhar, NAO derruba o instalador: avisa e segue para os atalhos.
Etapa 'Visual C++ da Microsoft' {
    $sys32 = Join-Path $env:SystemRoot 'System32'
    if ((Test-Path (Join-Path $sys32 'msvcp140.dll')) -and
        (Test-Path (Join-Path $sys32 'vcruntime140.dll'))) {
        Write-Host "Visual C++ da Microsoft: OK (ja estava instalado)"
    } else {
        $vcArch = if ($arch -eq 'ARM64') { 'arm64' } else { 'x64' }
        $vcUrl = "https://aka.ms/vs/17/release/vc_redist.$vcArch.exe"
        Write-Host "Baixando o Visual C++ oficial da Microsoft ($vcArch)..."
        Invoke-WebRequest $vcUrl -OutFile 'vc_redist.exe' -UseBasicParsing
        # tira a marca "baixado da internet" para o Windows nao barrar
        # a execucao do instalador assinado da Microsoft
        Unblock-File '.\vc_redist.exe' -ErrorAction SilentlyContinue
        Write-Host "Instalando o Visual C++... Se o Windows pedir permissao" -ForegroundColor Yellow
        Write-Host "(janela de administrador), clique em Sim - e da Microsoft." -ForegroundColor Yellow
        $proc = $null
        try {
            $proc = Start-Process '.\vc_redist.exe' -Wait -PassThru `
                -ArgumentList '/install', '/quiet', '/norestart'
        } catch {
            # sem elevacao o instalador da Microsoft nao roda: tenta
            # de novo pedindo a permissao de administrador (UAC)
            Write-Host "Tentando de novo com permissao de administrador..."
            $proc = Start-Process '.\vc_redist.exe' -Wait -PassThru -Verb RunAs `
                -ArgumentList '/install', '/quiet', '/norestart'
        }
        Remove-Item 'vc_redist.exe' -ErrorAction SilentlyContinue
        # 0 = ok, 1638 = ja havia versao mais nova, 3010 = ok (reiniciar depois)
        $codigosOk = @(0, 1638, 3010)
        if (($codigosOk -contains $proc.ExitCode) -and
            (Test-Path (Join-Path $sys32 'msvcp140.dll'))) {
            Write-Host "Visual C++ da Microsoft: OK"
            if ($proc.ExitCode -eq 3010) {
                Write-Host "Ele pediu reiniciar o computador depois; pode reiniciar quando quiser." -ForegroundColor Yellow
            }
        } else {
            throw "o instalador do Visual C++ terminou com codigo $($proc.ExitCode) e o MSVCP140.dll continua faltando. Rode o instalar.bat de novo e aceite a permissao de administrador."
        }
    }
} $false | Out-Null

# 5) Atalhos na area de trabalho, direto no Python assinado
# (pythonw.exe/python.exe sao assinados pela Python Software Foundation;
# assim abrir o Scriva nao passa por .bat sem assinatura, que o Controle
# de Aplicativo Inteligente costuma bloquear. Os .bat ficam so de reserva.)
Etapa 'Atalhos na area de trabalho' {
    $ws = New-Object -ComObject WScript.Shell
    $atalho = $ws.CreateShortcut("$([Environment]::GetFolderPath('Desktop'))\Scriva.lnk")
    $atalho.TargetPath = "$base\python\pythonw.exe"
    $atalho.Arguments = "`"$base\scriva.py`""
    $atalho.WorkingDirectory = $base
    $atalho.Description = 'Scriva - segure F9, fale e solte para colar'
    $atalho.IconLocation = "$base\scriva.ico"
    $atalho.Save()
    $atalho = $ws.CreateShortcut("$([Environment]::GetFolderPath('Desktop'))\Scriva CLI.lnk")
    $atalho.TargetPath = "$base\python\python.exe"
    # -i mantem a janela aberta p/ digitar comandos (ex.: historico)
    $atalho.Arguments = "-i `"$base\scriva.py`" status"
    $atalho.WorkingDirectory = $base
    $atalho.Description = 'Scriva - historico, transcrever arquivo, reunioes'
    $atalho.IconLocation = "$base\scriva.ico"
    $atalho.Save()
    Write-Host "Atalhos: OK"
} $false | Out-Null

Etapa 'Atalhos no menu Iniciar' {
    # tambem no Iniciar: aparece em Todos os aplicativos, na busca e pode ser
    # fixado com o botao direito > Fixar em Iniciar
    $ws = New-Object -ComObject WScript.Shell
    $iniciar = [Environment]::GetFolderPath('Programs')
    $atalho = $ws.CreateShortcut("$iniciar\Scriva.lnk")
    $atalho.TargetPath = "$base\python\pythonw.exe"
    $atalho.Arguments = "`"$base\scriva.py`""
    $atalho.WorkingDirectory = $base
    $atalho.Description = 'Scriva - ditado por voz: toque F2, fale e o texto aparece onde o cursor estiver'
    $atalho.IconLocation = "$base\scriva.ico"
    $atalho.Save()
    $atalho = $ws.CreateShortcut("$iniciar\Scriva CLI.lnk")
    $atalho.TargetPath = "$base\python\python.exe"
    $atalho.Arguments = "-i `"$base\scriva.py`" status"
    $atalho.WorkingDirectory = $base
    $atalho.Description = 'Scriva CLI - historico, transcrever arquivo, reunioes'
    $atalho.IconLocation = "$base\scriva.ico"
    $atalho.Save()
    Write-Host "Iniciar: OK"
} $false | Out-Null

Write-Host ""
if ($avisos.Count -gt 0) {
    Write-Host "Instalacao terminou COM AVISOS nas etapas: $($avisos -join ', ')" -ForegroundColor Yellow
    Write-Host "Veja os detalhes em instalar.log, na pasta do Scriva." -ForegroundColor Yellow
    Write-Host "Se foi o Visual C++, rode o instalar.bat de novo e aceite a permissao." -ForegroundColor Yellow
} else {
    Write-Host "Pronto! Clique no atalho Scriva na area de trabalho." -ForegroundColor Green
}
Write-Host "Uso: clique onde quer o texto, SEGURE F9, fale, SOLTE. O texto cola sozinho."
} catch {
    Write-Host ""
    Write-Host "A instalacao parou com um erro:" -ForegroundColor Red
    Write-Host ($_ | Out-String) -ForegroundColor Red
    Write-Host "O erro ficou salvo em instalar.log, na pasta do Scriva:" -ForegroundColor Yellow
    Write-Host $log -ForegroundColor Yellow
    Write-Host "Mande esse arquivo para quem esta te ajudando, ou rode o instalar.bat de novo."
} finally {
    try { Stop-Transcript | Out-Null } catch { }
}
