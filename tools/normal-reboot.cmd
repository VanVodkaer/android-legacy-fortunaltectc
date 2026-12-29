@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
title SM-G5309W 通过 USB 正常重启
set "PATH=C:\Software\platform-tools;%PATH%"
where adb.exe >nul 2>nul
if errorlevel 1 goto missing
set "LOADER="
set "BUILD="
set "VERSION="
set "REV="
set "CTCREC="
for /f "delims=" %%a in ('adb.exe -d shell getprop ro.bootloader 2^>nul') do set "LOADER=%%a"
if not "%LOADER%"=="G5309WKEU1AOI1" goto mismatch
for /f "delims=" %%a in ('adb.exe -d shell getprop ro.build.display.id 2^>nul') do set "BUILD=%%a"
for /f "delims=" %%a in ('adb.exe -d shell getprop ro.build.version.release 2^>nul') do set "VERSION=%%a"
for /f "delims=" %%a in ('adb.exe -d shell getprop ro.revision 2^>nul') do set "REV=%%a"
if "%BUILD%"=="KTU84P.G5309WZNU1AOE2" goto recovery
for /f "delims=" %%a in ('adb.exe -d shell getprop ro.ctc.recovery 2^>nul') do set "CTCREC=%%a"
if "%CTCREC%"=="rev11" goto twrp
if "%VERSION%"=="11" goto lineage
if not "%REV%"=="11" goto mismatch
if "%BUILD%"=="KTU84P.G5309WKEU1AOH2" goto stock
goto mismatch
:twrp
echo 已识别 SM-G5309W Rev11 专用 TWRP。
echo 如果手机正在安装、清理或校验，请关闭本窗口。
goto confirm
:recovery
echo 已识别本机的 CWM 6.0.5.1。
echo 如果手机正在安装、清理或校验，请关闭本窗口。
goto confirm
:stock
echo 已识别 SM-G5309W Rev11 原系统。
goto confirm
:lineage
set "BOARD="
for /f "delims=" %%a in ('adb.exe -d shell getprop ro.ctc.board 2^>nul') do set "BOARD=%%a"
if not "%BOARD%"=="G5309W-R11-AOI1" goto mismatch
echo 已识别 SM-G5309W Rev11 Android 11 测试包。
:confirm
if /i "%~1"=="--check" exit /b 0
echo.
echo 此工具只发出普通 ADB 重启请求，不刷机也不清除数据。
choice /C YN /N /M "确认手机空闲并立即重启到系统？[Y/N] "
if errorlevel 2 exit /b 0
if not errorlevel 1 exit /b 1
adb.exe -d reboot
if errorlevel 1 goto failed
echo 已发出普通重启请求，等待手机重新连接。
pause
exit /b 0
:missing
echo 未找到 Google Android 平台工具中的 adb.exe。
goto failed
:mismatch
echo 连接不唯一、未授权或型号不匹配。没有发送重启请求。
:failed
if /i not "%~1"=="--check" pause
exit /b 1
