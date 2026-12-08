<#
.SYNOPSIS
    Compila o aplicativo desktop VerificadorDeVersoes.exe (janela nativa, sem navegador).
.DESCRIPTION
    Executa os testes unitários offline, verifica o PyInstaller e gera
    dist\VerificadorDeVersoes.exe via verificador_versoes.spec.
    Use -IncluirCLI para compilar também dist\verificar-versoes-cli.exe.
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
    powershell -ExecutionPolicy Bypass -File .\build_exe.ps1 -IncluirCLI
#>
param(
    [switch]$IncluirCLI
)

$ErrorActionPreference = "Stop"
$pasta = $PSScriptRoot
Push-Location $pasta

function Invoke-Python {
    param(
        [string]$Binario,
        [bool]$UsarLauncherPy,
        [string[]]$Argumentos
    )
    if ($UsarLauncherPy) {
        & $Binario -3 @Argumentos | Out-Host
    } else {
        & $Binario @Argumentos | Out-Host
    }
    return [int]$LASTEXITCODE
}

try {
    # 1) Detectar Python 3.11+ (prefere 'python' do PATH/venv antes do launcher 'py')
    $python = $null
    $usarLauncherPy = $false
    foreach ($candidato in @("python", "python3", "py")) {
        $cmd = Get-Command $candidato -ErrorAction SilentlyContinue
        if (-not $cmd) { continue }
        $isPy = ($candidato -eq "py")
        $codigo = Invoke-Python -Binario $cmd.Source -UsarLauncherPy $isPy -Argumentos @(
            "-c", "import sys; sys.exit(sys.version_info < (3, 11))"
        )
        if ($codigo -eq 0) {
            $python = $cmd.Source
            $usarLauncherPy = $isPy
            break
        }
    }
    if (-not $python) {
        throw "Python 3.11+ não encontrado no PATH. Instale em https://www.python.org/downloads/."
    }

    Write-Host "Usando Python: $python" -ForegroundColor Cyan
    $null = Invoke-Python -Binario $python -UsarLauncherPy $usarLauncherPy -Argumentos @("--version")

    # 2) Validar testes offline antes de compilar
    Write-Host "Executando testes unitários offline..." -ForegroundColor Cyan
    $codigo = Invoke-Python -Binario $python -UsarLauncherPy $usarLauncherPy -Argumentos @("-m", "unittest", "-v")
    if ($codigo -ne 0) {
        throw "Os testes unitários falharam (código $codigo). Build cancelado."
    }

    # 3) Garantir PyInstaller instalado neste Python
    $codigo = Invoke-Python -Binario $python -UsarLauncherPy $usarLauncherPy -Argumentos @("-m", "PyInstaller", "--version")
    if ($codigo -ne 0) {
        Write-Host "Instalando PyInstaller..." -ForegroundColor Yellow
        $codigo = Invoke-Python -Binario $python -UsarLauncherPy $usarLauncherPy -Argumentos @(
            "-m", "pip", "install", "--upgrade", "pyinstaller"
        )
        if ($codigo -ne 0) {
            throw "Falha ao instalar PyInstaller (código $codigo)."
        }
    }

    # 4) Compilar GUI (.exe sem console e sem navegador)
    Write-Host "Compilando VerificadorDeVersoes.exe (desktop nativo)..." -ForegroundColor Cyan
    $codigo = Invoke-Python -Binario $python -UsarLauncherPy $usarLauncherPy -Argumentos @(
        "-m", "PyInstaller", "--clean", "--noconfirm", ".\verificador_versoes.spec"
    )
    $exeGui = Join-Path $pasta "dist\VerificadorDeVersoes.exe"
    if ($codigo -ne 0 -or -not (Test-Path $exeGui)) {
        throw "Falha ao compilar VerificadorDeVersoes.exe (código $codigo)."
    }
    Write-Host "Gerado: $exeGui" -ForegroundColor Green

    # 5) Opcionalmente compilar executável CLI
    if ($IncluirCLI) {
        Write-Host "Compilando verificar-versoes-cli.exe..." -ForegroundColor Cyan
        $codigo = Invoke-Python -Binario $python -UsarLauncherPy $usarLauncherPy -Argumentos @(
            "-m", "PyInstaller", "--clean", "--noconfirm", "--onefile", "--console",
            "--name", "verificar-versoes-cli",
            "--add-data", "versoes.toml;.",
            "--add-data", "VERSION;.",
            ".\verificar_versoes.py"
        )
        $exeCli = Join-Path $pasta "dist\verificar-versoes-cli.exe"
        if ($codigo -ne 0 -or -not (Test-Path $exeCli)) {
            throw "Falha ao compilar verificar-versoes-cli.exe (código $codigo)."
        }
        Write-Host "Gerado: $exeCli" -ForegroundColor Green
    }
}
finally {
    Pop-Location
}
