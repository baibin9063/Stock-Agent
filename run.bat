@echo off
chcp 65001 >nul
echo.
echo ============================================================
echo   Stock Agent - 美股资讯分析系统
echo ============================================================
echo.
echo 正在启动分析...
echo.

cd /d "%~dp0"
.\venv\Scripts\python.exe main.py

echo.
pause
