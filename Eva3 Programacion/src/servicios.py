"""Reglas de negocio. La interfaz (app.py) sólo llama a estos métodos.

Control de acceso: las operaciones de gestión (destinos y paquetes) exigen rol "admin".
Los métodos reciben el usuario que actúa (`actor`) y la validación ocurre aquí, no en la interfaz.
"""
from __future__ import annotations

import sqlite3
import time
from datetime import date

import seguridad
import validaciones as v
from modelos import Destino, Paquete, Reserva, Usuario
from persistencia import Repositorio
from validaciones import ErrorValidacion

MARGEN_GESTION = 0.10       # 10 % sobre la suma de los destinos
MAX_INTENTOS = 5            # intentos fallidos de inicio de sesión antes de bloquear
SEGUNDOS_BLOQUEO = 15 * 60  # duración del bloqueo temporal
_CAMPOS_DESTINO = {"nombre", "pais", "costo", "descripcion"}


class Agencia:
    def __init__(self, repo: Repositorio):
        self.repo = repo
        # email -> (intentos fallidos, instante en que termina el bloqueo)
        self._intentos: dict[str, tuple[int, float]] = {}

    # ---------- Control de acceso ----------
    @staticmethod
    def _exigir_admin(actor: Usuario | None) -> None:
        if actor is None or actor.rol != "admin":
            raise ErrorValidacion("Solo un administrador puede realizar esta acción")

    # ---------- Usuarios ----------
    def registrar_usuario(self, nombre: str, email: str, clave: str) -> Usuario:
        nombre = v.texto(nombre, "El nombre", 80)
        email = v.email(email)
        v.clave(clave)
        # El primer usuario del sistema es el administrador; los demás son clientes
        rol = "cliente" if self.repo.hay_administrador() else "admin"
        try:
            return self.repo.crear_usuario(
                Usuario(nombre, email, seguridad.hashear_clave(clave), rol=rol)
            )
        except sqlite3.IntegrityError:
            raise ErrorValidacion("Ya existe una cuenta con ese email")

    def autenticar(self, email: str, clave: str) -> Usuario | None:
        clave_email = str(email).strip().lower()
        ahora = time.monotonic()
        intentos, bloqueado_hasta = self._intentos.get(clave_email, (0, 0.0))
        if bloqueado_hasta > ahora:
            raise ErrorValidacion("Demasiados intentos fallidos. Espera 15 minutos e inténtalo de nuevo")

        usuario = self.repo.obtener_usuario_por_email(clave_email)
        if usuario is not None and seguridad.verificar_clave(clave, usuario.hash_clave):
            self._intentos.pop(clave_email, None)
            return usuario

        # Mensaje genérico y el mismo conteo para emails existentes o no
        intentos += 1
        if intentos >= MAX_INTENTOS:
            self._intentos[clave_email] = (0, ahora + SEGUNDOS_BLOQUEO)
        else:
            self._intentos[clave_email] = (intentos, 0.0)
        return None

    # ---------- Destinos ----------
    def registrar_destino(self, actor: Usuario, nombre, pais, costo, descripcion: str = "") -> Destino:
        self._exigir_admin(actor)
        d = Destino(
            nombre=v.texto(nombre, "El nombre"),
            pais=v.texto(pais, "El país", 60),
            costo=v.monto_positivo(costo, "El costo"),
            descripcion=v.texto(descripcion or "", "La descripción", 500) if descripcion else "",
        )
        try:
            return self.repo.crear_destino(d)
        except sqlite3.IntegrityError:
            raise ErrorValidacion("Ya existe un destino con ese nombre")

    def modificar_destino(self, actor: Usuario, destino_id: int, **cambios) -> Destino:
        self._exigir_admin(actor)
        destino = self.repo.obtener_destino(destino_id)
        if destino is None:
            raise ErrorValidacion("El destino no existe")
        for campo, valor in cambios.items():
            if campo not in _CAMPOS_DESTINO:
                raise ErrorValidacion(f"Campo no modificable: {campo}")
            if campo == "costo":
                valor = v.monto_positivo(valor, "El costo")
            elif campo == "descripcion":
                valor = v.texto(valor, "La descripción", 500) if valor else ""
            elif campo == "pais":
                valor = v.texto(valor, "El país", 60)
            else:
                valor = v.texto(valor, "El nombre")
            setattr(destino, campo, valor)
        try:
            self.repo.actualizar_destino(destino)
        except sqlite3.IntegrityError:
            raise ErrorValidacion("Ya existe un destino con ese nombre")
        return destino

    def eliminar_destino(self, actor: Usuario, destino_id: int) -> None:
        self._exigir_admin(actor)
        try:
            self.repo.eliminar_destino(destino_id)
        except sqlite3.IntegrityError:
            raise ErrorValidacion("El destino forma parte de al menos un paquete")

    def listar_destinos(self) -> list[Destino]:
        return self.repo.listar_destinos()

    # ---------- Paquetes ----------
    def calcular_costo(self, destino_ids: list[int]) -> float:
        if not destino_ids:
            raise ErrorValidacion("Un paquete necesita al menos un destino")
        total = 0.0
        for did in destino_ids:
            destino = self.repo.obtener_destino(did)
            if destino is None:
                raise ErrorValidacion(f"El destino #{did} no existe")
            total += destino.costo
        return round(total * (1 + MARGEN_GESTION), 2)

    def crear_paquete(self, actor: Usuario, nombre, destino_ids: list[int], inicio, fin, cupos) -> Paquete:
        self._exigir_admin(actor)
        nombre = v.texto(nombre, "El nombre del paquete", 100)
        f_inicio = v.fecha(inicio, "La fecha de inicio")
        f_fin = v.fecha(fin, "La fecha de término")
        v.rango_fechas(f_inicio, f_fin)
        if f_fin < date.today():
            raise ErrorValidacion("El paquete no puede crearse con fechas ya vencidas")
        cupos = v.entero_positivo(cupos, "Los cupos")
        costo = self.calcular_costo(destino_ids)
        return self.repo.crear_paquete(
            Paquete(nombre, sorted(set(destino_ids)), f_inicio, f_fin, cupos, costo)
        )

    def listar_paquetes(self) -> list[Paquete]:
        return self.repo.listar_paquetes()

    def modificar_paquete(self, actor: Usuario, paquete_id: int, nombre=None, destino_ids=None,
                          inicio=None, fin=None, cupos=None) -> Paquete:
        self._exigir_admin(actor)
        paquete = self._paquete_o_error(paquete_id)
        if nombre is not None:
            paquete.nombre = v.texto(nombre, "El nombre del paquete", 100)
        if destino_ids is not None:
            # se recalcula el costo con los destinos nuevos
            paquete.destino_ids = sorted(set(destino_ids))
            paquete.costo_total = self.calcular_costo(paquete.destino_ids)
        if inicio is not None:
            paquete.fecha_inicio = v.fecha(inicio, "La fecha de inicio")
        if fin is not None:
            paquete.fecha_fin = v.fecha(fin, "La fecha de término")
        v.rango_fechas(paquete.fecha_inicio, paquete.fecha_fin)
        if paquete.fecha_fin < date.today():
            raise ErrorValidacion("El paquete no puede quedar con fechas ya vencidas")
        if cupos is not None:
            paquete.cupos = v.entero_positivo(cupos, "Los cupos")
        if paquete.cupos < self.repo.personas_reservadas(paquete_id):
            raise ErrorValidacion("Los cupos no pueden ser menores que las personas ya reservadas")
        self.repo.actualizar_paquete(paquete)
        return paquete

    def consultar_disponibilidad(self, paquete_id: int) -> dict:
        paquete = self._paquete_o_error(paquete_id)
        reservados = self.repo.personas_reservadas(paquete_id)
        return {
            "cupos": paquete.cupos,
            "reservados": reservados,
            "disponibles": max(0, paquete.cupos - reservados),
        }

    def eliminar_paquete(self, actor: Usuario, paquete_id: int) -> None:
        self._exigir_admin(actor)
        self._paquete_o_error(paquete_id)
        try:
            self.repo.eliminar_paquete(paquete_id)
        except sqlite3.IntegrityError:
            raise ErrorValidacion("El paquete tiene reservas y no puede eliminarse")

    # ---------- Reservas ----------
    def reservar(self, usuario: Usuario, paquete_id: int, personas) -> Reserva:
        personas = v.entero_positivo(personas, "El número de personas")
        paquete = self._paquete_o_error(paquete_id)
        if paquete.fecha_inicio <= date.today():
            raise ErrorValidacion("El paquete ya comenzó o está vencido")
        disponibles = self.consultar_disponibilidad(paquete_id)["disponibles"]
        if personas > disponibles:
            raise ErrorValidacion(f"Solo quedan {disponibles} cupos disponibles")
        total = round(paquete.costo_total * personas, 2)
        return self.repo.crear_reserva(
            Reserva(usuario.id, paquete_id, personas, total, date.today())
        )

    def historial(self, usuario: Usuario) -> list[Reserva]:
        # Cada usuario sólo ve sus propias reservas
        return self.repo.reservas_de_usuario(usuario.id)

    # ---------- Auxiliar ----------
    def _paquete_o_error(self, paquete_id: int) -> Paquete:
        paquete = self.repo.obtener_paquete(paquete_id)
        if paquete is None:
            raise ErrorValidacion("El paquete no existe")
        return paquete
