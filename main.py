import os
import secrets
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import desc, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import schemas
import tcgdex
from database import get_db, preparar_base
from models import (
    CONDICIONES, Apartado, Carta, ExistenciaCarta, Evento, Expansion, Juego, Producto,
    Usuario, Venta, VersionCarta,
)
from security import (
    crear_token, hashear_password, solo_cliente_o_mas, solo_dueno, solo_personal,
    verificar_password,
)

preparar_base()  # crea las tablas y actualiza la base si viene de una versión anterior

MEDIA_DIR = Path(os.getenv("TIENDA_MEDIA", "media"))
MEDIA_DIR.mkdir(parents=True, exist_ok=True)
MAX_IMAGEN = 5 * 1024 * 1024
EXTENSIONES = {".png", ".jpg", ".jpeg", ".webp", ".gif"}

app = FastAPI(title="Sistema Tienda TCG", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("TIENDA_CORS", "*").split(","),  # en producción: tu dominio
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/media", StaticFiles(directory=MEDIA_DIR), name="media")


@app.exception_handler(IntegrityError)
async def error_integridad(_: Request, __: IntegrityError):
    return JSONResponse(
        status_code=409,
        content={"detail": "Dato duplicado o referencia a algo que no existe"},
    )


def obtener_o_404(db: Session, modelo, id_: int):
    obj = db.get(modelo, id_)
    if obj is None:
        raise HTTPException(404, "No encontrado")
    return obj


# =====================================================================
# AUTENTICACIÓN
# =====================================================================
auth = APIRouter(prefix="/auth", tags=["Autenticación"])


@auth.post("/registro", response_model=schemas.TokenOut, status_code=201)
def registro(datos: schemas.RegistroIn, db: Session = Depends(get_db)):
    email = datos.email.lower()
    if db.scalar(select(Usuario).where(Usuario.email == email)):
        raise HTTPException(409, "Ese correo ya está registrado")
    usuario = Usuario(
        nombre=datos.nombre.strip(),
        email=email,
        telefono=datos.telefono,
        password_hash=hashear_password(datos.password),
        rol="cliente",
    )
    db.add(usuario)
    db.commit()
    db.refresh(usuario)
    return {"token": crear_token(usuario), "usuario": usuario}


@auth.post("/login", response_model=schemas.TokenOut)
def login(datos: schemas.LoginIn, db: Session = Depends(get_db)):
    usuario = db.scalar(select(Usuario).where(Usuario.email == datos.email.lower()))
    if not usuario or not usuario.activo or not verificar_password(datos.password, usuario.password_hash):
        raise HTTPException(401, "Correo o contraseña incorrectos")
    return {"token": crear_token(usuario), "usuario": usuario}


@auth.get("/yo", response_model=schemas.UsuarioOut)
def yo(usuario: Usuario = Depends(solo_cliente_o_mas)):
    return usuario


# =====================================================================
# CATÁLOGO PÚBLICO
# =====================================================================
publico = APIRouter(tags=["Catálogo público"])


@publico.get("/juegos", response_model=list[schemas.JuegoOut])
def listar_juegos(db: Session = Depends(get_db)):
    return db.scalars(select(Juego).where(Juego.activo).order_by(Juego.nombre)).all()


@publico.get("/juegos/{juego_id}/expansiones", response_model=list[schemas.ExpansionOut])
def listar_expansiones(juego_id: int, db: Session = Depends(get_db)):
    consulta = (
        select(Expansion)
        .where(Expansion.juego_id == juego_id, Expansion.activo)
        .order_by(desc(Expansion.fecha_lanzamiento), Expansion.nombre)
    )
    return db.scalars(consulta).all()


@publico.get("/expansiones/{expansion_id}/cartas", response_model=list[schemas.CartaOut])
def listar_cartas(
    expansion_id: int,
    q: str | None = None,
    solo_disponibles: bool = True,
    db: Session = Depends(get_db),
):
    consulta = select(Carta).where(Carta.expansion_id == expansion_id).order_by(Carta.numero, Carta.nombre)
    if q:
        consulta = consulta.where(Carta.nombre.ilike(f"%{q}%"))
    if solo_disponibles:
        con_stock = (
            select(VersionCarta.carta_id)
            .join(ExistenciaCarta, ExistenciaCarta.version_id == VersionCarta.id)
            .where(ExistenciaCarta.cantidad > 0)
        )
        consulta = consulta.where(Carta.id.in_(con_stock))
    return db.scalars(consulta).all()


@publico.get("/cartas/{carta_id}", response_model=schemas.CartaDetalle)
def detalle_carta(carta_id: int, incluir_agotadas: bool = False, db: Session = Depends(get_db)):
    """Artes disponibles de la carta, con condición y precio de cada una."""
    carta = obtener_o_404(db, Carta, carta_id)
    versiones = []
    for v in carta.versiones:
        existencias = [e for e in v.existencias if incluir_agotadas or e.cantidad > 0]
        # Con incluir_agotadas (lo usa el panel del dueño) también salen los artes sin existencias
        if not existencias and not incluir_agotadas:
            continue
        existencias.sort(key=lambda e: CONDICIONES.index(e.condicion) if e.condicion in CONDICIONES else 99)
        versiones.append({
            "id": v.id, "arte": v.arte,
            "imagen_url": v.imagen_url or carta.imagen_url,
            "imagen_trasera_url": v.imagen_trasera_url,
            "existencias": existencias,
        })
    return {
        "id": carta.id, "expansion_id": carta.expansion_id, "nombre": carta.nombre,
        "numero": carta.numero, "imagen_url": carta.imagen_url,
        "versiones": versiones,
    }


@publico.get("/productos", response_model=list[schemas.ProductoOut])
def listar_productos(
    juego_id: int | None = None,
    tipo: str | None = None,
    q: str | None = None,
    solo_disponibles: bool = False,
    solo_generales: bool = False,
    db: Session = Depends(get_db),
):
    """Productos en venta libre (los que se compran en la tienda). Las preventas van en /preventas."""
    consulta = select(Producto).where(Producto.activo, Producto.en_venta_libre).order_by(Producto.nombre)
    if juego_id:
        # Los productos generales (sin juego: tazas, playeras…) salen en todos los juegos
        consulta = consulta.where(or_(Producto.juego_id == juego_id, Producto.juego_id.is_(None)))
    if solo_generales:
        consulta = consulta.where(Producto.juego_id.is_(None))
    if tipo:
        consulta = consulta.where(Producto.tipo == tipo)
    if q:
        consulta = consulta.where(Producto.nombre.ilike(f"%{q}%"))
    if solo_disponibles:
        consulta = consulta.where(Producto.stock > 0)
    return db.scalars(consulta).all()


@publico.get("/productos/{producto_id}", response_model=schemas.ProductoOut)
def detalle_producto(producto_id: int, db: Session = Depends(get_db)):
    producto = obtener_o_404(db, Producto, producto_id)
    if not producto.activo:
        raise HTTPException(404, "No encontrado")
    return producto


@publico.get("/preventas", response_model=list[schemas.ProductoOut])
def listar_preventas(juego_id: int | None = None, db: Session = Depends(get_db)):
    consulta = (
        select(Producto)
        .where(Producto.activo, Producto.en_preventa)
        .order_by(Producto.fecha_lanzamiento, Producto.nombre)
    )
    if juego_id:
        consulta = consulta.where(Producto.juego_id == juego_id)
    return db.scalars(consulta).all()


@publico.get("/eventos", response_model=list[schemas.EventoOut])
def listar_eventos(juego_id: int | None = None, limite: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    """Próximos eventos (los que ya pasaron más de 3 horas no salen)."""
    desde = datetime.now() - timedelta(hours=3)
    consulta = select(Evento).where(Evento.activo, Evento.inicia >= desde).order_by(Evento.inicia).limit(limite)
    if juego_id:
        consulta = consulta.where(Evento.juego_id == juego_id)
    return db.scalars(consulta).all()


# --- Datos para el asistente de IA y para la página de cada juego ---
@publico.get("/destacados/mas-vendidos", response_model=list[schemas.DestacadoOut])
def mas_vendidos(
    dias: int = Query(30, ge=1, le=365),
    limite: int = Query(5, ge=1, le=20),
    juego_id: int | None = None,
    db: Session = Depends(get_db),
):
    desde = datetime.utcnow() - timedelta(days=dias)
    vendidos = func.sum(Venta.cantidad).label("vendidos")
    consulta = (
        select(Producto, vendidos)
        .join(Venta, Venta.producto_id == Producto.id)
        .where(Venta.fecha >= desde, Producto.activo)
        .group_by(Producto.id)
        .order_by(desc("vendidos"))
        .limit(limite)
    )
    if juego_id:
        consulta = consulta.where(Producto.juego_id == juego_id)
    return [{"producto": p, "vendidos": int(v)} for p, v in db.execute(consulta).all()]


@publico.get("/destacados/novedades", response_model=list[schemas.ProductoOut])
def novedades(limite: int = Query(5, ge=1, le=20), juego_id: int | None = None, db: Session = Depends(get_db)):
    consulta = select(Producto).where(Producto.activo).order_by(desc(Producto.creado_en)).limit(limite)
    if juego_id:
        consulta = consulta.where(Producto.juego_id == juego_id)
    return db.scalars(consulta).all()


# =====================================================================
# APARTADOS (reservas que se pagan en tienda)
# =====================================================================
apartados = APIRouter(tags=["Apartados"])


def apartado_a_salida(a: Apartado) -> schemas.ApartadoOut:
    return schemas.ApartadoOut(
        id=a.id, producto_id=a.producto_id, cantidad=a.cantidad, estado=a.estado,
        creado_en=a.creado_en, producto_nombre=a.producto.nombre,
        producto_precio=precio_apartado(a),
        cliente_nombre=a.usuario.nombre, cliente_email=a.usuario.email,
        cliente_telefono=a.usuario.telefono,
    )


def precio_apartado(a: Apartado) -> float:
    """Precio de una pieza apartada: el de preventa que se prometió al apartar."""
    if a.precio_unitario is not None:
        return a.precio_unitario
    return a.producto.precio_preventa or a.producto.precio


def devolver_stock(db: Session, apartado: Apartado):
    """Al cancelar un apartado, las piezas regresan al cupo de preventa."""
    db.execute(
        update(Producto).where(Producto.id == apartado.producto_id)
        .values(stock_preventa=Producto.stock_preventa + apartado.cantidad)
    )


@apartados.post("/apartados", response_model=schemas.ApartadoOut, status_code=201)
def crear_apartado(
    datos: schemas.ApartadoIn,
    usuario: Usuario = Depends(solo_cliente_o_mas),
    db: Session = Depends(get_db),
):
    producto = obtener_o_404(db, Producto, datos.producto_id)
    if not producto.activo:
        raise HTTPException(404, "No encontrado")
    if not producto.en_preventa:
        raise HTTPException(409, "Este producto no está en preventa")

    if producto.limite_por_cliente:
        ya_apartadas = db.scalar(
            select(func.coalesce(func.sum(Apartado.cantidad), 0)).where(
                Apartado.usuario_id == usuario.id,
                Apartado.producto_id == producto.id,
                Apartado.estado.in_(("pendiente", "entregado")),
            )
        )
        if ya_apartadas + datos.cantidad > producto.limite_por_cliente:
            raise HTTPException(
                409, f"Límite de {producto.limite_por_cliente} pieza(s) por cliente para este producto"
            )

    # Descuento atómico del cupo de preventa: evita que dos clientes aparten la última pieza a la vez
    resultado = db.execute(
        update(Producto)
        .where(Producto.id == producto.id, Producto.stock_preventa >= datos.cantidad)
        .values(stock_preventa=Producto.stock_preventa - datos.cantidad)
    )
    if resultado.rowcount == 0:
        raise HTTPException(409, "No hay suficientes lugares en la preventa para esa cantidad")

    apartado = Apartado(
        usuario_id=usuario.id, producto_id=producto.id, cantidad=datos.cantidad,
        precio_unitario=producto.precio_preventa,
    )
    db.add(apartado)
    db.commit()
    db.refresh(apartado)
    return apartado_a_salida(apartado)


@apartados.get("/apartados/mios", response_model=list[schemas.ApartadoOut])
def mis_apartados(usuario: Usuario = Depends(solo_cliente_o_mas), db: Session = Depends(get_db)):
    filas = db.scalars(
        select(Apartado).where(Apartado.usuario_id == usuario.id).order_by(desc(Apartado.creado_en))
    ).all()
    return [apartado_a_salida(a) for a in filas]


@apartados.post("/apartados/{apartado_id}/cancelar", response_model=schemas.ApartadoOut)
def cancelar_mi_apartado(
    apartado_id: int,
    usuario: Usuario = Depends(solo_cliente_o_mas),
    db: Session = Depends(get_db),
):
    apartado = obtener_o_404(db, Apartado, apartado_id)
    if apartado.usuario_id != usuario.id:
        raise HTTPException(404, "No encontrado")
    if apartado.estado != "pendiente":
        raise HTTPException(409, "Solo se pueden cancelar apartados pendientes")
    apartado.estado = "cancelado"
    devolver_stock(db, apartado)
    db.commit()
    return apartado_a_salida(apartado)


@apartados.get("/apartados", response_model=list[schemas.ApartadoOut], dependencies=[Depends(solo_personal)])
def listar_apartados(estado: schemas.EstadoApartado | None = None, db: Session = Depends(get_db)):
    consulta = select(Apartado).order_by(desc(Apartado.creado_en))
    if estado:
        consulta = consulta.where(Apartado.estado == estado)
    return [apartado_a_salida(a) for a in db.scalars(consulta).all()]


@apartados.patch("/apartados/{apartado_id}/estado", response_model=schemas.ApartadoOut)
def cambiar_estado_apartado(
    apartado_id: int,
    datos: schemas.EstadoIn,
    personal: Usuario = Depends(solo_personal),
    db: Session = Depends(get_db),
):
    """Entregado = el cliente pagó en tienda y recogió (se registra la venta)."""
    apartado = obtener_o_404(db, Apartado, apartado_id)
    if apartado.estado != "pendiente":
        raise HTTPException(409, "Ese apartado ya fue cerrado")
    apartado.estado = datos.estado
    if datos.estado == "entregado":
        db.add(Venta(
            producto_id=apartado.producto_id, cantidad=apartado.cantidad,
            precio_unitario=precio_apartado(apartado), empleado_id=personal.id,
        ))
    else:
        devolver_stock(db, apartado)
    db.commit()
    return apartado_a_salida(apartado)


# =====================================================================
# EMPLEADO: STOCK Y VENTAS
# =====================================================================
personal = APIRouter(tags=["Empleado"], dependencies=[Depends(solo_personal)])


class FilaInventario(BaseModel):
    existencia_id: int
    juego: str
    expansion: str
    carta: str
    numero: str | None
    arte: str
    condicion: str
    precio: float
    cantidad: int


@personal.get("/admin/productos", response_model=list[schemas.ProductoOut])
def admin_productos(q: str | None = None, db: Session = Depends(get_db)):
    """Todos los productos, también los ocultos y agotados."""
    consulta = select(Producto).order_by(Producto.nombre)
    if q:
        consulta = consulta.where(Producto.nombre.ilike(f"%{q}%"))
    return db.scalars(consulta).all()


@personal.get("/admin/juegos", response_model=list[schemas.JuegoOut])
def admin_juegos(db: Session = Depends(get_db)):
    """Todos los juegos, también los ocultos (el público solo ve los activos)."""
    return db.scalars(select(Juego).order_by(Juego.nombre)).all()


@personal.get("/admin/juegos/{juego_id}/expansiones", response_model=list[schemas.ExpansionOut])
def admin_expansiones(juego_id: int, db: Session = Depends(get_db)):
    consulta = (
        select(Expansion).where(Expansion.juego_id == juego_id)
        .order_by(desc(Expansion.fecha_lanzamiento), Expansion.nombre)
    )
    return db.scalars(consulta).all()


@personal.get("/admin/inventario-cartas", response_model=list[FilaInventario])
def admin_inventario_cartas(q: str | None = None, juego_id: int | None = None, db: Session = Depends(get_db)):
    consulta = (
        select(ExistenciaCarta, VersionCarta, Carta, Expansion, Juego)
        .join(VersionCarta, ExistenciaCarta.version_id == VersionCarta.id)
        .join(Carta, VersionCarta.carta_id == Carta.id)
        .join(Expansion, Carta.expansion_id == Expansion.id)
        .join(Juego, Expansion.juego_id == Juego.id)
        .order_by(Juego.nombre, Expansion.nombre, Carta.numero, Carta.nombre)
    )
    if q:
        consulta = consulta.where(Carta.nombre.ilike(f"%{q}%"))
    if juego_id:
        consulta = consulta.where(Juego.id == juego_id)
    return [
        FilaInventario(
            existencia_id=e.id, juego=j.nombre, expansion=x.nombre, carta=c.nombre,
            numero=c.numero, arte=v.arte, condicion=e.condicion, precio=e.precio, cantidad=e.cantidad,
        )
        for e, v, c, x, j in db.execute(consulta).all()
    ]


@personal.patch("/productos/{producto_id}/stock", response_model=schemas.ProductoOut)
def ajustar_stock_producto(producto_id: int, datos: schemas.StockIn, db: Session = Depends(get_db)):
    """Piezas disponibles en venta libre (las que se venden en la tienda)."""
    producto = obtener_o_404(db, Producto, producto_id)
    producto.stock = datos.stock
    db.commit()
    return producto


@personal.patch("/productos/{producto_id}/stock-preventa", response_model=schemas.ProductoOut)
def ajustar_stock_preventa(producto_id: int, datos: schemas.StockIn, db: Session = Depends(get_db)):
    """Lugares disponibles para apartar en la preventa."""
    producto = obtener_o_404(db, Producto, producto_id)
    producto.stock_preventa = datos.stock
    db.commit()
    return producto


@personal.patch("/existencias/{existencia_id}/cantidad", response_model=schemas.ExistenciaOut)
def ajustar_cantidad_carta(existencia_id: int, datos: schemas.CantidadIn, db: Session = Depends(get_db)):
    existencia = obtener_o_404(db, ExistenciaCarta, existencia_id)
    existencia.cantidad = datos.cantidad
    db.commit()
    return existencia


@personal.post("/ventas", response_model=schemas.VentaOut, status_code=201)
def registrar_venta(datos: schemas.VentaIn, empleado: Usuario = Depends(solo_personal), db: Session = Depends(get_db)):
    """Venta directa en mostrador: descuenta stock y queda registrada."""
    if (datos.producto_id is None) == (datos.existencia_id is None):
        raise HTTPException(422, "Indica producto_id o existencia_id (uno solo)")

    if datos.producto_id is not None:
        item = obtener_o_404(db, Producto, datos.producto_id)
        if not item.en_venta_libre:
            raise HTTPException(409, "Este producto no está en venta libre (solo en preventa)")
        precio = item.precio
        resultado = db.execute(
            update(Producto).where(Producto.id == item.id, Producto.stock >= datos.cantidad)
            .values(stock=Producto.stock - datos.cantidad)
        )
    else:
        item = obtener_o_404(db, ExistenciaCarta, datos.existencia_id)
        precio = item.precio
        resultado = db.execute(
            update(ExistenciaCarta).where(ExistenciaCarta.id == item.id, ExistenciaCarta.cantidad >= datos.cantidad)
            .values(cantidad=ExistenciaCarta.cantidad - datos.cantidad)
        )
    if resultado.rowcount == 0:
        raise HTTPException(409, "No hay suficiente stock")

    venta = Venta(
        producto_id=datos.producto_id, existencia_id=datos.existencia_id,
        cantidad=datos.cantidad, precio_unitario=precio, empleado_id=empleado.id,
    )
    db.add(venta)
    db.commit()
    db.refresh(venta)
    return venta


# =====================================================================
# DUEÑO: CONTROL TOTAL
# =====================================================================
dueno = APIRouter(tags=["Dueño"], dependencies=[Depends(solo_dueno)])


def montar_crud(ruta, Modelo, Entrada, Cambios, Salida):
    @dueno.post(ruta, response_model=Salida, status_code=201)
    def crear(datos: Entrada, db: Session = Depends(get_db)):
        obj = Modelo(**datos.model_dump())
        db.add(obj)
        db.commit()
        db.refresh(obj)
        return obj

    @dueno.patch(ruta + "/{id_}", response_model=Salida)
    def actualizar(id_: int, datos: Cambios, db: Session = Depends(get_db)):
        obj = obtener_o_404(db, Modelo, id_)
        for campo, valor in datos.model_dump(exclude_unset=True).items():
            setattr(obj, campo, valor)
        db.commit()
        db.refresh(obj)
        return obj

    @dueno.delete(ruta + "/{id_}", status_code=204)
    def eliminar(id_: int, db: Session = Depends(get_db)):
        db.delete(obtener_o_404(db, Modelo, id_))
        db.commit()


montar_crud("/juegos", Juego, schemas.JuegoIn, schemas.JuegoUpdate, schemas.JuegoOut)
montar_crud("/expansiones", Expansion, schemas.ExpansionIn, schemas.ExpansionUpdate, schemas.ExpansionOut)
montar_crud("/cartas", Carta, schemas.CartaIn, schemas.CartaUpdate, schemas.CartaOut)
montar_crud("/versiones", VersionCarta, schemas.VersionIn, schemas.VersionUpdate, schemas.VersionOut)
montar_crud("/eventos", Evento, schemas.EventoIn, schemas.EventoUpdate, schemas.EventoOut)
montar_crud("/existencias", ExistenciaCarta, schemas.ExistenciaIn, schemas.ExistenciaUpdate, schemas.ExistenciaOut)


@dueno.get("/admin/eventos", response_model=list[schemas.EventoOut])
def admin_eventos(db: Session = Depends(get_db)):
    """Todos los eventos (también pasados y ocultos), del más próximo al más lejano."""
    return db.scalars(select(Evento).order_by(desc(Evento.inicia))).all()


# ---- Productos: igual que el resto, pero revisando la regla de venta libre / preventa ----
def revisar_modos(p: Producto):
    """Un producto debe estar en venta libre, en preventa o en ambas, con su precio en cada una."""
    if not p.en_venta_libre and not p.en_preventa:
        raise HTTPException(422, "El producto debe estar en venta libre, en preventa, o en las dos.")
    if p.juego_id is None and p.en_preventa:
        raise HTTPException(422, "Los productos sin juego (tazas, playeras…) solo se venden en venta libre.")
    if p.en_venta_libre and (p.precio or 0) <= 0:
        raise HTTPException(422, "Pon el precio de venta libre.")
    if p.en_preventa and (p.precio_preventa or 0) <= 0:
        raise HTTPException(422, "Pon el precio de preventa.")


@dueno.post("/productos", response_model=schemas.ProductoOut, status_code=201)
def crear_producto(datos: schemas.ProductoIn, db: Session = Depends(get_db)):
    producto = Producto(**datos.model_dump())
    revisar_modos(producto)
    db.add(producto)
    db.commit()
    db.refresh(producto)
    return producto


@dueno.patch("/productos/{producto_id}", response_model=schemas.ProductoOut)
def actualizar_producto(producto_id: int, datos: schemas.ProductoUpdate, db: Session = Depends(get_db)):
    producto = obtener_o_404(db, Producto, producto_id)
    for campo, valor in datos.model_dump(exclude_unset=True).items():
        setattr(producto, campo, valor)
    revisar_modos(producto)
    db.commit()
    db.refresh(producto)
    return producto


@dueno.delete("/productos/{producto_id}", status_code=204)
def eliminar_producto(producto_id: int, db: Session = Depends(get_db)):
    db.delete(obtener_o_404(db, Producto, producto_id))
    db.commit()


@dueno.get("/usuarios", response_model=list[schemas.UsuarioOut])
def listar_usuarios(rol: str | None = None, db: Session = Depends(get_db)):
    consulta = select(Usuario).order_by(Usuario.nombre)
    if rol:
        consulta = consulta.where(Usuario.rol == rol)
    return db.scalars(consulta).all()


@dueno.post("/usuarios", response_model=schemas.UsuarioOut, status_code=201)
def crear_personal(datos: schemas.EmpleadoIn, db: Session = Depends(get_db)):
    """Da de alta empleados (o a otro dueño)."""
    email = datos.email.lower()
    if db.scalar(select(Usuario).where(Usuario.email == email)):
        raise HTTPException(409, "Ese correo ya está registrado")
    usuario = Usuario(
        nombre=datos.nombre.strip(), email=email, telefono=datos.telefono,
        password_hash=hashear_password(datos.password), rol=datos.rol,
    )
    db.add(usuario)
    db.commit()
    db.refresh(usuario)
    return usuario


@dueno.patch("/usuarios/{usuario_id}/activo", response_model=schemas.UsuarioOut)
def activar_usuario(usuario_id: int, activo: bool, db: Session = Depends(get_db)):
    usuario = obtener_o_404(db, Usuario, usuario_id)
    usuario.activo = activo
    db.commit()
    return usuario


def es_imagen_valida(ext: str, datos: bytes) -> bool:
    firmas = {
        ".png": datos.startswith(b"\x89PNG\r\n\x1a\n"),
        ".jpg": datos.startswith(b"\xff\xd8\xff"),
        ".jpeg": datos.startswith(b"\xff\xd8\xff"),
        ".gif": datos[:6] in (b"GIF87a", b"GIF89a"),
        ".webp": datos[:4] == b"RIFF" and datos[8:12] == b"WEBP",
    }
    return firmas.get(ext, False)


@dueno.post("/imagenes")
async def subir_imagen(archivo: UploadFile = File(...)):
    """Sube una imagen y devuelve su URL para usarla en productos, cartas, juegos, etc."""
    ext = Path(archivo.filename or "").suffix.lower()
    if ext not in EXTENSIONES:
        raise HTTPException(400, "Formato no permitido (usa png, jpg, webp o gif)")
    contenido = await archivo.read(MAX_IMAGEN + 1)
    if len(contenido) > MAX_IMAGEN:
        raise HTTPException(413, "La imagen pesa más de 5 MB")
    if not es_imagen_valida(ext, contenido):
        raise HTTPException(400, "El archivo no es una imagen válida")
    nombre = f"{secrets.token_hex(12)}{ext}"
    (MEDIA_DIR / nombre).write_bytes(contenido)
    return {"url": f"/media/{nombre}"}


def _fecha_iso(texto):
    from datetime import date
    try:
        return date.fromisoformat((texto or "")[:10])
    except ValueError:
        return None


@dueno.get("/admin/tcgdex/sets")
def tcgdex_sets():
    """Expansiones Pokémon disponibles en TCGdex (para elegir cuál importar)."""
    try:
        return [
            {"id": s["id"], "nombre": s.get("name", s["id"]), "total": (s.get("cardCount") or {}).get("total")}
            for s in tcgdex.listar_sets()
        ]
    except tcgdex.TcgdexError as e:
        raise HTTPException(502, str(e))


@dueno.get("/admin/tcgdex/sets/{set_id}")
def tcgdex_cartas(set_id: str):
    """Cartas de una expansión de TCGdex: número, nombre y si tiene imagen."""
    try:
        s = tcgdex.detalle_set(set_id)
    except tcgdex.TcgdexError as e:
        raise HTTPException(502, str(e))
    return {
        "id": s["id"], "nombre": s.get("name", s["id"]), "fecha": s.get("releaseDate"),
        "cartas": [{"numero": c["localId"], "nombre": c.get("name", ""), "con_imagen": bool(c.get("image"))}
                   for c in s.get("cards", [])],
    }


@dueno.get("/admin/tcgdex/buscar")
def tcgdex_buscar(q: str = Query(min_length=2, max_length=60)):
    """Busca cartas por nombre en todas las expansiones de TCGdex (para elegir el arte)."""
    try:
        encontradas = tcgdex.buscar_cartas(q)
    except tcgdex.TcgdexError as e:
        raise HTTPException(502, str(e))
    return [
        {"id": c["id"], "nombre": c.get("name", ""), "numero": c.get("localId", ""),
         "set_id": c["id"].rsplit("-", 1)[0], "con_imagen": bool(c.get("image"))}
        for c in encontradas[:60] if c.get("id")
    ]


@dueno.post("/admin/tcgdex/imagen")
def tcgdex_imagen(datos: schemas.ImagenTcgdexIn):
    """Descarga la imagen de una carta de TCGdex al servidor y devuelve su URL y un nombre sugerido de arte."""
    try:
        c = tcgdex.detalle_carta(datos.card_id)
        if not c.get("image"):
            raise tcgdex.TcgdexError("Esa carta no tiene imagen en TCGdex.")
        archivo = f"tcgdex-{c['id']}.webp".replace("/", "_")
        destino = MEDIA_DIR / archivo
        if not destino.exists():
            contenido = tcgdex.descargar_imagen(c["image"])
            if len(contenido) > MAX_IMAGEN or not es_imagen_valida(".webp", contenido):
                raise tcgdex.TcgdexError("La imagen descargada no es válida.")
            destino.write_bytes(contenido)
    except tcgdex.TcgdexError as e:
        raise HTTPException(502, str(e))
    nombre_set = (c.get("set") or {}).get("name", "")
    arte = f"{nombre_set} {c.get('localId', '')}".strip()
    return {"url": f"/media/{archivo}", "arte": arte[:100], "rareza": c.get("rarity")}


@dueno.post("/admin/tcgdex/importar", response_model=schemas.ImportarTcgdexOut)
def tcgdex_importar(datos: schemas.ImportarTcgdexIn, db: Session = Depends(get_db)):
    """Crea la expansión (si no existe) y las cartas elegidas, guardando la imagen en alta calidad
    en la carpeta de medios del servidor. Si la carta ya existe en esa expansión, no se duplica."""
    obtener_o_404(db, Juego, datos.juego_id)
    try:
        s = tcgdex.detalle_set(datos.set_id)
    except tcgdex.TcgdexError as e:
        raise HTTPException(502, str(e))
    expansion = db.scalars(
        select(Expansion).where(Expansion.juego_id == datos.juego_id, Expansion.codigo == s["id"])
    ).first()
    if not expansion:
        expansion = Expansion(
            juego_id=datos.juego_id, nombre=s.get("name", s["id"])[:150], codigo=s["id"][:30],
            fecha_lanzamiento=_fecha_iso(s.get("releaseDate")),
        )
        db.add(expansion)
        db.flush()
    elegidas = set(datos.cartas) if datos.cartas else None
    ya = {c.numero for c in db.scalars(select(Carta).where(Carta.expansion_id == expansion.id))}
    creadas = existentes = sin_imagen = 0
    for c in s.get("cards", []):
        numero = c["localId"]
        if elegidas is not None and numero not in elegidas:
            continue
        if numero in ya:
            existentes += 1
            continue
        url = None
        if c.get("image"):
            archivo = f"tcgdex-{c['id']}.webp".replace("/", "_")
            destino = MEDIA_DIR / archivo
            try:
                if not destino.exists():
                    contenido = tcgdex.descargar_imagen(c["image"])
                    if len(contenido) > MAX_IMAGEN or not es_imagen_valida(".webp", contenido):
                        raise tcgdex.TcgdexError("imagen inválida")
                    destino.write_bytes(contenido)
                url = f"/media/{archivo}"
            except tcgdex.TcgdexError:
                url = None
        if not url:
            sin_imagen += 1
        carta = Carta(expansion_id=expansion.id, nombre=c.get("name", numero)[:150], numero=numero[:30], imagen_url=url)
        db.add(carta)
        db.flush()
        db.add(VersionCarta(carta_id=carta.id, arte="Normal", imagen_url=url, imagen_trasera_url=datos.imagen_trasera_url))
        creadas += 1
    db.commit()
    return schemas.ImportarTcgdexOut(expansion_id=expansion.id, creadas=creadas, existentes=existentes, sin_imagen=sin_imagen)


from finanzas import router as finanzas  # noqa: E402  (usa los mismos modelos y la misma base)

for router in (auth, publico, apartados, personal, dueno, finanzas):
    app.include_router(router)


@app.get("/", include_in_schema=False)
def raiz():
    return RedirectResponse("/tienda/")


# Página pública (HTML/CSS/JS) servida por el mismo sistema: http://127.0.0.1:8000/
WEB_DIR = Path(__file__).parent / "web"
if WEB_DIR.exists():
    app.mount("/tienda", StaticFiles(directory=WEB_DIR, html=True), name="web")
