@echo off
rem =====================================================================
rem Quill v0.3.0 portable build script (onedir, all-bundled)
rem 产物：dist\Quill\（便携目录）与 dist\Quill-v0.3.0-portable.zip
rem =====================================================================
setlocal
cd /d "%~dp0"

set PYTHON=%~dp0.venv314\Scripts\python.exe
if not exist "%PYTHON%" (
    echo [ERROR] venv not found: %PYTHON%
    echo Please create it first: uv venv .venv314 ^&^& uv pip install ...
    exit /b 1
)

echo [1/5] Checking PyInstaller...
%PYTHON% -c "import PyInstaller" 2>nul
if errorlevel 1 (
    %PYTHON% -m pip install pyinstaller
)

echo [2/5] Checking frontend build...
if not exist "frontend\dist\index.html" (
    echo   frontend/dist missing, building...
    pushd frontend
    call npm install
    call npm run build
    popd
) else (
    echo   frontend/dist OK
)

echo [3/5] Running PyInstaller (onedir)...
%PYTHON% -m PyInstaller quill.spec --clean --noconfirm
if errorlevel 1 (
    echo [ERROR] PyInstaller failed
    exit /b 1
)

echo [4/5] Pruning QtWebEngine locales + devtools resources...
set "LOCALES=%~dp0dist\Quill\_internal\PyQt6\Qt6\translations\qtwebengine_locales"
if exist "%LOCALES%" (
    for %%f in ("%LOCALES%\*.pak") do (
        if /i not "%%~nf"=="en-US" if /i not "%%~nf"=="zh-CN" if /i not "%%~nf"=="zh-TW" (
            del "%%f"
        )
    )
    echo   locales pruned
) else (
    echo   locales dir not found, skip
)
rem devtools 调试资源仅开发用（83MB），发布包删除
set "QTRES=%~dp0dist\Quill\_internal\PyQt6\Qt6\resources"
if exist "%QTRES%\qtwebengine_devtools_resources.debug.pak" del "%QTRES%\qtwebengine_devtools_resources.debug.pak"
if exist "%QTRES%\qtwebengine_devtools_resources.pak" del "%QTRES%\qtwebengine_devtools_resources.pak"
echo   devtools resources pruned

echo [5/5] Creating portable zip...
powershell -NoProfile -Command "if (Test-Path 'dist\Quill-v0.3.0-portable.zip') { Remove-Item 'dist\Quill-v0.3.0-portable.zip' -Force }; Compress-Archive -Path 'dist\Quill\*' -DestinationPath 'dist\Quill-v0.3.0-portable.zip' -Force"

echo.
echo ============================================================
echo Build complete:
echo   portable dir : dist\Quill\
echo   zip          : dist\Quill-v0.3.0-portable.zip
echo ============================================================
endlocal
