@echo off
rem ---------------------------------------------------------------------------
rem  A copier DANS le dossier d'installation (a cote de GestionTroupeau.exe),
rem  puis double-clic. Verifie que CETTE copie sait demarrer QtWebEngine
rem  (aucun Python, aucun Qt, aucun pilote special a installer).
rem ---------------------------------------------------------------------------
setlocal
cd /d "%~dp0"

echo ==========================================================
echo   Verification de GestionTroupeau
echo ==========================================================
echo   dossier : %CD%
echo.

if not exist "GestionTroupeau.exe" goto no_exe

set "KO=0"
call :check "_internal\PyQt6\QtWebEngineWidgets.pyd"
call :check "_internal\PyQt6\QtWebEngineCore.pyd"
call :check "_internal\PyQt6\QtWebChannel.pyd"
call :check "_internal\PyQt6\Qt6\bin\Qt6WebEngineCore.dll"
call :check "_internal\PyQt6\Qt6\bin\Qt6WebEngineWidgets.dll"
call :check "_internal\PyQt6\Qt6\bin\QtWebEngineProcess.exe"
call :check "_internal\PyQt6\Qt6\resources\qtwebengine_resources.pak"
call :check "_internal\PyQt6\Qt6\resources\icudtl.dat"
call :check "_internal\webui\static\index.html"

echo.
if not "%KO%"=="0" goto echec

echo   Test du moteur WebView en cours...
start /wait "" GestionTroupeau.exe --webui-probe
echo.
if errorlevel 1 goto echec_probe

echo   Diagnostic des compléments (runtime\.) ...
start /wait "" GestionTroupeau.exe --portable-check >nul 2>&1
echo   -> portable_report.txt
echo.
echo   RESULTAT : OK - cette copie fonctionnera sur cette machine.
echo              Vous pouvez lancer GestionTroupeau.exe normalement.
echo.
pause
exit /b 0

:check
if exist %1 (
    echo   [OK]      %~1
) else (
    echo   [MANQUE]  %~1
    set "KO=1"
)
exit /b 0

:echec
echo   RESULTAT : ECHEC - des fichiers du moteur WebView sont absents.
echo              Le dossier a ete copie de facon incomplete ou l'antivirus
echo              les a supprimes : recopiez le dossier d'installation
echo              et ajoutez une exception antivirus.
echo.
pause
exit /b 1

:echec_probe
echo   RESULTAT : ECHEC - les fichiers sont la mais le moteur ne demarre pas.
echo.
echo   A verifier :
echo    1. Antivirus : exception pour ce dossier.
echo    2. Journal : %%USERPROFILE%%\.gestion_troupeau\logs\frontend.log
echo    3. Pilotes graphiques : testez avec
echo          set QTWEBENGINE_CHROMIUM_FLAGS=--disable-gpu
echo          GestionTroupeau.exe --webui-probe
echo.
pause
exit /b 1

:no_exe
echo   ERREUR : GestionTroupeau.exe introuvable.
echo            Placez ce .bat DANS le dossier d'installation.
pause
exit /b 2
