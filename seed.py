"""Carga datos de DEMOSTRACIÓN para probar el sistema. No usar en producción.

Crea usuarios demo con contraseñas conocidas (dueno@demo.mx / empleado@demo.mx,
contraseña 'demo12345'). Bórralos o cambia la contraseña antes de abrir la tienda.

Uso:  python seed.py
"""
from datetime import date, datetime, timedelta

from sqlalchemy import select

from database import SessionLocal, preparar_base
from models import (
    Carta, Compra, Evento, ExistenciaCarta, Expansion, Juego, Producto, Usuario, Venta, VersionCarta,
)
from security import hashear_password

preparar_base()

with SessionLocal() as db:
    if db.scalar(select(Juego)):
        raise SystemExit("La base ya tiene datos; no se cargó el demo.")

    for nombre, email, rol in (
        ("Dueño Demo", "dueno@demo.mx", "dueno"),
        ("Empleado Demo", "empleado@demo.mx", "empleado"),
        ("Cliente Demo", "cliente@demo.mx", "cliente"),
    ):
        db.add(Usuario(nombre=nombre, email=email, rol=rol, password_hash=hashear_password("demo12345")))

    pokemon, palworld, yugioh, onepiece = (
        Juego(nombre=n) for n in ("Pokémon", "Palworld", "Yu-Gi-Oh!", "One Piece")
    )
    db.add_all([pokemon, palworld, yugioh, onepiece])
    db.flush()

    fates = Expansion(juego_id=pokemon.id, nombre="Paldean Fates", codigo="SV4.5", fecha_lanzamiento=date(2024, 1, 26))
    mega = Expansion(juego_id=pokemon.id, nombre="Mega Evolution", codigo="ME1", fecha_lanzamiento=date(2025, 9, 26))
    db.add_all([fates, mega])
    db.flush()

    charizard = Carta(expansion_id=fates.id, nombre="Charizard ex", numero="054")
    pikachu = Carta(expansion_id=fates.id, nombre="Pikachu", numero="062")
    db.add_all([charizard, pikachu])
    db.flush()

    normal = VersionCarta(carta_id=charizard.id, arte="Normal")
    alterno = VersionCarta(carta_id=charizard.id, arte="Arte alterno")
    pika_rev = VersionCarta(carta_id=pikachu.id, arte="Reverse Holo")
    db.add_all([normal, alterno, pika_rev])
    db.flush()

    db.add_all([
        ExistenciaCarta(version_id=normal.id, condicion="near_mint", precio=180, cantidad=3),
        ExistenciaCarta(version_id=normal.id, condicion="played", precio=120, cantidad=1),
        ExistenciaCarta(version_id=alterno.id, condicion="mint", precio=950, cantidad=1),
        ExistenciaCarta(version_id=pika_rev.id, condicion="near_mint", precio=25, cantidad=10),
    ])

    # Solo venta libre
    caja = Producto(juego_id=pokemon.id, expansion_id=fates.id, nombre="Paldean Fates Elite Trainer Box",
                    tipo="etb", precio=1200, stock=8)
    sobre = Producto(juego_id=pokemon.id, nombre="Sobre Pokémon (genérico)", tipo="booster_pack", precio=95, stock=40)
    # Solo preventa (todavía no se vende en la tienda)
    preventa = Producto(juego_id=pokemon.id, expansion_id=mega.id, nombre="Mega Evolution Booster Box",
                        tipo="booster_box", en_venta_libre=False, en_preventa=True, precio_preventa=2800,
                        stock_preventa=6, fecha_lanzamiento=date.today() + timedelta(days=30),
                        limite_por_cliente=2)
    # En las dos: precio de preventa más barato y, además, algunas piezas ya en tienda
    ambas = Producto(juego_id=pokemon.id, expansion_id=mega.id, nombre="Mega Evolution Elite Trainer Box",
                     tipo="etb", precio=1350, stock=3, en_preventa=True, precio_preventa=1250,
                     stock_preventa=10, fecha_lanzamiento=date.today() + timedelta(days=30))
    # General: no es de ningún juego (se ve en todos) y solo se vende en tienda
    taza = Producto(nombre="Taza The Warp Zone", tipo="merch", precio=180, stock=15,
                    descripcion="Taza de cerámica con el logo de la tienda.")
    db.add_all([caja, sobre, preventa, ambas, taza])
    db.flush()

    manana = (datetime.now() + timedelta(days=1)).replace(hour=18, minute=0, second=0, microsecond=0)
    db.add_all([
        Evento(juego_id=pokemon.id, tipo="torneo", nombre="Torneo semanal", inicia=manana,
               descripcion="Formato estándar. Trae tu mazo.", precio=80),
        Evento(juego_id=pokemon.id, tipo="prerelease", nombre="Prerelease Mega Evolution",
               inicia=manana + timedelta(days=6, hours=-2), precio=0),
        Evento(juego_id=onepiece.id, tipo="casual", inicia=manana + timedelta(days=2), precio=50),
    ])

    hace_5 = datetime.utcnow() - timedelta(days=5)
    db.add_all([
        Venta(producto_id=sobre.id, cantidad=12, precio_unitario=95, fecha=hace_5),
        Venta(producto_id=caja.id, cantidad=3, precio_unitario=1200, fecha=hace_5),
        Venta(producto_id=sobre.id, cantidad=5, precio_unitario=95),
    ])
    db.add_all([
        Compra(concepto="Sobres Pokémon", cantidad=40, costo_unitario=60, producto_id=sobre.id),
        Compra(concepto="Lote de cartas sueltas", cantidad=1, costo_unitario=900),
    ])
    db.commit()

print("Datos demo cargados. Usuarios: dueno@demo.mx, empleado@demo.mx, cliente@demo.mx (contraseña: demo12345)")
