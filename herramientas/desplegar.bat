@echo off
rem Despliegue desde cero: borra lo anterior y aplica k8s\
setlocal EnableExtensions
cd /d "%~dp0.."
set "N=kubectl --context kind-comprobantes -n comprobantes"
kubectl --context kind-comprobantes delete namespace comprobantes --ignore-not-found
echo.
echo ^> kubectl apply -f k8s/
kubectl --context kind-comprobantes apply -f k8s/
if errorlevel 1 exit /b 1
echo.
%N% rollout status deployment/redis --timeout=180s
if errorlevel 1 exit /b 1
%N% rollout status deployment/master --timeout=180s
if errorlevel 1 exit /b 1
%N% rollout status deployment/worker --timeout=180s
if errorlevel 1 exit /b 1
rem Lleva al Master el resultado secuencial para poder comparar
%N% exec -i deployment/master -- sh -c "mkdir -p /tmp/resultados && cat > /tmp/resultados/secuencial.json" < resultados\secuencial.json
exit /b %errorlevel%
