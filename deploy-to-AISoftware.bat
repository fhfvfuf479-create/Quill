@echo off
setlocal
set "SRC=%~dp0dist\Quill"
set "DST=D:\AISoftware\Quill\v0.2.0"

echo ============================================
echo   Quill v0.2.0 - Deploy to release folder
echo ============================================
echo.
echo Source:      %SRC%
echo Destination: %DST%
echo.

REM ===== Pre-check: is source newer than destination? =====
if not exist "%SRC%\Quill.exe" (
    echo [ERROR] Source Quill.exe not found!
    echo.
    echo Please run this FIRST:
    echo   1. Double-click build-exe.bat in project folder
    echo   2. Wait for PyInstaller to finish (5-15 min)
    echo   3. Then run deploy-to-AISoftware.bat again
    echo.
    pause
    goto END
)

for %%F in ("%SRC%\Quill.exe") do set SRC_TIME=%%~tF
if exist "%DST%\Quill.exe" (
    for %%F in ("%DST%\Quill.exe") do set DST_TIME=%%~tF
    echo Source Quill.exe time:     %SRC_TIME%
    echo Existing v0.2.0 time:       %DST_TIME%
    echo (If source is NOT newer, run build-exe.bat first)
    echo.
) else (
    echo First-time deploy to %DST%
    echo.
)

echo [1/3] Cleaning old release folder...
if exist "%DST%" (
    echo   Removing old v0.2.0 folder...
    rmdir /s /q "%DST%"
    if errorlevel 1 (
        echo.
        echo [WARNING] Cannot remove old folder!
        echo Possible causes:
        echo   - Quill.exe is still running (close it first)
        echo   - Explorer or antivirus is reading files in that folder
        echo.
        echo Please close any running Quill instances,
        echo or manually delete D:\AISoftware\Quill\v0.2.0,
        echo then try again.
        echo.
        pause
        goto END
    )
)
echo   OK.

echo.
echo [2/3] Creating target folder...
if not exist "D:\AISoftware\Quill" mkdir "D:\AISoftware\Quill"
mkdir "%DST%"
echo   OK.

echo.
echo [3/3] Copying files with robocopy (1-5 min)...
echo   Do NOT close this window until "Deployment complete" shows.
echo.
robocopy "%SRC%" "%DST%" /e /is /it /np /r:2 /w:2
REM robocopy: 0-7 = success, >=8 = error
if errorlevel 8 (
    echo.
    echo [ERROR] Copy failed with error code %ERRORLEVEL%!
    echo.
    pause
    goto END
)
echo.
echo   Copy OK.

echo.
echo ===== Quick verification =====
if exist "%DST%\Quill.exe" (
    echo   Quill.exe:            OK
) else (
    echo   [FAIL] Quill.exe missing!
    pause
    goto END
)
if exist "%DST%\_internal\PyQt6\QtWebEngineCore.pyd" (
    echo   PyQt6 WebEngine:      OK
) else (
    echo   [FAIL] QtWebEngineCore.pyd missing!
)
if exist "%DST%\_internal\frontend\dist\index.html" (
    echo   Frontend dist:        OK
) else (
    echo   [FAIL] frontend/dist/index.html missing!
)
if exist "%DST%\_internal\torch\lib\torch.dll" (
    echo   PyTorch:              OK
) else (
    echo   [WARNING] torch.dll not found (torch features may be missing)
)
echo ===============================

echo.
echo ============================================
echo   Deployment complete!
echo   Folder: %DST%
echo   Launch: %DST%\Quill.exe
echo ============================================
echo.
echo IMPORTANT — what changed in this build:
echo   1. Fixed exit crash "write() argument must be str, not bytes"
echo   2. Fixed env dialog blank/black list area after auto-fix
echo   3. Stronger guards so env items are never lost or truncated
echo   4. Fixed env check in frozen mode: bundled packages show as OK
echo   5. Fixed in-app "one-click fix" freezing the UI (now async)
echo   6. After fix, re-checks environment for fresh authoritative results
echo.
echo You can now send the entire v0.2.0 folder to others.
pause
goto :EOF

:END
echo.
echo Deploy stopped.
pause
endlocal
