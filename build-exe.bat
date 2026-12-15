@echo off
setlocal
set "PROJECT_DIR=%~dp0"
set "PYTHON_EXE=C:\Users\Lenovo\.workbuddy\binaries\python\versions\3.13.12\python.exe"
set "NODE_EXE=C:\Users\Lenovo\.workbuddy\binaries\node\versions\22.22.2\node.exe"
set "VITE_JS=%PROJECT_DIR%frontend\node_modules\vite\bin\vite.js"
set "OUTPUT_DIR=%PROJECT_DIR%v0.2.0"
set "DIST_DIR=%PROJECT_DIR%dist"
set "BUILD_DIR=%PROJECT_DIR%build"
set "PYI_SPEC=%PROJECT_DIR%quill.spec"

echo ============================================
echo   Quill v0.2.0 - Packaging
echo ============================================
echo.

REM ===== Step 1: Build frontend =====
echo [1/4] Building frontend...
cd /d "%PROJECT_DIR%frontend"
"%NODE_EXE%" "%VITE_JS%" build
if errorlevel 1 (
    echo.
    echo [ERROR] Frontend build failed!
    pause
    goto END
)
cd /d "%PROJECT_DIR%"
echo   OK.

REM ===== Step 2: Ensure PyInstaller is available =====
echo.
echo [2/4] Checking PyInstaller...
"%PYTHON_EXE%" -c "import PyInstaller" 2>nul
if errorlevel 1 (
    echo   Not installed, running pip install...
    "%PYTHON_EXE%" -m pip install pyinstaller
    if errorlevel 1 (
        echo [ERROR] Failed to install PyInstaller
        pause
        goto END
    )
)
echo   OK.

REM ===== Step 3: Run PyInstaller =====
echo.
echo [3/4] Running PyInstaller (this may take 5-15 min)...
if exist "%DIST_DIR%" rmdir /s /q "%DIST_DIR%"
if exist "%BUILD_DIR%" rmdir /s /q "%BUILD_DIR%"

"%PYTHON_EXE%" -m PyInstaller "%PYI_SPEC%" --clean --noconfirm
if errorlevel 1 (
    echo.
    echo [ERROR] PyInstaller build failed!
    pause
    goto END
)

if not exist "%DIST_DIR%\Quill\Quill.exe" (
    echo [ERROR] Quill.exe not found after PyInstaller build!
    pause
    goto END
)
echo   OK.

REM ===== Step 4: Copy files to v0.2.0 output =====
echo.
echo [4/4] Copying to "%OUTPUT_DIR%" ...
if exist "%OUTPUT_DIR%" rmdir /s /q "%OUTPUT_DIR%"
mkdir "%OUTPUT_DIR%"

xcopy "%DIST_DIR%\Quill\*.*" "%OUTPUT_DIR%\" /s /e /i /h /y
if errorlevel 1 (
    echo.
    echo [ERROR] xcopy failed, trying robocopy...
    robocopy "%DIST_DIR%\Quill" "%OUTPUT_DIR%" /e /is /it
    REM robocopy returns 0-7 as success codes, not just 0
    if errorlevel 8 (
        echo [ERROR] Failed to copy files!
        pause
        goto END
    )
)

echo.
echo ============================================
echo   Packaging complete!
echo   Output folder: %OUTPUT_DIR%
echo   Launch:        %OUTPUT_DIR%\Quill.exe
echo ============================================
pause
goto :EOF

:END
echo.
echo Build stopped due to error.
pause
endlocal
