"""Version secuencial de referencia: un solo proceso, una tarea tras otra.

Su resultado es la "verdad" contra la que se compara el sistema distribuido.

Variables de entorno: RUTA_LOTE, RUTA_RESULTADO, ITERACIONES_SELLO
"""
import json
import os
import time
from pathlib import Path

from app.comprobantes import acumular, consolidar, parcial_vacio, procesar


def main():
    ruta = Path(os.getenv("RUTA_LOTE", "datos/lote.jsonl"))
    salida = Path(os.getenv("RUTA_RESULTADO", "resultados/secuencial.json"))
    iteraciones = int(os.getenv("ITERACIONES_SELLO", "30000"))

    # La lectura del disco queda fuera de la medicion.
    with ruta.open(encoding="utf-8") as f:
        tareas = [json.loads(linea) for linea in f]

    print(f"Procesando {len(tareas)} comprobantes en secuencia...", flush=True)
    paso = max(1, len(tareas) // 10)
    parcial = parcial_vacio()
    inicio = time.perf_counter()
    for i, tarea in enumerate(tareas, 1):
        acumular(parcial, procesar(tarea["id"], tarea["xml"], iteraciones))
        if i % paso == 0:
            print(f"  {i:>6} / {len(tareas)}  ({time.perf_counter() - inicio:.1f} s)",
                  flush=True)
    segundos = time.perf_counter() - inicio

    informe = {
        "resultado": consolidar(parcial),
        "medicion": {
            "modo": "secuencial",
            "iteraciones_sello": iteraciones,
            "segundos": round(segundos, 3),
            "tareas_por_segundo": round(len(tareas) / segundos, 1),
        },
    }
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(json.dumps(informe, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(informe, indent=2))


if __name__ == "__main__":
    main()
