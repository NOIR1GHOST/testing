@echo off
title Next Ride Motors - Backend Server
color 0A

echo.
echo  ========================================
echo    NEXT RIDE MOTORS LLC - Backend
echo  ========================================
echo.

:: Check Python
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo  [ERROR] Python is not installed.
    echo.
    echo  Please download it from: https://www.python.org/downloads/
    echo  During install, CHECK the box: "Add Python to PATH"
    echo.
    pause
    exit /b 1
)

:: Create venv if needed
if not exist venv (
    echo  Creating virtual environment...
    python -m venv venv
    echo  Done.
    echo.
)

:: Activate and install
call venv\Scripts\activate.bat
echo  Installing / updating dependencies...
pip install -r requirements.txt --quiet --upgrade
echo  Done.
echo.

echo  ----------------------------------------
echo   Website:     http://localhost:8000
echo   Admin Panel: http://localhost:8000/admin.html
echo   API Docs:    http://localhost:8000/docs
echo  ----------------------------------------
echo.
echo  Press Ctrl+C to stop the server.
echo.

python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload

pause
