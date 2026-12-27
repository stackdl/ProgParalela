"""Comunicacion con Redis: cola de tareas, resultados y sincronizacion.

Claves usadas:
  tareas                Stream con los bloques pendientes (grupo "workers")
  lote_activo           Candado: id del unico lote en ejecucion
  lote:<id>             Hash con los datos y contadores del lote
  lote:<id>:resultados  Hash bloque -> resultado parcial (un campo por bloque)
  lote:<id>:fin         Lista donde se avisa que ya estan todos los bloques
"""
import os

import redis
from redis.backoff import ExponentialBackoff
from redis.exceptions import ConnectionError, ResponseError, TimeoutError
from redis.retry import Retry

STREAM = "tareas"
GRUPO = "workers"
ACTIVO = "lote_activo"
ERRORES_RED = (ConnectionError, TimeoutError)

# Redis ejecuta el script completo sin intercalar otros comandos, asi que
# guardar el resultado, confirmar la tarea y avisar el fin es UN solo paso.
# HSETNX solo escribe si el bloque no tenia resultado: si dos Workers
# terminan el mismo bloque, el segundo se descarta y no se suma dos veces.
LUA_CONFIRMAR = """
local nuevo = redis.call('HSETNX', KEYS[2], ARGV[3], ARGV[4])
redis.call('XACK', KEYS[1], ARGV[1], ARGV[2])
redis.call('XDEL', KEYS[1], ARGV[2])
if nuevo == 1 then
  if redis.call('HLEN', KEYS[2]) == tonumber(ARGV[5]) then
    redis.call('LPUSH', KEYS[4], '1')
  end
else
  redis.call('HINCRBY', KEYS[3], 'duplicados_descartados', 1)
end
return nuevo
"""


def clave(lote: str, parte: str = "") -> str:
    return f"lote:{lote}" + (f":{parte}" if parte else "")


def conectar() -> redis.Redis:
    return redis.Redis(
        host=os.environ["REDIS_HOST"],
        port=int(os.getenv("REDIS_PUERTO", "6379")),
        password=os.getenv("REDIS_CLAVE") or None,
        decode_responses=True,
        socket_connect_timeout=3,
        socket_timeout=10,
        retry=Retry(ExponentialBackoff(cap=2, base=0.1), 5),
        retry_on_error=[ConnectionError, TimeoutError],
    )


def asegurar_grupo(r: redis.Redis) -> None:
    try:
        r.xgroup_create(STREAM, GRUPO, id="0", mkstream=True)
    except ResponseError as e:
        if "BUSYGROUP" not in str(e):   # otro proceso ya lo creo: esta bien
            raise
