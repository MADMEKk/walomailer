@echo off
echo Starting Gmail Manager on http://localhost:5000 ...
call backend\venv\Scripts\activate.bat
cd backend
python run.py
