"""Persistencia en SQLite (librería estándar). Todas las consultas usan parámetros ? para evitar inyección SQL."""
from __future__ import annotations

import sqlite3
from datetime import date

from modelos import Destino, Paquete, Reserva, Usuario

ESQUEMA = """
CREATE TABLE IF NOT EXISTS destinos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre      TEXT NOT NULL UNIQUE,
    pais        TEXT NOT NULL,
    costo       REAL NOT NULL CHECK (costo > 0),
    descripcion TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS paquetes (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre       TEXT NOT NULL,
    fecha_inicio TEXT NOT NULL,
    fecha_fin    TEXT NOT NULL,
    cupos        INTEGER NOT NULL CHECK (cupos > 0),
    costo_total  REAL NOT NULL CHECK (costo_total > 0)
);
CREATE TABLE IF NOT EXISTS paquete_destinos (
    paquete_id INTEGER NOT NULL REFERENCES paquetes(id) ON DELETE CASCADE,
    destino_id INTEGER NOT NULL REFERENCES destinos(id),
    PRIMARY KEY (paquete_id, destino_id)
);
CREATE TABLE IF NOT EXISTS usuarios (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre     TEXT NOT NULL,
    email      TEXT NOT NULL UNIQUE,
    hash_clave TEXT NOT NULL,
    rol        TEXT NOT NULL DEFAULT 'cliente' CHECK (rol IN ('admin', 'cliente'))
);
CREATE TABLE IF NOT EXISTS reservas (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id     INTEGER NOT NULL REFERENCES usuarios(id),
    paquete_id     INTEGER NOT NULL REFERENCES paquetes(id),
    personas       INTEGER NOT NULL CHECK (personas > 0),
    total          REAL NOT NULL,
    fecha_reserva  TEXT NOT NULL
);
"""


class Repositorio:
    def __init__(self, ruta: str = "agencia.db"):
        self._con = sqlite3.connect(ruta)
        self._con.row_factory = sqlite3.Row
        self._con.execute("PRAGMA foreign_keys = ON")
        self._con.executescript(ESQUEMA)
        self._migrar()

    def _migrar(self) -> None:
        # Bases creadas antes de existir el rol: se agrega la columna sin perder datos
        columnas = {f["name"] for f in self._con.execute("PRAGMA table_info(usuarios)")}
        if "rol" not in columnas:
            with self._con:
                self._con.execute("ALTER TABLE usuarios ADD COLUMN rol TEXT NOT NULL DEFAULT 'cliente'")

    def cerrar(self) -> None:
        self._con.close()

    # ---------- Destinos ----------
    def crear_destino(self, d: Destino) -> Destino:
        with self._con:
            cur = self._con.execute(
                "INSERT INTO destinos (nombre, pais, costo, descripcion) VALUES (?, ?, ?, ?)",
                (d.nombre, d.pais, d.costo, d.descripcion),
            )
        d.id = cur.lastrowid
        return d

    def obtener_destino(self, destino_id: int) -> Destino | None:
        fila = self._con.execute("SELECT * FROM destinos WHERE id = ?", (destino_id,)).fetchone()
        return _a_destino(fila) if fila else None

    def listar_destinos(self) -> list[Destino]:
        filas = self._con.execute("SELECT * FROM destinos ORDER BY nombre").fetchall()
        return [_a_destino(f) for f in filas]

    def actualizar_destino(self, d: Destino) -> None:
        with self._con:
            self._con.execute(
                "UPDATE destinos SET nombre = ?, pais = ?, costo = ?, descripcion = ? WHERE id = ?",
                (d.nombre, d.pais, d.costo, d.descripcion, d.id),
            )

    def eliminar_destino(self, destino_id: int) -> None:
        # Lanza sqlite3.IntegrityError si el destino pertenece a algún paquete (FK)
        with self._con:
            self._con.execute("DELETE FROM destinos WHERE id = ?", (destino_id,))

    # ---------- Paquetes ----------
    def crear_paquete(self, p: Paquete) -> Paquete:
        with self._con:  # transacción: paquete y sus destinos se guardan juntos o no se guardan
            cur = self._con.execute(
                "INSERT INTO paquetes (nombre, fecha_inicio, fecha_fin, cupos, costo_total) "
                "VALUES (?, ?, ?, ?, ?)",
                (p.nombre, p.fecha_inicio.isoformat(), p.fecha_fin.isoformat(), p.cupos, p.costo_total),
            )
            p.id = cur.lastrowid
            self._con.executemany(
                "INSERT INTO paquete_destinos (paquete_id, destino_id) VALUES (?, ?)",
                [(p.id, did) for did in p.destino_ids],
            )
        return p

    def obtener_paquete(self, paquete_id: int) -> Paquete | None:
        fila = self._con.execute("SELECT * FROM paquetes WHERE id = ?", (paquete_id,)).fetchone()
        return self._a_paquete(fila) if fila else None

    def listar_paquetes(self) -> list[Paquete]:
        filas = self._con.execute("SELECT * FROM paquetes ORDER BY fecha_inicio").fetchall()
        return [self._a_paquete(f) for f in filas]

    def actualizar_paquete(self, p: Paquete) -> None:
        with self._con:  # datos y destinos se actualizan en una sola transacción
            self._con.execute(
                "UPDATE paquetes SET nombre = ?, fecha_inicio = ?, fecha_fin = ?, cupos = ?, costo_total = ? "
                "WHERE id = ?",
                (p.nombre, p.fecha_inicio.isoformat(), p.fecha_fin.isoformat(), p.cupos, p.costo_total, p.id),
            )
            self._con.execute("DELETE FROM paquete_destinos WHERE paquete_id = ?", (p.id,))
            self._con.executemany(
                "INSERT INTO paquete_destinos (paquete_id, destino_id) VALUES (?, ?)",
                [(p.id, did) for did in p.destino_ids],
            )

    def eliminar_paquete(self, paquete_id: int) -> None:
        with self._con:
            self._con.execute("DELETE FROM paquetes WHERE id = ?", (paquete_id,))

    def _a_paquete(self, fila) -> Paquete:
        ids = self._con.execute(
            "SELECT destino_id FROM paquete_destinos WHERE paquete_id = ? ORDER BY destino_id",
            (fila["id"],),
        ).fetchall()
        return Paquete(
            id=fila["id"],
            nombre=fila["nombre"],
            destino_ids=[r["destino_id"] for r in ids],
            fecha_inicio=date.fromisoformat(fila["fecha_inicio"]),
            fecha_fin=date.fromisoformat(fila["fecha_fin"]),
            cupos=fila["cupos"],
            costo_total=fila["costo_total"],
        )

    # ---------- Usuarios ----------
    def crear_usuario(self, u: Usuario) -> Usuario:
        with self._con:
            cur = self._con.execute(
                "INSERT INTO usuarios (nombre, email, hash_clave, rol) VALUES (?, ?, ?, ?)",
                (u.nombre, u.email, u.hash_clave, u.rol),
            )
        u.id = cur.lastrowid
        return u

    def obtener_usuario_por_email(self, email: str) -> Usuario | None:
        fila = self._con.execute("SELECT * FROM usuarios WHERE email = ?", (email,)).fetchone()
        if fila is None:
            return None
        return Usuario(id=fila["id"], nombre=fila["nombre"], email=fila["email"],
                       hash_clave=fila["hash_clave"], rol=fila["rol"])

    def hay_administrador(self) -> bool:
        return self._con.execute("SELECT 1 FROM usuarios WHERE rol = 'admin' LIMIT 1").fetchone() is not None

    # ---------- Reservas ----------
    def crear_reserva(self, r: Reserva) -> Reserva:
        with self._con:
            cur = self._con.execute(
                "INSERT INTO reservas (usuario_id, paquete_id, personas, total, fecha_reserva) "
                "VALUES (?, ?, ?, ?, ?)",
                (r.usuario_id, r.paquete_id, r.personas, r.total, r.fecha_reserva.isoformat()),
            )
        r.id = cur.lastrowid
        return r

    def personas_reservadas(self, paquete_id: int) -> int:
        fila = self._con.execute(
            "SELECT COALESCE(SUM(personas), 0) AS total FROM reservas WHERE paquete_id = ?",
            (paquete_id,),
        ).fetchone()
        return int(fila["total"])

    def reservas_de_usuario(self, usuario_id: int) -> list[Reserva]:
        filas = self._con.execute(
            "SELECT * FROM reservas WHERE usuario_id = ? ORDER BY fecha_reserva DESC, id DESC",
            (usuario_id,),
        ).fetchall()
        return [
            Reserva(
                id=f["id"],
                usuario_id=f["usuario_id"],
                paquete_id=f["paquete_id"],
                personas=f["personas"],
                total=f["total"],
                fecha_reserva=date.fromisoformat(f["fecha_reserva"]),
            )
            for f in filas
        ]


def _a_destino(fila) -> Destino:
    return Destino(
        id=fila["id"], nombre=fila["nombre"], pais=fila["pais"],
        costo=fila["costo"], descripcion=fila["descripcion"],
    )
