@echo off
echo === Gmail Manager - Windows Installer ===
if not exist ".env" (
    copy ".env.example" ".env"
    echo Created .env from .env.example. Please configure GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET.
)

if not exist "backend\venv" (
    python -m venv backend\venv
)
call backend\venv\Scripts\activate.bat
pip install -r backend\requirements.txt

cd frontend
call npm install
call npm run build
cd ..

echo === Installation complete! Run start.bat to launch Gmail Manager. ===
pause
