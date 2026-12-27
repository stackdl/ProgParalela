# Procesamiento distribuido de comprobantes XML

Aplicación Master-Worker en Python, contenerizada con Docker y orquestada en
Kubernetes (kind). Procesa en paralelo 20 000 comprobantes XML/SOAP simulados
usando Redis Streams como broker.

## Arquitectura

```mermaid
flowchart LR
  C[Cliente] -->|POST /lotes| M[Master<br/>Deployment + Service]
  M -->|XADD bloques| R[(Redis<br/>Deployment + Service + PVC)]
  R -->|XREADGROUP| W1[Worker 1]
  R -->|XREADGROUP| W2[Worker 2]
  R -->|XREADGROUP| Wn[Worker P]
  W1 & W2 & Wn -->|Lua: guardar + confirmar| R
  R -->|parciales| M
```

| Carpeta | Contenido |
|---|---|
| `app/` | `secuencial.py`, `master.py`, `worker.py`, `generador.py`, `cliente.py` y la lógica común en `comprobantes.py` |
| `k8s/` | Namespace, ConfigMap, Redis, Master y Worker |
| `kind/` | Definición del clúster local (1 nodo de control + 2 de trabajo) |
| `herramientas/` | Preparación del clúster y gráficos |
| `tests/` | Pruebas unitarias |

## Uso en Windows

Requiere Docker Desktop, kind y kubectl.

1. `paso2_secuencial.bat`: pruebas, lote y resultado secuencial de referencia.
2. `paso3_distribuido.bat`: prueba local con Docker Compose.
3. `paso4_kubernetes.bat`: despliegue, caída de Pods, mediciones y gráficos.
4. `sustentacion.bat`: demostración en vivo.

## Uso manual

```
docker compose build
kind create cluster --config kind/cluster.yaml
kind load docker-image comprobantes-master:1.0 comprobantes-worker:1.0 --name comprobantes
kubectl apply -f k8s/
kubectl -n comprobantes scale deployment worker --replicas=4
kubectl -n comprobantes exec deployment/master -- python -m app.cliente 4
```

## Garantías

- **Exclusión mutua:** `SET lote_activo NX` permite un solo lote a la vez.
- **Atomicidad:** un script Lua guarda el parcial (`HSETNX`) y confirma el mensaje (`XACK`) en un paso.
- **Sin pérdida:** un bloque sin confirmar durante 5 s lo retoma otro Worker (`XAUTOCLAIM`).
- **Sin duplicidad:** un bloque puede calcularse dos veces, pero solo se guarda una.
- **Verificación:** la huella global cambia si falta, sobra o varía cualquier comprobante.

El sello PBKDF2 es una carga de CPU simulada; no es una firma digital legal.
