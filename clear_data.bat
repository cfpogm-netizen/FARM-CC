@echo off
rem ---------------------------------------------------------------------------
rem  clear_data.bat  -  Remet la base de donnees a VIDE (mode demo)
rem
rem  A executer DANS le dossier de l'application, a cote de GestionTroupeau.exe.
rem
rem  - Efface Data\troupeau.db (et tous ses fichiers annexes : -wal, -shm).
rem  - NE touche PAS a Data\backups (sauvegardes conservees).
rem  - Au prochain lancement, GestionTroupeau.exe recree une base vide
rem    automatiquement (tables, reglages, groupes de vaches, aliments).
rem
rem  Aucune installation, aucun Python a installer.
rem ---------------------------------------------------------------------------
setlocal
cd /d "%~dp0"

echo ==========================================================
echo   clear_data - Remise a zero de la base de donnees
echo ==========================================================
echo.

if not exist "GestionTroupeau.exe" goto pas_installation

tasklist /FI "IMAGENAME eq GestionTroupeau.exe" 2>nul | findstr /I "GestionTroupeau.exe" >nul
if not errorlevel 1 goto encore_ouvert

if not exist "Data\troupeau.db" goto rien_a_faire

echo   Base actuelle : Data\troupeau.db
for %%A in ("Data\troupeau.db") do echo   Taille        : %%~zA octets
echo.
echo   ATTENTION : TOUS les animaux, evenements, lait, couts et reglages
echo   saisis dans cette base seront effaces definitivement.
echo   (Les fichiers de Data\backups ne sont PAS supprimes.)
echo.
choice /C ON /N /M "  Tapez O pour tout effacer, N pour annuler : "
if errorlevel 2 goto annule

echo.
echo   Suppression de la base...
del /f /q "Data\troupeau.db"       >nul 2>&1
del /f /q "Data\troupeau.db-wal"   >nul 2>&1
del /f /q "Data\troupeau.db-shm"   >nul 2>&1

if exist "Data\troupeau.db" (
    echo   ECHEC : impossible de supprimer la base.
    echo   Cause la plus frequente : GestionTroupeau.exe est encore ouvert.
    echo   Fermez l'application puis relancez clear_data.bat.
    echo.
    pause
    exit /b 1
)

echo   OK - base effacee.
echo.
echo   Au prochain lancement de GestionTroupeau.exe, une base vide sera
echo   creee automatiquement. Vous pourrez saisir vos propres donnees.
echo.
pause
exit /b 0

:encore_ouvert
echo   L'application est encore ouverte : fermez GestionTroupeau.exe
echo   puis relancez clear_data.bat.
echo.
pause
exit /b 1

:rien_a_faire
echo   Rien a effacer : aucune base a Data\troupeau.db.
echo   Elle sera creee vide au premier lancement de l'application.
echo.
pause
exit /b 0

:pas_installation
echo   ERREUR : GestionTroupeau.exe introuvable.
echo            Placez clear_data.bat DANS le dossier de l'application
echo            (a cote de GestionTroupeau.exe), puis relancez-le.
echo.
pause
exit /b 2

:annule
echo.
echo   Annule : aucune modification.
exit /b 0