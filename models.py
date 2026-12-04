from datetime import date, datetime

from sqlalchemy import (
    Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base

ROLES = ("cliente", "empleado", "dueno")
TIPOS_EVENTO = ("torneo", "liga", "draft", "prerelease", "casual", "otro")
CONDICIONES = ("mint", "near_mint", "played", "slightly_damaged", "damaged")
ESTADOS_APARTADO = ("pendiente", "entregado", "cancelado")


def ahora() -> datetime:
    return datetime.utcnow()


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    telefono: Mapped[str | None] = mapped_column(String(30))
    password_hash: Mapped[str] = mapped_column(String(300))
    rol: Mapped[str] = mapped_column(String(20), default="cliente")
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=ahora)


class Juego(Base):
    __tablename__ = "juegos"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100), unique=True)
    imagen_url: Mapped[str | None] = mapped_column(String(500))
    fondo_url: Mapped[str | None] = mapped_column(String(500))  # fondo de la página cuando se elige este juego
    activo: Mapped[bool] = mapped_column(Boolean, default=True)

    expansiones: Mapped[list["Expansion"]] = relationship(back_populates="juego")


class Expansion(Base):
    __tablename__ = "expansiones"

    id: Mapped[int] = mapped_column(primary_key=True)
    juego_id: Mapped[int] = mapped_column(ForeignKey("juegos.id"), index=True)
    nombre: Mapped[str] = mapped_column(String(150))
    codigo: Mapped[str | None] = mapped_column(String(30))
    fecha_lanzamiento: Mapped[date | None] = mapped_column(Date)
    imagen_url: Mapped[str | None] = mapped_column(String(500))
    activo: Mapped[bool] = mapped_column(Boolean, default=True)

    juego: Mapped[Juego] = relationship(back_populates="expansiones")
    cartas: Mapped[list["Carta"]] = relationship(back_populates="expansion")


class Carta(Base):
    """La carta "base" del set (ej. Charizard ex #054).

    Lo que cambia entre copias (arte o rareza, condición, precio) va en VersionCarta
    y ExistenciaCarta; por eso aquí no se guarda la rareza.
    """

    __tablename__ = "cartas"

    id: Mapped[int] = mapped_column(primary_key=True)
    expansion_id: Mapped[int] = mapped_column(ForeignKey("expansiones.id"), index=True)
    nombre: Mapped[str] = mapped_column(String(150), index=True)
    numero: Mapped[str | None] = mapped_column(String(30))
    imagen_url: Mapped[str | None] = mapped_column(String(500))

    expansion: Mapped[Expansion] = relationship(back_populates="cartas")
    versiones: Mapped[list["VersionCarta"]] = relationship(back_populates="carta")


class VersionCarta(Base):
    """Un arte/variante de la carta (Normal, Reverse Holo, Alt Art...)."""

    __tablename__ = "versiones_carta"

    id: Mapped[int] = mapped_column(primary_key=True)
    carta_id: Mapped[int] = mapped_column(ForeignKey("cartas.id"), index=True)
    arte: Mapped[str] = mapped_column(String(100))
    imagen_url: Mapped[str | None] = mapped_column(String(500))
    imagen_trasera_url: Mapped[str | None] = mapped_column(String(500))  # reverso de la carta

    carta: Mapped[Carta] = relationship(back_populates="versiones")
    existencias: Mapped[list["ExistenciaCarta"]] = relationship(back_populates="version")


class ExistenciaCarta(Base):
    """Copias a la venta de una versión en una condición, con su precio."""

    __tablename__ = "existencias_carta"
    __table_args__ = (UniqueConstraint("version_id", "condicion"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("versiones_carta.id"), index=True)
    condicion: Mapped[str] = mapped_column(String(20))
    precio: Mapped[float] = mapped_column(Float)
    cantidad: Mapped[int] = mapped_column(Integer, default=0)

    version: Mapped[VersionCarta] = relationship(back_populates="existencias")


class Producto(Base):
    """Producto sellado o accesorio.

    Si no tiene juego (juego_id vacío) es un producto GENERAL (tazas, playeras, etc.): se muestra en
    todos los juegos y solo puede venderse en venta libre.

    Se puede ofrecer de dos formas, cada una con su propio precio y sus propias piezas:
      · venta libre: se compra en la tienda en el momento      → precio, stock
      · preventa:    el cliente la aparta desde la página      → precio_preventa, stock_preventa
    Un producto puede estar solo en venta libre, solo en preventa, o en las dos.
    """

    __tablename__ = "productos"

    id: Mapped[int] = mapped_column(primary_key=True)
    juego_id: Mapped[int | None] = mapped_column(ForeignKey("juegos.id"), index=True)
    expansion_id: Mapped[int | None] = mapped_column(ForeignKey("expansiones.id"))
    nombre: Mapped[str] = mapped_column(String(200))
    tipo: Mapped[str] = mapped_column(String(40), default="otro")
    descripcion: Mapped[str | None] = mapped_column(Text)
    imagen_url: Mapped[str | None] = mapped_column(String(500))

    en_venta_libre: Mapped[bool] = mapped_column(Boolean, default=True)
    precio: Mapped[float] = mapped_column(Float, default=0)
    stock: Mapped[int] = mapped_column(Integer, default=0)

    en_preventa: Mapped[bool] = mapped_column(Boolean, default=False)
    precio_preventa: Mapped[float | None] = mapped_column(Float)
    stock_preventa: Mapped[int] = mapped_column(Integer, default=0)
    fecha_lanzamiento: Mapped[date | None] = mapped_column(Date)
    limite_por_cliente: Mapped[int | None] = mapped_column(Integer)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=ahora)


class Apartado(Base):
    """Reserva de un cliente. Se paga en tienda."""

    __tablename__ = "apartados"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id"), index=True)
    producto_id: Mapped[int] = mapped_column(ForeignKey("productos.id"), index=True)
    cantidad: Mapped[int] = mapped_column(Integer)
    precio_unitario: Mapped[float | None] = mapped_column(Float)  # precio de preventa al momento de apartar
    estado: Mapped[str] = mapped_column(String(20), default="pendiente")
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime, default=ahora, onupdate=ahora)

    usuario: Mapped[Usuario] = relationship()
    producto: Mapped[Producto] = relationship()


class Venta(Base):
    """Registro de venta; alimenta "lo más vendido" del asistente."""

    __tablename__ = "ventas"

    id: Mapped[int] = mapped_column(primary_key=True)
    producto_id: Mapped[int | None] = mapped_column(ForeignKey("productos.id"), index=True)
    existencia_id: Mapped[int | None] = mapped_column(ForeignKey("existencias_carta.id"))
    cantidad: Mapped[int] = mapped_column(Integer)
    precio_unitario: Mapped[float] = mapped_column(Float)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=ahora, index=True)
    empleado_id: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))


class Evento(Base):
    """Evento de la tienda para un juego: torneo, liga, draft, prerelease..."""

    __tablename__ = "eventos"

    id: Mapped[int] = mapped_column(primary_key=True)
    juego_id: Mapped[int] = mapped_column(ForeignKey("juegos.id"), index=True)
    tipo: Mapped[str] = mapped_column(String(20), default="torneo")
    nombre: Mapped[str | None] = mapped_column(String(150))
    inicia: Mapped[datetime] = mapped_column(DateTime, index=True)  # hora local de la tienda
    imagen_url: Mapped[str | None] = mapped_column(String(500))  # flyer del evento
    precio: Mapped[float | None] = mapped_column(Float)  # costo de entrada; 0 = gratis; vacío = no se muestra
    descripcion: Mapped[str | None] = mapped_column(Text)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)


class Compra(Base):
    """Dinero gastado en mercancía (producto sellado, cartas, merch...). Sirve para calcular la ganancia real."""

    __tablename__ = "compras"

    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=ahora, index=True)
    concepto: Mapped[str] = mapped_column(String(150))
    cantidad: Mapped[int] = mapped_column(Integer, default=1)
    costo_unitario: Mapped[float] = mapped_column(Float)
    producto_id: Mapped[int | None] = mapped_column(ForeignKey("productos.id"))  # si sumó piezas al inventario


class ReporteSemanal(Base):
    """Resumen guardado de una semana (lunes a domingo). Una fila por semana."""

    __tablename__ = "reportes_semanales"

    id: Mapped[int] = mapped_column(primary_key=True)
    inicio: Mapped[date] = mapped_column(Date, unique=True)  # lunes
    fin: Mapped[date] = mapped_column(Date)  # domingo
    generado_en: Mapped[datetime] = mapped_column(DateTime, default=ahora)
    dinero_vendido: Mapped[float] = mapped_column(Float, default=0)
    piezas_vendidas: Mapped[int] = mapped_column(Integer, default=0)
    ventas_registradas: Mapped[int] = mapped_column(Integer, default=0)
    gasto_compras: Mapped[float] = mapped_column(Float, default=0)
    ganancia_real: Mapped[float] = mapped_column(Float, default=0)  # vendido - gastado en compras
    detalle: Mapped[str | None] = mapped_column(Text)  # JSON: qué se vendió
