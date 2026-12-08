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

try {
    # 1) Detectar Python 3.11+
    $python = $null
    foreach ($candidato in @("py", "python")) {
        if (Get-Command $candidato -ErrorAction SilentlyContinue) {
            $python = $candidato
            break
        }
    }
    if (-not $python) {
        throw "Python 3.11+ não encontrado no PATH. Instale em https://www.python.org/downloads/."
    }

    $pyArgs = if ($python -eq "py") { @("-3") } else { @() }
    & $python @pyArgs -c "import sys; sys.exit(sys.version_info < (3, 11))"
    if ($LASTEXITCODE -ne 0) {
        throw "É necessário Python 3.11 ou superior."
    }

    # 2) Validar testes offline antes de compilar
    Write-Host "Executando testes unitários offline..." -ForegroundColor Cyan
    & $python @pyArgs -m unittest -v
    if ($LASTEXITCODE -ne 0) {
        throw "Os testes unitários falharam. Build cancelado."
    }

    # 3) Garantir PyInstaller
    & $python @pyArgs -m PyInstaller --version 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Instalando PyInstaller..." -ForegroundColor Yellow
        & $python @pyArgs -m pip install --upgrade pyinstaller
        if ($LASTEXITCODE -ne 0) {
            throw "Falha ao instalar PyInstaller."
        }
    }

    # 4) Compilar GUI (.exe sem console e sem navegador)
    Write-Host "Compilando VerificadorDeVersoes.exe (desktop nativo)..." -ForegroundColor Cyan
    & $python @pyArgs -m PyInstaller --clean --noconfirm .\verificador_versoes.spec
    if ($LASTEXITCODE -ne 0) {
        throw "Falha ao compilar VerificadorDeVersoes.exe."
    }

    Write-Host "Gerado: $pasta\dist\VerificadorDeVersoes.exe" -ForegroundColor Green

    # 5) Opcionalmente compilar executável CLI
    if ($IncluirCLI) {
        Write-Host "Compilando verificar-versoes-cli.exe..." -ForegroundColor Cyan
        & $python @pyArgs -m PyInstaller --clean --noconfirm --onefile --console `
            --name verificar-versoes-cli `
            --add-data "versoes.toml;." `
            --add-data "VERSION;." `
            .\verificar_versoes.py
        if ($LASTEXITCODE -ne 0) {
            throw "Falha ao compilar verificar-versoes-cli.exe."
        }
        Write-Host "Gerado: $pasta\dist\verificar-versoes-cli.exe" -ForegroundColor Green
    }
}
finally {
    Pop-Location
}
