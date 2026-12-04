@echo off
title Game Dashboard
echo ============================================
echo   Game Dashboard - Simple Launcher
echo ============================================
echo.
echo Starting server on http://localhost:8765
echo Data will be saved in: %~dp0\data
echo.
echo Press Ctrl+C to stop
echo ============================================
echo.

cd /d "%~dp0"

if not exist "data" mkdir data

python launcher.py

pause