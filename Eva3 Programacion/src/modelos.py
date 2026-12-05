"""Entidades del dominio: Destino, Paquete, Usuario y Reserva."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass
class Destino:
    nombre: str
    pais: str
    costo: float
    descripcion: str = ""
    id: int | None = None


@dataclass
class Paquete:
    nombre: str
    destino_ids: list[int]
    fecha_inicio: date
    fecha_fin: date
    cupos: int
    costo_total: float  # costo por persona, ya incluye el margen de gestión
    id: int | None = None


@dataclass
class Usuario:
    nombre: str
    email: str
    hash_clave: str
    id: int | None = None
    rol: str = "cliente"  # "admin" o "cliente"


@dataclass
class Reserva:
    usuario_id: int
    paquete_id: int
    personas: int
    total: float
    fecha_reserva: date
    id: int | None = None
