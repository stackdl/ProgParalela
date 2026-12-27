@echo off
rem Uso: escalar.bat REPLICAS
setlocal EnableExtensions
set "N=kubectl --context kind-comprobantes -n comprobantes"
echo ^> kubectl scale deployment worker --replicas=%1
%N% scale deployment worker --replicas=%1
%N% rollout status deployment/worker --timeout=120s
if errorlevel 1 exit /b 1
rem Espera a que salgan los Pods sobrantes al reducir
ping -n 6 127.0.0.1 >nul
exit /b 0
