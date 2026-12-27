"""Pruebas de la logica compartida. Ejecutar: python -m unittest -v"""
import random
import unittest

from app.comprobantes import (acumular, calcular_igv, combinar, consolidar,
                              parcial_vacio, procesar, ruc_valido)
from app.generador import generar_lote

LOTE = list(generar_lote(400, 7))


def reducir(tareas):
    p = parcial_vacio()
    for id_tarea, xml, _ in tareas:
        acumular(p, procesar(id_tarea, xml, 1))
    return p


class PruebasComprobantes(unittest.TestCase):
    def test_ruc(self):
        self.assertTrue(ruc_valido("20131312955"))   # RUC publico de SUNAT
        self.assertFalse(ruc_valido("20131312954"))
        self.assertFalse(ruc_valido("123"))

    def test_redondeo_igv(self):
        self.assertEqual(calcular_igv(10000), 1800)
        self.assertEqual(calcular_igv(25), 5)        # 4.5 centimos sube a 5

    def test_lote_reproducible(self):
        self.assertEqual(LOTE, list(generar_lote(400, 7)))

    def test_detecta_cada_error_insertado(self):
        for id_tarea, xml, error in LOTE:
            self.assertEqual(procesar(id_tarea, xml, 1)["motivo"], error)

    def test_repartir_y_desordenar_no_cambia_el_resultado(self):
        esperado = consolidar(reducir(LOTE))
        mezcla = LOTE[:]
        random.Random(1).shuffle(mezcla)
        for p in (1, 2, 4):
            total = parcial_vacio()
            for w in range(p):
                total = combinar(total, reducir(mezcla[w::p]))
            self.assertEqual(consolidar(total), esperado)

    def test_huella_delata_perdidas_y_duplicados(self):
        bueno = consolidar(reducir(LOTE))["huella_global"]
        self.assertNotEqual(bueno, consolidar(reducir(LOTE[1:]))["huella_global"])
        self.assertNotEqual(bueno, consolidar(reducir(LOTE + LOTE[:1]))["huella_global"])
        # Una perdida y otra duplicada: el conteo coincide, la huella no.
        cambiado = consolidar(reducir(LOTE[1:] + LOTE[1:2]))
        self.assertEqual(cambiado["procesados"], len(LOTE))
        self.assertNotEqual(bueno, cambiado["huella_global"])


if __name__ == "__main__":
    unittest.main()
