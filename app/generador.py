"""Genera un lote reproducible de comprobantes XML/SOAP simulados.

Misma SEMILLA y misma CANTIDAD => archivo identico byte a byte.
Incluye errores a proposito (~5 %) para comprobar que la validacion los detecta.

Variables de entorno: CANTIDAD, SEMILLA, RUTA_LOTE
"""
import hashlib
import json
import os
import random
from pathlib import Path

from app.comprobantes import NS, a_texto, calcular_igv, digito_ruc

PRODUCTOS = ("Laptop", "Teclado", "Mouse", "Monitor", "Impresora", "Tinta",
             "Cable de red", "Router", "Memoria USB", "Disco SSD")

# Umbrales acumulados sobre 1000
ERRORES = ((20, "igv_incorrecto"), (30, "total_incorrecto"),
           (40, "ruc_invalido"), (50, "xml_malformado"))


def crear_comprobante(rnd: random.Random, numero: int):
    """Devuelve (xml, error_insertado o None)."""
    sorteo = rnd.randrange(1000)
    error = next((nombre for limite, nombre in ERRORES if sorteo < limite), None)

    tipo, serie = ("01", "F001") if rnd.randrange(10) < 6 else ("03", "B001")
    raiz = "20" + f"{rnd.randrange(10 ** 8):08d}"
    digito = digito_ruc(raiz)
    if error == "ruc_invalido":
        digito = (digito + 1) % 10

    base, lineas = 0, []
    for i in range(1, rnd.randrange(3, 13)):
        cantidad, precio = rnd.randrange(1, 21), rnd.randrange(100, 300000)
        base += cantidad * precio
        lineas.append(
            f"<cac:Linea><cbc:Item>{i}</cbc:Item>"
            f"<cbc:Descripcion>{PRODUCTOS[rnd.randrange(len(PRODUCTOS))]}</cbc:Descripcion>"
            f"<cbc:Cantidad>{cantidad}</cbc:Cantidad>"
            f"<cbc:PrecioUnitario>{a_texto(precio)}</cbc:PrecioUnitario></cac:Linea>")

    igv = calcular_igv(base)
    total = base + igv
    if error == "igv_incorrecto":
        igv += 100
    elif error == "total_incorrecto":
        total += 100

    xml = (
        f'<soap:Envelope xmlns:soap="{NS["soap"]}" xmlns:cbc="{NS["cbc"]}" '
        f'xmlns:cac="{NS["cac"]}"><soap:Body><cac:Comprobante>'
        f"<cbc:Tipo>{tipo}</cbc:Tipo><cbc:Numero>{serie}-{numero:08d}</cbc:Numero>"
        f"<cbc:Moneda>PEN</cbc:Moneda>"
        f"<cac:Emisor><cbc:RUC>{raiz}{digito}</cbc:RUC>"
        f"<cbc:RazonSocial>EMISOR SIMULADO</cbc:RazonSocial></cac:Emisor>"
        f"{''.join(lineas)}"
        f"<cbc:Base>{a_texto(base)}</cbc:Base><cbc:IGV>{a_texto(igv)}</cbc:IGV>"
        f"<cbc:Total>{a_texto(total)}</cbc:Total>"
        f"</cac:Comprobante></soap:Body></soap:Envelope>")
    if error == "xml_malformado":
        xml = xml[:len(xml) // 2]
    return xml, error


def generar_lote(cantidad: int, semilla: int):
    """Produce (id, xml, error_insertado) de uno en uno."""
    rnd = random.Random(semilla)
    for n in range(1, cantidad + 1):
        xml, error = crear_comprobante(rnd, n)
        yield f"T{n:06d}", xml, error


def main():
    cantidad = int(os.getenv("CANTIDAD", "20000"))
    semilla = int(os.getenv("SEMILLA", "2026"))
    ruta = Path(os.getenv("RUTA_LOTE", "datos/lote.jsonl"))
    ruta.parent.mkdir(parents=True, exist_ok=True)

    sha, errores, bytes_total = hashlib.sha256(), {}, 0
    with ruta.open("wb") as f:
        for id_tarea, xml, error in generar_lote(cantidad, semilla):
            linea = (json.dumps({"id": id_tarea, "xml": xml}) + "\n").encode()
            f.write(linea)
            sha.update(linea)
            bytes_total += len(linea)
            if error:
                errores[error] = errores.get(error, 0) + 1

    print(f"Comprobantes generados : {cantidad}")
    print(f"Semilla                : {semilla}")
    print(f"Tamano                 : {bytes_total / 1e6:.1f} MB")
    print(f"Errores insertados     : {dict(sorted(errores.items()))}")
    print(f"SHA-256 del lote       : {sha.hexdigest()}")


if __name__ == "__main__":
    main()
