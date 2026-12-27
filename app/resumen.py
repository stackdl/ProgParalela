"""Tabla de Speedup y Eficiencia a partir de los JSON de resultados."""
import json
import os
from pathlib import Path

SALIDA = Path(os.getenv("DIR_RESULTADOS", "resultados"))


def leer(nombre: str) -> dict | None:
    ruta = SALIDA / f"{nombre}.json"
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else None


def main():
    corridas = {p: d for p in (1, 2, 4) if (d := leer(f"distribuido_P{p}"))}
    secuencial = leer("secuencial")
    if secuencial:
        print(f"Secuencial: {secuencial['medicion']['segundos']:.2f} s")
    if 1 not in corridas:
        raise SystemExit("Falta la corrida con 1 replica")
    t1 = corridas[1]["medicion"]["segundos"]
    print(" P | Tp (s)  | Sp=T1/Tp | Ep=Sp/P | tareas/s | coincide")
    print("---+---------+----------+---------+----------+---------")
    for p, d in corridas.items():
        tp = d["medicion"]["segundos"]
        print(f" {p} | {tp:7.2f} | {t1 / tp:8.2f} | {t1 / tp / p:6.1%}  | "
              f"{d['medicion']['tareas_por_segundo']:8.1f} | "
              f"{'SI' if d['coincide_con_secuencial'] else 'NO'}")
    caida = leer("caida_worker")
    if caida:
        t = caida["tolerancia"]
        print(f"Caida de un Worker: {caida['medicion']['segundos']:.2f} s, "
              f"recuperados {t['bloques_recuperados']}, "
              f"duplicados descartados {t['duplicados_descartados']}, "
              f"coincide {'SI' if caida['coincide_con_secuencial'] else 'NO'}")


if __name__ == "__main__":
    main()
