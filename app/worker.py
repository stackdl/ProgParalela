"""Worker: toma bloques de la cola, los procesa y confirma el resultado.

No guarda estado propio, por eso se pueden agregar o quitar replicas en
cualquier momento.

Variables de entorno: REDIS_HOST, REDIS_PUERTO, REDIS_CLAVE, INACTIVIDAD_MS
"""
import json
import os
import signal
import socket
import time

from redis.exceptions import ResponseError

from app import cola
from app.comprobantes import acumular, parcial_vacio, procesar

NOMBRE = os.getenv("NOMBRE_WORKER") or socket.gethostname()
# Tiempo sin confirmar tras el cual un bloque se considera abandonado.
INACTIVIDAD_MS = int(os.getenv("INACTIVIDAD_MS", "5000"))
REVISAR_CADA = 1.0

seguir = True


def detener(_senal, _marco):
    """SIGTERM (kubectl delete pod): termina el bloque actual y sale."""
    global seguir
    seguir = False


def siguiente_bloque(r, revisar_abandonados: bool):
    """Devuelve (id_mensaje, datos) o None si no hay trabajo."""
    if revisar_abandonados:
        respuesta = r.xautoclaim(cola.STREAM, cola.GRUPO, NOMBRE,
                                 min_idle_time=INACTIVIDAD_MS, count=1)
        if respuesta[1]:
            id_mensaje, datos = respuesta[1][0]
            r.hincrby(cola.clave(datos["lote"]), "bloques_recuperados", 1)
            print(f"[{NOMBRE}] recupera el bloque {datos['bloque']} abandonado", flush=True)
            return id_mensaje, datos
    respuesta = r.xreadgroup(cola.GRUPO, NOMBRE, {cola.STREAM: ">"}, count=1, block=1000)
    return respuesta[0][1][0] if respuesta else None


def main():
    signal.signal(signal.SIGTERM, detener)
    signal.signal(signal.SIGINT, detener)
    r = cola.conectar()
    confirmar = r.register_script(cola.LUA_CONFIRMAR)
    listo, ultima_revision, hechos = False, 0.0, 0

    while seguir:
        try:
            if not listo:
                cola.asegurar_grupo(r)
                listo = True
                print(f"[{NOMBRE}] listo, esperando tareas", flush=True)

            revisar = time.monotonic() - ultima_revision >= REVISAR_CADA
            if revisar:
                ultima_revision = time.monotonic()
            mensaje = siguiente_bloque(r, revisar)
            if mensaje is None:
                continue
            id_mensaje, datos = mensaje

            # Mensaje repetido (p. ej. reenviado por un Master que se reinicio):
            # se descarta sin gastar CPU. La garantia real sigue siendo HSETNX.
            if r.hexists(cola.clave(datos["lote"], "resultados"), datos["bloque"]):
                with r.pipeline() as t:
                    t.xack(cola.STREAM, cola.GRUPO, id_mensaje)
                    t.xdel(cola.STREAM, id_mensaje)
                    t.hincrby(cola.clave(datos["lote"]), "duplicados_descartados", 1)
                    t.execute()
                continue

            inicio = time.perf_counter()
            parcial = parcial_vacio()          # reduccion local del bloque
            for id_tarea, xml in json.loads(datos["tareas"]):
                acumular(parcial, procesar(id_tarea, xml, int(datos["iteraciones"])))
            resultado = json.dumps({"worker": NOMBRE, "parcial": parcial,
                                    "segundos": time.perf_counter() - inicio})

            lote = datos["lote"]
            confirmar(keys=[cola.STREAM, cola.clave(lote, "resultados"),
                            cola.clave(lote), cola.clave(lote, "fin")],
                      args=[cola.GRUPO, id_mensaje, datos["bloque"], resultado,
                            datos["total_bloques"]])
            hechos += 1
        except cola.ERRORES_RED as e:
            # El bloque en curso queda pendiente en Redis y se recupera luego.
            print(f"[{NOMBRE}] sin conexion con Redis ({e}), reintento", flush=True)
            time.sleep(1)
        except ResponseError as e:
            # NOGROUP: Redis se reinicio vacio. LOADING: aun esta cargando.
            print(f"[{NOMBRE}] Redis respondio: {e}", flush=True)
            listo = False
            time.sleep(1)

    print(f"[{NOMBRE}] detenido con orden tras {hechos} bloques", flush=True)


if __name__ == "__main__":
    main()
