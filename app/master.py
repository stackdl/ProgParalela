"""Master: recibe un lote, lo parte en bloques, los encola y consolida.

API HTTP:
  GET  /salud        el proceso vive y Redis responde
  POST /lotes        {"cantidad": 20000, "semilla": 2026, "tamano_bloque": 25}
                     (el tamano es opcional) -> inicia un lote
  GET  /lotes/<id>   avance o resultado final

Variables de entorno: REDIS_HOST, REDIS_PUERTO, REDIS_CLAVE, PUERTO,
                      TAMANO_BLOQUE, ITERACIONES_SELLO
"""
import json
import os
import signal
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from redis.exceptions import RedisError

from app import cola
from app.comprobantes import combinar, consolidar, parcial_vacio
from app.generador import generar_lote

PUERTO = int(os.getenv("PUERTO", "8000"))
TAMANO_BLOQUE = int(os.getenv("TAMANO_BLOQUE", "25"))
ITERACIONES = int(os.getenv("ITERACIONES_SELLO", "30000"))
MAX_CANTIDAD = 50000
CADUCIDAD = 24 * 3600     # los lotes terminados se borran de Redis en un dia

r = cola.conectar()


# ---------------------------------------------------- particionar y consolidar
def particionar(cantidad: int, semilla: int, tamano: int) -> list:
    tareas = [(i, xml) for i, xml, _ in generar_lote(cantidad, semilla)]
    return [json.dumps(tareas[i:i + tamano]) for i in range(0, cantidad, tamano)]


def reducir(crudos) -> tuple:
    """Une los parciales y resume cuanto hizo cada Worker."""
    total, balance = parcial_vacio(), {}
    for crudo in crudos:
        dato = json.loads(crudo)
        total = combinar(total, dato["parcial"])
        w = balance.setdefault(dato["worker"], {"tareas": 0, "segundos_calculo": 0.0})
        w["tareas"] += dato["parcial"]["procesados"]
        w["segundos_calculo"] += dato["segundos"]
    for w in balance.values():
        w["segundos_calculo"] = round(w["segundos_calculo"], 2)
    return consolidar(total), dict(sorted(balance.items()))


def ejecutar(lote: str) -> None:
    """Lleva un lote hasta el final. Sirve igual para uno nuevo o retomado."""
    h = cola.clave(lote)
    meta = r.hgetall(h)
    bloques = particionar(int(meta["cantidad"]), int(meta["semilla"]),
                          int(meta["tamano_bloque"]))

    # El reloj arranca cuando el lote ya esta en memoria, igual que en el
    # secuencial, e incluye enviar, procesar, recuperar fallos y consolidar.
    if r.hsetnx(h, "inicio", time.time()):
        hechos = set()
    else:
        hechos = r.hkeys(cola.clave(lote, "resultados"))
        hechos = {int(b) for b in hechos}
        print(f"[master] retoma {lote}: faltan {len(bloques) - len(hechos)}", flush=True)

    tuberia = r.pipeline(transaction=False)
    for n, tareas in enumerate(bloques):
        if n in hechos:
            continue
        tuberia.xadd(cola.STREAM, {"lote": lote, "bloque": n, "tareas": tareas,
                                   "total_bloques": len(bloques),
                                   "iteraciones": meta["iteraciones"]})
        if len(tuberia) >= 50:
            tuberia.execute()
    tuberia.execute()
    r.hset(h, "estado", "procesando")

    while r.hlen(cola.clave(lote, "resultados")) < len(bloques):
        r.blpop(cola.clave(lote, "fin"), timeout=1)   # espera sin gastar CPU

    resultado, balance = reducir(r.hvals(cola.clave(lote, "resultados")))
    segundos = time.time() - float(r.hget(h, "inicio"))
    r.hset(h, mapping={"estado": "terminado", "segundos": round(segundos, 3),
                       "resultado": json.dumps(resultado),
                       "balance": json.dumps(balance)})
    for parte in ("", "resultados", "fin"):
        r.expire(cola.clave(lote, parte), CADUCIDAD)
    r.delete(cola.ACTIVO)
    print(f"[master] {lote} terminado en {segundos:.2f} s", flush=True)


def ejecutar_con_reintento(lote: str) -> None:
    while True:
        try:
            return ejecutar(lote)
        except RedisError as e:
            print(f"[master] fallo de Redis: {e}; reintento", flush=True)
            time.sleep(2)


def lanzar(lote: str) -> None:
    threading.Thread(target=ejecutar_con_reintento, args=(lote,), daemon=True).start()


def retomar_pendiente() -> None:
    """Si el Master anterior murio a la mitad, continua su lote."""
    while True:
        try:
            cola.asegurar_grupo(r)
            lote = r.get(cola.ACTIVO)
            if lote and r.exists(cola.clave(lote)):
                lanzar(lote)
            elif lote:
                r.delete(cola.ACTIVO)
            return
        except RedisError as e:
            print(f"[master] esperando a Redis: {e}", flush=True)
            time.sleep(1)


# ------------------------------------------------------------------------ API
class Api(BaseHTTPRequestHandler):
    def responder(self, codigo: int, cuerpo: dict) -> None:
        datos = json.dumps(cuerpo).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)

    def log_message(self, *_):
        pass

    def do_GET(self):
        try:
            if self.path == "/salud":
                r.ping()
                return self.responder(200, {"estado": "ok"})
            if self.path.startswith("/lotes/"):
                lote = self.path.removeprefix("/lotes/")
                meta = r.hgetall(cola.clave(lote))
                if meta:
                    for campo in ("resultado", "balance"):
                        if campo in meta:
                            meta[campo] = json.loads(meta[campo])
                    meta["bloques_listos"] = r.hlen(cola.clave(lote, "resultados"))
                    return self.responder(200, meta)
            self.responder(404, {"error": "no existe"})
        except RedisError as e:
            self.responder(503, {"error": str(e)})

    def do_POST(self):
        if self.path != "/lotes":
            return self.responder(404, {"error": "no existe"})
        try:
            pedido = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            cantidad, semilla = int(pedido["cantidad"]), int(pedido["semilla"])
            tamano = int(pedido.get("tamano_bloque", TAMANO_BLOQUE))
            if not (1 <= cantidad <= MAX_CANTIDAD and 1 <= tamano <= 500):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            return self.responder(400, {"error": f"se espera cantidad (1 a {MAX_CANTIDAD}), "
                                                 "semilla y tamano_bloque (1 a 500)"})
        try:
            lote = uuid.uuid4().hex[:8]
            r.hset(cola.clave(lote), mapping={
                "estado": "preparando", "cantidad": cantidad, "semilla": semilla,
                "tamano_bloque": tamano, "iteraciones": ITERACIONES,
                "total_bloques": -(-cantidad // tamano),
                "bloques_recuperados": 0, "duplicados_descartados": 0})
            # SET NX es atomico: solo un pedido puede ganar el candado.
            if not r.set(cola.ACTIVO, lote, nx=True):
                r.delete(cola.clave(lote))
                return self.responder(409, {"error": "ya hay un lote en curso",
                                            "lote": r.get(cola.ACTIVO)})
            lanzar(lote)
            self.responder(202, {"lote": lote})
        except RedisError as e:
            self.responder(503, {"error": str(e)})


def main():
    servidor = ThreadingHTTPServer(("", PUERTO), Api)
    signal.signal(signal.SIGTERM,
                  lambda *_: threading.Thread(target=servidor.shutdown).start())
    threading.Thread(target=retomar_pendiente, daemon=True).start()
    print(f"[master] escuchando en el puerto {PUERTO}", flush=True)
    servidor.serve_forever()


if __name__ == "__main__":
    main()
