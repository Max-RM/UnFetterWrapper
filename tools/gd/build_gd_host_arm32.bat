@echo off
setlocal EnableExtensions

rem Builds UnFetterWrapper.GeometryDash.exe and UnFetterWrapper.DLL. Pass diagnostics for tracing.
set "FLAGS=-DNDEBUG -Wno-unused-function -Wno-unused-variable -Wno-unused-but-set-variable"
set "SUBSYSTEM=windows"
if /i "%~1"=="diagnostics" (
  set "FLAGS="
  set "SUBSYSTEM=console"
  if not defined DIST set "DIST=dist-gd-debug"
)
rem Imports KERNEL32 only (d3d11.dll + combase.dll + GeometryJumpComponent.dll are loaded at run time).
rem Same toolchain as build_m0probe_arm32.bat.  Overridable: LLVM_BIN SDKROOT SDKVER MSVCINC BUILD DIST

cd /d "%~dp0..\.."
if not defined LLVM_BIN set "LLVM_BIN=D:\repo\llvm-rt\scratch\RT23P\build-rt21\bin"
if not defined SDKVER set "SDKVER=10.0.19041.0"
if not defined SDKROOT set "SDKROOT=D:\Windows Kits\10"
if not defined MSVCINC set "MSVCINC=D:\Program Files\vs22buildtools\VC\Tools\MSVC\14.44.35207\include"
if not defined BUILD set "BUILD=build-gd\obj-arm32"
if not defined DIST set "DIST=dist-gd"
set "UM=%SDKROOT%\Lib\%SDKVER%\um\arm"
set "INC=%SDKROOT%\Include\%SDKVER%"

if not exist "%BUILD%" mkdir "%BUILD%" || exit /b 1
if not exist "%DIST%" mkdir "%DIST%" || exit /b 1

for %%G in (gd_host launcher) do "%LLVM_BIN%\clang.exe" --target=thumbv7-pc-windows-msvc -march=armv7-a -mfpu=neon -mfloat-abi=hard -O2 -ffreestanding -fno-builtin -fno-stack-protector -Wall -Wno-microsoft-cast -Wno-ignored-attributes -D_WIN32_WINNT=0x0603 -DWINVER=0x0603 -DUNFETTER_DLL %FLAGS% -isystem "%MSVCINC%" -isystem "%INC%\um" -isystem "%INC%\shared" -isystem "%INC%\ucrt" -c tools\gd\%%G.c -o "%BUILD%\%%G.obj" || exit /b 1
"%LLVM_BIN%\lld-link.exe" /dll /noentry /machine:arm /subsystem:windows,6.02 /nodefaultlib /brepro /out:"%DIST%\UnFetterWrapper.DLL" /implib:"%BUILD%\wrapper.lib" "%BUILD%\gd_host.obj" "%UM%\kernel32.lib" "%UM%\user32.lib" "%UM%\armrt.lib" || exit /b 1
"%LLVM_BIN%\lld-link.exe" /machine:arm /subsystem:%SUBSYSTEM%,6.02 /entry:mainCRTStartup /nodefaultlib /brepro /out:"%DIST%\UnFetterWrapper.GeometryDash.exe" "%BUILD%\launcher.obj" "%BUILD%\wrapper.lib" "%UM%\kernel32.lib" || exit /b 1
exit /b 0
