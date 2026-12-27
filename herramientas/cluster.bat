@echo off
rem Deja listo el cluster kind "comprobantes" con las imagenes cargadas.
rem Lo llaman paso4_kubernetes.bat y sustentacion.bat.
setlocal EnableExtensions
cd /d "%~dp0.."
set "K=kubectl --context kind-comprobantes"
set "TARIMG=%TEMP%\comprobantes_imagenes.tar"

docker info >nul 2>&1
if errorlevel 1 echo Docker no responde. Abre Docker Desktop, espera a Running y repite.
if errorlevel 1 exit /b 1

docker compose build
if errorlevel 1 exit /b 1
docker image inspect redis:7-alpine >nul 2>&1
if errorlevel 1 docker pull redis:7-alpine

kind get clusters 2>nul | findstr /x /c:"comprobantes" >nul
if errorlevel 1 goto CREAR
echo Revisando el cluster existente...
%K% wait --for=condition=Ready nodes --all --timeout=60s
if not errorlevel 1 goto CARGA
echo El cluster no responde, se vuelve a crear.
kind delete cluster --name comprobantes

:CREAR
kind create cluster --config kind\cluster.yaml
if errorlevel 1 exit /b 1
%K% wait --for=condition=Ready nodes --all --timeout=180s
if errorlevel 1 exit /b 1

:CARGA
echo Cargando las imagenes en los nodos...
docker save --platform linux/amd64 -o "%TARIMG%" comprobantes-master:1.0 comprobantes-worker:1.0 redis:7-alpine
if errorlevel 1 exit /b 1
set "MAL=0"
for /f %%N in ('kind get nodes --name comprobantes') do call :NODO %%N
del "%TARIMG%" >nul 2>&1
exit /b %MAL%

:NODO
docker cp -q "%TARIMG%" %1:/imagenes.tar
if errorlevel 1 set "MAL=1"
docker exec %1 ctr -n k8s.io images import /imagenes.tar >nul
if errorlevel 1 set "MAL=1"
docker exec %1 rm -f /imagenes.tar
echo   %1 listo
exit /b 0
