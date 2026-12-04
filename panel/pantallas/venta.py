"""Pantalla «Venta en mostrador»: registrar lo que se vende a un cliente que llega a la tienda."""
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QVBoxLayout,
)

from panel.pantallas.base import Pantalla
from panel.utiles import (
    CONDICIONES, TIPOS_PRODUCTO, avisar, confirmar, crear_tabla, dato_seleccionado, dinero, filtrar_tabla, intentar,
    llenar_tabla, mostrar_error,
)


class PantallaVenta(Pantalla):
    titulo = "Venta en mostrador"
    subtitulo = "Para cuando el cliente está en la tienda y se lleva algo en el momento."
    ayuda = (
        "1) Busca lo que se lleva y pulsa «Agregar a la venta» (o doble clic).  "
        "2) Revisa el total a la derecha.  3) Cobra y pulsa «Registrar venta»: el inventario se descuenta solo."
    )

    def __init__(self, api):
        super().__init__(api)
        self.articulos: dict[tuple, dict] = {}   # clave -> artículo a la venta
        self.carrito: dict[tuple, int] = {}      # clave -> cantidad

        cuerpo = QHBoxLayout()
        cuerpo.setSpacing(18)
        self.raiz.addLayout(cuerpo, 1)

        # ---- columna izquierda: qué se puede vender ----
        izq = QVBoxLayout()
        self.buscar = QLineEdit()
        self.buscar.setPlaceholderText("Buscar producto o carta…")
        self.buscar.setClearButtonEnabled(True)
        self.buscar.textChanged.connect(lambda t: filtrar_tabla(self.tabla, t))
        izq.addWidget(self.buscar)

        self.tabla = crear_tabla(["Artículo", "Detalle", "Precio", "Hay"], numericas=(2, 3), ancho_flexible=(0, 1))
        self.tabla.itemSelectionChanged.connect(self._ajustar_botones)
        self.tabla.itemDoubleClicked.connect(lambda _: self._agregar())
        izq.addWidget(self.tabla, 1)

        fila = QHBoxLayout()
        fila.addWidget(QLabel("Cantidad:"))
        self.cantidad = QSpinBox()
        self.cantidad.setRange(1, 1000)
        fila.addWidget(self.cantidad)
        fila.addStretch()
        self.btn_agregar = QPushButton("Agregar a la venta  →")
        self.btn_agregar.setObjectName("principal")
        self.btn_agregar.clicked.connect(self._agregar)
        fila.addWidget(self.btn_agregar)
        izq.addLayout(fila)
        cuerpo.addLayout(izq, 5)

        # ---- columna derecha: la venta en curso ----
        der = QVBoxLayout()
        titulo = QLabel("Venta actual")
        titulo.setObjectName("titulo")
        titulo.setStyleSheet("font-size: 18px;")
        der.addWidget(titulo)
        self.tabla_carrito = crear_tabla(["Artículo", "Cant.", "Subtotal"], numericas=(1, 2), ancho_flexible=0)
        self.tabla_carrito.itemSelectionChanged.connect(self._ajustar_botones)
        der.addWidget(self.tabla_carrito, 1)
        self.total = QLabel("Total: $0.00")
        self.total.setObjectName("total")
        der.addWidget(self.total)
        fila2 = QHBoxLayout()
        self.btn_quitar = QPushButton("Quitar")
        self.btn_quitar.clicked.connect(self._quitar)
        self.btn_vaciar = QPushButton("Vaciar")
        self.btn_vaciar.clicked.connect(self._vaciar)
        fila2.addWidget(self.btn_quitar)
        fila2.addWidget(self.btn_vaciar)
        der.addLayout(fila2)
        self.btn_cobrar = QPushButton("Registrar venta")
        self.btn_cobrar.setObjectName("principal")
        self.btn_cobrar.setMinimumHeight(44)
        self.btn_cobrar.clicked.connect(self._cobrar)
        der.addWidget(self.btn_cobrar)
        cuerpo.addLayout(der, 3)

        self._ajustar_botones()

    # ---------- datos ----------
    def actualizar(self):
        ok, productos = intentar(self, self.api.get, "/admin/productos")
        if not ok:
            return
        ok, cartas = intentar(self, self.api.get, "/admin/inventario-cartas")
        if not ok:
            return
        self.articulos = {}
        for p in productos:
            if p["en_venta_libre"] and p["stock"] > 0:
                detalle = TIPOS_PRODUCTO.get(p["tipo"], p["tipo"])
                self.articulos[("p", p["id"])] = {
                    "tipo": "Producto", "nombre": p["nombre"], "detalle": detalle,
                    "precio": p["precio"], "hay": p["stock"],
                    "envio": {"producto_id": p["id"]},
                }
        for c in cartas:
            if c["cantidad"] > 0:
                detalle = f"{c['expansion']} · {c['arte']} · {CONDICIONES.get(c['condicion'], c['condicion'])}"
                self.articulos[("c", c["existencia_id"])] = {
                    "tipo": "Carta", "nombre": c["carta"], "detalle": detalle,
                    "precio": c["precio"], "hay": c["cantidad"],
                    "envio": {"existencia_id": c["existencia_id"]},
                }
        # Si algo del carrito ya no existe o bajó el stock, se ajusta
        for clave in list(self.carrito):
            if clave not in self.articulos:
                del self.carrito[clave]
            else:
                self.carrito[clave] = min(self.carrito[clave], self.articulos[clave]["hay"])
        claves = list(self.articulos)
        llenar_tabla(
            self.tabla,
            [[a["nombre"], a["detalle"], dinero(a["precio"]), a["hay"]] for a in self.articulos.values()],
            claves,
        )
        filtrar_tabla(self.tabla, self.buscar.text())
        self._pintar_carrito()

    def _pintar_carrito(self):
        claves = list(self.carrito)
        filas = []
        total = 0.0
        for clave in claves:
            a, n = self.articulos[clave], self.carrito[clave]
            sub = a["precio"] * n
            total += sub
            etiqueta = a["nombre"] + (f" ({a['detalle']})" if a["detalle"] and a["tipo"] == "Carta" else "")
            filas.append([etiqueta, n, dinero(sub)])
        llenar_tabla(self.tabla_carrito, filas, claves)
        self.total.setText(f"Total: {dinero(total)}")
        self._ajustar_botones()

    def _ajustar_botones(self):
        self.btn_agregar.setEnabled(dato_seleccionado(self.tabla) is not None)
        self.btn_quitar.setEnabled(dato_seleccionado(self.tabla_carrito) is not None)
        self.btn_vaciar.setEnabled(bool(self.carrito))
        self.btn_cobrar.setEnabled(bool(self.carrito))

    # ---------- acciones ----------
    def _agregar(self):
        clave = dato_seleccionado(self.tabla)
        if clave is None:
            return
        a = self.articulos[clave]
        nueva = self.carrito.get(clave, 0) + self.cantidad.value()
        if nueva > a["hay"]:
            mostrar_error(self, f"Solo hay {a['hay']} de «{a['nombre']}» en inventario.")
            return
        self.carrito[clave] = nueva
        self.cantidad.setValue(1)
        self._pintar_carrito()

    def _quitar(self):
        clave = dato_seleccionado(self.tabla_carrito)
        if clave in self.carrito:
            del self.carrito[clave]
            self._pintar_carrito()

    def _vaciar(self):
        self.carrito.clear()
        self._pintar_carrito()

    def _cobrar(self):
        if not self.carrito:
            return
        total = sum(self.articulos[c]["precio"] * n for c, n in self.carrito.items())
        if not confirmar(self, "Registrar venta", f"¿Registrar la venta por {dinero(total)}?\n\n"
                         "Se descontará del inventario.", si="Sí, registrar", no="Todavía no"):
            return
        for clave, n in list(self.carrito.items()):
            envio = dict(self.articulos[clave]["envio"], cantidad=n)
            ok, _ = intentar(self, self.api.post, "/ventas", envio)
            if not ok:  # se detiene; lo ya registrado se quita del carrito y el resto sigue ahí
                self.actualizar()
                return
            del self.carrito[clave]
        avisar(self, "Venta registrada", f"Listo: venta por {dinero(total)} registrada.")
        self.actualizar()
