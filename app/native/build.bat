@echo off
setlocal
set "ROOT=%~dp0"
set "VS=C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools"
set "VCVER=14.44.35207"
set "SDKVER=10.0.26100.0"
set "WINSDK=C:\Program Files (x86)\Windows Kits\10"
set "VCBIN=%VS%\VC\Tools\MSVC\%VCVER%\bin\Hostx64\x64"

rem Set tool environment directly (avoids vcvars64.bat / reg.exe dependency)
set "PATH=%VCBIN%;%WINSDK%\bin\%SDKVER%\x64;%PATH%"
set "INCLUDE=%VS%\VC\Tools\MSVC\%VCVER%\include;%WINSDK%\Include\%SDKVER%\ucrt;%WINSDK%\Include\%SDKVER%\um;%WINSDK%\Include\%SDKVER%\shared;%WINSDK%\Include\%SDKVER%\winrt"
set "LIB=%VS%\VC\Tools\MSVC\%VCVER%\lib\x64;%WINSDK%\Lib\%SDKVER%\ucrt\x64;%WINSDK%\Lib\%SDKVER%\um\x64"

cd /d "%ROOT%"
where cl >nul 2>&1 || (echo [ERROR] cl.exe not found & exit /b 1)

echo [1/3] Compile resources...
rc /nologo /fo tripmap.res tripmap.rc
if errorlevel 1 exit /b 1

echo [2/3] Compile C source...
cl /nologo /c /O2 /W3 /Fotripmap.obj tripmap.c
if errorlevel 1 exit /b 1

echo [3/3] Link...
link /nologo /SUBSYSTEM:WINDOWS /MACHINE:X64 /OUT:..\tripmap.exe tripmap.obj tripmap.res sdk\WebView2LoaderStatic.lib
if errorlevel 1 exit /b 1

echo [OK] Built ..\tripmap.exe
