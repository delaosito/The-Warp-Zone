"""Pantalla «Apartados»: lo que los clientes reservaron desde la página."""
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLineEdit, QPushButton

from panel.pantallas.base import Pantalla
from panel.utiles import (
    COLOR_AVISO, COLOR_OK, COLOR_PELIGRO, ESTADOS_APARTADO, confirmar, crear_tabla, dato_seleccionado,
    dinero, fecha_hora, filtrar_tabla, intentar, llenar_tabla,
)

COLOR_ESTADO = {"pendiente": COLOR_AVISO, "entregado": COLOR_OK, "cancelado": COLOR_PELIGRO}


class PantallaApartados(Pantalla):
    titulo = "Apartados"
    subtitulo = "Lo que tus clientes reservaron desde la página."
    ayuda = (
        "Cuando el cliente llegue a la tienda y pague, selecciónalo en la lista y pulsa «Entregar y cobrar». "
        "Si ya no lo quiere, pulsa «Cancelar apartado»: las piezas regresan al inventario."
    )

    def __init__(self, api):
        super().__init__(api)
        self.apartados: dict[int, dict] = {}

        barra = QHBoxLayout()
        self.filtro = QComboBox()
        self.filtro.addItem("Pendientes", "pendiente")
        self.filtro.addItem("Entregados", "entregado")
        self.filtro.addItem("Cancelados", "cancelado")
        self.filtro.addItem("Todos", None)
        self.filtro.currentIndexChanged.connect(lambda _: self.actualizar())
        self.buscar = QLineEdit()
        self.buscar.setPlaceholderText("Buscar por cliente o producto…")
        self.buscar.setClearButtonEnabled(True)
        self.buscar.textChanged.connect(lambda t: filtrar_tabla(self.tabla, t))
        refrescar = QPushButton("Actualizar")
        refrescar.clicked.connect(self.actualizar)
        barra.addWidget(self.filtro)
        barra.addWidget(self.buscar, 1)
        barra.addWidget(refrescar)
        self.raiz.addLayout(barra)

        self.tabla = crear_tabla(
            ["Fecha", "Cliente", "Contacto", "Producto", "Piezas", "Total a cobrar", "Estado"],
            numericas=(4, 5), ancho_flexible=3,
        )
        self.tabla.itemSelectionChanged.connect(self._ajustar_botones)
        self.raiz.addWidget(self.tabla, 1)

        acciones = QHBoxLayout()
        acciones.addStretch()
        self.btn_cancelar = QPushButton("Cancelar apartado")
        self.btn_cancelar.setObjectName("peligro")
        self.btn_cancelar.clicked.connect(self._cancelar)
        self.btn_entregar = QPushButton("Entregar y cobrar")
        self.btn_entregar.setObjectName("principal")
        self.btn_entregar.clicked.connect(self._entregar)
        acciones.addWidget(self.btn_cancelar)
        acciones.addWidget(self.btn_entregar)
        self.raiz.addLayout(acciones)
        self._ajustar_botones()

    def actualizar(self):
        ok, lista = intentar(self, self.api.get, "/apartados", estado=self.filtro.currentData())
        if not ok:
            return
        self.apartados = {a["id"]: a for a in lista}
        filas = []
        for a in lista:
            total = (a.get("producto_precio") or 0) * a["cantidad"]
            filas.append([
                fecha_hora(a["creado_en"]),
                a.get("cliente_nombre") or "",
                a.get("cliente_telefono") or a.get("cliente_email") or "",
                a.get("producto_nombre") or "",
                a["cantidad"],
                dinero(total),
                (ESTADOS_APARTADO.get(a["estado"], a["estado"]), COLOR_ESTADO.get(a["estado"])),
            ])
        llenar_tabla(self.tabla, filas, [a["id"] for a in lista])
        filtrar_tabla(self.tabla, self.buscar.text())
        self._ajustar_botones()

    def _seleccionado(self) -> dict | None:
        return self.apartados.get(dato_seleccionado(self.tabla))

    def _ajustar_botones(self):
        a = self._seleccionado()
        pendiente = bool(a) and a["estado"] == "pendiente"
        self.btn_entregar.setEnabled(pendiente)
        self.btn_cancelar.setEnabled(pendiente)

    def _entregar(self):
        a = self._seleccionado()
        if not a:
            return
        total = (a.get("producto_precio") or 0) * a["cantidad"]
        if not confirmar(
            self, "Entregar y cobrar",
            f"¿Confirmas que {a['cliente_nombre']} ya pagó {dinero(total)} y se llevó "
            f"{a['cantidad']} × {a['producto_nombre']}?\n\nSe registrará como venta.",
            si="Sí, ya pagó", no="Todavía no",
        ):
            return
        ok, _ = intentar(self, self.api.patch, f"/apartados/{a['id']}/estado", {"estado": "entregado"})
        if ok:
            self.actualizar()

    def _cancelar(self):
        a = self._seleccionado()
        if not a:
            return
        if not confirmar(
            self, "Cancelar apartado",
            f"¿Cancelar el apartado de {a['cliente_nombre']} ({a['cantidad']} × {a['producto_nombre']})?\n\n"
            "Las piezas volverán a estar disponibles.",
            si="Sí, cancelar", no="No",
        ):
            return
        ok, _ = intentar(self, self.api.patch, f"/apartados/{a['id']}/estado", {"estado": "cancelado"})
        if ok:
            self.actualizar()
