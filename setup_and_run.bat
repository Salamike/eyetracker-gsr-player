@echo off
echo ========================================
echo Eye Tracking ^& GSR Visualization Player
echo ========================================
echo.

cd /d "%~dp0"

REM ========================================
REM ЭТАП 1: Проверка и установка окружения
REM ========================================

REM Проверка наличия conda
where conda >nul 2>&1
if %errorlevel% equ 0 (
    echo [1/4] Conda detected. Checking environment...
    
    REM Проверка существования окружения eyetracker_gsr
    conda env list | findstr "eyetracker_gsr" >nul 2>&1
    if %errorlevel% neq 0 (
        echo.
        echo Conda environment 'eyetracker_gsr' not found.
        echo Creating new environment...
        echo.
        conda create -n eyetracker_gsr python=3.9 -y
        if %errorlevel% neq 0 (
            echo.
            echo ERROR: Failed to create conda environment
            pause
            exit /b 1
        )
        echo.
        echo Environment created successfully!
        echo.
        echo [2/4] Installing dependencies...
        call conda activate eyetracker_gsr
        pip install -r requirements.txt
        if %errorlevel% neq 0 (
            echo.
            echo ERROR: Failed to install dependencies
            pause
            exit /b 1
        )
        echo.
        echo Dependencies installed successfully!
    ) else (
        echo Environment 'eyetracker_gsr' already exists.
        echo.
        echo [2/4] Activating environment...
        call conda activate eyetracker_gsr
        
        echo.
        echo [3/4] Checking dependencies...
        python -c "import PyQt5, numpy, pandas, cv2, mne, pyqtgraph" >nul 2>&1
        if errorlevel 1 (
            echo Some dependencies are missing. Installing...
            pip install -r requirements.txt
            if errorlevel 1 (
                echo.
                echo ERROR: Failed to install dependencies
                pause
                exit /b 1
            )
        ) else (
            echo All dependencies are installed.
        )
    )

) else (
    echo [1/4] Conda not found. Using system Python...
    echo.
    echo WARNING: Conda is recommended for better dependency management.
    echo Download from: https://www.anaconda.com/products/distribution
    echo.

    REM Проверка Python
    python --version >nul 2>&1
    if errorlevel 1 (
        echo ERROR: Python is not installed or not in PATH
        echo.
        echo Please install either:
        echo   1. Anaconda/Miniconda (recommended)
        echo   2. Python 3.8+ from https://www.python.org/
        pause
        exit /b 1
    )

    REM Проверка зависимостей
    echo [2/4] Checking dependencies...
    python -c "import PyQt5, numpy, pandas, cv2, mne, pyqtgraph" >nul 2>&1
    if errorlevel 1 (
        echo.
        echo Some dependencies are missing. Installing...
        echo [3/4] Installing from requirements.txt...
        pip install -r requirements.txt
        if errorlevel 1 (
            echo.
            echo ERROR: Failed to install dependencies
            pause
            exit /b 1
        )
        echo.
        echo Dependencies installed successfully!
    ) else (
        echo All dependencies are installed.
        echo [3/4] Skipping installation (already installed)
    )
)

echo.
echo ========================================
echo ENVIRONMENT INFO
echo ========================================

REM Показать информацию о Python и окружении
python -c "import sys; print('Python executable:', sys.executable); print('Python version:', sys.version.split()[0]); print('Environment path:', sys.prefix)"

REM Показать активное conda окружение (если есть)
if defined CONDA_DEFAULT_ENV (
    echo Conda environment: %CONDA_DEFAULT_ENV%
) else (
    echo Conda environment: Not using conda
)

echo.
echo Verifying installed packages...
python -c "import PyQt5, numpy, pandas, cv2, mne, pyqtgraph, scipy, PIL; print('✓ All required packages are installed')" 2>nul
if errorlevel 1 (
    echo WARNING: Some packages may be missing
    echo.
    python -c "try: import PyQt5; print('  ✓ PyQt5')\nexcept: print('  ✗ PyQt5')" 2>nul
    python -c "try: import numpy; print('  ✓ numpy')\nexcept: print('  ✗ numpy')" 2>nul
    python -c "try: import pandas; print('  ✓ pandas')\nexcept: print('  ✗ pandas')" 2>nul
    python -c "try: import cv2; print('  ✓ opencv-python')\nexcept: print('  ✗ opencv-python')" 2>nul
    python -c "try: import mne; print('  ✓ mne')\nexcept: print('  ✗ mne')" 2>nul
    python -c "try: import pyqtgraph; print('  ✓ pyqtgraph')\nexcept: print('  ✗ pyqtgraph')" 2>nul
    echo.
)

echo ========================================
echo.
echo [4/4] Starting application...
echo.

REM Очистка Python кеша для предотвращения проблем со старыми путями
if exist "eyetracker_gsr_player\__pycache__" (
    echo Cleaning Python cache...
    rmdir /s /q "eyetracker_gsr_player\__pycache__"
    echo Cache cleaned.
    echo.
)

REM Запуск приложения с передачей всех аргументов
python eyetracker_gsr_player\main.py %*

if errorlevel 1 (
    echo.
    echo ========================================
    echo ERROR: Application failed to start
    echo ========================================
    echo Check the error messages above
    echo.
    pause
    exit /b 1
)

REM Деактивация окружения при выходе (если использовался conda)
if defined CONDA_DEFAULT_ENV (
    call conda deactivate
)

echo.
echo Application closed successfully.
pause
