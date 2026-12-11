@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ========================================
echo  PDKS — pdks_setup.exe
echo ========================================
echo.

where python >nul 2>&1
if errorlevel 1 (
  echo Python bu PC'de gerekli ^(sadece DERLEME^).
  pause
  exit /b 1
)

if not exist "tools\nssm.exe" (
  echo tools\nssm.exe yok!
  pause
  exit /b 1
)

set "ISCC="
if exist "%LocalAppData%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if "%ISCC%"=="" (
  echo Inno Setup 6 bulunamadi.
  echo Kurun: winget install JRSoftware.InnoSetup
  pause
  exit /b 1
)

echo [1/3] Bagimliliklar...
python -m pip install -q --upgrade pip
python -m pip install -q -r requirements-sync.txt pyinstaller
if errorlevel 1 goto :fail

echo [2/4] PDKSSync ajani ^(PyInstaller^)...
python -m PyInstaller --noconfirm --clean PDKSSync.spec
if errorlevel 1 goto :fail
if not exist "dist\PDKSSync\PDKSSync.exe" (
  echo PDKSSync.exe olusmadi.
  goto :fail
)

echo [3/4] PDKS paneli ^(PyInstaller^)...
python -m PyInstaller --noconfirm --clean PDKS.spec
if errorlevel 1 goto :fail
if not exist "dist\PDKS.exe" (
  echo PDKS.exe olusmadi.
  goto :fail
)

echo [4/4] Klasik Windows Setup ^(Inno^)...
"%ISCC%" "installer\PDKSSync.iss"
if errorlevel 1 goto :fail

echo.
echo ========================================
echo  TAMAM — dagitilacak dosya:
echo    dist\installer\pdks_setup.exe
echo.
echo  Sube PC: yonetici olarak calistirin.
echo  Masaustunde PDKS kisayolu olusur.
echo ========================================
pause
exit /b 0

:fail
echo.
echo DERLEME BASARISIZ.
pause
exit /b 1
