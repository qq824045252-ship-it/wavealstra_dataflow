@echo off
setlocal

cd /d "%~dp0"

cls
echo ========================================
echo              Build Menu
echo ========================================
echo.
echo  1. Build FastAPIGUI
echo  2. Build ModbusTool
echo  3. Build ModbusSimulator
echo  4. Build VirtualPet
echo  5. Build All
echo  0. Exit
echo.
set /p "choice=Please enter build number: "

if "%choice%"=="0" exit /b 0

if "%choice%"=="1" (
    echo.
    echo ========================================
    echo Building FastAPIGUI...
    echo ========================================
    uv run python -m PyInstaller FastAPIGUI.spec --clean --noconfirm
    if errorlevel 1 (
        echo.
        echo [ERROR] Build failed. Please check the log above.
        pause
        exit /b 1
    )
    echo.
    echo [OK] FastAPIGUI build finished successfully.
    echo FastAPIGUI: dist\FastAPIGUI\FastAPIGUI.exe
    pause
    exit /b 0
)

if "%choice%"=="2" (
    echo.
    echo ========================================
    echo Building ModbusTool...
    echo ========================================
    uv run python -m PyInstaller ModbusTool.spec --clean --noconfirm
    if errorlevel 1 (
        echo.
        echo [ERROR] Build failed. Please check the log above.
        pause
        exit /b 1
    )
    echo.
    echo [OK] ModbusTool build finished successfully.
    echo ModbusTool: dist\ModbusTool\ModbusTool.exe
    pause
    exit /b 0
)

if "%choice%"=="3" (
    echo.
    echo ========================================
    echo Building ModbusSimulator...
    echo ========================================
    uv run python -m PyInstaller ModbusSimulator.spec --clean --noconfirm
    if errorlevel 1 (
        echo.
        echo [ERROR] Build failed. Please check the log above.
        pause
        exit /b 1
    )
    echo.
    echo [OK] ModbusSimulator build finished successfully.
    echo ModbusSimulator: dist\ModbusSimulator\ModbusSimulator.exe
    pause
    exit /b 0
)

if "%choice%"=="4" (
    echo.
    echo ========================================
    echo Building VirtualPet...
    echo ========================================
    uv run python -m PyInstaller VirtualPet.spec --clean --noconfirm
    if errorlevel 1 (
        echo.
        echo [ERROR] Build failed. Please check the log above.
        pause
        exit /b 1
    )
    echo.
    echo [OK] VirtualPet build finished successfully.
    echo VirtualPet: dist\VirtualPet\VirtualPet.exe
    pause
    exit /b 0
)

if "%choice%"=="5" (
    echo.
    echo ========================================
    echo Building FastAPIGUI...
    echo ========================================
    uv run python -m PyInstaller FastAPIGUI.spec --clean --noconfirm
    if errorlevel 1 (
        echo.
        echo [ERROR] Build failed. Please check the log above.
        pause
        exit /b 1
    )

    echo.
    echo ========================================
    echo Building ModbusTool...
    echo ========================================
    uv run python -m PyInstaller ModbusTool.spec --clean --noconfirm
    if errorlevel 1 (
        echo.
        echo [ERROR] Build failed. Please check the log above.
        pause
        exit /b 1
    )

    echo.
    echo ========================================
    echo Building ModbusSimulator...
    echo ========================================
    uv run python -m PyInstaller ModbusSimulator.spec --clean --noconfirm
    if errorlevel 1 (
        echo.
        echo [ERROR] Build failed. Please check the log above.
        pause
        exit /b 1
    )

    echo.
    echo ========================================
    echo Building VirtualPet...
    echo ========================================
    uv run python -m PyInstaller VirtualPet.spec --clean --noconfirm
    if errorlevel 1 (
        echo.
        echo [ERROR] Build failed. Please check the log above.
        pause
        exit /b 1
    )

    echo.
    echo [OK] All builds finished successfully.
    echo FastAPIGUI: dist\FastAPIGUI\FastAPIGUI.exe
    echo ModbusTool: dist\ModbusTool\ModbusTool.exe
    echo ModbusSimulator: dist\ModbusSimulator\ModbusSimulator.exe
    echo VirtualPet: dist\VirtualPet\VirtualPet.exe
    pause
    exit /b 0
)

echo.
echo Invalid input.
pause
exit /b 1
