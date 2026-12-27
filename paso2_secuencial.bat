@echo off
setlocal EnableExtensions
title Paso 2 - Generador y version secuencial
cd /d "%~dp0"
if not exist "app\secuencial.py" goto SINCARPETA
if not exist resultados mkdir resultados
set "LOG=resultados\paso2.txt"
set "IMG=python:3.12-slim"
set "CORRER=docker run --rm --cpus=1 -e PYTHONDONTWRITEBYTECODE=1 -v "%CD%:/trabajo" -w /trabajo %IMG%"

echo === 1/5  Revisando Docker y kind ===
docker info >nul 2>&1
if errorlevel 1 goto SINDOCKER
> "%LOG%" echo RESULTADO PASO 2
docker info --format "Docker {{.ServerVersion}} - CPU: {{.NCPU}} - RAM bytes: {{.MemTotal}} - {{.OSType}}" >> "%LOG%"
kind version >> "%LOG%" 2>&1
if errorlevel 1 >> "%LOG%" echo AVISO: el comando kind no se encuentra en el PATH
kubectl version --client >> "%LOG%" 2>&1
if errorlevel 1 >> "%LOG%" echo AVISO: el comando kubectl no se encuentra en el PATH
type "%LOG%"

echo.
echo === 2/5  Descargando Python 3.12 en contenedor, solo la primera vez ===
docker pull %IMG%
if errorlevel 1 goto ERROR

echo.
echo === 3/5  Pruebas automaticas ===
%CORRER% python -m unittest -v
if errorlevel 1 goto ERROR
>> "%LOG%" echo Pruebas automaticas: OK

echo.
echo === 4/5  Generando 20000 comprobantes ===
%CORRER% python -m app.generador > resultados\generador.txt
if errorlevel 1 goto ERROR
type resultados\generador.txt
type resultados\generador.txt >> "%LOG%"

echo.
echo === 5/5  Version secuencial, tarda unos minutos ===
%CORRER% python -m app.secuencial
if errorlevel 1 goto ERROR
type resultados\secuencial.json >> "%LOG%"
>> "%LOG%" echo ESTADO: PASO 2 COMPLETO

echo.
echo ************************************************************
echo   PASO 2 COMPLETO. Copia lo de abajo y pegalo en el chat:
echo ************************************************************
type "%LOG%"
goto FIN

:SINCARPETA
echo Primero extrae TODO el .zip y ejecuta este archivo desde la carpeta extraida.
goto FIN
:SINDOCKER
echo Docker no responde. Abre Docker Desktop, espera a que diga Running y repite.
goto FIN
:ERROR
echo.
echo Hubo un error. Copia lo que ves en pantalla y pegalo en el chat.
:FIN
echo.
pause
exit /b
