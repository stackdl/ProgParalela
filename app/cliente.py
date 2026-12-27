"""Cliente: envia un lote al Master, muestra el avance y verifica el resultado.

Uso: python -m app.cliente <replicas> [etiqueta]

Variables de entorno: MASTER_URL, CANTIDAD, SEMILLA, TAMANO_BLOQUE,
                      RUTA_REFERENCIA, DIR_RESULTADOS
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

URL = os.getenv("MASTER_URL", "http://localhost:8000")
REFERENCIA = Path(os.getenv("RUTA_REFERENCIA", "resultados/secuencial.json"))
SALIDA = Path(os.getenv("DIR_RESULTADOS", "resultados"))


def pedir(ruta: str, cuerpo: dict | None = None) -> dict:
    datos = json.dumps(cuerpo).encode() if cuerpo else None
    peticion = urllib.request.Request(URL + ruta, data=datos,
                                      headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(peticion, timeout=15) as respuesta:
        return json.load(respuesta)


def esperar_master() -> None:
    for _ in range(60):
        try:
            pedir("/salud")
            return
        except OSError:
            time.sleep(1)
    sys.exit("El Master no responde")


def main():
    replicas = int(sys.argv[1])
    etiqueta = sys.argv[2] if len(sys.argv) > 2 else f"distribuido_P{replicas}"
    esperar_master()
    try:
        lote = pedir("/lotes", {"cantidad": int(os.getenv("CANTIDAD", "20000")),
                                "semilla": int(os.getenv("SEMILLA", "2026")),
                                "tamano_bloque": int(os.getenv("TAMANO_BLOQUE", "25"))})["lote"]
    except urllib.error.HTTPError as e:
        sys.exit(f"El Master rechazo el lote: {e.read().decode()}")
    print(f"Lote {lote} enviado, replicas = {replicas}", flush=True)

    ultimo = -1
    while True:
        try:
            info = pedir(f"/lotes/{lote}")
        except OSError as e:
            print(f"  Master no disponible ({e}), reintento", flush=True)
            time.sleep(1)
            continue
        avance = 10 * info["bloques_listos"] // int(info["total_bloques"])
        if avance != ultimo:
            print(f"  {avance * 10:>3} %  ({info['bloques_listos']} de "
                  f"{info['total_bloques']} bloques)", flush=True)
            ultimo = avance
        if info["estado"] == "terminado":
            break
        time.sleep(0.5)

    coincide = None
    if REFERENCIA.exists():
        coincide = (json.loads(REFERENCIA.read_text(encoding="utf-8"))["resultado"]
                    == info["resultado"])
    segundos = float(info["segundos"])
    informe = {
        "resultado": info["resultado"],
        "medicion": {
            "modo": "distribuido", "replicas": replicas,
            "iteraciones_sello": int(info["iteraciones"]),
            "tamano_bloque": int(info["tamano_bloque"]),
            "segundos": segundos,
            "tareas_por_segundo": round(int(info["cantidad"]) / segundos, 1),
        },
        "tolerancia": {
            "bloques_recuperados": int(info["bloques_recuperados"]),
            "duplicados_descartados": int(info["duplicados_descartados"]),
        },
        "balance": info["balance"],
        "coincide_con_secuencial": coincide,
    }
    SALIDA.mkdir(parents=True, exist_ok=True)
    (SALIDA / f"{etiqueta}.json").write_text(json.dumps(informe, indent=2) + "\n",
                                             encoding="utf-8")

    print(f"Tiempo                 : {segundos:.2f} s")
    for worker, w in info["balance"].items():
        print(f"  {worker:<22} : {w['tareas']} tareas, {w['segundos_calculo']} s de calculo")
    print(f"Bloques recuperados    : {info['bloques_recuperados']}")
    print(f"Duplicados descartados : {info['duplicados_descartados']}")
    print(f"Huella global          : {info['resultado']['huella_global']}")
    print("Coincide con secuencial: "
          + {True: "SI", False: "NO", None: "sin referencia"}[coincide])
    sys.exit(1 if coincide is False else 0)


if __name__ == "__main__":
    main()
