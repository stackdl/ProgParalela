@echo off
setlocal EnableExtensions
title Subir el proyecto a GitHub
cd /d "%~dp0"
if not exist "k8s\04-worker.yaml" goto SINCARPETA
where git >nul 2>&1
if errorlevel 1 goto SINGIT

echo Crea antes un repositorio VACIO en https://github.com/new
echo No marques README, .gitignore ni licencia.
echo.
set "URL="
set /p "URL=Pega la direccion del repositorio y presiona Enter: "
if not defined URL goto FIN

git config user.name >nul 2>&1
if not errorlevel 1 goto CONNOMBRE
set /p "NOMBRE=Tu nombre para los commits: "
git config --global user.name "%NOMBRE%"
:CONNOMBRE
git config user.email >nul 2>&1
if not errorlevel 1 goto CONCORREO
set /p "CORREO=Tu correo de GitHub: "
git config --global user.email "%CORREO%"
:CONCORREO

if not exist ".git" git init -b main
if errorlevel 1 goto ERROR
git add -A
if errorlevel 1 goto ERROR
git diff --cached --quiet
if errorlevel 1 git commit -m "Procesamiento distribuido de comprobantes: Master-Worker en Kubernetes"
git remote remove origin >nul 2>&1
git remote add origin "%URL%"
echo.
echo Si se abre el navegador, inicia sesion en GitHub y autoriza.
git push -u origin main
if errorlevel 1 goto ERROR
echo.
echo LISTO. Archivos subidos:
git ls-files
goto FIN

:SINCARPETA
echo Ejecuta este archivo dentro de la carpeta comprobantes-distribuidos.
goto FIN
:SINGIT
echo Falta Git. Se instalara; al terminar, vuelve a abrir este archivo.
winget install -e --id Git.Git --accept-package-agreements --accept-source-agreements
goto FIN
:ERROR
echo.
echo No se pudo subir. Copia lo que ves en pantalla y pegalo en el chat.
:FIN
echo.
pause
exit /b
