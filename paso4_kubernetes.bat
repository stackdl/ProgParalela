@echo off
setlocal EnableExtensions
title Paso 4 - Kubernetes: despliegue, caida y mediciones
cd /d "%~dp0"
if not exist "k8s\04-worker.yaml" goto SINCARPETA
if not exist "resultados\secuencial.json" goto SINREFERENCIA
if not exist "resultados\mediciones" mkdir "resultados\mediciones"
del /q "resultados\mediciones\*.json" >nul 2>&1
set "LOG=resultados\paso4.txt"
set "N=kubectl --context kind-comprobantes -n comprobantes"
> "%LOG%" echo RESULTADO PASO 4

echo === 1/5  Cluster kind e imagenes, la primera vez tarda ===
call herramientas\cluster.bat
if errorlevel 1 goto ERROR
kubectl --context kind-comprobantes get nodes >> "%LOG%"

echo.
echo === 2/5  Despliegue desde cero ===
call herramientas\desplegar.bat
if errorlevel 1 goto ERROR

echo.
echo === 3/5  Caida de Pods durante la ejecucion ===
call herramientas\escalar.bat 4
if errorlevel 1 goto ERROR
%N% get pods -o wide
%N% get pods -o wide >> "%LOG%"
set "POD="
for /f %%P in ('%N% get pods -l "app=worker" -o name') do set "POD=%%P"
echo --- A: kubectl delete %POD% a los 8 segundos
start "" /b cmd /c "ping -n 9 127.0.0.1 >nul & %N% delete %POD% --wait=false"
%N% exec deployment/master -- python -m app.cliente 4 caida_pod
if errorlevel 1 goto ERROR
>> "%LOG%" echo --- A: kubectl delete pod
%N% exec deployment/master -- python -c "import json;d=json.load(open('/tmp/resultados/caida_pod.json'));print(d['medicion']['segundos'],d['tolerancia'],d['balance'],d['coincide_con_secuencial'])" >> "%LOG%"
%N% get pods >> "%LOG%"
echo --- B: muerte brusca del proceso, kill -9, a los 8 segundos
start "" /b cmd /c "ping -n 9 127.0.0.1 >nul & docker exec comprobantes-worker pkill -9 -o -f app.worker"
%N% exec deployment/master -- python -m app.cliente 4 caida_brusca
if errorlevel 1 goto ERROR
>> "%LOG%" echo --- B: kill -9
%N% exec deployment/master -- python -c "import json;d=json.load(open('/tmp/resultados/caida_brusca.json'));print(d['medicion']['segundos'],d['tolerancia'],d['balance'],d['coincide_con_secuencial'])" >> "%LOG%"
%N% get pods >> "%LOG%"

echo.
echo === 4/5  Mediciones: 3 repeticiones, unos 12 minutos. No uses la PC ===
for %%R in (1 2 3) do call :REPETICION %%R
if exist "resultados\fallo.tmp" goto ERROR

echo.
echo === 5/5  Tablas y graficos ===
docker build -t comprobantes-graficos herramientas
if errorlevel 1 goto ERROR
docker run --rm -v "%CD%\resultados:/srv/resultados" comprobantes-graficos >> "%LOG%"
if errorlevel 1 goto ERROR
type resultados\mediciones.csv >> "%LOG%"
>> "%LOG%" echo ESTADO: PASO 4 COMPLETO

echo.
echo ************************************************************
echo   PASO 4 COMPLETO. Copia lo de abajo y pegalo en el chat:
echo ************************************************************
type "%LOG%"
goto FIN

:REPETICION
if "%1"=="1" del "resultados\fallo.tmp" >nul 2>&1
for %%P in (1 2 4) do call :MEDIR %%P 25 %1
call :MEDIR 4 1 %1
call :MEDIR 4 200 %1
exit /b 0

:MEDIR
if exist "resultados\fallo.tmp" exit /b 1
echo.
echo --- P=%1  bloque=%2  repeticion=%3 de 3
call herramientas\escalar.bat %1
if errorlevel 1 goto MEDIRMAL
%N% exec deployment/master -- env TAMANO_BLOQUE=%2 python -m app.cliente %1 medicion
if errorlevel 1 goto MEDIRMAL
%N% exec deployment/master -- cat /tmp/resultados/medicion.json > "resultados\mediciones\P%1_B%2_R%3.json"
if errorlevel 1 goto MEDIRMAL
exit /b 0
:MEDIRMAL
> "resultados\fallo.tmp" echo fallo
exit /b 1

:SINCARPETA
echo Primero extrae TODO el .zip y ejecuta este archivo desde la carpeta extraida.
goto FIN
:SINREFERENCIA
echo Falta resultados\secuencial.json. Extrae este zip encima de la misma carpeta
echo de los pasos 2 y 3.
goto FIN
:ERROR
echo.
echo --- Estado para diagnosticar:
%N% get pods -o wide
%N% get events --sort-by=.lastTimestamp
echo.
echo Hubo un error. Copia lo que ves en pantalla y pegalo en el chat.
:FIN
echo.
pause
exit /b
