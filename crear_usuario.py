"""Crea un usuario de la tienda desde la terminal (útil para el primer dueño).

Uso:  python crear_usuario.py
"""
import getpass

from sqlalchemy import select

from database import SessionLocal, preparar_base
from models import ROLES, Usuario
from security import hashear_password

preparar_base()

nombre = input("Nombre: ").strip()
email = input("Correo: ").strip().lower()
rol = input(f"Rol {ROLES} [dueno]: ").strip() or "dueno"
if rol not in ROLES:
    raise SystemExit(f"Rol inválido. Usa uno de {ROLES}")
password = getpass.getpass("Contraseña (mínimo 8 caracteres): ")
if len(password) < 8:
    raise SystemExit("La contraseña es muy corta")
if password != getpass.getpass("Repite la contraseña: "):
    raise SystemExit("Las contraseñas no coinciden")

with SessionLocal() as db:
    if db.scalar(select(Usuario).where(Usuario.email == email)):
        raise SystemExit("Ya existe un usuario con ese correo")
    db.add(Usuario(nombre=nombre, email=email, rol=rol, password_hash=hashear_password(password)))
    db.commit()
print(f"Usuario {email} creado como {rol}.")
