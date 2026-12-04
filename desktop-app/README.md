# Game Dashboard - Desktop App

A native desktop application built with **Tauri 2** that wraps the Game Dashboard Python API.

## Features

- 🎮 **Native desktop experience** - No browser needed
- 🔄 **Auto-starts embedded Python API** - Runs completely offline with SQLite
- 🔔 **System tray integration** - Minimize to tray, global shortcut (Cmd/Ctrl+Shift+G)
- 🌙 **Dark/Light theme** - System preference detection
- 🔔 **Native notifications** - Game alerts, deal notifications
- 📦 **Single binary distribution** - Easy to share and install

## Architecture

```
┌─────────────────────────────────────┐
│           Tauri Frontend            │
│  (HTML/CSS/JS - WebView)            │
├─────────────────────────────────────┤
│         Tauri Rust Backend          │
│  - Sidecar management               │
│  - System tray & notifications      │
│  - Window management                │
│  - Settings persistence             │
├─────────────────────────────────────┤
│      Python API Sidecar             │
│  - FastAPI + Uvicorn                │
│  - SQLite database                  │
│  - Celery tasks (embedded)          │
│  - All fetchers                     │
└─────────────────────────────────────┘
```

## Prerequisites

- **Rust** (latest stable): `curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh`
- **Node.js** 18+: `https://nodejs.org/`
- **Python** 3.11+ with `pyinstaller`: `pip install pyinstaller`
- **Tauri CLI**: `cargo install tauri-cli`

## Development Setup

```bash
cd desktop-app

# Install frontend dependencies
npm install

# Build Python sidecar (required for first run)
python ../build_sidecar.py

# Start development server
npm run tauri dev
```

## Building for Distribution

```bash
cd desktop-app

# Build sidecar first
python ../build_sidecar.py

# Build Tauri app
npm run tauri build
```

Output locations:
- **Windows**: `src-tauri/target/release/bundle/msi/` or `.exe`
- **macOS**: `src-tauri/target/release/bundle/dmg/` or `.app`
- **Linux**: `src-tauri/target/release/bundle/deb/` or `.AppImage`

## Configuration

### Environment Variables (for sidecar)

| Variable | Description | Default |
|----------|-------------|---------|
| `JWT_SECRET_KEY` | JWT signing secret | Auto-generated |
| `DATABASE_URL` | SQLite path | `%APPDATA%/game-dashboard/dashboard.db` |
| `REDIS_URL` | Redis (disabled) | Empty |
| `PORT` | API port | 18080 |
| `HOST` | Bind address | 127.0.0.1 |

### User Settings (stored in app data dir)

```json
{
  "theme": "dark",
  "auto_start": false,
  "minimize_to_tray": true,
  "notifications_enabled": true
}
```

## Platform-Specific Notes

### Windows
- Requires WebView2 Runtime (installed automatically)
- Creates `.msi` installer
- Sidecar: `dashboard-api.exe`

### macOS
- Minimum macOS 10.15 (Catalina)
- Creates `.dmg` with `.app` bundle
- Requires code signing for distribution
- Sidecar: `dashboard-api` (universal binary)

### Linux
- Requires `libwebkit2gtk-4.1`, `libayatana-appindicator3`
- Creates `.deb`, `.AppImage`
- Sidecar: `dashboard-api` (ELF binary)

## Development Tips

### Hot Reload
```bash
# Terminal 1: Frontend dev server (Vite)
npm run dev

# Terminal 2: Tauri with sidecar
npm run tauri dev
```

### Debug Sidecar Logs
The sidecar logs to stdout/stderr, visible in the terminal running `tauri dev`.

### Database Location
- **Windows**: `%APPDATA%\game-dashboard\dashboard.db`
- **macOS**: `~/Library/Application Support/game-dashboard/dashboard.db`
- **Linux**: `~/.local/share/game-dashboard/dashboard.db`

## Troubleshooting

### Sidecar fails to start
1. Check `build_sidecar.py` completed successfully
2. Verify `src-tauri/sidecar/dashboard-api(.exe)` exists
3. Check console output for Python errors

### WebView2 missing (Windows)
```bash
# Install WebView2 Evergreen Bootstrapper
winget install Microsoft.WebView2
```

### Port conflicts
The API runs on port 18080 by default. Change in `src-tauri/src/main.rs` if needed.

## License

MIT - See LICENSE file