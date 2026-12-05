"""Interfaz de consola de Viajes Aventura. Ejecutar con: python src/app.py

El primer usuario registrado es el administrador. Los administradores gestionan destinos y paquetes;
los clientes consultan paquetes y hacen reservas. Las reglas se aplican en servicios.py.
"""
from __future__ import annotations

import getpass
import os

from persistencia import Repositorio
from servicios import Agencia
from validaciones import ErrorValidacion

RUTA_DB = os.environ.get("AGENCIA_DB", "agencia.db")


def _pedir(msg: str) -> str:
    return input(msg).strip()


def _pedir_id(msg: str) -> int:
    try:
        return int(_pedir(msg))
    except ValueError:
        raise ErrorValidacion("El identificador debe ser un número entero")


def menu_destinos(ag: Agencia, actor) -> None:
    while True:
        print("\n-- Destinos --\n1. Registrar (admin)\n2. Listar\n3. Modificar (admin)\n4. Eliminar (admin)\n0. Volver")
        op = _pedir("Opción: ")
        if op == "0":
            return
        try:
            if op == "1":
                d = ag.registrar_destino(
                    actor, _pedir("Nombre: "), _pedir("País: "), _pedir("Costo base: "), _pedir("Descripción: ")
                )
                print(f"Destino #{d.id} creado.")
            elif op == "2":
                for d in ag.listar_destinos():
                    print(f"#{d.id} {d.nombre} ({d.pais}) ${d.costo:,.0f} - {d.descripcion}")
            elif op == "3":
                did = _pedir_id("ID del destino: ")
                cambios = {}
                for campo in ("nombre", "pais", "costo", "descripcion"):
                    valor = _pedir(f"Nuevo {campo} (vacío = sin cambio): ")
                    if valor:
                        cambios[campo] = valor
                ag.modificar_destino(actor, did, **cambios)
                print("Destino actualizado.")
            elif op == "4":
                ag.eliminar_destino(actor, _pedir_id("ID del destino: "))
                print("Destino eliminado.")
        except ErrorValidacion as e:
            print(f"Error: {e}")


def menu_paquetes(ag: Agencia, actor) -> None:
    while True:
        print("\n-- Paquetes --\n1. Crear (admin)\n2. Listar\n3. Ver disponibilidad\n"
              "4. Eliminar (admin)\n5. Modificar (admin)\n0. Volver")
        op = _pedir("Opción: ")
        if op == "0":
            return
        try:
            if op == "1":
                ids_txt = _pedir("IDs de destinos separados por coma: ")
                ids = [int(x) for x in ids_txt.split(",") if x.strip()]
                p = ag.crear_paquete(
                    actor, _pedir("Nombre: "), ids,
                    _pedir("Inicio (AAAA-MM-DD): "), _pedir("Término (AAAA-MM-DD): "),
                    _pedir("Cupos: "),
                )
                print(f"Paquete #{p.id} creado. Costo por persona: ${p.costo_total:,.2f}")
            elif op == "2":
                for p in ag.listar_paquetes():
                    print(f"#{p.id} {p.nombre} {p.fecha_inicio} a {p.fecha_fin} "
                          f"${p.costo_total:,.2f}/persona, cupos {p.cupos}")
            elif op == "3":
                d = ag.consultar_disponibilidad(_pedir_id("ID del paquete: "))
                print(f"Cupos: {d['cupos']}, reservados: {d['reservados']}, disponibles: {d['disponibles']}")
            elif op == "4":
                ag.eliminar_paquete(actor, _pedir_id("ID del paquete: "))
                print("Paquete eliminado.")
            elif op == "5":
                pid = _pedir_id("ID del paquete: ")
                nuevos_destinos = _pedir("Nuevos IDs de destinos separados por coma (vacío = sin cambio): ")
                ids = [int(x) for x in nuevos_destinos.split(",") if x.strip()] or None
                cambios = {
                    "nombre": _pedir("Nuevo nombre (vacío = sin cambio): ") or None,
                    "inicio": _pedir("Nueva fecha de inicio AAAA-MM-DD (vacío = sin cambio): ") or None,
                    "fin": _pedir("Nueva fecha de término AAAA-MM-DD (vacío = sin cambio): ") or None,
                    "cupos": _pedir("Nuevos cupos (vacío = sin cambio): ") or None,
                }
                p = ag.modificar_paquete(actor, pid, destino_ids=ids, **cambios)
                print(f"Paquete #{p.id} actualizado. Costo por persona: ${p.costo_total:,.2f}")
        except ValueError as e:
            print(f"Error: {e}")


def menu_reservas(ag: Agencia, usuario) -> None:
    while True:
        print("\n-- Reservas --\n1. Reservar paquete\n2. Mi historial\n0. Volver")
        op = _pedir("Opción: ")
        if op == "0":
            return
        try:
            if op == "1":
                r = ag.reservar(usuario, _pedir_id("ID del paquete: "), _pedir("Número de personas: "))
                print(f"Reserva #{r.id} confirmada. Total: ${r.total:,.2f}")
            elif op == "2":
                reservas = ag.historial(usuario)
                if not reservas:
                    print("No tienes reservas.")
                for r in reservas:
                    print(f"#{r.id} paquete {r.paquete_id}, {r.personas} persona(s), "
                          f"${r.total:,.2f}, reservado el {r.fecha_reserva}")
        except ValueError as e:
            print(f"Error: {e}")


def sesion(ag: Agencia, usuario) -> None:
    rol = "administrador" if usuario.rol == "admin" else "cliente"
    print(f"\nBienvenido/a, {usuario.nombre} ({rol}).")
    while True:
        print("\n== Menú ==\n1. Destinos\n2. Paquetes\n3. Reservas\n0. Cerrar sesión")
        op = _pedir("Opción: ")
        if op == "1":
            menu_destinos(ag, usuario)
        elif op == "2":
            menu_paquetes(ag, usuario)
        elif op == "3":
            menu_reservas(ag, usuario)
        elif op == "0":
            return


def main() -> None:
    repo = Repositorio(RUTA_DB)
    ag = Agencia(repo)
    try:
        while True:
            print("\n== Viajes Aventura ==\n1. Iniciar sesión\n2. Registrarse\n0. Salir")
            op = _pedir("Opción: ")
            if op == "0":
                break
            try:
                if op == "2":
                    u = ag.registrar_usuario(_pedir("Nombre: "), _pedir("Email: "),
                                             getpass.getpass("Clave (mín. 10 caracteres): "))
                    if u.rol == "admin":
                        print("Cuenta de administrador creada (primer usuario del sistema).")
                    else:
                        print("Cuenta creada. Ya puedes iniciar sesión.")
                elif op == "1":
                    u = ag.autenticar(_pedir("Email: "), getpass.getpass("Clave: "))
                    if u is None:
                        print("Credenciales inválidas.")
                    else:
                        sesion(ag, u)
            except ErrorValidacion as e:
                print(f"Error: {e}")
    finally:
        repo.cerrar()


if __name__ == "__main__":
    main()
