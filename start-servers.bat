@echo off
echo Starter backend og frontend servere...

REM Start backend server i ny terminal
start "Backend Server" pwsh -NoExit -Command "cd /d %~dp0; C:\Users\dq17877\AppData\Local\Programs\Python\Python312\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload"

REM Vent lidt
timeout /t 2 /nobreak >nul

REM Start frontend server i ny terminal
start "Frontend Server" pwsh -NoExit -Command "cd /d %~dp0\frontend; npm run dev"

echo.
echo Begge servere er nu startet!
echo Backend: http://localhost:8000
echo Frontend: http://localhost:5173
echo.
echo Luk terminalerne for at stoppe serverne.
pause



