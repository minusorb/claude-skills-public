@echo off
cd /d "%~dp0"
call "C:\Program Files\Microsoft Visual Studio\2022\Enterprise\VC\Auxiliary\Build\vcvars64.bat" >nul
set WV2=%USERPROFILE%\.claude\ed\tools\wv2\pkg\build\native
cl /nologo /LD /EHa /O2 /MT ed_cheat.cpp user32.lib /Fe:app\ed_cheat.dll /Fo:%TEMP%\ed_cheat.obj /link /IMPLIB:%TEMP%\ed_cheat.lib || exit /b 1
rc /nologo /fo %TEMP%\ed_launcher.res ed_launcher.rc || exit /b 1
cl /nologo /EHsc /O2 /MT /std:c++17 /I"%WV2%\include" ed_launcher.cpp %TEMP%\ed_launcher.res /Fe:app\ed_launcher.exe /Fo:%TEMP%\ed_launcher.obj /link /SUBSYSTEM:WINDOWS "%WV2%\x64\WebView2LoaderStatic.lib" user32.lib gdi32.lib ole32.lib dwmapi.lib advapi32.lib shell32.lib version.lib || exit /b 1
for /f "usebackq delims=" %%d in (`powershell -NoProfile -Command "[Environment]::GetFolderPath('Desktop')"`) do copy /y app\ed_launcher.exe "%%d\ed.exe" >nul
echo built
