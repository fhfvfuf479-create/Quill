@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

set "PROJECT=%~dp0"
set "TOOLS=%PROJECT%tools"
set "FFMPEG_DIR=%TOOLS%\ffmpeg"
set "YTDLP_DIR=%TOOLS%\ytdlp"

echo ============================================
echo   Download FFmpeg + yt-dlp for Quill
echo ============================================
echo.

if not exist "%TOOLS%" mkdir "%TOOLS%"
if not exist "%FFMPEG_DIR%" mkdir "%FFMPEG_DIR%"
if not exist "%YTDLP_DIR%" mkdir "%YTDLP_DIR%"

echo [1/2] Downloading FFmpeg (this may take 1-3 minutes)...
if exist "%FFMPEG_DIR%\ffmpeg.exe" (
    echo   FFmpeg already exists, skipping.
) else (
    echo   Downloading ffmpeg-release-essentials.zip ...
    powershell -ExecutionPolicy Bypass -Command ^
        "$url='https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip';" ^
        "$out='%FFMPEG_DIR%\ffmpeg.zip';" ^
        "Write-Host 'Downloading...';" ^
        "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12;" ^
        "Invoke-WebRequest -Uri $url -OutFile $out -UseBasicParsing;" ^
        "Write-Host 'Done.';" ^
        "Write-Host 'Extracting...';" ^
        "$extractPath='%FFMPEG_DIR%';" ^
        "Expand-Archive -Path $out -DestinationPath $extractPath -Force;" ^
        "Write-Host 'Extracted.';" ^
        "Get-ChildItem -Path $extractPath -Recurse -Filter 'ffmpeg.exe' |" ^
        "  Where-Object { $_.DirectoryName -match 'bin' } |" ^
        "  ForEach-Object { Move-Item $_.FullName (Join-Path $extractPath 'ffmpeg.exe') -Force; Write-Host ('Moved ' + $_.Name) };" ^
        "Remove-Item -Path (Join-Path $extractPath 'ffmpeg.zip') -Force -ErrorAction SilentlyContinue;" ^
        "Get-ChildItem -Path $extractPath -Directory | Where-Object { $_.Name -match 'ffmpeg-release' } | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue;" ^
        "Write-Host 'FFmpeg ready.'"
    if exist "%FFMPEG_DIR%\ffmpeg.exe" (
        echo   FFmpeg downloaded successfully!
    ) else (
        echo   [ERROR] FFmpeg download failed. Please check your network.
    )
)

echo.
echo [2/2] Downloading yt-dlp...
if exist "%YTDLP_DIR%\yt-dlp.exe" (
    echo   yt-dlp already exists, skipping.
) else (
    echo   Downloading yt-dlp.exe ...
    powershell -ExecutionPolicy Bypass -Command ^
        "$url='https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe';" ^
        "$out='%YTDLP_DIR%\yt-dlp.exe';" ^
        "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12;" ^
        "Invoke-WebRequest -Uri $url -OutFile $out -UseBasicParsing;" ^
        "Write-Host 'yt-dlp ready.'"
    if exist "%YTDLP_DIR%\yt-dlp.exe" (
        echo   yt-dlp downloaded successfully!
    ) else (
        echo   [ERROR] yt-dlp download failed. Please check your network.
    )
)

echo.
echo ============================================
echo   Verification:
for %%f in ("%FFMPEG_DIR%\ffmpeg.exe") do echo   FFmpeg: %%~zf bytes
for %%f in ("%YTDLP_DIR%\yt-dlp.exe") do echo   yt-dlp: %%~zf bytes
echo ============================================
echo.
echo Now you can run build-exe.bat to package everything.
pause
