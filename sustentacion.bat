@echo off
setlocal EnableExtensions
title Sustentacion en vivo
cd /d "%~dp0"
set "N=kubectl --context kind-comprobantes -n comprobantes"
echo Preparando el cluster, haz esto 10 minutos ANTES de exponer...
call herramientas\cluster.bat
if errorlevel 1 goto ERROR
cls
echo ============ LISTO PARA EXPONER ============
echo Deja esta ventana abierta y presiona una tecla al empezar.
pause >nul

cls
echo === 1. Despliegue desde cero ===
call herramientas\desplegar.bat
if errorlevel 1 goto ERROR
echo.
%N% get pods,services -o wide
echo.
echo Siguiente: corrida con 1 replica
pause

cls
echo === 2. Corrida con 1 replica ===
%N% exec deployment/master -- python -m app.cliente 1
if errorlevel 1 goto ERROR
echo.
echo Siguiente: corrida con 4 replicas
pause

cls
echo === 3. Corrida con 4 replicas ===
call herramientas\escalar.bat 4
if errorlevel 1 goto ERROR
%N% exec deployment/master -- python -m app.cliente 4
if errorlevel 1 goto ERROR
echo.
%N% exec deployment/master -- python -m app.resumen
echo.
echo Siguiente: caida de un Pod Worker. Se abre otra ventana que vigila los Pods.
pause

cls
echo === 4. Caida y recuperacion de un Pod ===
start "Pods en vivo" cmd /k %N% get pods -l "app=worker" -w
set "POD="
for /f %%P in ('%N% get pods -l "app=worker" -o name') do set "POD=%%P"
echo A los 8 segundos: kubectl delete %POD%
start "" /b cmd /c "ping -n 9 127.0.0.1 >nul & %N% delete %POD% --wait=false"
%N% exec deployment/master -- python -m app.cliente 4 caida_worker
if errorlevel 1 goto ERROR
echo.
%N% get pods -l "app=worker"
echo.
echo FIN: el resultado coincide aunque se elimino un Pod.
goto FIN
:ERROR
echo Hubo un error. Copia lo que ves en pantalla.
:FIN
echo.
pause
exit /b
