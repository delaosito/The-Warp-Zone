import os

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DB_URL = os.getenv("TIENDA_DB", "sqlite:///./tienda.db")

engine = create_engine(
    DB_URL,
    connect_args={"check_same_thread": False} if DB_URL.startswith("sqlite") else {},
)
if DB_URL.startswith("sqlite"):
    # SQLite no revisa llaves foráneas a menos que se active
    @event.listens_for(engine, "connect")
    def _activar_fk(conexion, _):
        conexion.execute("PRAGMA foreign_keys=ON")


SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass


def migrar():
    """Actualiza una base de datos creada con una versión anterior, sin perder datos.

    SQLAlchemy crea las tablas que faltan, pero no agrega columnas nuevas a tablas que ya
    existen. Aquí se agregan a mano (solo si faltan), así que es seguro correrla siempre.
    """
    if not DB_URL.startswith("sqlite"):
        return
    with engine.begin() as con:
        def columnas(tabla):
            return {fila[1] for fila in con.exec_driver_sql(f"PRAGMA table_info({tabla})")}

        # v2: precio y piezas separados para venta libre y preventa
        productos = columnas("productos")
        if productos and "precio_preventa" not in productos:
            con.exec_driver_sql("ALTER TABLE productos ADD COLUMN precio_preventa FLOAT")
            con.exec_driver_sql("ALTER TABLE productos ADD COLUMN stock_preventa INTEGER NOT NULL DEFAULT 0")
            con.exec_driver_sql("ALTER TABLE productos ADD COLUMN en_venta_libre BOOLEAN NOT NULL DEFAULT 1")
            con.exec_driver_sql("ALTER TABLE productos RENAME COLUMN es_preventa TO en_preventa")
            # Lo que antes era una "preventa" pasa a vivir solo en los campos de preventa
            con.exec_driver_sql(
                "UPDATE productos SET precio_preventa = precio, stock_preventa = stock, "
                "en_venta_libre = 0, precio = 0, stock = 0 WHERE en_preventa = 1"
            )
        # v3: flyer de los eventos
        eventos = columnas("eventos")
        if eventos and "imagen_url" not in eventos:
            con.exec_driver_sql("ALTER TABLE eventos ADD COLUMN imagen_url VARCHAR(500)")
        # v4: costo de entrada de los eventos
        if eventos and "precio" not in columnas("eventos"):
            con.exec_driver_sql("ALTER TABLE eventos ADD COLUMN precio FLOAT")
        # v5: reverso de las cartas y fondo de cada juego
        versiones = columnas("versiones_carta")
        if versiones and "imagen_trasera_url" not in versiones:
            con.exec_driver_sql("ALTER TABLE versiones_carta ADD COLUMN imagen_trasera_url VARCHAR(500)")
        juegos = columnas("juegos")
        if juegos and "fondo_url" not in juegos:
            con.exec_driver_sql("ALTER TABLE juegos ADD COLUMN fondo_url VARCHAR(500)")
        # v2: el apartado recuerda el precio al que se apartó
        apartados = columnas("apartados")
        if apartados and "precio_unitario" not in apartados:
            con.exec_driver_sql("ALTER TABLE apartados ADD COLUMN precio_unitario FLOAT")
            con.exec_driver_sql(
                "UPDATE apartados SET precio_unitario = (SELECT COALESCE(precio_preventa, precio) "
                "FROM productos WHERE productos.id = apartados.producto_id)"
            )


def preparar_base():
    """Crea las tablas que falten y actualiza las que vienen de una versión anterior."""
    import models  # noqa: F401  (registra las tablas en Base)

    Base.metadata.create_all(engine)
    migrar()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
