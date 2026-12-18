@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ==========================================
echo   Speaking Coach - Inicializador Windows
echo ==========================================

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Criando ambiente virtual Python ^(.venv^)...
    python -m venv .venv
    if errorlevel 1 (
        echo ERRO: Python nao encontrado. Instale o Python 3.11+ em python.org marcando "Add Python to PATH".
        pause
        exit /b 1
    )
)

echo [2/3] Verificando dependencias...
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt

if not exist ".env" (
    copy .env.example .env >nul
    echo.
    echo ATENCAO: Arquivo .env criado! Cole sua GEMINI_API_KEY nele ou na barra lateral do app.
)

echo [3/3] Iniciando o Speaking Coach...
streamlit run app.py
pause
