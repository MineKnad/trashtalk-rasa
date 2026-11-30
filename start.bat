@echo off
setlocal

cd /d "%~dp0"

if not exist .venv (
    echo Creating virtual environment...
    py -m venv .venv
)

call .venv\Scripts\activate.bat

python -m pip install --upgrade pip
python -m pip install -r requirements.txt

if not exist models (
    echo Training Rasa model...
    rasa train
)

echo Starting Rasa server on http://localhost:5005...
start "Rasa" cmd /k "call .venv\Scripts\activate.bat && rasa run --enable-api --cors ""*"" --port 5005"

echo Waiting for Rasa to start...
timeout /t 10 /nobreak >nul

echo Starting Flask app on http://localhost:3000...
start "Flask" cmd /k "call .venv\Scripts\activate.bat && python app.py"

echo.
echo Chatbot started successfully.
echo Rasa: http://localhost:5005
echo Flask: http://localhost:3000
echo.
exit /b 0
