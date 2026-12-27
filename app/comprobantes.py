"""Logica de negocio compartida por la version secuencial, el Master y los Workers.

Que las tres partes usen ESTE mismo modulo es lo que hace valida la comparacion:
solo cambia la forma de repartir el trabajo, no el trabajo en si.

Los montos se manejan como enteros en centimos. Con float, sumar en distinto
orden puede dar resultados distintos, y en paralelo el orden no esta garantizado.
"""
import hashlib
import xml.etree.ElementTree as ET

NS = {
    "soap": "http://schemas.xmlsoap.org/soap/envelope/",
    "cbc": "urn:simulado:componentes-basicos",
    "cac": "urn:simulado:componentes-agregados",
}
IGV_PORCENTAJE = 18
MODULO_HUELLA = 2 ** 256
PESOS_RUC = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)


# ---------------------------------------------------------------- utilidades
def digito_ruc(diez_digitos: str) -> int:
    """Digito verificador del RUC (modulo 11)."""
    suma = sum(int(d) * p for d, p in zip(diez_digitos, PESOS_RUC))
    return (11 - suma % 11) % 10


def ruc_valido(ruc: str) -> bool:
    return (len(ruc) == 11 and ruc.isascii() and ruc.isdigit()
            and digito_ruc(ruc[:10]) == int(ruc[10]))


def calcular_igv(base: int) -> int:
    """IGV en centimos, redondeando la mitad hacia arriba."""
    return (base * IGV_PORCENTAJE + 50) // 100


def a_texto(centimos: int) -> str:
    return f"{centimos // 100}.{centimos % 100:02d}"


def a_centimos(texto: str) -> int:
    entero, decimales = texto.split(".")
    if len(decimales) != 2:
        raise ValueError(f"monto invalido: {texto}")
    return int(entero) * 100 + int(decimales)


# --------------------------------------------------------- procesar una tarea
def _validar(xml: str):
    """Devuelve (motivo_rechazo o None, tipo, base, igv, total)."""
    try:
        doc = ET.fromstring(xml).find("soap:Body/cac:Comprobante", NS)
        tipo = doc.findtext("cbc:Tipo", namespaces=NS)
        ruc = doc.findtext("cac:Emisor/cbc:RUC", namespaces=NS)
        base = 0
        for linea in doc.iterfind("cac:Linea", NS):
            cantidad = int(linea.findtext("cbc:Cantidad", namespaces=NS))
            precio = a_centimos(linea.findtext("cbc:PrecioUnitario", namespaces=NS))
            base += cantidad * precio
        igv_declarado = a_centimos(doc.findtext("cbc:IGV", namespaces=NS))
        total_declarado = a_centimos(doc.findtext("cbc:Total", namespaces=NS))
    except (ET.ParseError, AttributeError, ValueError, TypeError):
        return "xml_malformado", None, 0, 0, 0

    igv = calcular_igv(base)
    if not ruc_valido(ruc or ""):
        return "ruc_invalido", tipo, 0, 0, 0
    if igv != igv_declarado:
        return "igv_incorrecto", tipo, 0, 0, 0
    if base + igv != total_declarado:
        return "total_incorrecto", tipo, 0, 0, 0
    return None, tipo, base, igv, base + igv


def procesar(id_tarea: str, xml: str, iteraciones: int) -> dict:
    """Valida un comprobante y calcula su sello.

    Es una funcion pura: la misma tarea da siempre el mismo resultado. Por eso
    es seguro repetirla en otro Worker si el primero muere a la mitad.

    El sello PBKDF2 representa el costo de CPU de firmar digitalmente el XML;
    `iteraciones` regula ese costo (es una carga simulada, no una firma legal).
    """
    motivo, tipo, base, igv, total = _validar(xml)
    sello = hashlib.pbkdf2_hmac("sha256", xml.encode(), id_tarea.encode(), iteraciones)
    huella = hashlib.sha256(
        sello + f"|{id_tarea}|{motivo}|{total}".encode()).hexdigest()
    return {"id": id_tarea, "motivo": motivo, "tipo": tipo,
            "base": base, "igv": igv, "total": total, "huella": huella}


# ------------------------------------------------------------------ reduccion
def parcial_vacio() -> dict:
    return {"procesados": 0, "aceptados": 0, "rechazados": 0,
            "base": 0, "igv": 0, "total": 0, "huella": 0,
            "motivos": {}, "tipos": {}}


def acumular(parcial: dict, r: dict) -> None:
    """Agrega el resultado de una tarea a un parcial."""
    parcial["procesados"] += 1
    if r["motivo"] is None:
        parcial["aceptados"] += 1
        parcial["tipos"][r["tipo"]] = parcial["tipos"].get(r["tipo"], 0) + 1
    else:
        parcial["rechazados"] += 1
        parcial["motivos"][r["motivo"]] = parcial["motivos"].get(r["motivo"], 0) + 1
    for campo in ("base", "igv", "total"):
        parcial[campo] += r[campo]
    # Suma modular y no XOR: con XOR una tarea duplicada dos veces se cancelaria.
    parcial["huella"] = (parcial["huella"] + int(r["huella"], 16)) % MODULO_HUELLA


def combinar(a: dict, b: dict) -> dict:
    """Une dos parciales. Es asociativa y conmutativa: el orden no importa."""
    c = {k: a[k] + b[k] for k in
         ("procesados", "aceptados", "rechazados", "base", "igv", "total")}
    c["huella"] = (a["huella"] + b["huella"]) % MODULO_HUELLA
    for grupo in ("motivos", "tipos"):
        c[grupo] = {k: a[grupo].get(k, 0) + b[grupo].get(k, 0)
                    for k in a[grupo].keys() | b[grupo].keys()}
    return c


def consolidar(parcial: dict) -> dict:
    """Formato final, el que se compara entre secuencial y distribuido."""
    return {
        "procesados": parcial["procesados"],
        "aceptados": parcial["aceptados"],
        "rechazados": parcial["rechazados"],
        "rechazos_por_motivo": dict(sorted(parcial["motivos"].items())),
        "aceptados_por_tipo": dict(sorted(parcial["tipos"].items())),
        "base_soles": a_texto(parcial["base"]),
        "igv_soles": a_texto(parcial["igv"]),
        "total_soles": a_texto(parcial["total"]),
        "huella_global": f"{parcial['huella']:064x}",
    }
