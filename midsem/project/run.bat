@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo The application is not set up yet. Please double-click setup.bat first.
    echo.
    pause
    exit /b 1
)
if not exist ".env" (
    echo The .env file is missing. Please double-click setup.bat first.
    echo.
    pause
    exit /b 1
)

findstr /I /R /C:"^GEMINI_API_KEY=." /C:"^GEMINI_API=." ".env" >nul 2>&1
if errorlevel 1 (
    if "%GEMINI_API_KEY%%Gemini_API%"=="" (
        echo No Gemini API key found. Open the .env file in Notepad, type your key after GEMINI_API_KEY= and save it.
        echo.
        pause
        exit /b 1
    )
)

rem ---- free port: start from 8000, use the next free one if it is busy ----
set "PORT_WANTED=8000"
set "PORT=%PORT_WANTED%"
:findport
netstat -ano | findstr /R /C:":%PORT% .*LISTENING" >nul
if not errorlevel 1 (
    set /a PORT+=1
    if %PORT% LSS 8050 goto :findport
    echo.
    echo  No free port was found between %PORT_WANTED% and 8049. Run stop.bat and try again.
    echo.
    pause
    exit /b 1
)
if not "%PORT%"=="%PORT_WANTED%" (
    echo.
    echo  Port %PORT_WANTED% is busy, so the application uses port %PORT% instead.
    echo  To free port %PORT_WANTED% run stop.bat in the project that uses it.
)

echo.
echo  Starting the Health Check assistant at http://127.0.0.1:%PORT%
echo  Keep this window open while you use it. To stop the application close this window or double-click stop.bat.
echo.
if not defined NO_BROWSER start "" /b cmd /c "ping -n 4 127.0.0.1 >nul & start http://127.0.0.1:%PORT%"
set "STOP_WITH_WINDOW=1"
".venv\Scripts\python.exe" -m uvicorn app.main:get_app --factory --app-dir "%~dp0." --host 127.0.0.1 --port %PORT%
set "EXITCODE=%errorlevel%"
echo %DATE% %TIME% port %PORT% exit code %EXITCODE% >> run.log
echo.
echo  The application has stopped (exit code %EXITCODE%). If this was not expected, read run.log and app.log for the reason.
echo  Nothing else is running. Close this window, fix the problem and double-click run.bat again.
pause
endlocal
