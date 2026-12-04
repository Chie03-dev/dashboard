# Build script for desktop app
# This script builds the Python API as a sidecar executable

import os
import sys
import subprocess
import shutil
from pathlib import Path


def run_cmd(cmd, cwd=None):
    print(f"Running: {cmd}")
    result = subprocess.run(cmd, shell=True, cwd=cwd)
    if result.returncode != 0:
        print(f"Command failed: {cmd}")
        sys.exit(1)
    return result


def main():
    project_root = Path(__file__).parent.parent
    desktop_app = project_root / "desktop-app"
    src_tauri = desktop_app / "src-tauri"
    sidecar_dir = src_tauri / "sidecar"

    # Create sidecar directory
    sidecar_dir.mkdir(exist_ok=True)

    # Build Python API with PyInstaller
    print("Building Python API sidecar...")

    # Create spec file for PyInstaller
    spec_content = f"""
# -*- mode: python ; coding: utf-8 -*-

block_cipher = None

a = Analysis(
    ['{project_root / "app" / "main.py"}'],
    pathex=['{project_root}'],
    binaries=[],
    datas=[
        ('{project_root / "app"}', 'app'),
        ('{project_root / "static"}', 'static'),
    ],
    hiddenimports=[
        'uvicorn',
        'uvicorn.logging',
        'uvicorn.protocols.http.h11_impl',
        'uvicorn.protocols.http.httptools_impl',
        'uvicorn.protocols.websockets.websockets_impl',
        'uvicorn.protocols.websockets.wsproto_impl',
        'fastapi',
        'fastapi.openapi',
        'pydantic',
        'pydantic_core',
        'sqlalchemy',
        'alembic',
        'celery',
        'redis',
        'httpx',
        'openai',
        'tenacity',
        'prometheus_client',
    ],
    hookspath=[],
    hooksconfig={{}},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='dashboard-api',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
"""

    spec_path = sidecar_dir / "dashboard-api.spec"
    spec_path.write_text(spec_content)

    # Run PyInstaller
    run_cmd(f"pyinstaller --clean --noconfirm {spec_path}", cwd=sidecar_dir)

    # Copy the built executable to the expected location
    dist_dir = sidecar_dir / "dist" / "dashboard-api"
    if sys.platform == "win32":
        exe_name = "dashboard-api.exe"
    else:
        exe_name = "dashboard-api"

    src_exe = dist_dir / exe_name
    dst_exe = sidecar_dir / exe_name

    if src_exe.exists():
        shutil.copy2(src_exe, dst_exe)
        print(f"Copied sidecar to {dst_exe}")
    else:
        print(f"Error: Built executable not found at {src_exe}")
        sys.exit(1)

    print("Sidecar build complete!")


if __name__ == "__main__":
    main()
