@echo off
chcp 65001 >nul
setlocal

set "ROOT=C:\Users/user\Desktop\modbus_project"
set "FRONTEND=%ROOT%\vue-vben-admin-5.5.9"

:menu
cls
echo ========================================
echo           Modbus 项目一键启动
echo ========================================
echo.
echo  1. 启动 Modbus Simulator
echo     uv run analog_data\Modbus_Simulator.py
echo.
echo  2. 启动 Modbus Tool
echo     uv run ModbusToDB\Modbus_Tool.py
echo.
echo  3. 启动 FastAPI GUI
echo     uv run Fastapi\fastapi_gui.py
echo.
echo  4. 启动前端 dev:ele
echo     pnpm dev:ele
echo.
echo  0. 退出
echo.
set /p "choice=请输入要启动的编号："

if "%choice%"=="1" goto simulator
if "%choice%"=="2" goto modbus_tool
if "%choice%"=="3" goto fastapi_gui
if "%choice%"=="4" goto frontend
if "%choice%"=="0" goto end

echo.
echo 输入无效，请重新选择。
pause >nul
goto menu

:simulator
start "Modbus Simulator" cmd /k "cd /d ""%ROOT%"" && uv run analog_data\Modbus_Simulator.py"
goto launched

:modbus_tool
start "Modbus Tool" cmd /k "cd /d ""%ROOT%"" && uv run ModbusToDB\Modbus_Tool.py"
goto launched

:fastapi_gui
start "FastAPI GUI" cmd /k "cd /d ""%ROOT%"" && uv run Fastapi\fastapi_gui.py"
goto launched

:frontend
start "Frontend dev:ele" cmd /k "cd /d ""%FRONTEND%"" && pnpm dev:ele"
goto launched

:launched
echo.
echo 已在新窗口启动。
pause
goto menu

:end
endlocal
exit /b 0
