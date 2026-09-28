@echo off
chcp 65001 > nul
setlocal enabledelayedexpansion

REM 设置基础路径
set NSSM_PATH=%~dp0nssm-2.24\win64
set BASE_PATH=%~dp0
set NGINX_PATH=%BASE_PATH%nginx-1.26.3
set NGINX_EXE=%NGINX_PATH%\nginx.exe

:menu
cls
echo ========================================
echo      服务管理器 - 请选择操作
echo ========================================
echo.
echo  [安装/卸载]
echo    1. 安装 Nginx 服务
echo    2. 重新安装 Nginx 服务（完全重装）
echo    3. 卸载/清理 Nginx 服务
echo.
echo  [服务控制]
echo    4. 启动 Nginx 服务
echo    5. 停止 Nginx 服务
echo    6. 重启 Nginx 服务
echo.
echo  [状态查看]
echo    7. 查看 Nginx 服务状态
echo    8. 查看 Nginx 服务详情
echo.
echo  [其他]
echo    0. 退出
echo.
echo ========================================
set /p choice=请输入数字选择操作: 

if "%choice%"=="1" goto install
if "%choice%"=="2" goto reinstall
if "%choice%"=="3" goto cleanup
if "%choice%"=="4" goto start
if "%choice%"=="5" goto stop
if "%choice%"=="6" goto restart
if "%choice%"=="7" goto status
if "%choice%"=="8" goto detail
if "%choice%"=="0" goto exit

echo [错误] 无效的选择，请重新输入
timeout /t 2 /nobreak > nul
goto menu

:install
cls
echo ========================================
echo      安装 Nginx 服务
echo ========================================
echo.
echo 当前目录: %BASE_PATH%
echo NSSM路径: %NSSM_PATH%
echo.

REM 切换到nssm目录
cd /d "%NSSM_PATH%"

echo 正在检查并清理旧服务（如果存在）...
echo.

REM 检查并清理Nginx服务
sc query Nginx >nul 2>&1
if %errorlevel% equ 0 (
    echo [信息] Nginx 服务已存在，正在移除...
    nssm stop Nginx >nul 2>&1
    timeout /t 2 /nobreak > nul
    nssm remove Nginx confirm >nul 2>&1
    timeout /t 1 /nobreak > nul
) else (
    echo [信息] Nginx 服务不存在，直接安装
)

echo.
echo 正在安装 Nginx 服务...

if not exist "%NGINX_EXE%" (
    echo [错误] 未找到 Nginx 可执行文件: %NGINX_EXE%
    pause
    goto menu
)

REM 安装 Nginx 服务
nssm install Nginx "%NGINX_EXE%"
if errorlevel 1 (
    echo [错误] 安装 Nginx 服务失败
    pause
    goto menu
)

REM 设置Nginx服务参数
nssm set Nginx AppDirectory "%NGINX_PATH%"
nssm set Nginx AppParameters "-c nginx.conf"
nssm set Nginx Description "Nginx Web服务器"
nssm set Nginx Start SERVICE_AUTO_START

REM 设置停止方法
nssm set Nginx AppStopMethodSkip 0
nssm set Nginx AppStopMethodConsole 1500

REM 配置服务停止时的行为
nssm set Nginx AppExit Default Restart
nssm set Nginx AppRestartDelay 5000

echo.
echo [成功] Nginx 服务安装完成！
echo.
echo [访问地址]
echo   - 前端页面: http://localhost/
echo.
echo [下一步] 按任意键返回主菜单，或输入 S 启动服务
set /p next=
if /i "%next%"=="S" goto start
goto menu

:reinstall
cls
echo ========================================
echo    完全回退并重装 Nginx 服务
echo ========================================
echo.
echo 第一步：终止所有 Nginx 进程...
taskkill /F /IM nginx.exe >nul 2>&1
timeout /t 2 /nobreak > nul

echo.
echo 第二步：使用 sc 命令强制删除服务...
sc delete Nginx >nul 2>&1
if %errorlevel% equ 0 (
    echo [成功] 已通过 sc delete 删除服务
) else (
    echo [信息] sc delete 失败或服务不存在
)

timeout /t 2 /nobreak > nul

echo.
echo 第三步：确认服务已删除...
sc query Nginx >nul 2>&1
if %errorlevel% equ 0 (
    echo [警告] 服务仍然存在！
    echo 请手动运行：services.msc 然后删除 Nginx 服务
    pause
    goto menu
) else (
    echo [成功] Nginx 服务已完全删除
)

echo.
echo 第四步：重新安装 Nginx 服务...
cd /d "%NSSM_PATH%"

if not exist "%NGINX_EXE%" (
    echo [错误] 未找到 Nginx: %NGINX_EXE%
    pause
    goto menu
)

REM 确保配置文件在 conf 目录
if not exist "%NGINX_PATH%\conf\nginx.conf" (
    echo [信息] 复制 nginx.conf 到 conf 目录...
    copy "%NGINX_PATH%\nginx.conf" "%NGINX_PATH%\conf\nginx.conf" >nul
)

REM 安装服务
nssm install Nginx "%NGINX_EXE%"
if errorlevel 1 (
    echo [错误] 安装失败
    pause
    goto menu
)

REM 配置服务
nssm set Nginx AppDirectory "%NGINX_PATH%"
nssm set Nginx AppParameters "-c nginx.conf"
nssm set Nginx Description "Nginx Web服务器"
nssm set Nginx Start SERVICE_AUTO_START
nssm set Nginx AppExit Default Restart
nssm set Nginx AppRestartDelay 5000

echo.
echo 第五步：启动服务...
nssm start Nginx
timeout /t 3 /nobreak > nul

echo.
echo ========================================
echo     最终状态检查
echo ========================================
sc query Nginx

echo.
echo [成功] 重装完成！
echo.
echo 如果服务状态仍然是 PAUSED：
echo 1. 检查 nginx-1.26.3\conf\nginx.conf 是否存在
echo 2. 检查 Nginx 配置文件语法是否正确
echo 3. 手动运行 nginx.exe 测试是否能启动
echo.
pause
goto menu

:cleanup
cls
echo ========================================
echo      卸载/清理 Nginx 服务
echo ========================================
echo.

cd /d "%NSSM_PATH%"

echo [1/3] 停止 Nginx 服务...
nssm stop Nginx >nul 2>&1
timeout /t 2 /nobreak > nul

echo [2/3] 移除 Nginx 服务...
nssm remove Nginx confirm >nul 2>&1

echo [3/3] 检查系统服务状态...
sc query Nginx >nul 2>&1
if %errorlevel% equ 0 (
    echo [警告] Nginx 服务仍然存在，尝试强制删除...
    sc delete Nginx
) else (
    echo [成功] Nginx 服务已移除
)

echo.
echo ========================================
echo     清理完成！
echo ========================================
echo 现在可以重新运行安装操作
echo.
pause
goto menu

:start
cls
echo ========================================
echo      启动 Nginx 服务
echo ========================================
echo.

cd /d "%NSSM_PATH%"

echo 正在启动 Nginx 服务...
nssm start Nginx
timeout /t 2 /nobreak > nul

echo.
echo Nginx 服务状态:
nssm status Nginx

echo.
echo ========================================
echo 注：服务可能需要几秒钟完全启动
echo ========================================
echo.
echo 访问地址：
echo   - 前端:  http://localhost/
echo.
pause
goto menu

:stop
cls
echo ========================================
echo      停止 Nginx 服务
echo ========================================
echo.

cd /d "%NSSM_PATH%"

echo 正在停止 Nginx 服务...
nssm stop Nginx
timeout /t 2 /nobreak > nul

echo.
echo Nginx 服务状态:
nssm status Nginx

echo.
echo ========================================
echo Nginx 服务已停止
echo ========================================
echo.
pause
goto menu

:restart
cls
echo ========================================
echo      重启 Nginx 服务
echo ========================================
echo.

cd /d "%NSSM_PATH%"

echo 第一步：停止 Nginx 服务...
nssm stop Nginx
timeout /t 2 /nobreak > nul

echo.
echo 第二步：等待服务完全停止...
timeout /t 2 /nobreak > nul

echo.
echo 第三步：启动 Nginx 服务...
nssm start Nginx
timeout /t 2 /nobreak > nul

echo.
echo ========================================
echo     服务状态检查
echo ========================================
echo.
echo Nginx 服务状态:
nssm status Nginx

echo.
echo ========================================
echo 重启完成！
echo ========================================
echo.
echo 访问地址：
echo   - 前端: http://localhost/
echo.
echo 服务可能需要几秒钟完全启动
echo.
pause
goto menu

:status
cls
echo ========================================
echo      Nginx 服务状态
echo ========================================
echo.

cd /d "%NSSM_PATH%"

echo [服务状态]
echo ------------
nssm status Nginx
echo.
nssm get Nginx AppPath

echo.
echo.
echo 按任意键返回主菜单...
pause > nul
goto menu

:detail
cls
echo ========================================
echo      Nginx 服务详情
echo ========================================
echo.

cd /d "%NSSM_PATH%"

nssm dump Nginx

echo.
echo.
echo 按任意键返回主菜单...
pause > nul
goto menu

:exit
echo.
echo 感谢使用，再见！
timeout /t 1 /nobreak > nul
exit /b 0
