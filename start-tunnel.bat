@echo off
cd /d "%~dp0"
echo === Starting Cloudflare Tunnel for Gmail Manager ===
echo.
echo The public HTTPS URL will appear below (ending in .trycloudflare.com).
echo.
if exist "cloudflared.exe" (
    cloudflared.exe tunnel --protocol http2 --url http://localhost:5000
) else (
    echo cloudflared.exe not found in this folder.
    pause
)
