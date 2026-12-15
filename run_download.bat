@echo off
chcp 65001 >nul
echo ============================================
echo  Quill FFmpeg & yt-dlp Downloader
echo ============================================
echo.

set "PYTHON=C:\Users\Lenovo\.workbuddy\binaries\python\versions\3.13.12\python.exe"
set "SCRIPT=d:\Workbuddy Home\Quill\Quill-v0.2.0\_download_and_bundle.py"

if not exist "%PYTHON%" (
    echo [ERROR] Python not found at: %PYTHON%
    pause
    exit /b 1
)

if not exist "%SCRIPT%" (
    echo [ERROR] Script not found at: %SCRIPT%
    pause
    exit /b 1
)

echo [INFO] Running download script...
echo.
"%PYTHON%" "%SCRIPT%"
echo.
echo [INFO] Exit code: %ERRORLEVEL%
pause