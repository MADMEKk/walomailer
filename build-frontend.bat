@echo off
cd /d "%~dp0frontend"
echo Building frontend...
call npm run build
if %errorlevel% neq 0 (
    echo.
    echo [ERROR] Frontend build failed!
    pause
    exit /b %errorlevel%
)
echo.
echo [OK] Frontend built successfully!
pause
