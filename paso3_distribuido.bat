@echo off
setlocal EnableExtensions
title Paso 3 - Master, Workers y Redis
cd /d "%~dp0"
if not exist "app\worker.py" goto SINCARPETA
if not exist "resultados\secuencial.json" goto SINREFERENCIA
set "LOG=resultados\paso3.txt"
set "CLIENTE=docker compose run --rm --no-deps cliente python -m app.cliente"

echo === 1/6  Revisando Docker ===
docker info >nul 2>&1
if errorlevel 1 goto SINDOCKER
> "%LOG%" echo RESULTADO PASO 3

echo.
echo === 2/6  Construyendo las imagenes ===
docker compose build
if errorlevel 1 goto ERROR
docker images --format "{{.Repository}}:{{.Tag}}  {{.Size}}" --filter "reference=comprobantes-*" >> "%LOG%"

echo.
echo === 3/6  Corrida con 1 Worker ===
call :CORRER 1
if errorlevel 1 goto ERROR
echo.
echo === 4/6  Corrida con 2 Workers ===
call :CORRER 2
if errorlevel 1 goto ERROR
echo.
echo === 5/6  Corrida con 4 Workers ===
call :CORRER 4
if errorlevel 1 goto ERROR

echo.
echo === 6/6  Caida: se mata un Worker a la mitad ===
docker rm -f prueba-caida >nul 2>&1
docker compose run -d --no-deps --name prueba-caida cliente python -m app.cliente 4 caida_worker
if errorlevel 1 goto ERROR
timeout /t 8 /nobreak >nul
echo Matando comprobantes-worker-2 ...
docker kill comprobantes-worker-2
if errorlevel 1 goto ERROR
docker logs -f prueba-caida
docker rm -f prueba-caida >nul 2>&1
docker compose logs worker | findstr /c:"abandonado" >> "%LOG%"

%CLIENTE:app.cliente=app.resumen% >> "%LOG%"
if errorlevel 1 goto ERROR
>> "%LOG%" echo ESTADO: PASO 3 COMPLETO
docker compose down >nul 2>&1

echo.
echo ************************************************************
echo   PASO 3 COMPLETO. Copia lo de abajo y pegalo en el chat:
echo ************************************************************
type "%LOG%"
goto FIN

:CORRER
docker compose up -d --scale worker=%1
if errorlevel 1 exit /b 1
%CLIENTE% %1
exit /b %errorlevel%

:SINCARPETA
echo Primero extrae TODO el .zip y ejecuta este archivo desde la carpeta extraida.
goto FIN
:SINREFERENCIA
echo Falta resultados\secuencial.json. Extrae este zip encima de la carpeta del
echo paso 2, o ejecuta primero paso2_secuencial.bat en esta carpeta.
goto FIN
:SINDOCKER
echo Docker no responde. Abre Docker Desktop, espera a que diga Running y repite.
goto FIN
:ERROR
docker compose down >nul 2>&1
echo.
echo Hubo un error. Copia lo que ves en pantalla y pegalo en el chat.
:FIN
echo.
pause
exit /b
