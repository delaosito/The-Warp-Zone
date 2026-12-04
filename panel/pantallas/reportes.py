"""Pantalla «Reportes» (solo dueño): resumen de ventas por semana (lunes a domingo) y compras de mercancía.

Ganancia real = dinero vendido en la semana - dinero gastado en comprar mercancía esa misma semana.
"""
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QTabWidget, QVBoxLayout, QWidget

from panel.dialogos import DialogoCompra
from panel.pantallas.base import Pantalla
from panel.utiles import (
    COLOR_OK, COLOR_PELIGRO, COLOR_SUAVE, avisar, confirmar, crear_tabla, dato_seleccionado, dinero, intentar,
    llenar_tabla,
)


def _fecha(iso: str) -> str:
    return QDate.fromString(iso[:10], "yyyy-MM-dd").toString("dd/MM/yyyy")


def _ganancia(valor: float) -> tuple:
    texto = ("+" if valor > 0 else "-" if valor < 0 else "") + dinero(abs(valor))
    return (texto, COLOR_OK if valor > 0 else COLOR_PELIGRO if valor < 0 else COLOR_SUAVE)


class _Dato(QFrame):
    """Tarjeta con un número grande y su etiqueta."""

    def __init__(self, etiqueta: str):
        super().__init__()
        self.setStyleSheet("QFrame { background: #151517; border: 1px solid #2b2b30; border-radius: 12px; }"
                           "QLabel { border: none; background: transparent; }")
        capa = QVBoxLayout(self)
        capa.setContentsMargins(16, 12, 16, 12)
        capa.setSpacing(2)
        self.etiqueta = QLabel(etiqueta)
        self.etiqueta.setStyleSheet("color: #a3a3ab; font-size: 12px;")
        self.valor = QLabel("—")
        self.valor.setStyleSheet("font-size: 22px; font-weight: 700;")
        capa.addWidget(self.etiqueta)
        capa.addWidget(self.valor)

    def poner(self, texto: str, color: str | None = None):
        self.valor.setText(texto)
        self.valor.setStyleSheet(f"font-size: 22px; font-weight: 700; color: {color or '#f5f5f6'};")


class PestanaSemanas(QWidget):
    def __init__(self, api):
        super().__init__()
        self.api = api
        self.reportes: dict[int, dict] = {}
        capa = QVBoxLayout(self)
        capa.setContentsMargins(0, 8, 0, 0)
        capa.setSpacing(12)

        barra = QHBoxLayout()
        nota = QLabel("Cada semana va de lunes a domingo. Por ahora el cierre se hace con este botón.")
        nota.setObjectName("subtitulo")
        nota.setWordWrap(True)
        barra.addWidget(nota, 1)
        self.btn_cerrar = QPushButton("Simular fin de semana")
        self.btn_cerrar.setObjectName("principal")
        self.btn_cerrar.clicked.connect(self._cerrar)
        barra.addWidget(self.btn_cerrar)
        capa.addLayout(barra)

        tarjetas = QHBoxLayout()
        tarjetas.setSpacing(12)
        self.d_vendido, self.d_piezas, self.d_gasto, self.d_ganancia = (
            _Dato("Dinero vendido"), _Dato("Piezas vendidas"), _Dato("Gastado en compras"), _Dato("Ganancia real"))
        for t in (self.d_vendido, self.d_piezas, self.d_gasto, self.d_ganancia):
            tarjetas.addWidget(t)
        capa.addLayout(tarjetas)

        self.tabla = crear_tabla(["Semana", "Vendido", "Piezas", "Gastado", "Ganancia real"],
                                 numericas=(1, 2, 3, 4), ancho_flexible=0)
        self.tabla.itemSelectionChanged.connect(self._mostrar)
        capa.addWidget(self.tabla, 1)

        self.detalle = QLabel("")
        self.detalle.setObjectName("ayuda")
        self.detalle.setWordWrap(True)
        capa.addWidget(self.detalle)

    def actualizar(self, seleccionar: int | None = None):
        ok, lista = intentar(self, self.api.get, "/reportes/semanales")
        if not ok:
            return
        self.reportes = {r["id"]: r for r in lista}
        filas = [[f"{_fecha(r['inicio'])} al {_fecha(r['fin'])}", dinero(r["dinero_vendido"]), r["piezas_vendidas"],
                  dinero(r["gasto_compras"]), _ganancia(r["ganancia_real"])] for r in lista]
        llenar_tabla(self.tabla, filas, [r["id"] for r in lista])
        if seleccionar is not None:
            for fila in range(self.tabla.rowCount()):
                if self.tabla.item(fila, 0).data(0x0100) == seleccionar:
                    self.tabla.selectRow(fila)
        elif lista and dato_seleccionado(self.tabla) is None:
            self.tabla.selectRow(0)
        self._mostrar()

    def _mostrar(self):
        r = self.reportes.get(dato_seleccionado(self.tabla))
        if r is None:
            for t in (self.d_vendido, self.d_piezas, self.d_gasto, self.d_ganancia):
                t.poner("—")
            self.detalle.setText("Aún no hay reportes. Pulsa «Simular fin de semana» para generar el de esta semana.")
            return
        texto, color = _ganancia(r["ganancia_real"])
        self.d_vendido.poner(dinero(r["dinero_vendido"]))
        self.d_piezas.poner(str(r["piezas_vendidas"]))
        self.d_gasto.poner(dinero(r["gasto_compras"]))
        self.d_ganancia.poner(texto, color)
        if r["detalle"]:
            lineas = "  ·  ".join(f"{x['nombre']}: {x['piezas']} pzas ({dinero(x['dinero'])})" for x in r["detalle"][:8])
            self.detalle.setText(f"Lo que se vendió: {lineas}")
        else:
            self.detalle.setText("Esa semana no hubo ventas registradas.")

    def _cerrar(self):
        if not confirmar(self, "Simular fin de semana",
                         "Se calculará el reporte de la semana actual (de lunes a domingo) con las ventas y compras "
                         "registradas hasta ahora. Si esa semana ya tenía reporte, se actualiza.",
                         si="Generar reporte", no="Cancelar"):
            return
        ok, r = intentar(self, self.api.post, "/reportes/semanales/cerrar", {})
        if not ok:
            return
        self.actualizar(seleccionar=r["id"])
        signo, _ = _ganancia(r["ganancia_real"])
        avisar(self, "Reporte de la semana",
               f"Semana del {_fecha(r['inicio'])} al {_fecha(r['fin'])}\n\n"
               f"Dinero vendido: {dinero(r['dinero_vendido'])}\n"
               f"Piezas vendidas: {r['piezas_vendidas']}\n"
               f"Gastado en compras: {dinero(r['gasto_compras'])}\n"
               f"Ganancia real: {signo}")


class PestanaCompras(QWidget):
    def __init__(self, api):
        super().__init__()
        self.api = api
        self.compras: dict[int, dict] = {}
        capa = QVBoxLayout(self)
        capa.setContentsMargins(0, 8, 0, 0)
        capa.setSpacing(12)
        barra = QHBoxLayout()
        nota = QLabel("Anota aquí lo que gastas en mercancía: de eso se calcula la ganancia real de la semana.")
        nota.setObjectName("subtitulo")
        nota.setWordWrap(True)
        barra.addWidget(nota, 1)
        nuevo = QPushButton("+ Registrar compra")
        nuevo.setObjectName("principal")
        nuevo.clicked.connect(self._nueva)
        barra.addWidget(nuevo)
        capa.addLayout(barra)
        self.tabla = crear_tabla(["Fecha", "Concepto", "Piezas", "Costo c/u", "Total"], numericas=(2, 3, 4), ancho_flexible=1)
        self.tabla.itemSelectionChanged.connect(self._ajustar)
        capa.addWidget(self.tabla, 1)
        pie = QHBoxLayout()
        pie.addStretch()
        self.btn_borrar = QPushButton("Quitar registro")
        self.btn_borrar.setObjectName("peligro")
        self.btn_borrar.clicked.connect(self._borrar)
        pie.addWidget(self.btn_borrar)
        capa.addLayout(pie)
        self._ajustar()

    def actualizar(self):
        ok, lista = intentar(self, self.api.get, "/admin/compras")
        if not ok:
            return
        self.compras = {c["id"]: c for c in lista}
        filas = [[_fecha(c["fecha"]), c["concepto"], c["cantidad"], dinero(c["costo_unitario"]), dinero(c["total"])]
                 for c in lista]
        llenar_tabla(self.tabla, filas, [c["id"] for c in lista])
        self._ajustar()

    def _ajustar(self):
        self.btn_borrar.setEnabled(dato_seleccionado(self.tabla) is not None)

    def _nueva(self):
        ok, productos = intentar(self, self.api.get, "/admin/productos")
        if not ok:
            return
        d = DialogoCompra(self, productos)
        if d.exec():
            ok, _ = intentar(self, self.api.post, "/compras", d.datos())
            if ok:
                self.actualizar()

    def _borrar(self):
        c = self.compras.get(dato_seleccionado(self.tabla))
        if c and confirmar(self, "Quitar registro",
                           f"¿Quitar «{c['concepto']}» de las compras?\nSi sumaste esas piezas al inventario, "
                           "se quedan ahí (ajústalas en Inventario).", si="Sí, quitar", no="No"):
            ok, _ = intentar(self, self.api.delete, f"/compras/{c['id']}")
            if ok:
                self.actualizar()


class PantallaReportes(Pantalla):
    titulo = "Reportes"
    subtitulo = "Cuánto vendiste, cuánto gastaste y cuánto ganaste de verdad cada semana."

    def __init__(self, api):
        super().__init__(api)
        self.pestanas = QTabWidget()
        self.semanas = PestanaSemanas(api)
        self.compras = PestanaCompras(api)
        self.pestanas.addTab(self.semanas, "Reportes semanales")
        self.pestanas.addTab(self.compras, "Compras")
        self.pestanas.currentChanged.connect(lambda _: self.actualizar())
        self.raiz.addWidget(self.pestanas, 1)

    def actualizar(self):
        self.pestanas.currentWidget().actualizar()
