"""
Build script for Game Dashboard Simple Executable
Creates a single .exe file with everything bundled.
"""

import os
import sys
import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
SIMPLE_EXE_DIR = Path(__file__).parent
DIST_DIR = SIMPLE_EXE_DIR / "dist"


def run_cmd(cmd):
    print(f"Running: {cmd}")
    result = subprocess.run(cmd, shell=True, cwd=PROJECT_ROOT)
    if result.returncode != 0:
        print(f"Command failed with exit code {result.returncode}")
        sys.exit(1)
    return result


def main():
    print("=" * 50)
    print("  Building Game Dashboard Executable")
    print("=" * 50)

    # Clean previous build
    if DIST_DIR.exists():
        import shutil

        shutil.rmtree(DIST_DIR)
    DIST_DIR.mkdir()

    # Build with PyInstaller
    print("\nBuilding with PyInstaller...")

    # Create spec file
    spec_content = f'''
# -*- mode: python ; coding: utf-8 -*-

import sys
from pathlib import Path

block_cipher = None

PROJECT_ROOT = r"{PROJECT_ROOT}"

a = Analysis(
    [r"{SIMPLE_EXE_DIR / "launcher.py"}"],
    pathex=[str(PROJECT_ROOT)],
    binaries=[],
    datas=[
        (str(PROJECT_ROOT / "app"), "app"),
        (str(PROJECT_ROOT / "static"), "static"),
    ],
    hiddenimports=[
        "uvicorn",
        "uvicorn.logging",
        "uvicorn.protocols.http.h11_impl",
        "uvicorn.protocols.http.httptools_impl",
        "uvicorn.protocols.websockets.websockets_impl",
        "uvicorn.protocols.websockets.wsproto_impl",
        "uvicorn.lifespan.on",
        "uvicorn.lifespan.off",
        "fastapi",
        "fastapi.openapi",
        "fastapi.middleware",
        "starlette",
        "starlette.middleware",
        "starlette.responses",
        "starlette.routing",
        "pydantic",
        "pydantic_core",
        "pydantic_settings",
        "httpx",
        "httpx._transports",
        "openai",
        "tenacity",
        "prometheus_client",
        "sqlalchemy",
        "alembic",
        "celery",
        "redis",
        "python_multipart",
        "jinja2",
        "websockets",
        "watchfiles",
        "httptools",
        "multipart",
        "email_validator",
        "python_dotenv",
    ],
    hookspath=[],
    hooksconfig={{}},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "pandas", "scipy", "PIL", "cv2"],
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
    name="GameDashboard",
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
    icon=None,
)
'''

    spec_path = SIMPLE_EXE_DIR / "GameDashboard.spec"
    spec_path.write_text(spec_content)

    # Run PyInstaller
    run_cmd(f"pyinstaller --clean --noconfirm {spec_path}", cwd=PROJECT_ROOT)

    # Move the exe to dist
    built_exe = PROJECT_ROOT / "dist" / "GameDashboard.exe"
    if built_exe.exists():
        import shutil

        shutil.move(str(built_exe), str(DIST_DIR / "GameDashboard.exe"))
        print(f"\n✓ Executable created: {DIST_DIR / 'GameDashboard.exe'}")
    else:
        print(f"\n✗ Expected exe not found at {built_exe}")
        sys.exit(1)

    # Clean up
    for d in ["build", "dist"]:
        cleanup = PROJECT_ROOT / d
        if cleanup.exists():
            import shutil

            shutil.rmtree(cleanup)

    if (PROJECT_ROOT / "GameDashboard.spec").exists():
        (PROJECT_ROOT / "GameDashboard.spec").unlink()

    print("\n" + "=" * 50)
    print("  Build Complete!")
    print(f"  Output: {DIST_DIR / 'GameDashboard.exe'}")
    print("=" * 50)


if __name__ == "__main__":
    main()
