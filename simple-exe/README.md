# Game Dashboard - Simple Executable

## Option 1: Just Run It (No Build Required)

If you have Python 3.11+ installed:

1. Double-click **`Start Dashboard.bat`**
2. Your browser will open automatically
3. That's it!

## Option 2: Build a Standalone .exe

Build once, then share the .exe with anyone:

```bash
# Install PyInstaller
pip install pyinstaller

# Build
cd simple-exe
python build.py
```

The output is a single file: `simple-exe/dist/GameDashboard.exe`

**To use:** Just double-click `GameDashboard.exe`. No Python, no installation, no setup.

## Option 3: Download Pre-Built .exe

Download from GitHub Releases (coming soon).

## What's Inside

- **Python API** (FastAPI + Uvicorn) - embedded
- **Frontend** (HTML/CSS/JS) - embedded
- **Database** - SQLite (stored in `data/` folder next to .exe)
- **No Redis/Celery needed** - uses sync.py for periodic updates

## First Run

On first launch:
1. Creates `data/dashboard.db` (SQLite database)
2. Creates `data/` folder for settings
3. Browser opens to `http://localhost:8765`
4. You're ready to use!

## Configuration

Settings are stored in the `data/` folder. You can also set environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `PORT` | 8765 | Server port |
| `JWT_SECRET_KEY` | auto-generated | JWT signing key |
| `LLM_BASE_URL` | (empty) | LLM API URL |
| `LLM_API_KEY` | (empty) | LLM API key |
| `GITHUB_TOKEN` | (empty) | GitHub token for notifications |

## Troubleshooting

### "Python not found"
Install Python from https://python.org (check "Add to PATH" during install)

### Port already in use
Set a different port: `set PORT=9000 && Start Dashboard.bat`

### Antivirus blocks the .exe
PyInstaller executables are sometimes flagged. Add an exception or use the .bat launcher.