"""Ventanitas de formulario (nuevo producto, editar precio, nuevo empleado, etc.).

Todas funcionan igual: se abren con exec(); si el usuario pulsa «Guardar» y los datos son
válidos, exec() devuelve True y los valores se leen con datos().
"""
from PySide6.QtCore import QDate, QTime, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDateEdit, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout,
    QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QSpinBox, QTextEdit,
    QListWidget, QListWidgetItem, QTimeEdit, QVBoxLayout, QWidget,
)

from panel.api_client import Api
from panel.utiles import CONDICIONES, TIPOS_EVENTO, TIPOS_PRODUCTO, intentar


class _AreaDesplazable(QScrollArea):
    """Zona con barra de desplazamiento que pide el tamaño completo de su contenido."""

    def sizeHint(self):
        return self.widget().sizeHint() if self.widget() else super().sizeHint()


class _Dialogo(QDialog):
    """Base: título, un formulario, un mensaje de error y los botones Guardar / Cancelar."""

    def __init__(self, parent, titulo: str, ancho: int = 480, texto_guardar: str = "Guardar"):
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.setModal(True)
        pantalla = (parent.screen() if parent is not None else QApplication.primaryScreen()).availableGeometry()
        self.setMinimumWidth(min(ancho, pantalla.width() - 40))
        self.setMaximumHeight(int(pantalla.height() * 0.92))
        capa = QVBoxLayout(self)
        capa.setContentsMargins(24, 22, 24, 20)
        capa.setSpacing(14)
        cabecera = QLabel(titulo)
        cabecera.setObjectName("titulo")
        cabecera.setStyleSheet("font-size: 20px;")
        capa.addWidget(cabecera)

        zona = _AreaDesplazable()
        zona.setWidgetResizable(True)
        zona.setFrameShape(QFrame.NoFrame)
        zona.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        contenido = QWidget()
        self.form = QFormLayout(contenido)
        self.form.setContentsMargins(0, 0, 8, 0)
        self.form.setLabelAlignment(Qt.AlignLeft)
        self.form.setHorizontalSpacing(18)
        self.form.setVerticalSpacing(12)
        zona.setWidget(contenido)
        capa.addWidget(zona, 1)

        self.error = QLabel("")
        self.error.setObjectName("error")
        self.error.setWordWrap(True)
        capa.addWidget(self.error)

        fila = QHBoxLayout()
        fila.addStretch()
        cancelar = QPushButton("Cancelar")
        cancelar.clicked.connect(self.reject)
        guardar = QPushButton(texto_guardar)
        guardar.setObjectName("principal")
        guardar.setDefault(True)
        guardar.clicked.connect(self._guardar)
        fila.addWidget(cancelar)
        fila.addWidget(guardar)
        capa.addLayout(fila)

    def agregar(self, etiqueta: str, widget: QWidget):
        self.form.addRow(etiqueta, widget)
        return widget

    def validar(self) -> str | None:
        """Cada diálogo devuelve aquí un mensaje si algo falta; None si todo está bien."""
        return None

    def _guardar(self):
        mensaje = self.validar()
        if mensaje:
            self.error.setText(mensaje)
        else:
            self.accept()


class SelectorImagen(QWidget):
    """Muestra la imagen actual y permite elegir otra desde la computadora."""

    def __init__(self, api: Api, url: str | None = None):
        super().__init__()
        self.api = api
        self.url = url
        capa = QHBoxLayout(self)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(12)
        self.vista = QLabel("Sin imagen")
        self.vista.setFixedSize(96, 96)
        self.vista.setAlignment(Qt.AlignCenter)
        self.vista.setStyleSheet("border: 1px dashed #2b2b30; border-radius: 10px; color: #a3a3ab;")
        capa.addWidget(self.vista)
        botones = QVBoxLayout()
        botones.addStretch()
        self.btn_elegir = QPushButton("Elegir imagen…")
        self.btn_elegir.clicked.connect(self._elegir)
        self.btn_quitar = QPushButton("Quitar")
        self.btn_quitar.clicked.connect(self._quitar)
        botones.addWidget(self.btn_elegir)
        botones.addWidget(self.btn_quitar)
        botones.addStretch()
        capa.addLayout(botones)
        capa.addStretch()
        if url:
            datos = api.descargar(url)
            if datos:
                self._mostrar(self._pixmap(datos))
        self.btn_quitar.setEnabled(bool(url))

    @staticmethod
    def _pixmap(datos: bytes) -> QPixmap:
        pm = QPixmap()
        pm.loadFromData(datos)
        return pm

    def _mostrar(self, pm: QPixmap):
        if pm.isNull():
            self.vista.setText("Sin imagen")
            return
        self.vista.setPixmap(pm.scaled(92, 92, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _elegir(self):
        ruta, _ = QFileDialog.getOpenFileName(
            self, "Elige una imagen", "", "Imágenes (*.png *.jpg *.jpeg *.webp *.gif)"
        )
        if not ruta:
            return
        ok, url = intentar(self, self.api.subir_imagen, ruta)
        if ok:
            self.url = url
            self._mostrar(QPixmap(ruta))
            self.btn_quitar.setEnabled(True)

    def poner(self, url: str):
        """Usa una imagen que ya está en el servidor (por ejemplo, la que bajó TCGdex)."""
        self.url = url
        datos = self.api.descargar(url)
        if datos:
            self._mostrar(self._pixmap(datos))
        self.btn_quitar.setEnabled(True)

    def _quitar(self):
        self.url = None
        self.vista.clear()
        self.vista.setText("Sin imagen")
        self.btn_quitar.setEnabled(False)


def _fecha_a_iso(widget: QDateEdit) -> str:
    return widget.date().toString("yyyy-MM-dd")


def _iso_a_fecha(iso: str | None, por_defecto: QDate) -> QDate:
    if iso:
        fecha = QDate.fromString(iso, "yyyy-MM-dd")
        if fecha.isValid():
            return fecha
    return por_defecto


# ---------------------------------------------------------------- Productos
class DialogoProducto(_Dialogo):
    def __init__(self, parent, api: Api, juegos: list[dict], producto: dict | None = None):
        super().__init__(parent, "Editar producto" if producto else "Nuevo producto", ancho=560)
        self.api = api
        p = producto or {}

        self.nombre = self.agregar("Nombre", QLineEdit(p.get("nombre", "")))
        self.nombre.setPlaceholderText("Ej. Paldean Fates Elite Trainer Box")

        self.juego = QComboBox()
        self.juego.addItem("Todos los juegos (taza, playera…)", None)
        for j in juegos:
            self.juego.addItem(j["nombre"], j["id"])
        self.agregar("Juego", self.juego)
        self.nota_general = QLabel("Se verá en todos los juegos y solo se vende en venta libre (tazas, playeras…).")
        self.nota_general.setObjectName("subtitulo")
        self.nota_general.setWordWrap(True)
        self.agregar("", self.nota_general)
        self.expansion = self.agregar("Set o expansión", QComboBox())

        self.tipo = QComboBox()
        for clave, texto in TIPOS_PRODUCTO.items():
            self.tipo.addItem(texto, clave)
        self.agregar("Tipo de producto", self.tipo)
        i = self.tipo.findData(p.get("tipo", "otro"))
        self.tipo.setCurrentIndex(max(i, 0))

        self.descripcion = self.agregar("Descripción", QTextEdit(p.get("descripcion") or ""))
        self.descripcion.setFixedHeight(72)
        self.descripcion.setPlaceholderText("Opcional: lo verá el cliente")

        self.imagen = SelectorImagen(api, p.get("imagen_url"))
        self.agregar("Imagen", self.imagen)

        # ---- Venta libre: se compra directo en la tienda
        self.en_venta_libre = QCheckBox("Venta libre (se vende en la tienda)")
        self.en_venta_libre.setChecked(p.get("en_venta_libre", True))
        self.agregar("", self.en_venta_libre)
        self.precio = self._dinero(p.get("precio", 0))
        self.agregar("Precio venta libre", self.precio)
        self.stock = self._piezas(p.get("stock", 0))
        self.agregar("Piezas en tienda", self.stock)

        # ---- Preventa: el cliente la aparta en la página y la paga al recogerla
        self.en_preventa = QCheckBox("Preventa (el cliente puede apartarla)")
        self.en_preventa.setChecked(bool(p.get("en_preventa")))
        self.agregar("", self.en_preventa)
        self.precio_preventa = self._dinero(p.get("precio_preventa") or 0)
        self.agregar("Precio de preventa", self.precio_preventa)
        self.stock_preventa = self._piezas(p.get("stock_preventa", 0))
        self.agregar("Cupo de preventa", self.stock_preventa)
        self.fecha = QDateEdit()
        self.fecha.setCalendarPopup(True)
        self.fecha.setDisplayFormat("dd/MM/yyyy")
        self.fecha.setDate(_iso_a_fecha(p.get("fecha_lanzamiento"), QDate.currentDate().addDays(30)))
        self.agregar("Fecha de lanzamiento", self.fecha)
        self.limite = QSpinBox()
        self.limite.setRange(0, 100)
        self.limite.setSpecialValueText("Sin límite")
        self.limite.setValue(int(p.get("limite_por_cliente") or 0))
        self.agregar("Límite por cliente", self.limite)

        self.en_venta_libre.toggled.connect(self._ajustar)
        self.en_preventa.toggled.connect(self._ajustar)
        self.juego.currentIndexChanged.connect(lambda _: self._ajustar())

        self.activo = QCheckBox("Mostrar en la página")
        self.activo.setChecked(p.get("activo", True))
        self.agregar("", self.activo)

        self.juego.currentIndexChanged.connect(lambda _: self._cargar_sets())
        self.juego.setCurrentIndex(max(self.juego.findData(p.get("juego_id")), 0))
        self._cargar_sets(p.get("expansion_id"))
        self._ajustar()

    @staticmethod
    def _dinero(valor) -> QDoubleSpinBox:
        w = QDoubleSpinBox()
        w.setRange(0, 999999)
        w.setDecimals(2)
        w.setPrefix("$ ")
        w.setValue(float(valor))
        return w

    @staticmethod
    def _piezas(valor) -> QSpinBox:
        w = QSpinBox()
        w.setRange(0, 100000)
        w.setValue(int(valor))
        return w

    def _ajustar(self, *_):
        """Solo se pueden editar los campos del modo que está activado."""
        general = self.juego.currentData() is None  # sin juego: se ve en todos y solo es venta libre
        if general:
            self.en_venta_libre.setChecked(True)
            self.en_preventa.setChecked(False)
        self.nota_general.setVisible(general)
        self.en_venta_libre.setEnabled(not general)
        self.en_preventa.setEnabled(not general)
        self.en_preventa.setToolTip("Los productos de todos los juegos solo se venden en venta libre." if general else "")
        self.expansion.setEnabled(not general)
        libre, pre = self.en_venta_libre.isChecked(), self.en_preventa.isChecked()
        for w in (self.precio, self.stock):
            w.setEnabled(libre)
        for w in (self.precio_preventa, self.stock_preventa, self.fecha, self.limite):
            w.setEnabled(pre)

    def _cargar_sets(self, seleccionar: int | None = None):
        self.expansion.clear()
        self.expansion.addItem("(Ninguno)", None)
        juego_id = self.juego.currentData()
        if juego_id is not None:
            ok, sets = intentar(self, self.api.get, f"/admin/juegos/{juego_id}/expansiones")
            for s in sets if ok else []:
                self.expansion.addItem(s["nombre"], s["id"])
        self.expansion.setCurrentIndex(max(self.expansion.findData(seleccionar), 0))

    def validar(self):
        if not self.nombre.text().strip():
            return "Escribe el nombre del producto."
        libre, pre = self.en_venta_libre.isChecked(), self.en_preventa.isChecked()
        if not libre and not pre:
            return "Activa al menos una opción: venta libre o preventa."
        if libre and self.precio.value() <= 0:
            return "Pon el precio de venta libre (mayor a cero)."
        if pre and self.precio_preventa.value() <= 0:
            return "Pon el precio de preventa (mayor a cero)."
        return None

    def datos(self) -> dict:
        libre, pre = self.en_venta_libre.isChecked(), self.en_preventa.isChecked()
        return {
            "nombre": self.nombre.text().strip(),
            "juego_id": self.juego.currentData(),
            "expansion_id": self.expansion.currentData(),
            "tipo": self.tipo.currentData(),
            "descripcion": self.descripcion.toPlainText().strip() or None,
            "imagen_url": self.imagen.url,
            "en_venta_libre": libre,
            "precio": self.precio.value() if libre else 0,
            "stock": self.stock.value() if libre else 0,
            "en_preventa": pre,
            "precio_preventa": self.precio_preventa.value() if pre else None,
            "stock_preventa": self.stock_preventa.value() if pre else 0,
            "fecha_lanzamiento": _fecha_a_iso(self.fecha) if pre else None,
            "limite_por_cliente": (self.limite.value() or None) if pre else None,
            "activo": self.activo.isChecked(),
        }


# ---------------------------------------------------------------- Compras
class DialogoCompra(_Dialogo):
    """Registra dinero gastado en mercancía. Si es un producto de la tienda, puede sumar las piezas al inventario."""

    def __init__(self, parent, productos: list[dict]):
        super().__init__(parent, "Registrar compra", texto_guardar="Registrar")
        self.productos = {p["id"]: p for p in productos}
        self.producto = QComboBox()
        self.producto.addItem("Otro gasto (cartas, accesorios…)", None)
        for p in productos:
            self.producto.addItem(p["nombre"], p["id"])
        self.agregar("¿Qué compraste?", self.producto)
        self.concepto = self.agregar("Concepto", QLineEdit())
        self.concepto.setPlaceholderText("Ej. Caja de sobres, lote de cartas")
        self.cantidad = QSpinBox()
        self.cantidad.setRange(1, 100000)
        self.agregar("Piezas compradas", self.cantidad)
        self.costo = QDoubleSpinBox()
        self.costo.setRange(0, 999999)
        self.costo.setDecimals(2)
        self.costo.setPrefix("$ ")
        self.agregar("Costo por pieza", self.costo)
        self.total = QLabel("")
        self.total.setObjectName("subtitulo")
        self.agregar("Total gastado", self.total)
        self.sumar = QCheckBox("Sumar estas piezas al inventario (venta libre)")
        self.agregar("", self.sumar)
        self.fecha = QDateEdit()
        self.fecha.setCalendarPopup(True)
        self.fecha.setDisplayFormat("dd/MM/yyyy")
        self.fecha.setDate(QDate.currentDate())
        self.agregar("Fecha", self.fecha)

        self.producto.currentIndexChanged.connect(self._cambio_producto)
        self.cantidad.valueChanged.connect(self._recalcular)
        self.costo.valueChanged.connect(self._recalcular)
        self._cambio_producto()

    def _cambio_producto(self, *_):
        p = self.productos.get(self.producto.currentData())
        if p:
            self.concepto.setText(p["nombre"])
        puede = bool(p and p["en_venta_libre"])
        self.sumar.setEnabled(puede)
        self.sumar.setChecked(puede)
        self.sumar.setToolTip("" if puede else "Solo aplica a productos que se venden en tienda.")
        self._recalcular()

    def _recalcular(self, *_):
        self.total.setText(f"${self.cantidad.value() * self.costo.value():,.2f}")

    def validar(self):
        if len(self.concepto.text().strip()) < 2:
            return "Escribe en qué se gastó."
        if self.costo.value() <= 0:
            return "Pon el costo por pieza (mayor a cero)."
        return None

    def datos(self) -> dict:
        return {
            "producto_id": self.producto.currentData(),
            "concepto": self.concepto.text().strip(),
            "cantidad": self.cantidad.value(),
            "costo_unitario": self.costo.value(),
            "sumar_al_inventario": self.sumar.isEnabled() and self.sumar.isChecked(),
            "fecha": f"{self.fecha.date().toString('yyyy-MM-dd')}T{QTime.currentTime().toString('HH:mm')}:00",
        }


# ---------------------------------------------------------------- Eventos
class DialogoEvento(_Dialogo):
    def __init__(self, parent, api: Api, juegos: list[dict], evento: dict | None = None):
        super().__init__(parent, "Editar evento" if evento else "Nuevo evento")
        e = evento or {}
        self.juego = QComboBox()
        self.juego.addItem("(Elige un juego)", None)
        for j in juegos:
            self.juego.addItem(j["nombre"], j["id"])
        self.juego.setCurrentIndex(max(self.juego.findData(e.get("juego_id")), 0))
        self.agregar("Juego", self.juego)
        self.tipo = QComboBox()
        for clave, texto in TIPOS_EVENTO.items():
            self.tipo.addItem(texto, clave)
        self.tipo.setCurrentIndex(max(self.tipo.findData(e.get("tipo", "torneo")), 0))
        self.agregar("Tipo de evento", self.tipo)
        self.nombre = self.agregar("Nombre", QLineEdit(e.get("nombre") or ""))
        self.nombre.setPlaceholderText("Opcional. Ej. Torneo semanal")
        inicia = e.get("inicia") or ""
        dia = QDate.fromString(inicia[:10], "yyyy-MM-dd") if inicia else QDate.currentDate().addDays(1)
        hora = QTime.fromString(inicia[11:16], "HH:mm") if inicia else QTime(18, 0)
        self.dia = QDateEdit()
        self.dia.setCalendarPopup(True)
        self.dia.setDisplayFormat("dd/MM/yyyy")
        self.dia.setDate(dia if dia.isValid() else QDate.currentDate())
        self.agregar("Día", self.dia)
        self.hora = QTimeEdit()
        self.hora.setDisplayFormat("HH:mm")
        self.hora.setTime(hora if hora.isValid() else QTime(18, 0))
        self.agregar("Hora (24 h)", self.hora)
        self.imagen = self.agregar("Flyer", SelectorImagen(api, e.get("imagen_url")))
        self.con_precio = QCheckBox("Mostrar el costo de entrada")
        self.con_precio.setChecked(e.get("precio") is not None)
        self.agregar("", self.con_precio)
        self.precio = DialogoProducto._dinero(e.get("precio") or 0)
        self.precio.setSpecialValueText("Gratis")
        self.agregar("Costo de entrada", self.precio)
        self.precio.setEnabled(self.con_precio.isChecked())
        self.con_precio.toggled.connect(self.precio.setEnabled)
        self.descripcion = self.agregar("Detalles", QTextEdit(e.get("descripcion") or ""))
        self.descripcion.setFixedHeight(64)
        self.descripcion.setPlaceholderText("Opcional: formato, costo de inscripción, qué llevar…")
        self.activo = QCheckBox("Mostrar en la página")
        self.activo.setChecked(e.get("activo", True))
        self.agregar("", self.activo)

    def validar(self):
        return None if self.juego.currentData() is not None else "Elige el juego del evento."

    def datos(self) -> dict:
        return {
            "juego_id": self.juego.currentData(),
            "tipo": self.tipo.currentData(),
            "nombre": self.nombre.text().strip() or None,
            "inicia": f"{self.dia.date().toString('yyyy-MM-dd')}T{self.hora.time().toString('HH:mm')}:00",
            "descripcion": self.descripcion.toPlainText().strip() or None,
            "imagen_url": self.imagen.url,
            "precio": self.precio.value() if self.con_precio.isChecked() else None,
            "activo": self.activo.isChecked(),
        }


# ---------------------------------------------------------------- Juegos y sets
class DialogoJuego(_Dialogo):
    def __init__(self, parent, api: Api, juego: dict | None = None):
        super().__init__(parent, "Editar juego" if juego else "Nuevo juego")
        j = juego or {}
        self.nombre = self.agregar("Nombre", QLineEdit(j.get("nombre", "")))
        self.nombre.setPlaceholderText("Ej. Pokémon")
        self.imagen = self.agregar("Imagen", SelectorImagen(api, j.get("imagen_url")))
        self.fondo = self.agregar("Fondo de la página", SelectorImagen(api, j.get("fondo_url")))
        nota = QLabel("El fondo se ve en la página cuando el cliente elige este juego. Si lo dejas vacío, se usa el fondo general.")
        nota.setWordWrap(True)
        nota.setObjectName("ayuda")
        self.agregar("", nota)
        self.activo = QCheckBox("Mostrar en la página")
        self.activo.setChecked(j.get("activo", True))
        self.agregar("", self.activo)

    def validar(self):
        return None if self.nombre.text().strip() else "Escribe el nombre del juego."

    def datos(self) -> dict:
        return {"nombre": self.nombre.text().strip(), "imagen_url": self.imagen.url,
                "fondo_url": self.fondo.url, "activo": self.activo.isChecked()}


class DialogoSet(_Dialogo):
    def __init__(self, parent, api: Api, juego_id: int, expansion: dict | None = None):
        super().__init__(parent, "Editar set" if expansion else "Nuevo set o expansión")
        self.juego_id = juego_id
        e = expansion or {}
        self.nombre = self.agregar("Nombre", QLineEdit(e.get("nombre", "")))
        self.nombre.setPlaceholderText("Ej. Paldean Fates")
        self.codigo = self.agregar("Código", QLineEdit(e.get("codigo") or ""))
        self.codigo.setPlaceholderText("Opcional. Ej. SV4.5")
        self.tiene_fecha = QCheckBox("Tiene fecha de lanzamiento")
        self.tiene_fecha.setChecked(bool(e.get("fecha_lanzamiento")))
        self.agregar("", self.tiene_fecha)
        self.fecha = QDateEdit()
        self.fecha.setCalendarPopup(True)
        self.fecha.setDisplayFormat("dd/MM/yyyy")
        self.fecha.setDate(_iso_a_fecha(e.get("fecha_lanzamiento"), QDate.currentDate()))
        self.fecha.setEnabled(self.tiene_fecha.isChecked())
        self.tiene_fecha.toggled.connect(self.fecha.setEnabled)
        self.agregar("Fecha", self.fecha)
        self.imagen = self.agregar("Imagen", SelectorImagen(api, e.get("imagen_url")))
        self.activo = QCheckBox("Mostrar en la página")
        self.activo.setChecked(e.get("activo", True))
        self.agregar("", self.activo)

    def validar(self):
        return None if self.nombre.text().strip() else "Escribe el nombre del set."

    def datos(self) -> dict:
        return {
            "juego_id": self.juego_id,
            "nombre": self.nombre.text().strip(),
            "codigo": self.codigo.text().strip() or None,
            "fecha_lanzamiento": _fecha_a_iso(self.fecha) if self.tiene_fecha.isChecked() else None,
            "imagen_url": self.imagen.url,
            "activo": self.activo.isChecked(),
        }


# ---------------------------------------------------------------- Cartas
class DialogoCarta(_Dialogo):
    def __init__(self, parent, api: Api, carta: dict | None = None):
        super().__init__(parent, "Editar carta" if carta else "Nueva carta")
        c = carta or {}
        self.nombre = self.agregar("Nombre", QLineEdit(c.get("nombre", "")))
        self.nombre.setPlaceholderText("Ej. Charizard ex")
        self.numero = self.agregar("Número en el set", QLineEdit(c.get("numero") or ""))
        self.numero.setPlaceholderText("Ej. 054")
        self.imagen = self.agregar("Imagen", SelectorImagen(api, c.get("imagen_url")))

    def validar(self):
        return None if self.nombre.text().strip() else "Escribe el nombre de la carta."

    def datos(self) -> dict:
        return {"nombre": self.nombre.text().strip(), "numero": self.numero.text().strip() or None,
                "imagen_url": self.imagen.url}


class DialogoArte(_Dialogo):
    SUGERENCIAS = ["Normal", "Reverse Holo", "Holo", "Full Art", "Arte alterno", "Secret Rare", "Promo"]

    def __init__(self, parent, api: Api, version: dict | None = None, nombre_carta: str = ""):
        super().__init__(parent, "Editar arte" if version else "Nuevo arte de la carta")
        v = version or {}
        self.api = api
        self.nombre_carta = nombre_carta
        self.arte = QComboBox()
        self.arte.setEditable(True)
        self.arte.addItems(self.SUGERENCIAS)
        self.arte.setCurrentText(v.get("arte", "Normal"))
        self.agregar("Arte o versión", self.arte)
        self.btn_tcgdex = QPushButton("Buscar este arte en TCGdex…")
        self.btn_tcgdex.clicked.connect(self._buscar_tcgdex)
        self.agregar("", self.btn_tcgdex)
        self.imagen = self.agregar("Imagen de este arte", SelectorImagen(api, v.get("imagen_url")))
        self.trasera = self.agregar("Imagen trasera (reverso)", SelectorImagen(api, v.get("imagen_trasera_url")))

    def _buscar_tcgdex(self):
        d = DialogoBuscarTcgdex(self, self.api, self.nombre_carta)
        if d.exec() and d.elegida:
            ok, r = intentar(self, self.api.post, "/admin/tcgdex/imagen", {"card_id": d.elegida})
            if ok:
                self.imagen.poner(r["url"])
                if r.get("arte"):
                    self.arte.setCurrentText(r["arte"])

    def validar(self):
        return None if self.arte.currentText().strip() else "Escribe el nombre del arte."

    def datos(self) -> dict:
        return {"arte": self.arte.currentText().strip(), "imagen_url": self.imagen.url,
                "imagen_trasera_url": self.trasera.url}


class DialogoExistencia(_Dialogo):
    def __init__(self, parent, existencia: dict | None = None, usadas: tuple[str, ...] = ()):
        super().__init__(parent, "Editar precio y cantidad" if existencia else "Agregar condición y precio")
        e = existencia or {}
        self.condicion = QComboBox()
        for clave, texto in CONDICIONES.items():
            if existencia or clave not in usadas:
                self.condicion.addItem(texto, clave)
        if existencia:
            self.condicion.setCurrentIndex(max(self.condicion.findData(e["condicion"]), 0))
            self.condicion.setEnabled(False)
        self.agregar("Condición", self.condicion)
        self.precio = QDoubleSpinBox()
        self.precio.setRange(0, 999999)
        self.precio.setDecimals(2)
        self.precio.setPrefix("$ ")
        self.precio.setValue(float(e.get("precio", 0)))
        self.agregar("Precio", self.precio)
        self.cantidad = QSpinBox()
        self.cantidad.setRange(0, 100000)
        self.cantidad.setValue(int(e.get("cantidad", 1 if not existencia else 0)))
        self.agregar("Piezas disponibles", self.cantidad)

    def validar(self):
        if self.condicion.count() == 0:
            return "Este arte ya tiene todas las condiciones."
        if self.precio.value() <= 0:
            return "El precio debe ser mayor a cero."
        return None

    def datos(self) -> dict:
        return {"condicion": self.condicion.currentData(), "precio": self.precio.value(),
                "cantidad": self.cantidad.value()}


# ---------------------------------------------------------------- Empleados
class DialogoEmpleado(_Dialogo):
    def __init__(self, parent):
        super().__init__(parent, "Nuevo empleado", texto_guardar="Crear usuario")
        self.nombre = self.agregar("Nombre", QLineEdit())
        self.correo = self.agregar("Correo", QLineEdit())
        self.correo.setPlaceholderText("Con este correo entrará al panel")
        self.telefono = self.agregar("Teléfono", QLineEdit())
        self.telefono.setPlaceholderText("Opcional")
        self.contrasena = self.agregar("Contraseña", QLineEdit())
        self.contrasena.setEchoMode(QLineEdit.Password)
        self.contrasena.setPlaceholderText("Mínimo 8 caracteres")
        self.rol = QComboBox()
        self.rol.addItem("Empleado (stock, apartados y ventas)", "empleado")
        self.rol.addItem("Dueño (acceso total)", "dueno")
        self.agregar("Puesto", self.rol)

    def validar(self):
        if len(self.nombre.text().strip()) < 2:
            return "Escribe el nombre."
        if "@" not in self.correo.text() or "." not in self.correo.text():
            return "Escribe un correo válido."
        if len(self.contrasena.text()) < 8:
            return "La contraseña debe tener al menos 8 caracteres."
        return None

    def datos(self) -> dict:
        return {"nombre": self.nombre.text().strip(), "email": self.correo.text().strip(),
                "telefono": self.telefono.text().strip() or None,
                "password": self.contrasena.text(), "rol": self.rol.currentData()}


# ---------------------------------------------------------------- Cantidad rápida
class DialogoCantidad(_Dialogo):
    def __init__(self, parent, nombre: str, actual: int):
        super().__init__(parent, "Cambiar cantidad", ancho=420)
        etiqueta = QLabel(nombre)
        etiqueta.setWordWrap(True)
        etiqueta.setObjectName("subtitulo")
        self.form.addRow(etiqueta)
        self.cantidad = QSpinBox()
        self.cantidad.setRange(0, 100000)
        self.cantidad.setValue(actual)
        self.cantidad.selectAll()
        self.agregar("Piezas disponibles", self.cantidad)

    def valor(self) -> int:
        return self.cantidad.value()


class DialogoTcgdex(_Dialogo):
    """Importa cartas Pokémon desde TCGdex: eliges la expansión, marcas las cartas y el servidor
    descarga cada imagen en alta calidad a su carpeta de medios."""

    LOTE = 8  # cartas por petición, para mostrar el avance y no saturar la conexión

    def __init__(self, parent, api: Api, juego_id: int):
        super().__init__(parent, "Importar cartas Pokémon (TCGdex)", ancho=560, texto_guardar="Importar")
        self.api = api
        self.juego_id = juego_id
        self.resultado: dict | None = None
        self.combo = QComboBox()
        self.combo.setEditable(True)
        self.combo.setInsertPolicy(QComboBox.NoInsert)
        self.agregar("Expansión", self.combo)
        self.lista = QListWidget()
        self.lista.setMinimumHeight(220)
        self.agregar("Cartas", self.lista)
        fila = QHBoxLayout()
        self.btn_todas = QPushButton("Marcar todas")
        self.btn_ninguna = QPushButton("Quitar marcas")
        self.btn_todas.clicked.connect(lambda: self._marcar(True))
        self.btn_ninguna.clicked.connect(lambda: self._marcar(False))
        fila.addWidget(self.btn_todas)
        fila.addWidget(self.btn_ninguna)
        fila.addStretch()
        cont = QWidget()
        cont.setLayout(fila)
        fila.setContentsMargins(0, 0, 0, 0)
        self.agregar("", cont)
        self.trasera = self.agregar("Reverso para todas", SelectorImagen(api))
        self.aviso = QLabel("Las imágenes se guardan en el servidor en calidad alta. Las cartas que ya "
                            "existan en la expansión no se duplican.")
        self.aviso.setWordWrap(True)
        self.aviso.setObjectName("subtitulo")
        self.form.addRow(self.aviso)
        self.combo.currentIndexChanged.connect(lambda _: self._cargar_cartas())
        ok, sets = intentar(self, api.get, "/admin/tcgdex/sets")
        for s in (sets or []):
            total = f" ({s['total']})" if s.get("total") else ""
            self.combo.addItem(f"{s['nombre']}{total} · {s['id']}", s["id"])
        self.combo.setCurrentIndex(-1)

    def _marcar(self, valor: bool):
        for i in range(self.lista.count()):
            self.lista.item(i).setCheckState(Qt.Checked if valor else Qt.Unchecked)

    def _cargar_cartas(self):
        self.lista.clear()
        set_id = self.combo.currentData()
        if not set_id:
            return
        ok, datos = intentar(self, self.api.get, f"/admin/tcgdex/sets/{set_id}")
        for c in (datos or {}).get("cartas", []):
            it = QListWidgetItem(f"{c['numero']} · {c['nombre']}" + ("" if c["con_imagen"] else "  (sin imagen)"))
            it.setData(Qt.UserRole, c["numero"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked)
            self.lista.addItem(it)

    def _elegidas(self) -> list[str]:
        return [self.lista.item(i).data(Qt.UserRole) for i in range(self.lista.count())
                if self.lista.item(i).checkState() == Qt.Checked]

    def validar(self):
        if not self.combo.currentData():
            return "Elige una expansión."
        if not self._elegidas():
            return "Marca al menos una carta."
        return None

    def _guardar(self):
        mensaje = self.validar()
        if mensaje:
            self.error.setText(mensaje)
            return
        self.error.setText("")
        numeros = self._elegidas()
        total = {"creadas": 0, "existentes": 0, "sin_imagen": 0}
        for i in range(0, len(numeros), self.LOTE):
            self.aviso.setText(f"Importando… {min(i + self.LOTE, len(numeros))} de {len(numeros)}")
            QApplication.processEvents()
            ok, r = intentar(self, self.api.post, "/admin/tcgdex/importar", {
                "juego_id": self.juego_id, "set_id": self.combo.currentData(),
                "cartas": numeros[i:i + self.LOTE], "imagen_trasera_url": self.trasera.url,
            })
            if not ok:
                break
            for k in total:
                total[k] += r[k]
        self.resultado = total
        self.accept()


class DialogoBuscarTcgdex(_Dialogo):
    """Busca una carta por nombre en todas las expansiones de TCGdex y deja elegir cuál impresión usar."""

    def __init__(self, parent, api: Api, nombre: str = ""):
        super().__init__(parent, "Buscar en TCGdex", ancho=480, texto_guardar="Usar esta")
        self.api = api
        self.elegida: str | None = None
        self.busqueda = self.agregar("Nombre de la carta", QLineEdit(nombre))
        self.btn_buscar = QPushButton("Buscar")
        self.btn_buscar.clicked.connect(self._buscar)
        self.busqueda.returnPressed.connect(self._buscar)
        self.agregar("", self.btn_buscar)
        self.lista = QListWidget()
        self.lista.setMinimumHeight(220)
        self.agregar("Resultados", self.lista)
        if nombre.strip():
            self._buscar()

    def _buscar(self):
        self.lista.clear()
        texto = self.busqueda.text().strip()
        if len(texto) < 2:
            self.error.setText("Escribe al menos 2 letras.")
            return
        self.error.setText("")
        ok, filas = intentar(self, self.api.get, "/admin/tcgdex/buscar", q=texto)
        for c in (filas or []):
            it = QListWidgetItem(f"{c['nombre']} · {c['set_id']} #{c['numero']}"
                                 + ("" if c["con_imagen"] else "  (sin imagen)"))
            it.setData(Qt.UserRole, c["id"])
            self.lista.addItem(it)
        if ok and not filas:
            self.error.setText("No se encontró ninguna carta con ese nombre.")

    def validar(self):
        item = self.lista.currentItem()
        if not item:
            return "Elige una carta de la lista."
        self.elegida = item.data(Qt.UserRole)
        return None
