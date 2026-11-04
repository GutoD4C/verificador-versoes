# Instala o comando "verificar-versoes" no Windows para o usuário atual (sem administrador).
# Uso (no PowerShell, dentro da pasta do repositório):
#   powershell -ExecutionPolicy Bypass -File .\instalar.ps1
# Depois, feche e abra o terminal e rode:  verificar-versoes

$ErrorActionPreference = "Stop"
$pasta = $PSScriptRoot

# 1) Python 3.11 ou superior
$python = $null
foreach ($candidato in @("py", "python")) {
    if (Get-Command $candidato -ErrorAction SilentlyContinue) { $python = $candidato; break }
}
if (-not $python) {
    Write-Host "Erro: Python não encontrado." -ForegroundColor Red
    Write-Host "Instale o Python 3.11 ou superior em https://www.python.org/downloads/"
    Write-Host "e marque a opção 'Add python.exe to PATH' na instalação."
    exit 1
}
$parametros = @("-c", "import sys; sys.exit(sys.version_info < (3, 11))")
if ($python -eq "py") { $parametros = @("-3") + $parametros }
& $python @parametros
if ($LASTEXITCODE -ne 0) {
    Write-Host "Erro: é preciso Python 3.11 ou superior." -ForegroundColor Red
    exit 1
}

# 2) Coloca a pasta do repositório (onde está verificar-versoes.cmd) no PATH do usuário
$pathUsuario = [Environment]::GetEnvironmentVariable("Path", "User")
$itens = @()
if ($pathUsuario) { $itens = @($pathUsuario -split ";" | Where-Object { $_ }) }
if ($itens -notcontains $pasta) {
    [Environment]::SetEnvironmentVariable("Path", (($itens + $pasta) -join ";"), "User")
    Write-Host "Pasta adicionada ao PATH do usuário: $pasta"
} else {
    Write-Host "A pasta já estava no PATH do usuário: $pasta"
}

Write-Host "Pronto. Feche e abra o terminal e rode:  verificar-versoes" -ForegroundColor Green
