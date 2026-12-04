"""Pantalla «Inventario»: ver y ajustar cuántas piezas hay de cada cosa.

Lo que cambies aquí se refleja de inmediato en la página de la tienda.
"""
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget

from panel.dialogos import DialogoCantidad
from panel.pantallas.base import Pantalla
from panel.utiles import (
    COLOR_AVISO, COLOR_PELIGRO, CONDICIONES, TIPOS_PRODUCTO, crear_tabla, dato_seleccionado, dinero,
    filtrar_tabla, intentar, llenar_tabla,
)


def color_cantidad(n: int) -> str | None:
    """Rojo si se agotó, ámbar si quedan pocas."""
    return COLOR_PELIGRO if n <= 0 else COLOR_AVISO if n <= 3 else None


class _TablaStock(QWidget):
    """Tabla con buscador y botones −1 / +1 / Cambiar cantidad.

    Las dos pestañas (productos y cartas) solo se diferencian en qué datos piden al servidor
    y en cómo guardan la nueva cantidad; todo lo demás está aquí.
    """

    columnas: list[str] = []
    numericas: tuple[int, ...] = ()
    flexible = 0
    marcador_buscar = "Buscar…"

    def __init__(self, api):
        super().__init__()
        self.api = api
        self.items: dict[int, dict] = {}
        capa = QVBoxLayout(self)
        capa.setContentsMargins(0, 8, 0, 0)
        capa.setSpacing(10)

        barra = QHBoxLayout()
        self.buscar = QLineEdit()
        self.buscar.setPlaceholderText(self.marcador_buscar)
        self.buscar.setClearButtonEnabled(True)
        self.buscar.textChanged.connect(lambda t: filtrar_tabla(self.tabla, t))
        recargar = QPushButton("Actualizar")
        recargar.clicked.connect(self.actualizar)
        barra.addWidget(self.buscar, 1)
        barra.addWidget(recargar)
        capa.addLayout(barra)

        self.tabla = crear_tabla(self.columnas, self.numericas, self.flexible)
        self.tabla.itemSelectionChanged.connect(self._ajustar_botones)
        self.tabla.itemDoubleClicked.connect(lambda _: self._cambiar())
        capa.addWidget(self.tabla, 1)

        acciones = QHBoxLayout()
        acciones.addStretch()
        self.btn_menos = QPushButton("−1")
        self.btn_mas = QPushButton("+1")
        self.btn_cambiar = QPushButton("Cambiar cantidad…")
        self.btn_cambiar.setObjectName("principal")
        self.btn_menos.clicked.connect(lambda: self._sumar(-1))
        self.btn_mas.clicked.connect(lambda: self._sumar(1))
        self.btn_cambiar.clicked.connect(self._cambiar)
        for b in (self.btn_menos, self.btn_mas, self.btn_cambiar):
            acciones.addWidget(b)
        capa.addLayout(acciones)
        self._ajustar_botones()

    # --- lo que cambia en cada pestaña ---
    def obtener(self) -> list[dict]:
        raise NotImplementedError

    def fila(self, item: dict) -> list:
        raise NotImplementedError

    def nombre(self, item: dict) -> str:
        raise NotImplementedError

    def cantidad(self, item: dict) -> int:
        raise NotImplementedError

    def guardar(self, item: dict, cantidad: int):
        raise NotImplementedError

    # --- comportamiento común ---
    def actualizar(self):
        ok, lista = intentar(self, self.obtener)
        if not ok:
            return
        self.items = {i["id"]: i for i in lista}
        llenar_tabla(self.tabla, [self.fila(i) for i in lista], [i["id"] for i in lista])
        filtrar_tabla(self.tabla, self.buscar.text())
        self._ajustar_botones()

    def _seleccionado(self) -> dict | None:
        return self.items.get(dato_seleccionado(self.tabla))

    def _ajustar_botones(self):
        item = self._seleccionado()
        for b in (self.btn_mas, self.btn_cambiar):
            b.setEnabled(item is not None)
        self.btn_menos.setEnabled(item is not None and self.cantidad(item) > 0)

    def _sumar(self, delta: int):
        item = self._seleccionado()
        if item:
            self._aplicar(item, max(0, self.cantidad(item) + delta))

    def _cambiar(self):
        item = self._seleccionado()
        if not item:
            return
        dialogo = DialogoCantidad(self, self.nombre(item), self.cantidad(item))
        if dialogo.exec():
            self._aplicar(item, dialogo.valor())

    def _aplicar(self, item: dict, cantidad: int):
        ok, _ = intentar(self, self.guardar, item, cantidad)
        if ok:
            self.actualizar()


class _TablaProductos(_TablaStock):
    """Base para las dos pestañas de producto sellado: cambia solo qué precio/cantidad se usan."""

    columnas = ["Producto", "Juego", "Tipo", "Precio", "Disponibles", "Estado"]
    numericas = (3, 4)
    flexible = 0
    marcador_buscar = "Buscar producto…"
    campo_activo = ""  # "en_venta_libre" o "en_preventa"

    def obtener(self):
        juegos = {j["id"]: j["nombre"] for j in self.api.get("/admin/juegos")}
        productos = [p for p in self.api.get("/admin/productos") if p[self.campo_activo]]
        for p in productos:
            p["juego"] = juegos.get(p.get("juego_id"), "")
        return productos

    def fila(self, p):
        estado = "Visible" if p["activo"] else "Oculto"
        return [p["nombre"], p["juego"], TIPOS_PRODUCTO.get(p["tipo"], p["tipo"]), dinero(self.precio(p)),
                (self.cantidad(p), color_cantidad(self.cantidad(p))), estado]

    def nombre(self, p):
        return p["nombre"]


class TablaVentaLibre(_TablaProductos):
    campo_activo = "en_venta_libre"

    def precio(self, p):
        return p["precio"]

    def cantidad(self, p):
        return p["stock"]

    def guardar(self, p, cantidad):
        self.api.patch(f"/productos/{p['id']}/stock", {"stock": cantidad})


class TablaPreventas(_TablaProductos):
    """El «cupo» son los lugares que quedan para apartar; baja solo cuando un cliente aparta."""

    campo_activo = "en_preventa"
    columnas = ["Producto", "Juego", "Tipo", "Precio preventa", "Cupo", "Estado"]

    def precio(self, p):
        return p["precio_preventa"]

    def cantidad(self, p):
        return p["stock_preventa"]

    def guardar(self, p, cantidad):
        self.api.patch(f"/productos/{p['id']}/stock-preventa", {"stock": cantidad})


class TablaCartas(_TablaStock):
    columnas = ["Juego", "Set", "Carta", "Núm.", "Arte", "Condición", "Precio", "Disponibles"]
    numericas = (6, 7)
    flexible = 2
    marcador_buscar = "Buscar carta…"

    def obtener(self):
        filas = self.api.get("/admin/inventario-cartas")
        for f in filas:
            f["id"] = f["existencia_id"]
        return filas

    def fila(self, f):
        return [f["juego"], f["expansion"], f["carta"], f["numero"] or "", f["arte"],
                CONDICIONES.get(f["condicion"], f["condicion"]), dinero(f["precio"]),
                (f["cantidad"], color_cantidad(f["cantidad"]))]

    def nombre(self, f):
        return f"{f['carta']} · {f['arte']} · {CONDICIONES.get(f['condicion'], f['condicion'])}"

    def cantidad(self, f):
        return f["cantidad"]

    def guardar(self, f, cantidad):
        self.api.patch(f"/existencias/{f['existencia_id']}/cantidad", {"cantidad": cantidad})


class PantallaInventario(Pantalla):
    titulo = "Inventario"
    subtitulo = "Cuántas piezas hay de cada cosa."
    ayuda = (
        "Selecciona una fila y usa −1 / +1, o «Cambiar cantidad» para escribir el número exacto "
        "(también funciona con doble clic). En rojo: agotado. En amarillo: quedan pocas."
    )

    def __init__(self, api):
        super().__init__(api)
        self.pestanas = QTabWidget()
        self.cartas = TablaCartas(api)
        self.libre = TablaVentaLibre(api)
        self.preventas = TablaPreventas(api)
        self.pestanas.addTab(self.libre, "Venta libre")
        self.pestanas.addTab(self.preventas, "Preventas")
        self.pestanas.addTab(self.cartas, "Cartas sueltas")
        self.pestanas.currentChanged.connect(lambda _: self.pestanas.currentWidget().actualizar())
        self.raiz.addWidget(self.pestanas, 1)

    def actualizar(self):
        self.pestanas.currentWidget().actualizar()
