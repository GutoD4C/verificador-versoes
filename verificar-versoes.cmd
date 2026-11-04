@echo off
rem Comando "verificar-versoes" no Windows. Instale com instalar.ps1.
where py >nul 2>nul
if %errorlevel%==0 (
    py -3 "%~dp0verificar_versoes.py" %*
) else (
    python "%~dp0verificar_versoes.py" %*
)
exit /b %errorlevel%
