@echo off
cd /d "%~dp0"
docker compose up -d --build
if errorlevel 1 goto error
for /L %%i in (1,1,60) do (
    curl.exe -fsS http://127.0.0.1:8080/api/health >nul 2>nul
    if not errorlevel 1 (
        start "" http://127.0.0.1:8080
        exit /b 0
    )
    timeout /T 2 /nobreak >nul
)
:error
echo Check Docker Desktop and the logs below.
docker compose logs --tail=50 app db
pause
exit /b 1
