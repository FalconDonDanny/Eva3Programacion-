"""Pruebas automáticas. Ejecutar desde la carpeta del proyecto: python -m unittest discover -s tests -v"""
import os
import sys
import tempfile
import unittest
from datetime import date, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import seguridad  # noqa: E402
import servicios  # noqa: E402
import validaciones as v  # noqa: E402
from persistencia import Repositorio  # noqa: E402
from servicios import MARGEN_GESTION, MAX_INTENTOS, Agencia  # noqa: E402
from validaciones import ErrorValidacion  # noqa: E402


class TestValidaciones(unittest.TestCase):
    def test_texto_vacio_falla(self):
        with self.assertRaises(ErrorValidacion):
            v.texto("   ", "Campo")

    def test_email_invalido_falla(self):
        with self.assertRaises(ErrorValidacion):
            v.email("sin-arroba")

    def test_monto_negativo_falla(self):
        with self.assertRaises(ErrorValidacion):
            v.monto_positivo("-5", "Costo")

    def test_monto_infinito_falla(self):
        with self.assertRaises(ErrorValidacion):
            v.monto_positivo("inf", "Costo")

    def test_fecha_con_formato_incorrecto_falla(self):
        with self.assertRaises(ErrorValidacion):
            v.fecha("01/02/2026", "Fecha")

    def test_rango_invertido_falla(self):
        with self.assertRaises(ErrorValidacion):
            v.rango_fechas(date(2027, 2, 1), date(2027, 1, 1))

    def test_entero_decimal_falla(self):
        with self.assertRaises(ErrorValidacion):
            v.entero_positivo(1.5, "Cupos")


class TestSeguridad(unittest.TestCase):
    def test_hash_verifica_clave_correcta(self):
        h = seguridad.hashear_clave("claveSegura123")
        self.assertTrue(seguridad.verificar_clave("claveSegura123", h))

    def test_hash_rechaza_clave_incorrecta(self):
        h = seguridad.hashear_clave("claveSegura123")
        self.assertFalse(seguridad.verificar_clave("otraClave999", h))

    def test_hash_no_guarda_la_clave_en_texto_plano(self):
        h = seguridad.hashear_clave("claveSegura123")
        self.assertNotIn("claveSegura123", h)

    def test_mismo_clave_genera_hash_distinto(self):
        self.assertNotEqual(seguridad.hashear_clave("claveSegura123"),
                            seguridad.hashear_clave("claveSegura123"))

    def test_hash_malformado_se_rechaza(self):
        self.assertFalse(seguridad.verificar_clave("claveSegura123", "dato-malformado"))


class TestSistema(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self._tmp.close()
        self.repo = Repositorio(self._tmp.name)
        self.ag = Agencia(self.repo)
        # El primer usuario registrado es administrador; el segundo, cliente
        self.admin = self.ag.registrar_usuario("Admin", "admin@agencia.cl", "claveAdmin123")
        self.ana = self.ag.registrar_usuario("Ana", "ana@mail.cl", "claveSegura123")

    def tearDown(self):
        self.repo.cerrar()
        os.unlink(self._tmp.name)

    def _paquete(self, cupos=10):
        d1 = self.ag.registrar_destino(self.admin, "Atacama", "Chile", 100000)
        d2 = self.ag.registrar_destino(self.admin, "Patagonia", "Chile", 200000)
        inicio = date.today() + timedelta(days=30)
        return self.ag.crear_paquete(self.admin, "Norte y Sur", [d1.id, d2.id],
                                     inicio.isoformat(), (inicio + timedelta(days=7)).isoformat(), cupos)

    # ----- Roles y control de acceso -----
    def test_primer_usuario_es_administrador_y_los_demas_clientes(self):
        self.assertEqual(self.admin.rol, "admin")
        self.assertEqual(self.ana.rol, "cliente")

    def test_cliente_no_puede_registrar_destinos(self):
        with self.assertRaises(ErrorValidacion):
            self.ag.registrar_destino(self.ana, "Atacama", "Chile", 100)

    def test_cliente_no_puede_crear_ni_eliminar_paquetes(self):
        d = self.ag.registrar_destino(self.admin, "Atacama", "Chile", 100)
        inicio = (date.today() + timedelta(days=30)).isoformat()
        with self.assertRaises(ErrorValidacion):
            self.ag.crear_paquete(self.ana, "P", [d.id], inicio, inicio, 5)
        p = self.ag.crear_paquete(self.admin, "P", [d.id], inicio, inicio, 5)
        with self.assertRaises(ErrorValidacion):
            self.ag.eliminar_paquete(self.ana, p.id)

    def test_cliente_si_puede_reservar(self):
        p = self._paquete()
        self.assertEqual(self.ag.reservar(self.ana, p.id, 1).usuario_id, self.ana.id)

    # ----- Bloqueo por intentos fallidos -----
    def test_cuenta_se_bloquea_tras_intentos_fallidos(self):
        for _ in range(MAX_INTENTOS):
            self.assertIsNone(self.ag.autenticar("ana@mail.cl", "claveMala123"))
        with self.assertRaises(ErrorValidacion):
            self.ag.autenticar("ana@mail.cl", "claveSegura123")  # incluso con la clave correcta

    def test_bloqueo_expira_despues_del_tiempo_definido(self):
        for _ in range(MAX_INTENTOS):
            self.ag.autenticar("ana@mail.cl", "claveMala123")
        ahora = servicios.time.monotonic()
        with mock.patch.object(servicios.time, "monotonic", return_value=ahora + servicios.SEGUNDOS_BLOQUEO + 1):
            self.assertIsNotNone(self.ag.autenticar("ana@mail.cl", "claveSegura123"))

    def test_login_correcto_reinicia_el_conteo(self):
        for _ in range(MAX_INTENTOS - 1):
            self.ag.autenticar("ana@mail.cl", "claveMala123")
        self.assertIsNotNone(self.ag.autenticar("ana@mail.cl", "claveSegura123"))
        for _ in range(MAX_INTENTOS - 1):
            self.ag.autenticar("ana@mail.cl", "claveMala123")
        self.assertIsNotNone(self.ag.autenticar("ana@mail.cl", "claveSegura123"))

    # ----- Reglas de negocio -----
    def test_costo_del_paquete_incluye_margen(self):
        p = self._paquete()
        self.assertEqual(p.costo_total, round(300000 * (1 + MARGEN_GESTION), 2))

    def test_destino_duplicado_falla(self):
        self.ag.registrar_destino(self.admin, "Atacama", "Chile", 100)
        with self.assertRaises(ErrorValidacion):
            self.ag.registrar_destino(self.admin, "Atacama", "Chile", 100)

    def test_modificar_paquete_recalcula_costo_y_cupos(self):
        p = self._paquete()
        nuevo = self.ag.registrar_destino(self.admin, "Valparaiso", "Chile", 50000)
        actualizado = self.ag.modificar_paquete(self.admin, p.id, destino_ids=[nuevo.id], cupos=20)
        self.assertEqual(actualizado.costo_total, round(50000 * (1 + MARGEN_GESTION), 2))
        self.assertEqual(self.repo.obtener_paquete(p.id).cupos, 20)
        self.assertEqual(self.repo.obtener_paquete(p.id).destino_ids, [nuevo.id])

    def test_no_se_puede_bajar_cupos_bajo_reservas(self):
        p = self._paquete(cupos=10)
        self.ag.reservar(self.ana, p.id, 6)
        with self.assertRaises(ErrorValidacion):
            self.ag.modificar_paquete(self.admin, p.id, cupos=5)

    def test_no_se_elimina_destino_usado_en_paquete(self):
        p = self._paquete()
        with self.assertRaises(ErrorValidacion):
            self.ag.eliminar_destino(self.admin, p.destino_ids[0])

    def test_paquete_con_fechas_vencidas_falla(self):
        d = self.ag.registrar_destino(self.admin, "Pasado", "Chile", 100)
        with self.assertRaises(ErrorValidacion):
            self.ag.crear_paquete(self.admin, "Viejo", [d.id], "2020-01-01", "2020-01-05", 5)

    def test_reserva_descuenta_cupos(self):
        p = self._paquete(cupos=10)
        self.ag.reservar(self.ana, p.id, 4)
        self.assertEqual(self.ag.consultar_disponibilidad(p.id)["disponibles"], 6)

    def test_no_se_reserva_el_mismo_dia_del_inicio(self):
        d = self.ag.registrar_destino(self.admin, "Hoy", "Chile", 100)
        hoy = date.today()
        p = self.ag.crear_paquete(
            self.admin, "Sale hoy", [d.id],
            hoy.isoformat(), (hoy + timedelta(days=7)).isoformat(), 5,
        )
        with self.assertRaises(ErrorValidacion):
            self.ag.reservar(self.ana, p.id, 1)

    def test_reserva_sobre_cupo_falla(self):
        p = self._paquete(cupos=2)
        with self.assertRaises(ErrorValidacion):
            self.ag.reservar(self.ana, p.id, 3)

    def test_autenticacion(self):
        self.assertIsNotNone(self.ag.autenticar("ANA@mail.cl", "claveSegura123"))
        self.assertIsNone(self.ag.autenticar("ana@mail.cl", "claveMala123"))

    def test_historial_muestra_solo_reservas_del_usuario(self):
        p = self._paquete()
        otro = self.ag.registrar_usuario("Luis", "luis@mail.cl", "claveSegura123")
        self.ag.reservar(self.ana, p.id, 1)
        self.ag.reservar(otro, p.id, 1)
        self.assertEqual(len(self.ag.historial(self.ana)), 1)


if __name__ == "__main__":
    unittest.main()
