"""Almacenamiento seguro de claves con la librería estándar (hashlib / hmac / secrets).

Se usa PBKDF2-HMAC-SHA256 con sal aleatoria por usuario. La clave nunca se guarda en texto plano.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets

ITERACIONES = 310_000
_ALGORITMO = "pbkdf2_sha256"


def hashear_clave(clave: str) -> str:
    sal = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", clave.encode("utf-8"), sal, ITERACIONES)
    return f"{_ALGORITMO}${ITERACIONES}${sal.hex()}${digest.hex()}"


def verificar_clave(clave: str, almacenado: str) -> bool:
    try:
        algoritmo, iteraciones, sal_hex, digest_hex = almacenado.split("$")
        if algoritmo != _ALGORITMO:
            return False
        iteraciones_numero = int(iteraciones)
        if iteraciones_numero <= 0:
            return False
        sal = bytes.fromhex(sal_hex)
        digest = bytes.fromhex(digest_hex)
        if len(sal) != 16 or len(digest) != hashlib.sha256().digest_size:
            return False
    except (AttributeError, TypeError, ValueError, OverflowError):
        return False
    calculado = hashlib.pbkdf2_hmac(
        "sha256", clave.encode("utf-8"), sal, iteraciones_numero
    )
    # compare_digest evita ataques de temporización
    return hmac.compare_digest(calculado, digest)
