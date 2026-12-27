"""Convierte las mediciones en CSV, tablas y graficos para el informe.

Lee   resultados/mediciones/P<replicas>_B<bloque>_R<repeticion>.json
Crea  resultados/mediciones.csv, tablas.txt, rendimiento.png, granularidad.png
"""
import csv
import json
import re
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

BASE = Path("resultados")
BLOQUE = 25                       # tamano usado en la comparacion por replicas
AZUL, TINTA, GRIS, REJILLA = "#257de0", "#191919", "#666666", "#e7e7e7"


def cargar() -> list:
    filas = []
    for ruta in sorted((BASE / "mediciones").glob("P*_B*_R*.json")):
        p, b, rep = map(int, re.fullmatch(r"P(\d+)_B(\d+)_R(\d+)", ruta.stem).groups())
        d = json.loads(ruta.read_text(encoding="utf-8"))
        tareas = [w["tareas"] for w in d["balance"].values()]
        filas.append({
            "P": p, "bloque": b, "rep": rep, "workers": len(tareas),
            "segundos": d["medicion"]["segundos"],
            "throughput": d["medicion"]["tareas_por_segundo"],
            "calculo": round(sum(w["segundos_calculo"] for w in d["balance"].values()), 2),
            "tareas": sum(tareas), "max_tareas": max(tareas), "min_tareas": min(tareas),
            "coincide": "SI" if d["coincide_con_secuencial"] else "NO",
        })
    return filas


def resumir(filas: list, campo: str) -> dict:
    grupos = defaultdict(list)
    for f in filas:
        grupos[f[campo]].append(f)
    salida = {}
    for k, g in sorted(grupos.items()):
        t = [f["segundos"] for f in g]
        tp = mean(t)
        salida[k] = {
            "tp": tp, "ds": stdev(t) if len(t) > 1 else 0.0, "n": len(t),
            "thr": mean(f["throughput"] for f in g),
            # Parte del tiempo de los Workers que NO fue calculo: comunicacion,
            # espera de tareas, arranque del lote y consolidacion.
            "overhead": mean(1 - f["calculo"] / (f["P"] * f["segundos"]) for f in g),
            "calculo": mean(f["calculo"] for f in g),
            "desbalance": mean(f["max_tareas"] * f["workers"] / f["tareas"] - 1
                               for f in g),
        }
    return salida


def preparar(eje, titulo, xs, etiqueta_x):
    eje.set_title(titulo, loc="left", fontsize=11, color=TINTA, fontweight="bold")
    eje.set_xticks(range(len(xs)), [str(x) for x in xs])
    eje.set_xlabel(etiqueta_x, color=GRIS, fontsize=9)
    eje.tick_params(colors=GRIS, labelsize=9, length=0)
    eje.set_axisbelow(True)
    eje.grid(axis="y", color=REJILLA, linewidth=0.8)
    for lado in ("top", "right", "left"):
        eje.spines[lado].set_visible(False)
    eje.spines["bottom"].set_color("#c2c2c2")


def barras(eje, valores, formato, tope=None):
    eje.bar(range(len(valores)), valores, width=0.5, color=AZUL)
    eje.set_ylim(0, tope or max(valores) * 1.18)
    for i, v in enumerate(valores):
        eje.annotate(formato(v), (i, v), xytext=(0, 4), textcoords="offset points",
                     ha="center", color=TINTA, fontsize=9)


def main():
    filas = cargar()
    with (BASE / "mediciones.csv").open("w", newline="", encoding="utf-8") as f:
        escritor = csv.DictWriter(f, fieldnames=filas[0].keys())
        escritor.writeheader()
        escritor.writerows(filas)

    por_p = resumir([f for f in filas if f["bloque"] == BLOQUE], "P")
    por_b = resumir([f for f in filas if f["P"] == max(por_p)], "bloque")
    ps, t1 = list(por_p), por_p[1]["tp"]
    sp = [t1 / por_p[p]["tp"] for p in ps]
    ep = [s / p for s, p in zip(sp, ps)]

    lineas = ["TABLA 1. Replicas (bloque de 25)",
              "P;Tp_s;desv_s;Sp;Ep;tareas_s;calculo_total_s;overhead;desbalance;n"]
    for p, s, e in zip(ps, sp, ep):
        d = por_p[p]
        lineas.append(f"{p};{d['tp']:.2f};{d['ds']:.2f};{s:.2f};{e:.1%};{d['thr']:.1f};"
                      f"{d['calculo']:.2f};{d['overhead']:.2%};{d['desbalance']:.2%};{d['n']}")
    lineas += [f"TABLA 2. Tamano de bloque (P={max(por_p)})",
               "bloque;Tp_s;desv_s;tareas_s;overhead;n"]
    for b, d in por_b.items():
        lineas.append(f"{b};{d['tp']:.2f};{d['ds']:.2f};{d['thr']:.1f};"
                      f"{d['overhead']:.2%};{d['n']}")
    lineas.append("Corridas que coinciden con el secuencial: "
                  f"{sum(f['coincide'] == 'SI' for f in filas)} de {len(filas)}")
    texto = "\n".join(lineas)
    (BASE / "tablas.txt").write_text(texto + "\n", encoding="utf-8")
    print(texto)

    plt.rcParams["font.family"] = "DejaVu Sans"
    fig, ejes = plt.subplots(2, 2, figsize=(9, 6.4))
    x = "Réplicas de Worker (P)"
    preparar(ejes[0, 0], "Tiempo de ejecución Tp (s)", ps, x)
    barras(ejes[0, 0], [por_p[p]["tp"] for p in ps], lambda v: f"{v:.1f}")
    eje = ejes[0, 1]
    preparar(eje, "Speedup Sp = T1 / Tp", ps, x)
    eje.set_xticks(ps, [str(p) for p in ps])
    eje.plot(ps, ps, color=GRIS, linewidth=1.5, linestyle="--")
    eje.plot(ps, sp, color=AZUL, linewidth=2, marker="o", markersize=8)
    eje.set_xlim(0.7, max(ps) + 0.6)
    eje.set_ylim(0, max(ps) * 1.15)
    eje.annotate("ideal", (max(ps), max(ps)), xytext=(-8, 4), ha="right",
                 textcoords="offset points", color=GRIS, fontsize=9)
    for p, s in zip(ps, sp):
        eje.annotate(f"{s:.2f}", (p, s), xytext=(6, -15), textcoords="offset points",
                     color=TINTA, fontsize=9)
    preparar(ejes[1, 0], "Eficiencia Ep = Sp / P", ps, x)
    barras(ejes[1, 0], [100 * e for e in ep], lambda v: f"{v:.0f} %",
           max(118, 118 * max(ep)))
    preparar(ejes[1, 1], "Throughput (comprobantes/s)", ps, x)
    barras(ejes[1, 1], [por_p[p]["thr"] for p in ps], lambda v: f"{v:.0f}")
    fig.tight_layout(h_pad=2.2, w_pad=2.5)
    fig.savefig(BASE / "rendimiento.png", dpi=200)

    bs = list(por_b)
    fig, ejes = plt.subplots(1, 2, figsize=(9, 3.2))
    x = "Comprobantes por bloque"
    preparar(ejes[0], f"Tiempo con P = {max(por_p)} (s)", bs, x)
    barras(ejes[0], [por_b[b]["tp"] for b in bs], lambda v: f"{v:.1f}")
    preparar(ejes[1], "Tiempo de Worker sin calcular (%)", bs, x)
    barras(ejes[1], [100 * por_b[b]["overhead"] for b in bs], lambda v: f"{v:.1f} %")
    fig.tight_layout(w_pad=2.5)
    fig.savefig(BASE / "granularidad.png", dpi=200)


if __name__ == "__main__":
    main()
