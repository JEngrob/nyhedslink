@echo off
REM Batch file to start Randers News Scraper servers
REM Change to the project directory
cd /d "%~dp0"

REM Start the development servers
echo Starting Randers News Scraper...
echo.
npm run dev

REM Keep window open if there's an error
if %errorlevel% neq 0 (
    pause
)
