@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

set "PROJECT=%~dp0"
set "PYTHON=C:\Users\Lenovo\.workbuddy\binaries\python\versions\3.13.12\python.exe"
set "DIST=%PROJECT%dist\Quill"
set "TARGET=D:\AISoftware\Quill\v0.2.0"

echo.
echo ============================================
echo   Quill v0.2.0 - One-Click Deploy
echo   (Download FFmpeg + yt-dlp ^> Copy to target)
echo ============================================
echo.

if not exist "%DIST%\Quill.exe" (
    echo [ERROR] dist\Quill\Quill.exe not found!
    echo Please run build-exe.bat first.
    pause
    exit /b 1
)

echo [1/3] Downloading FFmpeg + yt-dlp into dist\Quill\_internal\tools\ ...
"%PYTHON%" "%PROJECT%_download_and_bundle.py"
if errorlevel 1 (
    echo [WARN] Download had issues, but continuing...
)

echo.
echo [2/3] Cleaning old target directory...
if exist "%TARGET%" (
    echo   Removing old files...
    rmdir /s /q "%TARGET%" 2>nul
    if exist "%TARGET%" (
        echo   [WARN] Some files may be locked. Close Quill.exe if running, then retry.
    )
)

echo.
echo [3/3] Copying dist\Quill to %TARGET% ...
echo   (This may take 30-60 seconds for large files like torch.dll)
robocopy "%DIST%" "%TARGET%" /E /NFL /NDL /NJH /NJS /NC /NS /NP
set "RC=%ERRORLEVEL%"

if %RC% GEQ 8 (
    echo [ERROR] Copy failed! robocopy exit code: %RC%
    pause
    exit /b 1
)

echo.
echo ============================================
echo   Verification:
if exist "%TARGET%\Quill.exe" (
    echo   Quill.exe          OK
) else (
    echo   Quill.exe          MISSING!
)
if exist "%TARGET%\_internal\tools\ffmpeg\ffmpeg.exe" (
    echo   FFmpeg             OK
) else (
    echo   FFmpeg             MISSING!
)
if exist "%TARGET%\_internal\tools\ytdlp\yt-dlp.exe" (
    echo   yt-dlp             OK
) else (
    echo   yt-dlp             MISSING!
)
if exist "%TARGET%\_internal\frontend\dist\index.html" (
    echo   Frontend           OK
) else (
    echo   Frontend           MISSING!
)
if exist "%TARGET%\_internal\PyQt6\QtWebEngineCore.pyd" (
    echo   QtWebEngine        OK
) else (
    echo   QtWebEngine        MISSING!
)
echo ============================================
echo.
echo Done! You can now go to:
echo   %TARGET%
echo and double-click Quill.exe to run.
echo.
pause
