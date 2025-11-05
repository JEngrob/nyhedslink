# Script til at starte både backend og frontend servere
# Brug: .\start-servers.ps1

Write-Host "Starter backend og frontend servere..." -ForegroundColor Green

# Find Python executable
$pythonPath = "C:\Users\dq17877\AppData\Local\Programs\Python\Python312\python.exe"

# Start backend server i ny terminal
Write-Host "Starter backend server på http://localhost:8000..." -ForegroundColor Yellow
Start-Process pwsh -ArgumentList "-NoExit", "-Command", "cd '$PWD'; $pythonPath -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload"

# Vent lidt for at backend kan starte
Start-Sleep -Seconds 2

# Start frontend server i ny terminal
Write-Host "Starter frontend server på http://localhost:5173..." -ForegroundColor Yellow
Start-Process pwsh -ArgumentList "-NoExit", "-Command", "cd '$PWD\frontend'; npm run dev"

Write-Host "`nBegge servere er nu startet!" -ForegroundColor Green
Write-Host "Backend: http://localhost:8000" -ForegroundColor Cyan
Write-Host "Frontend: http://localhost:5173" -ForegroundColor Cyan
Write-Host "`nTryk Ctrl+C i terminalerne for at stoppe serverne." -ForegroundColor Gray



