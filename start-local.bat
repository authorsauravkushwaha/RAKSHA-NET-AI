@echo off
setlocal EnableExtensions
cd /d "%~dp0"

rem ==========================================================================
rem  RAKSHA-NET AI - one-click local host for Windows. Just double-click me.
rem
rem  First run  : creates .env, the Python venv, installs backend packages
rem               and frontend node_modules (a few minutes, needs network).
rem  Later runs : start in seconds.
rem
rem  It opens two service windows:
rem    - "RAKSHA-NET Backend :8000"   FastAPI, demo data seeded on first boot
rem    - "RAKSHA-NET Frontend :5173"  Vite dev server
rem  then opens http://localhost:5173 in your browser.
rem
rem  To stop everything, close those two service windows.
rem ==========================================================================

rem --- internal roles: the service windows re-enter this same file ---
if /i "%~1"=="--backend"  goto :run_backend
if /i "%~1"=="--frontend" goto :run_frontend

echo ============================================================
echo   RAKSHA-NET AI - local host launcher
echo ============================================================
echo   First run installs everything; later runs start in seconds.
echo.

rem ---------------- [1/4] prerequisites ----------------
echo [1/4] Checking Python, Node.js and npm ...
set "PY="
where python >nul 2>&1
if not errorlevel 1 (
    python -c "pass" >nul 2>&1
    if not errorlevel 1 set "PY=python"
)
if not defined PY (
    where py >nul 2>&1
    if not errorlevel 1 (
        py -3 -c "pass" >nul 2>&1
        if not errorlevel 1 set "PY=py -3"
    )
)
if not defined PY (
    echo [ERROR] Python 3.11+ was not found on this PC.
    echo         Install it from https://www.python.org/downloads/
    echo         and tick "Add python.exe to PATH" in the installer.
    echo.
    pause
    exit /b 1
)
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3.11 or newer is required. This PC has:
    %PY% --version
    echo.
    pause
    exit /b 1
)
where node >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Node.js was not found on this PC.
    echo         Install it from https://nodejs.org/ and run this file again.
    echo.
    pause
    exit /b 1
)
node -e "const [m,n]=process.versions.node.split('.').map(Number);process.exit((m===22 ? n>=13 : m===24 ? true : m>=26) ? 0 : 1)" >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Node.js 24 LTS is recommended (also supports Node 22.13+ or 26+). Found:
    node --version
    echo.
    pause
    exit /b 1
)
where npm >nul 2>&1
if errorlevel 1 (
    echo [ERROR] npm was not found. Reinstall Node.js from https://nodejs.org/
    echo.
    pause
    exit /b 1
)
echo       OK - Python, Node.js and npm found.
echo.

rem ---------------- [2/4] .env ----------------
echo [2/4] Checking .env file ...
if not exist ".env" (
    if exist ".env.example" (
        copy /y ".env.example" ".env" >nul
        echo       Created .env from .env.example - safe local dev defaults.
    ) else (
        echo       No .env.example found - the app will use built-in dev defaults.
    )
) else (
    echo       .env already exists - keeping your version.
)
echo.

rem ---------------- [3/4] Python packages ----------------
echo [3/4] Checking Python environment ...
if exist ".venv\Scripts\uvicorn.exe" goto :venv_ok
if exist ".venv\Scripts\activate.bat" goto :venv_install
if exist ".venv" (
    echo [ERROR] The .venv folder exists but looks incomplete.
    echo         Delete the .venv folder, then run this file again.
    echo.
    pause
    exit /b 1
)
echo       First run: creating .venv - please wait ...
%PY% -m venv .venv
if errorlevel 1 (
    echo [ERROR] Could not create the Python virtual environment.
    echo.
    pause
    exit /b 1
)
:venv_install
echo       First run: installing backend packages - please wait a few minutes ...
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip >nul 2>&1
python -m pip install -r backend\requirements.txt
if errorlevel 1 (
    echo [ERROR] Installing the backend packages failed - see the messages above.
    echo.
    pause
    exit /b 1
)
echo       Backend packages installed.
:venv_ok
echo.

rem ---------------- [4/4] frontend dependencies ----------------
echo [4/4] Checking frontend dependencies ...
if exist "frontend\node_modules" goto :fe_ok
echo       First run: running npm ci - please wait a few minutes ...
pushd frontend
call npm ci
if errorlevel 1 (
    popd
    echo [ERROR] npm ci failed - see the messages above.
    echo.
    pause
    exit /b 1
)
popd
echo       Frontend dependencies installed.
:fe_ok
echo.

rem ---------------- start both services ----------------
echo Starting services ...
set "HAVE_CURL="
where curl.exe >nul 2>&1
if not errorlevel 1 set "HAVE_CURL=1"

set "BACKEND_UP="
set "FRONTEND_UP="
if defined HAVE_CURL (
    curl -sf -m 5 -o nul http://127.0.0.1:8000/api/v1/health >nul 2>&1
    if not errorlevel 1 set "BACKEND_UP=1"
    curl -s -m 5 -o nul http://127.0.0.1:5173/ >nul 2>&1
    if not errorlevel 1 set "FRONTEND_UP=1"
)

if defined BACKEND_UP (
    echo   Backend  : already running on port 8000 - not starting a second copy.
) else (
    echo   Backend  : starting in a new window - http://127.0.0.1:8000
    start "RAKSHA-NET Backend :8000" cmd /k call "%~f0" --backend
)

if defined FRONTEND_UP (
    echo   Frontend : already running on port 5173 - not starting a second copy.
) else (
    echo   Frontend : starting in a new window - http://localhost:5173
    start "RAKSHA-NET Frontend :5173" cmd /k call "%~f0" --frontend
)

echo.
if not defined HAVE_CURL (
    echo   curl not found on this PC - waiting 15 seconds for the servers ...
    timeout /t 15 /nobreak >nul
    goto :open_browser
)

echo   Waiting for the backend to answer on http://127.0.0.1:8000 ...
set /a WAITED=0
:wait_backend
curl -sf -m 5 -o nul http://127.0.0.1:8000/api/v1/health >nul 2>&1
if not errorlevel 1 goto :backend_ready
set /a WAITED+=1
if %WAITED% geq 90 goto :backend_slow
timeout /t 1 /nobreak >nul
goto :wait_backend
:backend_ready
echo   Backend is healthy - API docs at http://127.0.0.1:8000/api/docs
goto :wait_frontend_start
:backend_slow
echo [WARN] The backend did not answer within 90 seconds.
echo        Look at the "RAKSHA-NET Backend" window for the reason.
:wait_frontend_start
echo   Waiting for the frontend on http://localhost:5173 ...
set /a WAITED=0
:wait_frontend
curl -s -m 5 -o nul http://127.0.0.1:5173/ >nul 2>&1
if not errorlevel 1 goto :frontend_ready
set /a WAITED+=1
if %WAITED% geq 60 goto :frontend_slow
timeout /t 1 /nobreak >nul
goto :wait_frontend
:frontend_ready
echo   Frontend is ready.
goto :open_browser
:frontend_slow
echo [WARN] The frontend did not answer within 60 seconds.
echo        Look at the "RAKSHA-NET Frontend" window for the reason.

:open_browser
echo.
echo   Opening http://localhost:5173 in your browser ...
start "" "http://localhost:5173"
echo.
echo ============================================================
echo   RAKSHA-NET AI is running
echo ============================================================
echo   App       : http://localhost:5173
echo   API docs  : http://localhost:8000/api/docs
echo.
echo   Demo sign-in - simulation only:
echo     Traffic authority : authority@raksha-net.demo / Authority@Raksha123
echo     Emergency control : dispatcher@raksha-net.demo / Dispatcher@Raksha123
echo     Driver opt-in     : driver@raksha-net.demo / Driver@Raksha123
echo.
echo   Keep the two service windows open while you use the app.
echo   To stop everything, close those two windows.
echo   Windows may ask to allow Python/Node.js through the firewall -
echo   choose Allow for this local demo.
echo.
pause
exit /b 0

rem ==========================================================================
rem  Internal roles - the two service windows re-enter this file
rem ==========================================================================

:run_backend
title RAKSHA-NET Backend :8000
if not exist "%~dp0.venv\Scripts\activate.bat" (
    echo [ERROR] .venv is missing - run start-local.bat once to set up.
    pause
    exit /b 1
)
call "%~dp0.venv\Scripts\activate.bat"
cd /d "%~dp0backend"
echo Starting uvicorn on http://127.0.0.1:8000
echo Demo data and demo accounts are seeded automatically on first boot.
uvicorn app.main:app --host 127.0.0.1 --port 8000
exit /b 0

:run_frontend
title RAKSHA-NET Frontend :5173
cd /d "%~dp0frontend"
if not exist "node_modules" (
    echo First run: installing frontend dependencies ...
    call npm ci
    if errorlevel 1 (
        echo [ERROR] npm ci failed.
        pause
        exit /b 1
    )
)
echo Starting Vite dev server on http://localhost:5173
call npm run dev
exit /b 0
