import hashlib
import hmac
import os
import secrets
import warnings
from datetime import datetime, timedelta

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from database import get_db
from models import Usuario

SECRET_KEY = os.getenv("TIENDA_SECRET")
if not SECRET_KEY:
    warnings.warn("TIENDA_SECRET no está definida: se usa una clave temporal (las sesiones se pierden al reiniciar).")
    SECRET_KEY = secrets.token_hex(32)

ALGORITMO = "HS256"
HORAS_SESION = 12
ITERACIONES = 200_000

bearer = HTTPBearer(auto_error=False)


def hashear_password(password: str) -> str:
    sal = secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), sal, ITERACIONES)
    return f"{sal.hex()}${h.hex()}"


def verificar_password(password: str, guardado: str) -> bool:
    try:
        sal_hex, h_hex = guardado.split("$")
        h = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(sal_hex), ITERACIONES)
        return hmac.compare_digest(h.hex(), h_hex)
    except ValueError:
        return False


def crear_token(usuario: Usuario) -> str:
    datos = {
        "sub": str(usuario.id),
        "exp": datetime.utcnow() + timedelta(hours=HORAS_SESION),
    }
    return jwt.encode(datos, SECRET_KEY, algorithm=ALGORITMO)


def usuario_actual(
    cred: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> Usuario:
    if cred is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Inicia sesión para continuar")
    try:
        datos = jwt.decode(cred.credentials, SECRET_KEY, algorithms=[ALGORITMO])
        usuario = db.get(Usuario, int(datos["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesión inválida o expirada")
    if usuario is None or not usuario.activo:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuario no válido")
    return usuario


def requiere_roles(*roles: str):
    def dependencia(usuario: Usuario = Depends(usuario_actual)) -> Usuario:
        if usuario.rol not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "No tienes permiso para esto")
        return usuario

    return dependencia


solo_cliente_o_mas = requiere_roles("cliente", "empleado", "dueno")
solo_personal = requiere_roles("empleado", "dueno")
solo_dueno = requiere_roles("dueno")
