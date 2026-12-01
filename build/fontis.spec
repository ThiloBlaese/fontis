# -*- mode: python ; coding: utf-8 -*-
import os
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

ROOT_DIR = os.path.abspath(os.path.join(SPECPATH, ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "fontis_web", "backend", "fastapi_app")
DIST_FRONTEND_DIR = os.path.join(ROOT_DIR, "fontis_web", "dist")
MODEL_DIR = os.path.join(ROOT_DIR, "build", "models", "fastembed")
ICON_PATH = os.path.join(ROOT_DIR, "build", "fontis.ico")

datas = [
    (DIST_FRONTEND_DIR, "fontis_web/dist"),
    (MODEL_DIR, "models/fastembed"),
]
binaries = []
hiddenimports = [
    "main",
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.http.h11_impl",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "multipart",
    "python_multipart",
    "sqlite3",
    "sqlite_utils",
    "sqlite_fts4",
    "fpdf",
    "fitz",
    "pymupdf",
]

hiddenimports += collect_submodules("fontis")

for pkg in ("webview", "fastembed", "onnxruntime", "tokenizers", "pymupdf"):
    try:
        pkg_datas, pkg_binaries, pkg_hidden = collect_all(pkg)
        datas += pkg_datas
        binaries += pkg_binaries
        hiddenimports += pkg_hidden
    except Exception:
        pass

for pkg in ("fpdf",):
    try:
        datas += collect_data_files(pkg)
    except Exception:
        pass

a = Analysis(
    [os.path.join(BACKEND_DIR, "desktop_app.py")],
    pathex=[BACKEND_DIR],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter.test", "pytest", "_pytest"],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Fontis",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=ICON_PATH if os.path.exists(ICON_PATH) else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Fontis",
)
