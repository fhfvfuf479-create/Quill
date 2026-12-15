@echo off
chcp 65001 >nul
setlocal

set "PROJECT=%~dp0"
set "PYTHON=C:\Users\Lenovo\.workbuddy\binaries\python\versions\3.13.12\python.exe"
set "DIST=%PROJECT%dist\Quill"
set "TARGET=D:\AISoftware\Quill\v0.2.0"

echo.
echo ============================================
echo   Quill v0.2.0 - One-Click Final Deploy
echo ============================================
echo.

if not exist "%DIST%\Quill.exe" (
    echo [ERROR] dist\Quill\Quill.exe not found!
    pause
    exit /b 1
)

echo [1/3] Downloading FFmpeg + yt-dlp...
"%PYTHON%" "%PROJECT%_download_and_bundle.py"
echo.

echo [2/3] Removing old target...
if exist "%TARGET%" rmdir /s /q "%TARGET%"

echo [3/3] Copying to %TARGET% ...
robocopy "%DIST%" "%TARGET%" /E /NFL /NDL /NJH /NJS /NC /NS /NP

echo.
echo ============================================
echo Done! Check these files:
dir "%TARGET%\Quill.exe" 2>nul && echo   Quill.exe: OK || echo   Quill.exe: MISSING
dir "%TARGET%\_internal\tools\ffmpeg\ffmpeg.exe" 2>nul && echo   FFmpeg: OK || echo   FFmpeg: MISSING
dir "%TARGET%\_internal\tools\ytdlp\yt-dlp.exe" 2>nul && echo   yt-dlp: OK || echo   yt-dlp: MISSING
echo ============================================
echo.
echo Press any key to exit...
pause >nul
