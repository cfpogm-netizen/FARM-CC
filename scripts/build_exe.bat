@echo off
rem ---------------------------------------------------------------------------
rem  Construit dist\GestionTroupeau\ avec TOUT le moteur WebView inclus,
rem  verifie que l'exe produit demarre bien le moteur (sonde QtWebEngine),
rem  puis prepare le dossier a copier sur la machine cliente.
rem  Double-clic ou :  build_exe.bat
rem ---------------------------------------------------------------------------
setlocal
cd /d "%~dp0\.."

rem PyInstaller 6 one-file : l'exe est autonome, produit dans dist\ (pas de _internal).
set "OUT=dist\GestionTroupeau"
set "EXE=dist\GestionTroupeau.exe"

if not exist ".venv\Scripts\python.exe" (
    echo [ERREUR] Environnement .venv introuvable.
    echo    py -3.12 -m venv .venv
    echo    .venv\Scripts\python.exe -m pip install -r requirements.txt
    exit /b 1
)

".venv\Scripts\python.exe" -c "import PyQt6.QtWebEngineWidgets" >nul 2>&1
if errorlevel 1 (
    echo [ERREUR] PyQt6-WebEngine n'est pas installe dans .venv :
    echo    .venv\Scripts\python.exe -m pip install -r requirements.txt
    exit /b 1
)

echo === Construction du dossier de distribution (PyInstaller) ===
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean packaging\app.spec > build\build_exe.log 2>&1
if errorlevel 1 (
    echo [ERREUR] La construction a echoue. Journal : build\build_exe.log
    type build\build_exe.log
    exit /b 1
)
echo     OK : %EXE%

echo === Verification du moteur WebView dans l'exe ===
"%EXE%" --backend-probe
if errorlevel 1 (
    echo [ERREUR] La sonde WebView a echoue : cet exe ne fonctionnera pas ailleurs.
    echo          Journal : %USERPROFILE%\.gestion_troupeau\logs\frontend.log
    exit /b 1
)
echo     OK : moteur WebView operationnel.

echo === Preparation du dossier client ===
if not exist "%OUT%" mkdir "%OUT%"
copy /y "%EXE%" "%OUT%\" >nul
if not exist "%OUT%\runtime" mkdir "%OUT%\runtime"
copy /y scripts\verifier_client.bat "%OUT%\verifier_client.bat" >nul
copy /y scripts\clear_data.bat "%OUT%\clear_data.bat" >nul
copy /y docs\LIRE-MOI-client.txt "%OUT%\LIRE-MOI.txt" >nul 2>&1
echo     OK : verifier_client.bat, clear_data.bat et LIRE-MOI.txt ajoutes.

echo.
echo Termine : copiez le dossier %OUT% sur la machine cible.
echo   - GestionTroupeau.exe  : l'application (one-file, runtime Python/QtWebEngine inclus)
echo   - runtime\             : ajoutez ici un fichier manquant si besoin
endlocal
