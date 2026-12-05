"""Validaciones de entrada. Todo dato del usuario pasa por aquí antes de llegar a la base de datos."""
from __future__ import annotations

import re
from datetime import date


class ErrorValidacion(ValueError):
    """Error controlado que se muestra al usuario."""


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def texto(valor, campo: str, maximo: int = 100) -> str:
    if not isinstance(valor, str):
        raise ErrorValidacion(f"{campo} debe ser texto")
    limpio = valor.strip()
    if not limpio:
        raise ErrorValidacion(f"{campo} es obligatorio")
    if len(limpio) > maximo:
        raise ErrorValidacion(f"{campo} supera los {maximo} caracteres")
    return limpio


def email(valor) -> str:
    limpio = texto(valor, "El email", 254).lower()
    if not _EMAIL_RE.match(limpio):
        raise ErrorValidacion("El email no tiene un formato válido")
    return limpio


def clave(valor) -> str:
    if not isinstance(valor, str) or len(valor) < 10:
        raise ErrorValidacion("La clave debe tener al menos 10 caracteres")
    if len(valor) > 128:
        raise ErrorValidacion("La clave supera los 128 caracteres")
    return valor


def monto_positivo(valor, campo: str) -> float:
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        raise ErrorValidacion(f"{campo} debe ser numérico")
    # descarta negativos, cero, NaN e infinito
    if numero <= 0 or numero != numero or numero == float("inf"):
        raise ErrorValidacion(f"{campo} debe ser un número finito mayor que cero")
    return round(numero, 2)


def entero_positivo(valor, campo: str) -> int:
    if isinstance(valor, bool):
        raise ErrorValidacion(f"{campo} debe ser un número entero")
    if isinstance(valor, int):
        numero = valor
    elif isinstance(valor, str):
        try:
            numero = int(valor.strip())
        except ValueError:
            raise ErrorValidacion(f"{campo} debe ser un número entero")
    else:
        raise ErrorValidacion(f"{campo} debe ser un número entero")
    if numero <= 0:
        raise ErrorValidacion(f"{campo} debe ser mayor que cero")
    return numero


def fecha(valor, campo: str) -> date:
    try:
        return date.fromisoformat(str(valor))
    except (TypeError, ValueError):
        raise ErrorValidacion(f"{campo} debe tener formato AAAA-MM-DD")


def rango_fechas(inicio: date, fin: date) -> None:
    if fin < inicio:
        raise ErrorValidacion("La fecha de término no puede ser anterior a la de inicio")
