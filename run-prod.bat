@echo off
set "PROJECT_DIR=%~dp0"
set "PYTHON_EXE=C:\Users\Lenovo\.workbuddy\binaries\python\versions\3.13.12\python.exe"
set "NODE_EXE=C:\Users\Lenovo\.workbuddy\binaries\node\versions\22.22.2\node.exe"
set "VITE_JS=%PROJECT_DIR%frontend\node_modules\vite\bin\vite.js"

echo ============================================
echo   Quill v0.2.0
echo ============================================
echo.

echo [1/2] Building frontend...
cd /d "%PROJECT_DIR%frontend"
"%NODE_EXE%" "%VITE_JS%" build
if errorlevel 1 (
    echo.
    echo [ERROR] Build failed!
    pause
    goto END
)
cd /d "%PROJECT_DIR%"

echo.
echo [2/2] Starting Quill...
"%PYTHON_EXE%" -u "%PROJECT_DIR%src\quill\app.py"

:END
pause
