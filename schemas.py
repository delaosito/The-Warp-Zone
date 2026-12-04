from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

Condicion = Literal["mint", "near_mint", "played", "slightly_damaged", "damaged"]
EstadoApartado = Literal["pendiente", "entregado", "cancelado"]


class Salida(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Usuarios / auth ----------
class RegistroIn(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    email: EmailStr
    telefono: str | None = Field(default=None, max_length=30)
    password: str = Field(min_length=8, max_length=100)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class UsuarioOut(Salida):
    id: int
    nombre: str
    email: str
    telefono: str | None
    rol: str
    activo: bool = True


class TokenOut(BaseModel):
    token: str
    usuario: UsuarioOut


class EmpleadoIn(RegistroIn):
    rol: Literal["empleado", "dueno"] = "empleado"


# ---------- Catálogo ----------
class JuegoIn(BaseModel):
    nombre: str = Field(min_length=1, max_length=100)
    imagen_url: str | None = None
    fondo_url: str | None = None
    activo: bool = True


class JuegoUpdate(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=100)
    imagen_url: str | None = None
    fondo_url: str | None = None
    activo: bool | None = None


class JuegoOut(Salida, JuegoIn):
    id: int


class ExpansionIn(BaseModel):
    juego_id: int
    nombre: str = Field(min_length=1, max_length=150)
    codigo: str | None = None
    fecha_lanzamiento: date | None = None
    imagen_url: str | None = None
    activo: bool = True


class ExpansionUpdate(BaseModel):
    nombre: str | None = None
    codigo: str | None = None
    fecha_lanzamiento: date | None = None
    imagen_url: str | None = None
    activo: bool | None = None


class ExpansionOut(Salida, ExpansionIn):
    id: int


class CartaIn(BaseModel):
    expansion_id: int
    nombre: str = Field(min_length=1, max_length=150)
    numero: str | None = None
    imagen_url: str | None = None


class CartaUpdate(BaseModel):
    nombre: str | None = None
    numero: str | None = None
    imagen_url: str | None = None


class CartaOut(Salida, CartaIn):
    id: int


class VersionIn(BaseModel):
    carta_id: int
    arte: str = Field(min_length=1, max_length=100)
    imagen_url: str | None = None
    imagen_trasera_url: str | None = None


class VersionUpdate(BaseModel):
    arte: str | None = None
    imagen_url: str | None = None
    imagen_trasera_url: str | None = None


class VersionOut(Salida, VersionIn):
    id: int


class ExistenciaIn(BaseModel):
    version_id: int
    condicion: Condicion
    precio: float = Field(gt=0)
    cantidad: int = Field(ge=0, default=0)


class ExistenciaUpdate(BaseModel):
    precio: float | None = Field(default=None, gt=0)
    cantidad: int | None = Field(default=None, ge=0)


class ExistenciaOut(Salida, ExistenciaIn):
    id: int


class VersionDetalle(Salida):
    id: int
    arte: str
    imagen_url: str | None
    imagen_trasera_url: str | None = None
    existencias: list[ExistenciaOut]


class CartaDetalle(Salida):
    id: int
    expansion_id: int
    nombre: str
    numero: str | None
    imagen_url: str | None
    versiones: list[VersionDetalle]


# ---------- Productos sellados ----------
# Un producto puede estar en venta libre (precio, stock), en preventa (precio_preventa,
# stock_preventa) o en ambas. Esa regla se revisa en main.py (revisar_modos).
class ProductoBase(BaseModel):
    juego_id: int | None = None
    expansion_id: int | None = None
    nombre: str = Field(min_length=1, max_length=200)
    tipo: str = "otro"
    descripcion: str | None = None
    imagen_url: str | None = None
    en_venta_libre: bool = True
    precio: float = Field(ge=0, default=0)
    stock: int = Field(ge=0, default=0)
    en_preventa: bool = False
    precio_preventa: float | None = Field(default=None, gt=0)
    stock_preventa: int = Field(ge=0, default=0)
    fecha_lanzamiento: date | None = None
    limite_por_cliente: int | None = Field(default=None, ge=1)
    activo: bool = True


class ProductoIn(ProductoBase):
    pass


class ProductoUpdate(BaseModel):
    juego_id: int | None = None
    expansion_id: int | None = None
    nombre: str | None = None
    tipo: str | None = None
    descripcion: str | None = None
    imagen_url: str | None = None
    en_venta_libre: bool | None = None
    precio: float | None = Field(default=None, ge=0)
    stock: int | None = Field(default=None, ge=0)
    en_preventa: bool | None = None
    precio_preventa: float | None = Field(default=None, gt=0)
    stock_preventa: int | None = Field(default=None, ge=0)
    fecha_lanzamiento: date | None = None
    limite_por_cliente: int | None = Field(default=None, ge=1)
    activo: bool | None = None


class ProductoOut(Salida, ProductoBase):
    id: int
    creado_en: datetime


class StockIn(BaseModel):
    stock: int = Field(ge=0)


class CantidadIn(BaseModel):
    cantidad: int = Field(ge=0)


# ---------- Apartados y ventas ----------
class ApartadoIn(BaseModel):
    producto_id: int
    cantidad: int = Field(ge=1, default=1)


class ApartadoOut(Salida):
    id: int
    producto_id: int
    cantidad: int
    estado: str
    creado_en: datetime
    producto_nombre: str | None = None
    producto_precio: float | None = None
    cliente_nombre: str | None = None
    cliente_email: str | None = None
    cliente_telefono: str | None = None


class EstadoIn(BaseModel):
    estado: Literal["entregado", "cancelado"]


class VentaIn(BaseModel):
    producto_id: int | None = None
    existencia_id: int | None = None
    cantidad: int = Field(ge=1, default=1)


class VentaOut(Salida):
    id: int
    producto_id: int | None
    existencia_id: int | None
    cantidad: int
    precio_unitario: float
    fecha: datetime


class DestacadoOut(BaseModel):
    producto: ProductoOut
    vendidos: int


# ---------- Eventos ----------
TipoEvento = Literal["torneo", "liga", "draft", "prerelease", "casual", "otro"]


class EventoBase(BaseModel):
    juego_id: int
    tipo: TipoEvento = "torneo"
    nombre: str | None = Field(default=None, max_length=150)
    inicia: datetime
    descripcion: str | None = None
    imagen_url: str | None = None  # flyer
    precio: float | None = Field(default=None, ge=0)  # 0 = gratis; vacío = no mostrar
    activo: bool = True


class EventoIn(EventoBase):
    pass


class EventoUpdate(BaseModel):
    juego_id: int | None = None
    tipo: TipoEvento | None = None
    nombre: str | None = None
    inicia: datetime | None = None
    descripcion: str | None = None
    imagen_url: str | None = None
    precio: float | None = Field(default=None, ge=0)
    activo: bool | None = None


class EventoOut(Salida, EventoBase):
    id: int


# ---------- Compras y reportes semanales ----------
class CompraIn(BaseModel):
    concepto: str | None = Field(default=None, max_length=150)
    cantidad: int = Field(default=1, ge=1)
    costo_unitario: float = Field(ge=0)
    producto_id: int | None = None
    sumar_al_inventario: bool = False  # si hay producto: suma estas piezas a la venta libre
    fecha: datetime | None = None  # hora local; vacío = ahora


class CompraOut(BaseModel):
    id: int
    fecha: datetime
    concepto: str
    cantidad: int
    costo_unitario: float
    total: float
    producto_id: int | None


class LineaReporte(BaseModel):
    nombre: str
    piezas: int
    dinero: float


class ReporteOut(BaseModel):
    id: int
    inicio: date
    fin: date
    generado_en: datetime
    dinero_vendido: float
    piezas_vendidas: int
    ventas_registradas: int
    gasto_compras: float
    ganancia_real: float
    detalle: list[LineaReporte]


class ImportarTcgdexIn(BaseModel):
    juego_id: int
    set_id: str = Field(min_length=1, max_length=60)
    cartas: list[str] | None = None        # números (localId) a importar; vacío = toda la expansión
    imagen_trasera_url: str | None = None  # reverso genérico para las artes creadas


class ImportarTcgdexOut(BaseModel):
    expansion_id: int
    creadas: int
    existentes: int
    sin_imagen: int


class ImagenTcgdexIn(BaseModel):
    card_id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9._-]+$")
