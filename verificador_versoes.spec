# -*- mode: python ; coding: utf-8 -*-
"""Especificação PyInstaller para gerar VerificadorDeVersoes.exe (janela nativa sem navegador)."""

from pathlib import Path

RAIZ = Path(SPECPATH)

a = Analysis(
    [str(RAIZ / "verificador_gui.py")],
    pathex=[str(RAIZ)],
    binaries=[],
    datas=[
        (str(RAIZ / "versoes.toml"), "."),
        (str(RAIZ / "VERSION"), "."),
    ],
    hiddenimports=["verificar_versoes"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "unittest", "pip", "setuptools"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="VerificadorDeVersoes",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
