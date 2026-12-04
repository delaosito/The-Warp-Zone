"""Pantalla «Catálogo» (solo dueño): todo lo que se muestra en la página.

Tiene cuatro pestañas:
  · Productos      → cajas, sobres, accesorios y preventas (precio, imagen, stock, visibilidad)
  · Cartas         → cartas sueltas: sus artes, condiciones y precios
  · Juegos y sets  → los juegos y las expansiones en las que se organizan las cartas
  · Eventos        → torneos, ligas y demás eventos de la tienda (cada uno es de un juego)
"""
from datetime import datetime, timedelta

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QComboBox, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget,
)

from panel.dialogos import (
    DialogoArte, DialogoCarta, DialogoEvento, DialogoExistencia, DialogoJuego, DialogoProducto, DialogoSet, DialogoTcgdex,
)
from panel.pantallas.base import Pantalla
from panel.utiles import (
    COLOR_AVISO, COLOR_PELIGRO, COLOR_SUAVE, CONDICIONES, TIPOS_EVENTO, TIPOS_PRODUCTO, avisar, confirmar, crear_tabla,
    dato_seleccionado, dinero, filtrar_tabla, intentar, llenar_tabla,
)


def _fila_botones(*botones: QPushButton, izquierda: bool = False) -> QHBoxLayout:
    fila = QHBoxLayout()
    if not izquierda:
        fila.addStretch()
    for b in botones:
        fila.addWidget(b)
    if izquierda:
        fila.addStretch()
    return fila


def _boton(texto: str, accion, estilo: str | None = None) -> QPushButton:
    b = QPushButton(texto)
    if estilo:
        b.setObjectName(estilo)
    b.setMinimumWidth(b.sizeHint().width())  # el texto nunca se corta
    b.clicked.connect(accion)
    return b


def _siono(valor: bool) -> tuple:
    return ("Sí", None) if valor else ("Oculto", COLOR_AVISO)


# ======================================================================= Productos
class PestanaProductos(QWidget):
    def __init__(self, api):
        super().__init__()
        self.api = api
        self.productos: dict[int, dict] = {}
        self.juegos: list[dict] = []

        capa = QVBoxLayout(self)
        capa.setContentsMargins(0, 8, 0, 0)
        barra = QHBoxLayout()
        self.buscar = QLineEdit()
        self.buscar.setPlaceholderText("Buscar producto…")
        self.buscar.setClearButtonEnabled(True)
        self.buscar.textChanged.connect(lambda t: filtrar_tabla(self.tabla, t))
        barra.addWidget(self.buscar, 1)
        barra.addWidget(_boton("+ Nuevo producto", self._nuevo, "principal"))
        capa.addLayout(barra)

        self.tabla = crear_tabla(
            ["Producto", "Juego", "Tipo", "Venta libre", "Preventa", "En la página"],
            numericas=(), ancho_flexible=0,
        )
        self.tabla.itemSelectionChanged.connect(self._ajustar)
        self.tabla.itemDoubleClicked.connect(lambda _: self._editar())
        capa.addWidget(self.tabla, 1)

        self.btn_editar = _boton("Editar", self._editar)
        self.btn_visible = _boton("Ocultar de la página", self._alternar)
        self.btn_borrar = _boton("Eliminar", self._borrar, "peligro")
        capa.addLayout(_fila_botones(self.btn_borrar, self.btn_visible, self.btn_editar))
        self._ajustar()

    def actualizar(self):
        ok, juegos = intentar(self, self.api.get, "/admin/juegos")
        if not ok:
            return
        self.juegos = juegos
        nombres = {j["id"]: j["nombre"] for j in juegos}
        ok, lista = intentar(self, self.api.get, "/admin/productos")
        if not ok:
            return
        self.productos = {p["id"]: p for p in lista}
        filas = [[p["nombre"], nombres.get(p.get("juego_id"), "Todos"), TIPOS_PRODUCTO.get(p["tipo"], p["tipo"]),
                  f'{dinero(p["precio"])} · {p["stock"]} pzas' if p["en_venta_libre"] else "—",
                  f'{dinero(p["precio_preventa"])} · cupo {p["stock_preventa"]}' if p["en_preventa"] else "—",
                  _siono(p["activo"])]
                 for p in lista]
        llenar_tabla(self.tabla, filas, [p["id"] for p in lista])
        filtrar_tabla(self.tabla, self.buscar.text())
        self._ajustar()

    def _actual(self):
        return self.productos.get(dato_seleccionado(self.tabla))

    def _ajustar(self):
        p = self._actual()
        for b in (self.btn_editar, self.btn_visible, self.btn_borrar):
            b.setEnabled(p is not None)
        self.btn_visible.setText("Mostrar en la página" if p and not p["activo"] else "Ocultar de la página")

    def _nuevo(self):
        d = DialogoProducto(self, self.api, self.juegos)
        if d.exec():
            ok, _ = intentar(self, self.api.post, "/productos", d.datos())
            if ok:
                self.actualizar()

    def _editar(self):
        p = self._actual()
        if not p:
            return
        d = DialogoProducto(self, self.api, self.juegos, p)
        if d.exec():
            ok, _ = intentar(self, self.api.patch, f"/productos/{p['id']}", d.datos())
            if ok:
                self.actualizar()

    def _alternar(self):
        p = self._actual()
        if p:
            ok, _ = intentar(self, self.api.patch, f"/productos/{p['id']}", {"activo": not p["activo"]})
            if ok:
                self.actualizar()

    def _borrar(self):
        p = self._actual()
        if not p:
            return
        if not confirmar(self, "Eliminar producto",
                         f"¿Eliminar «{p['nombre']}» para siempre?\n\nSi solo quieres que no se vea en la página, "
                         "mejor usa «Ocultar de la página».", si="Sí, eliminar", no="No"):
            return
        ok, _ = intentar(self, self.api.delete, f"/productos/{p['id']}",
                         conflicto="Este producto ya tiene apartados o ventas registradas, así que no se puede "
                                   "eliminar. Usa «Ocultar de la página».")
        if ok:
            self.actualizar()


# ======================================================================= Cartas
class PestanaCartas(QWidget):
    def __init__(self, api):
        super().__init__()
        self.api = api
        self.cartas: dict[int, dict] = {}
        self.carta: dict | None = None          # detalle de la carta seleccionada
        self.filas_detalle: dict[tuple, tuple] = {}  # ("e"|"v", id) -> (version, existencia|None)

        capa = QHBoxLayout(self)
        capa.setContentsMargins(0, 8, 0, 0)
        capa.setSpacing(18)

        # ---- izquierda: juego → set → cartas ----
        izq = QVBoxLayout()
        selectores = QHBoxLayout()
        self.combo_juego = QComboBox()
        self.combo_set = QComboBox()
        self.combo_juego.currentIndexChanged.connect(lambda _: self._cargar_sets())
        self.combo_set.currentIndexChanged.connect(lambda _: self._cargar_cartas())
        selectores.addWidget(self.combo_juego, 1)
        selectores.addWidget(self.combo_set, 1)
        izq.addLayout(selectores)
        self.buscar = QLineEdit()
        self.buscar.setPlaceholderText("Buscar carta…")
        self.buscar.setClearButtonEnabled(True)
        self.buscar.textChanged.connect(lambda t: filtrar_tabla(self.tabla, t))
        izq.addWidget(self.buscar)
        self.tabla = crear_tabla(["Carta", "Núm."], ancho_flexible=0)
        self.tabla.itemSelectionChanged.connect(self._cargar_detalle)
        izq.addWidget(self.tabla, 1)
        self.btn_tcgdex = _boton("TCGdex", self._importar_tcgdex)
        self.btn_nueva = _boton("+ Carta", self._nueva_carta, "principal")
        self.btn_editar_carta = _boton("Editar", self._editar_carta)
        self.btn_borrar_carta = _boton("Eliminar", self._borrar_carta, "peligro")
        izq.addLayout(_fila_botones(self.btn_tcgdex, self.btn_borrar_carta, self.btn_editar_carta, self.btn_nueva))
        capa.addLayout(izq, 4)

        # ---- derecha: artes, condiciones y precios de la carta elegida ----
        self.grupo = QGroupBox("Artes, condiciones y precios")
        der = QVBoxLayout(self.grupo)
        self.titulo_carta = QLabel("Elige una carta de la lista.")
        self.titulo_carta.setObjectName("subtitulo")
        der.addWidget(self.titulo_carta)
        self.tabla_detalle = crear_tabla(["Arte", "Condición", "Precio", "Disponibles"], numericas=(2, 3),
                                         ancho_flexible=0)
        self.tabla_detalle.itemSelectionChanged.connect(self._ajustar)
        der.addWidget(self.tabla_detalle, 1)

        self.btn_nuevo_arte = _boton("+ Arte", self._nuevo_arte)
        self.btn_editar_arte = _boton("Editar arte", self._editar_arte)
        self.btn_quitar_arte = _boton("Quitar arte", self._quitar_arte, "peligro")
        der.addLayout(_fila_botones(self.btn_nuevo_arte, self.btn_editar_arte, self.btn_quitar_arte,
                                    izquierda=True))
        self.btn_nueva_cond = _boton("+ Precio", self._nueva_condicion, "principal")
        self.btn_editar_cond = _boton("Editar precio", self._editar_condicion)
        self.btn_quitar_cond = _boton("Quitar precio", self._quitar_condicion, "peligro")
        der.addLayout(_fila_botones(self.btn_nueva_cond, self.btn_editar_cond, self.btn_quitar_cond,
                                    izquierda=True))
        capa.addWidget(self.grupo, 5)
        self._ajustar()

    # ---------- carga en cascada: juego → set → cartas → detalle ----------
    def actualizar(self):
        ok, juegos = intentar(self, self.api.get, "/admin/juegos")
        if not ok:
            return
        anterior = self.combo_juego.currentData()
        self.combo_juego.blockSignals(True)
        self.combo_juego.clear()
        for j in juegos:
            self.combo_juego.addItem(j["nombre"], j["id"])
        self.combo_juego.setCurrentIndex(max(self.combo_juego.findData(anterior), 0))
        self.combo_juego.blockSignals(False)
        self._cargar_sets()

    def _cargar_sets(self):
        juego_id = self.combo_juego.currentData()
        sets = []
        if juego_id is not None:
            ok, sets = intentar(self, self.api.get, f"/admin/juegos/{juego_id}/expansiones")
            sets = sets if ok else []
        anterior = self.combo_set.currentData()
        self.combo_set.blockSignals(True)
        self.combo_set.clear()
        for s in sets:
            self.combo_set.addItem(s["nombre"], s["id"])
        self.combo_set.setCurrentIndex(max(self.combo_set.findData(anterior), 0))
        self.combo_set.blockSignals(False)
        self._cargar_cartas()

    def _cargar_cartas(self):
        set_id = self.combo_set.currentData()
        cartas = []
        if set_id is not None:
            ok, cartas = intentar(self, self.api.get, f"/expansiones/{set_id}/cartas", solo_disponibles="false")
            cartas = cartas if ok else []
        self.cartas = {c["id"]: c for c in cartas}
        llenar_tabla(self.tabla, [[c["nombre"], c.get("numero") or ""] for c in cartas],
                     [c["id"] for c in cartas])
        filtrar_tabla(self.tabla, self.buscar.text())
        if self.tabla.currentRow() < 0 and self.tabla.rowCount():
            self.tabla.selectRow(0)
        self._cargar_detalle()

    def _cargar_detalle(self):
        carta_id = dato_seleccionado(self.tabla)
        self.carta = None
        if carta_id is not None:
            ok, detalle = intentar(self, self.api.get, f"/cartas/{carta_id}", incluir_agotadas="true")
            self.carta = detalle if ok else None
        self.filas_detalle = {}
        filas, datos = [], []
        for v in (self.carta["versiones"] if self.carta else []):
            if not v["existencias"]:
                self.filas_detalle[("v", v["id"])] = (v, None)
                filas.append([(v["arte"] + (" · con reverso" if v.get("imagen_trasera_url") else ""), None), ("sin condiciones todavía", COLOR_SUAVE), "", ""])
                datos.append(("v", v["id"]))
            for e in v["existencias"]:
                self.filas_detalle[("e", e["id"])] = (v, e)
                color = COLOR_PELIGRO if e["cantidad"] <= 0 else (COLOR_AVISO if e["cantidad"] <= 3 else None)
                filas.append([v["arte"] + (" · con reverso" if v.get("imagen_trasera_url") else ""), CONDICIONES.get(e["condicion"], e["condicion"]), dinero(e["precio"]),
                              (e["cantidad"], color)])
                datos.append(("e", e["id"]))
        llenar_tabla(self.tabla_detalle, filas, datos)
        if self.tabla_detalle.currentRow() < 0 and self.tabla_detalle.rowCount():
            self.tabla_detalle.selectRow(0)
        if self.carta:
            self.titulo_carta.setText(self.carta["nombre"] + (f"  ·  #{self.carta['numero']}" if self.carta.get("numero") else ""))
        else:
            self.titulo_carta.setText("Elige una carta de la lista.")
        self._ajustar()

    # ---------- botones activos según lo seleccionado ----------
    def _fila_detalle(self):
        return self.filas_detalle.get(dato_seleccionado(self.tabla_detalle))

    def _ajustar(self):
        hay_set = self.combo_set.currentData() is not None
        hay_carta = self.carta is not None
        fila = self._fila_detalle()
        self.btn_nueva.setEnabled(hay_set)
        self.btn_editar_carta.setEnabled(hay_carta)
        self.btn_borrar_carta.setEnabled(hay_carta)
        self.btn_nuevo_arte.setEnabled(hay_carta)
        self.btn_editar_arte.setEnabled(fila is not None)
        self.btn_quitar_arte.setEnabled(fila is not None)
        self.btn_nueva_cond.setEnabled(fila is not None)
        self.btn_editar_cond.setEnabled(fila is not None and fila[1] is not None)
        self.btn_quitar_cond.setEnabled(fila is not None and fila[1] is not None)

    # ---------- cartas ----------
    def _nueva_carta(self):
        d = DialogoCarta(self, self.api)
        if d.exec():
            datos = dict(d.datos(), expansion_id=self.combo_set.currentData())
            ok, _ = intentar(self, self.api.post, "/cartas", datos)
            if ok:
                self._cargar_cartas()

    def _importar_tcgdex(self):
        juego_id = self.combo_juego.currentData()
        if juego_id is None:
            return
        d = DialogoTcgdex(self, self.api, juego_id)
        if d.exec() and d.resultado:
            r = d.resultado
            avisar(self, "Importación terminada",
                   f"Cartas nuevas: {r['creadas']}\nYa existían: {r['existentes']}\nSin imagen: {r['sin_imagen']}")
            self._cargar_sets()

    def _editar_carta(self):
        if not self.carta:
            return
        d = DialogoCarta(self, self.api, self.carta)
        if d.exec():
            ok, _ = intentar(self, self.api.patch, f"/cartas/{self.carta['id']}", d.datos())
            if ok:
                self._cargar_cartas()

    def _borrar_carta(self):
        if not self.carta:
            return
        if not confirmar(self, "Eliminar carta", f"¿Eliminar «{self.carta['nombre']}»?", si="Sí, eliminar", no="No"):
            return
        ok, _ = intentar(self, self.api.delete, f"/cartas/{self.carta['id']}",
                         conflicto="Esta carta todavía tiene artes o condiciones. Quítalos primero.")
        if ok:
            self._cargar_cartas()

    # ---------- artes ----------
    def _nuevo_arte(self):
        d = DialogoArte(self, self.api, nombre_carta=self.carta["nombre"])
        if d.exec():
            datos = dict(d.datos(), carta_id=self.carta["id"])
            ok, _ = intentar(self, self.api.post, "/versiones", datos)
            if ok:
                self._cargar_detalle()

    def _editar_arte(self):
        fila = self._fila_detalle()
        if not fila:
            return
        version = fila[0]
        d = DialogoArte(self, self.api, version, nombre_carta=self.carta["nombre"])
        if d.exec():
            ok, _ = intentar(self, self.api.patch, f"/versiones/{version['id']}", d.datos())
            if ok:
                self._cargar_detalle()

    def _quitar_arte(self):
        fila = self._fila_detalle()
        if not fila:
            return
        version = fila[0]
        if not confirmar(self, "Quitar arte", f"¿Quitar el arte «{version['arte']}»?", si="Sí, quitar", no="No"):
            return
        ok, _ = intentar(self, self.api.delete, f"/versiones/{version['id']}",
                         conflicto="Este arte todavía tiene condiciones y precios. Quítalos primero.")
        if ok:
            self._cargar_detalle()

    # ---------- condiciones y precios ----------
    def _nueva_condicion(self):
        fila = self._fila_detalle()
        if not fila:
            return
        version = fila[0]
        usadas = tuple(e["condicion"] for e in version["existencias"])
        d = DialogoExistencia(self, usadas=usadas)
        if d.exec():
            datos = dict(d.datos(), version_id=version["id"])
            ok, _ = intentar(self, self.api.post, "/existencias", datos)
            if ok:
                self._cargar_detalle()

    def _editar_condicion(self):
        fila = self._fila_detalle()
        if not fila or fila[1] is None:
            return
        existencia = fila[1]
        d = DialogoExistencia(self, existencia)
        if d.exec():
            datos = d.datos()
            ok, _ = intentar(self, self.api.patch, f"/existencias/{existencia['id']}",
                             {"precio": datos["precio"], "cantidad": datos["cantidad"]})
            if ok:
                self._cargar_detalle()

    def _quitar_condicion(self):
        fila = self._fila_detalle()
        if not fila or fila[1] is None:
            return
        existencia = fila[1]
        nombre = CONDICIONES.get(existencia["condicion"], existencia["condicion"])
        if not confirmar(self, "Quitar precio", f"¿Quitar «{nombre}» de este arte?", si="Sí, quitar", no="No"):
            return
        ok, _ = intentar(self, self.api.delete, f"/existencias/{existencia['id']}",
                         conflicto="Ya tiene ventas registradas, así que no se puede quitar. "
                                   "Mejor déjala en 0 disponibles.")
        if ok:
            self._cargar_detalle()


# ======================================================================= Juegos y sets
class PestanaJuegosSets(QWidget):
    def __init__(self, api):
        super().__init__()
        self.api = api
        self.juegos: dict[int, dict] = {}
        self.sets: dict[int, dict] = {}

        capa = QHBoxLayout(self)
        capa.setContentsMargins(0, 8, 0, 0)
        capa.setSpacing(18)

        # ---- juegos ----
        izq = QVBoxLayout()
        izq.addWidget(self._titulo("Juegos"))
        self.tabla_juegos = crear_tabla(["Juego", "En la página"], ancho_flexible=0)
        self.tabla_juegos.itemSelectionChanged.connect(self._cargar_sets)
        izq.addWidget(self.tabla_juegos, 1)
        self.j_nuevo = _boton("+ Juego", self._nuevo_juego, "principal")
        self.j_editar = _boton("Editar", self._editar_juego)
        self.j_visible = _boton("Ocultar", self._alternar_juego)
        self.j_borrar = _boton("Eliminar", self._borrar_juego, "peligro")
        izq.addLayout(_fila_botones(self.j_nuevo, self.j_editar, self.j_visible, self.j_borrar, izquierda=True))
        capa.addLayout(izq, 4)

        # ---- sets del juego elegido ----
        der = QVBoxLayout()
        self.titulo_sets = self._titulo("Sets o expansiones")
        der.addWidget(self.titulo_sets)
        self.tabla_sets = crear_tabla(["Set", "Código", "Lanzamiento", "En la página"], ancho_flexible=0)
        self.tabla_sets.itemSelectionChanged.connect(self._ajustar)
        der.addWidget(self.tabla_sets, 1)
        self.s_nuevo = _boton("+ Set", self._nuevo_set, "principal")
        self.s_editar = _boton("Editar", self._editar_set)
        self.s_visible = _boton("Ocultar", self._alternar_set)
        self.s_borrar = _boton("Eliminar", self._borrar_set, "peligro")
        der.addLayout(_fila_botones(self.s_nuevo, self.s_editar, self.s_visible, self.s_borrar, izquierda=True))
        capa.addLayout(der, 3)
        self._ajustar()

    @staticmethod
    def _titulo(texto: str) -> QLabel:
        t = QLabel(texto)
        t.setStyleSheet("font-size: 17px; font-weight: 700;")
        return t

    def actualizar(self):
        ok, juegos = intentar(self, self.api.get, "/admin/juegos")
        if not ok:
            return
        self.juegos = {j["id"]: j for j in juegos}
        llenar_tabla(self.tabla_juegos, [[j["nombre"], _siono(j["activo"])] for j in juegos],
                     [j["id"] for j in juegos])
        if self.tabla_juegos.currentRow() < 0 and self.tabla_juegos.rowCount():
            self.tabla_juegos.selectRow(0)
        self._cargar_sets()

    def _juego(self):
        return self.juegos.get(dato_seleccionado(self.tabla_juegos))

    def _set(self):
        return self.sets.get(dato_seleccionado(self.tabla_sets))

    def _cargar_sets(self):
        j = self._juego()
        sets = []
        if j:
            ok, sets = intentar(self, self.api.get, f"/admin/juegos/{j['id']}/expansiones")
            sets = sets if ok else []
        self.titulo_sets.setText(f"Sets o expansiones de {j['nombre']}" if j else "Sets o expansiones")
        self.sets = {s["id"]: s for s in sets}
        llenar_tabla(self.tabla_sets,
                     [[s["nombre"], s.get("codigo") or "", s.get("fecha_lanzamiento") or "", _siono(s["activo"])]
                      for s in sets], [s["id"] for s in sets])
        self._ajustar()

    def _ajustar(self):
        j, s = self._juego(), self._set()
        for b in (self.j_editar, self.j_visible, self.j_borrar, self.s_nuevo):
            b.setEnabled(j is not None)
        for b in (self.s_editar, self.s_visible, self.s_borrar):
            b.setEnabled(s is not None)
        self.j_visible.setText("Mostrar" if j and not j["activo"] else "Ocultar")
        self.s_visible.setText("Mostrar" if s and not s["activo"] else "Ocultar")

    # ---------- juegos ----------
    def _nuevo_juego(self):
        d = DialogoJuego(self, self.api)
        if d.exec():
            ok, _ = intentar(self, self.api.post, "/juegos", d.datos())
            if ok:
                self.actualizar()

    def _editar_juego(self):
        j = self._juego()
        if j:
            d = DialogoJuego(self, self.api, j)
            if d.exec():
                ok, _ = intentar(self, self.api.patch, f"/juegos/{j['id']}", d.datos())
                if ok:
                    self.actualizar()

    def _alternar_juego(self):
        j = self._juego()
        if j:
            ok, _ = intentar(self, self.api.patch, f"/juegos/{j['id']}", {"activo": not j["activo"]})
            if ok:
                self.actualizar()

    def _borrar_juego(self):
        j = self._juego()
        if not j:
            return
        if not confirmar(self, "Eliminar juego", f"¿Eliminar «{j['nombre']}»?", si="Sí, eliminar", no="No"):
            return
        ok, _ = intentar(self, self.api.delete, f"/juegos/{j['id']}",
                         conflicto="Este juego todavía tiene sets o productos. Si solo quieres que no se vea, "
                                   "usa «Ocultar».")
        if ok:
            self.actualizar()

    # ---------- sets ----------
    def _nuevo_set(self):
        j = self._juego()
        if j:
            d = DialogoSet(self, self.api, j["id"])
            if d.exec():
                ok, _ = intentar(self, self.api.post, "/expansiones", d.datos())
                if ok:
                    self._cargar_sets()

    def _editar_set(self):
        s = self._set()
        if s:
            d = DialogoSet(self, self.api, s["juego_id"], s)
            if d.exec():
                datos = d.datos()
                datos.pop("juego_id")
                ok, _ = intentar(self, self.api.patch, f"/expansiones/{s['id']}", datos)
                if ok:
                    self._cargar_sets()

    def _alternar_set(self):
        s = self._set()
        if s:
            ok, _ = intentar(self, self.api.patch, f"/expansiones/{s['id']}", {"activo": not s["activo"]})
            if ok:
                self._cargar_sets()

    def _borrar_set(self):
        s = self._set()
        if not s:
            return
        if not confirmar(self, "Eliminar set", f"¿Eliminar «{s['nombre']}»?", si="Sí, eliminar", no="No"):
            return
        ok, _ = intentar(self, self.api.delete, f"/expansiones/{s['id']}",
                         conflicto="Este set todavía tiene cartas o productos. Si solo quieres que no se vea, "
                                   "usa «Ocultar».")
        if ok:
            self._cargar_sets()


# ======================================================================= Eventos
def _estado_evento(e: dict) -> tuple:
    """«Pasado» si ya terminó (la página deja de mostrarlo 3 horas después de empezar)."""
    if datetime.fromisoformat(e["inicia"]) < datetime.now() - timedelta(hours=3):
        return ("Pasado", COLOR_SUAVE)
    return _siono(e["activo"])

class PestanaEventos(QWidget):
    def __init__(self, api):
        super().__init__()
        self.api = api
        self.juegos: list[dict] = []
        self.eventos: dict[int, dict] = {}
        capa = QVBoxLayout(self)
        capa.setContentsMargins(0, 8, 0, 0)
        capa.setSpacing(10)
        barra = QHBoxLayout()
        barra.addStretch()
        barra.addWidget(_boton("+ Nuevo evento", self._nuevo, "principal"))
        capa.addLayout(barra)
        self.tabla = crear_tabla(["Juego", "Evento", "Tipo", "Cuándo", "Costo", "En la página"], ancho_flexible=1)
        self.tabla.itemSelectionChanged.connect(self._ajustar)
        self.tabla.itemDoubleClicked.connect(lambda _: self._editar())
        capa.addWidget(self.tabla, 1)
        self.btn_editar = _boton("Editar", self._editar)
        self.btn_visible = _boton("Ocultar de la página", self._alternar)
        self.btn_borrar = _boton("Eliminar", self._borrar, "peligro")
        capa.addLayout(_fila_botones(self.btn_borrar, self.btn_visible, self.btn_editar))
        self._ajustar()

    def actualizar(self):
        ok, juegos = intentar(self, self.api.get, "/admin/juegos")
        if not ok:
            return
        ok, lista = intentar(self, self.api.get, "/admin/eventos")
        if not ok:
            return
        self.juegos = juegos
        nombres = {j["id"]: j["nombre"] for j in juegos}
        self.eventos = {e["id"]: e for e in lista}
        filas = []
        for e in lista:
            dia = QDate.fromString(e["inicia"][:10], "yyyy-MM-dd").toString("dd/MM/yyyy")
            tipo = TIPOS_EVENTO.get(e["tipo"], e["tipo"])
            filas.append([nombres.get(e["juego_id"], ""), e.get("nombre") or tipo, tipo,
                          f"{dia}  {e['inicia'][11:16]}",
                          "" if e.get("precio") is None else ("Gratis" if e["precio"] == 0 else dinero(e["precio"])),
                          _estado_evento(e)])
        llenar_tabla(self.tabla, filas, [e["id"] for e in lista])
        self._ajustar()

    def _actual(self):
        return self.eventos.get(dato_seleccionado(self.tabla))

    def _ajustar(self):
        e = self._actual()
        for b in (self.btn_editar, self.btn_visible, self.btn_borrar):
            b.setEnabled(e is not None)
        self.btn_visible.setText("Mostrar en la página" if e and not e["activo"] else "Ocultar de la página")

    def _nuevo(self):
        d = DialogoEvento(self, self.api, self.juegos)
        if d.exec():
            ok, _ = intentar(self, self.api.post, "/eventos", d.datos())
            if ok:
                self.actualizar()

    def _editar(self):
        e = self._actual()
        if e:
            d = DialogoEvento(self, self.api, self.juegos, e)
            if d.exec():
                ok, _ = intentar(self, self.api.patch, f"/eventos/{e['id']}", d.datos())
                if ok:
                    self.actualizar()

    def _alternar(self):
        e = self._actual()
        if e:
            ok, _ = intentar(self, self.api.patch, f"/eventos/{e['id']}", {"activo": not e["activo"]})
            if ok:
                self.actualizar()

    def _borrar(self):
        e = self._actual()
        if e and confirmar(self, "Eliminar evento", "¿Eliminar este evento?", si="Sí, eliminar", no="No"):
            ok, _ = intentar(self, self.api.delete, f"/eventos/{e['id']}")
            if ok:
                self.actualizar()


# ======================================================================= Pantalla
class PantallaCatalogo(Pantalla):
    titulo = "Catálogo de la tienda"
    subtitulo = "Todo lo que aparece en la página: productos, cartas, eventos, precios e imágenes."

    def __init__(self, api):
        super().__init__(api)
        self.pestanas = QTabWidget()
        self.productos = PestanaProductos(api)
        self.cartas = PestanaCartas(api)
        self.juegos = PestanaJuegosSets(api)
        self.pestanas.addTab(self.productos, "Productos")
        self.pestanas.addTab(self.cartas, "Cartas")
        self.pestanas.addTab(self.juegos, "Juegos y sets")
        self.eventos = PestanaEventos(api)
        self.pestanas.addTab(self.eventos, "Eventos")
        self.pestanas.currentChanged.connect(lambda _: self.pestanas.currentWidget().actualizar())
        self.raiz.addWidget(self.pestanas, 1)

    def actualizar(self):
        self.pestanas.currentWidget().actualizar()
