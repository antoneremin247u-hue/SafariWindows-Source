# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller one-folder build for SafariWindows (Windows x64)."""
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve().parent
APP_SCRIPT = ROOT / "src" / "SafariWindows.py"
APP_ICON = ROOT / "assets" / "SafariWindows.ico"

# Collect QtWebView2 package resources and native modules. The exact
# qtwebview2 version is taken from the already-working developer environment;
# the build script deliberately does not upgrade it.
qtwebview2_datas, qtwebview2_binaries, qtwebview2_hiddenimports = collect_all("qtwebview2")

# These are runtime dependencies of QtWebView2 on current releases. Collect
# them explicitly when installed; older compatible versions may not use them.
optional_datas = []
optional_binaries = []
optional_hiddenimports = []
for package_name in ("qtpy", "wryview"):
    try:
        package_datas, package_binaries, package_hiddenimports = collect_all(package_name)
        optional_datas += package_datas
        optional_binaries += package_binaries
        optional_hiddenimports += package_hiddenimports
    except Exception:
        pass

a = Analysis(
    [str(APP_SCRIPT)],
    pathex=[str(ROOT / "src")],
    binaries=qtwebview2_binaries + optional_binaries,
    datas=qtwebview2_datas + optional_datas + [
        (str(APP_ICON), "assets"),
        (str(ROOT / "assets" / "SafariWindows_icon.png"), "assets"),
    ],
    hiddenimports=qtwebview2_hiddenimports + optional_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="SafariWindows",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(APP_ICON),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="SafariWindows",
)
