@echo off
setlocal EnableDelayedExpansion
cd /d "%~dp0"
set LOG=setup.log
echo ===== Setup started %DATE% %TIME% ===== > "%LOG%"
echo Setting up the Health Check assistant. Details are written to %LOG%.
echo.

rem ---- optional reset: setup.bat reset
if /I "%~1"=="reset" (
    echo Removing the old .venv folder so it can be rebuilt...
    if exist ".venv" rmdir /s /q ".venv"
    echo Reset done. >> "%LOG%"
)

rem ---- 1. Python 3.10 or newer
set PY=
where python >nul 2>&1 && set PY=python
if "%PY%"=="" where py >nul 2>&1 && set PY=py
if "%PY%"=="" (
    echo [FAILED] Python was not found.
    echo   Fix: install Python 3.11 from https://www.python.org/downloads/ , tick "Add Python to PATH",
    echo   then double-click setup.bat again.
    echo Python not found >> "%LOG%"
    goto :fail
)
for /f "tokens=2 delims= " %%v in ('%PY% --version 2^>^&1') do set PYVER=%%v
echo Found Python %PYVER% >> "%LOG%"
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" >nul 2>&1
if errorlevel 1 (
    echo [FAILED] Python %PYVER% is too old. This application needs Python 3.10 or newer.
    echo   Fix: install Python 3.11 from https://www.python.org/downloads/ and run setup.bat again.
    goto :fail
)
echo [OK] Python %PYVER%

rem ---- 2. virtual environment
if not exist ".venv\Scripts\python.exe" (
    echo Creating the virtual environment...
    %PY% -m venv .venv >> "%LOG%" 2>&1
    if errorlevel 1 (
        echo [FAILED] Could not create the .venv folder.
        echo   Fix: close other programs using this folder, then run:  setup.bat reset
        goto :fail
    )
)
echo [OK] Virtual environment ready

rem ---- 3. packages, with up to 3 tries because the network can be slow
set TRIES=0
:install
set /a TRIES+=1
echo Installing packages (try !TRIES! of 3)...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt >> "%LOG%" 2>&1
if errorlevel 1 (
    if !TRIES! LSS 3 (
        echo   That did not work. Waiting 5 seconds and trying again...
        timeout /t 5 /nobreak >nul
        goto :install
    )
    echo [FAILED] Packages could not be installed.
    echo   Fix: check the internet connection, then run setup.bat again.
    echo   If it keeps failing, run:  setup.bat reset
    goto :fail
)
echo [OK] Packages installed

rem ---- 4. the .env file with the online model key (optional when the local model is used)
if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo Created a .env file for you.
)
set HASKEY=0
findstr /I /R /C:"^GEMINI_API_KEY=." /C:"^GEMINI_API=." ".env" >nul 2>&1
if not errorlevel 1 set HASKEY=1
if not "%GEMINI_API_KEY%%Gemini_API%"=="" set HASKEY=1
if "!HASKEY!"=="1" (echo [OK] Online model key found) else (echo [NOTE] No Gemini key yet. The online model will not work until you add one to the .env file.)

rem ---- 5. the local model (Ollama)
set OLL=
where ollama >nul 2>&1 && set OLL=ollama
if "!OLL!"=="" if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set OLL="%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
set HASLOCAL=0
if "!OLL!"=="" (
    echo [NOTE] Ollama is not installed, so the local model is not available.
    echo   To use it: install Ollama from https://ollama.com/download , then run:  setup.bat --model
) else (
    if /I "%~1"=="--model" (
        echo Downloading the local model llama3.2:3b, about 2 GB. This can take a while...
        !OLL! pull llama3.2:3b >> "%LOG%" 2>&1
    )
    !OLL! list 2>nul | findstr /C:"llama3.2:3b" >nul 2>&1
    if errorlevel 1 (
        echo [NOTE] The local model llama3.2:3b is not downloaded yet. Run:  setup.bat --model
    ) else (
        set HASLOCAL=1
        echo [OK] Local model llama3.2:3b is installed
    )
)

if "!HASKEY!!HASLOCAL!"=="00" (
    echo.
    echo [ACTION NEEDED] Neither model is available yet. Add a Gemini key to the .env file, or run setup.bat --model.
    echo Neither model available >> "%LOG%"
    goto :end
)

echo.
echo Setup finished successfully. Now double-click run.bat.
echo Setup finished OK >> "%LOG%"
goto :end

:fail
echo.
echo Setup did NOT finish. See %LOG% for details.
echo Setup FAILED >> "%LOG%"

:end
echo.
pause
endlocal
