@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo NOT: Sube kurulumu icin Python GEREKMEZ.
echo   1) Bu PC'de: build_setup.bat
echo   2) Subeye dagitin: dist\installer\PDKSSyncSetup.exe
echo.
echo Bu bat sadece gelistirme (kaynak kod + Python) icindir.
echo.
pause
net session >nul 2>&1
if %errorLevel% NEQ 0 (
  echo Yonetici olarak calistirin.
  pause
  exit /b 1
)
where python >nul 2>&1
if %errorLevel% NEQ 0 (
  echo Python yok. Sube icin PDKSSyncSetup.exe kullanin.
  pause
  exit /b 1
)
python setup_sync.py
pause
