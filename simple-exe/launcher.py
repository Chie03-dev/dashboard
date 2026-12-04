"""
Game Dashboard - Simple Launcher
Runs the embedded FastAPI server and opens the default browser.
Everything is bundled into a single .exe via PyInstaller.
"""

import os
import sys
import threading
import time
import webbrowser
from pathlib import Path

# When frozen, resource files are in sys._MEIPASS
if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys._MEIPASS)
    EXE_DIR = Path(sys.executable).parent
else:
    BASE_DIR = Path(__file__).parent.parent
    EXE_DIR = Path(__file__).parent

# Add app to path
sys.path.insert(0, str(BASE_DIR))

# Set up data directory
DATA_DIR = EXE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

# Configure environment - MUST be before importing app
os.environ.setdefault("DATABASE_URL", f"sqlite:///{DATA_DIR / 'dashboard.db'}")
os.environ.setdefault("DB_PATH", str(DATA_DIR / "dashboard.db"))
os.environ.setdefault("JWT_SECRET_KEY", "change-this-secret-in-production")
os.environ.setdefault("REDIS_URL", "")
os.environ.setdefault("PORT", "8765")
os.environ.setdefault("HOST", "127.0.0.1")
os.environ.setdefault("LOG_LEVEL", "info")

PORT = int(os.environ.get("PORT", 8765))
HOST = os.environ.get("HOST", "127.0.0.1")


def open_browser():
    """Open the default browser after a short delay."""
    time.sleep(2)
    url = f"http://{HOST}:{PORT}"
    webbrowser.open(url)


def run_server():
    """Run the FastAPI server."""
    import uvicorn
    from app.main import app

    uvicorn.run(
        app,
        host=HOST,
        port=PORT,
        log_level="info",
    )


if __name__ == "__main__":
    print("=" * 50)
    print("  Game Dashboard")
    print("=" * 50)
    print(f"  Starting server on http://{HOST}:{PORT}")
    print(f"  Data directory: {DATA_DIR}")
    print(f"  Press Ctrl+C to stop")
    print("=" * 50)

    # Open browser in background
    browser_thread = threading.Thread(target=open_browser, daemon=True)
    browser_thread.start()

    # Run server (blocks)
    try:
        run_server()
    except KeyboardInterrupt:
        print("\nShutting down...")
