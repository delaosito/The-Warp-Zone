"""Compras y reportes semanales (solo dueño).

Ganancia real de una semana = dinero vendido (lunes a domingo) - dinero gastado en comprar mercancía
esa misma semana. Ejemplo: gastas 1000 y vendes 1300 -> ganancia real 300; vendes 500 -> -500.
"""
import json
from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

import schemas
from database import get_db
from models import Carta, Compra, ExistenciaCarta, Producto, ReporteSemanal, Venta, VersionCarta, ahora
from security import solo_dueno

router = APIRouter(tags=["Finanzas (dueño)"], dependencies=[Depends(solo_dueno)])


# Las fechas se guardan en UTC; las semanas se cuentan con la hora local de la tienda (este equipo).
def a_utc(local: datetime) -> datetime:
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def a_local(utc: datetime) -> datetime:
    return utc.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)


def rango_semana(dia: date) -> tuple[date, date, datetime, datetime]:
    """Lunes y domingo de la semana de `dia`, y los límites de esa semana en UTC."""
    lunes = dia - timedelta(days=dia.weekday())
    inicio = datetime.combine(lunes, time.min)
    return lunes, lunes + timedelta(days=6), a_utc(inicio), a_utc(inicio + timedelta(days=7))


def salida_compra(c: Compra) -> schemas.CompraOut:
    return schemas.CompraOut(
        id=c.id, fecha=a_local(c.fecha), concepto=c.concepto, cantidad=c.cantidad,
        costo_unitario=c.costo_unitario, total=round(c.cantidad * c.costo_unitario, 2), producto_id=c.producto_id,
    )


def salida_reporte(r: ReporteSemanal) -> schemas.ReporteOut:
    return schemas.ReporteOut(
        id=r.id, inicio=r.inicio, fin=r.fin, generado_en=a_local(r.generado_en),
        dinero_vendido=r.dinero_vendido, piezas_vendidas=r.piezas_vendidas, ventas_registradas=r.ventas_registradas,
        gasto_compras=r.gasto_compras, ganancia_real=r.ganancia_real, detalle=json.loads(r.detalle or "[]"),
    )


# ---------------------------------------------------------------- Compras
@router.post("/compras", response_model=schemas.CompraOut, status_code=201)
def registrar_compra(datos: schemas.CompraIn, db: Session = Depends(get_db)):
    concepto = (datos.concepto or "").strip()
    if datos.producto_id is not None:
        producto = db.get(Producto, datos.producto_id)
        if producto is None:
            raise HTTPException(404, "Producto no encontrado")
        concepto = concepto or producto.nombre
        if datos.sumar_al_inventario:
            if not producto.en_venta_libre:
                raise HTTPException(409, "Ese producto solo está en preventa: registra la compra sin sumar piezas.")
            db.execute(update(Producto).where(Producto.id == producto.id).values(stock=Producto.stock + datos.cantidad))
    if len(concepto) < 2:
        raise HTTPException(422, "Escribe en qué se gastó (por ejemplo: «Cajas de sobres»).")
    compra = Compra(
        concepto=concepto, cantidad=datos.cantidad, costo_unitario=datos.costo_unitario,
        producto_id=datos.producto_id, fecha=a_utc(datos.fecha) if datos.fecha else ahora(),
    )
    db.add(compra)
    db.commit()
    db.refresh(compra)
    return salida_compra(compra)


@router.get("/admin/compras", response_model=list[schemas.CompraOut])
def listar_compras(db: Session = Depends(get_db)):
    return [salida_compra(c) for c in db.scalars(select(Compra).order_by(Compra.fecha.desc()).limit(300))]


@router.delete("/compras/{compra_id}", status_code=204)
def borrar_compra(compra_id: int, db: Session = Depends(get_db)):
    """Quita el registro del gasto (por si te equivocaste). No resta las piezas que ya se sumaron al inventario."""
    compra = db.get(Compra, compra_id)
    if compra is None:
        raise HTTPException(404, "No encontrado")
    db.delete(compra)
    db.commit()


# ---------------------------------------------------------------- Reportes semanales
def nombre_vendido(db: Session, v: Venta) -> str:
    if v.producto_id is not None:
        p = db.get(Producto, v.producto_id)
        return p.nombre if p else "Producto eliminado"
    e = db.get(ExistenciaCarta, v.existencia_id)
    version = db.get(VersionCarta, e.version_id) if e else None
    carta = db.get(Carta, version.carta_id) if version else None
    return f"{carta.nombre} ({version.arte})" if carta else "Carta eliminada"


@router.post("/reportes/semanales/cerrar", response_model=schemas.ReporteOut)
def cerrar_semana(fecha: date | None = None, db: Session = Depends(get_db)):
    """Calcula y guarda el reporte de la semana (lunes a domingo) que contiene `fecha` (por defecto, hoy).
    Si esa semana ya tenía reporte, se recalcula. Por ahora lo dispara el botón del panel."""
    lunes, domingo, desde, hasta = rango_semana(fecha or datetime.now().date())

    ventas = db.scalars(select(Venta).where(Venta.fecha >= desde, Venta.fecha < hasta)).all()
    lineas: dict[str, list] = {}
    for v in ventas:
        fila = lineas.setdefault(nombre_vendido(db, v), [0, 0.0])
        fila[0] += v.cantidad
        fila[1] += v.cantidad * v.precio_unitario
    detalle = sorted(
        ({"nombre": n, "piezas": p, "dinero": round(d, 2)} for n, (p, d) in lineas.items()),
        key=lambda x: -x["dinero"],
    )
    vendido = round(sum(v.cantidad * v.precio_unitario for v in ventas), 2)
    gastado = round(sum(
        c.cantidad * c.costo_unitario
        for c in db.scalars(select(Compra).where(Compra.fecha >= desde, Compra.fecha < hasta))
    ), 2)

    reporte = db.scalar(select(ReporteSemanal).where(ReporteSemanal.inicio == lunes)) or ReporteSemanal(inicio=lunes)
    reporte.fin = domingo
    reporte.generado_en = ahora()
    reporte.dinero_vendido = vendido
    reporte.piezas_vendidas = sum(v.cantidad for v in ventas)
    reporte.ventas_registradas = len(ventas)
    reporte.gasto_compras = gastado
    reporte.ganancia_real = round(vendido - gastado, 2)
    reporte.detalle = json.dumps(detalle, ensure_ascii=False)
    db.add(reporte)
    db.commit()
    db.refresh(reporte)
    return salida_reporte(reporte)


@router.get("/reportes/semanales", response_model=list[schemas.ReporteOut])
def listar_reportes(db: Session = Depends(get_db)):
    return [salida_reporte(r) for r in db.scalars(select(ReporteSemanal).order_by(ReporteSemanal.inicio.desc()))]
