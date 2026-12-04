"""Ventana principal: menú lateral a la izquierda y la pantalla elegida a la derecha."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from panel.api_client import Api
from panel.pantallas.apartados import PantallaApartados
from panel.pantallas.catalogo import PantallaCatalogo
from panel.pantallas.inventario import PantallaInventario
from panel.pantallas.reportes import PantallaReportes
from panel.pantallas.usuarios import PantallaEmpleados
from panel.pantallas.venta import PantallaVenta
from panel.utiles import ROLES
from panel.ventana_login import RAIZ

ICONO = RAIZ / "web" / "assets" / "logo-icon.png"

# (texto del botón, clase de la pantalla, ¿solo dueño?)
MENU = [
    ("Apartados", PantallaApartados, False),
    ("Inventario", PantallaInventario, False),
    ("Venta en mostrador", PantallaVenta, False),
    ("Catálogo de la tienda", PantallaCatalogo, True),
    ("Reportes", PantallaReportes, True),
    ("Empleados", PantallaEmpleados, True),
]


class VentanaPrincipal(QWidget):
    cerrar_sesion = Signal()

    def __init__(self, api: Api):
        super().__init__()
        self.api = api
        es_dueno = api.usuario["rol"] == "dueno"
        self.setWindowTitle("The Warp Zone · Panel de la tienda")
        self.resize(1280, 780)
        self.setMinimumSize(1100, 640)

        raiz = QHBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)

        # ---------- menú lateral ----------
        lateral = QFrame()
        lateral.setObjectName("lateral")
        lateral.setFixedWidth(240)
        capa = QVBoxLayout(lateral)
        capa.setContentsMargins(16, 20, 16, 16)
        capa.setSpacing(4)

        marca = QHBoxLayout()
        if ICONO.exists():
            icono = QLabel()
            icono.setPixmap(QPixmap(str(ICONO)).scaledToHeight(34, Qt.SmoothTransformation))
            marca.addWidget(icono)
        nombre = QLabel("THE WARP\nZONE")
        nombre.setObjectName("marca")
        nombre.setStyleSheet("color: #f5f5f6;")
        marca.addWidget(nombre)
        marca.addStretch()
        capa.addLayout(marca)
        capa.addSpacing(22)

        self.pila = QStackedWidget()
        self.pantallas: list = []
        self.grupo = QButtonGroup(self)
        self.grupo.setExclusive(True)
        for i, (texto, clase, solo_dueno) in enumerate(MENU):
            if solo_dueno and not es_dueno:
                continue
            pantalla = clase(api)
            idx = self.pila.addWidget(pantalla)
            self.pantallas.append(pantalla)
            boton = QPushButton(texto)
            boton.setObjectName("menu")
            boton.setCheckable(True)
            boton.setCursor(Qt.PointingHandCursor)
            self.grupo.addButton(boton, idx)
            capa.addWidget(boton)
        self.grupo.idClicked.connect(self._mostrar)

        capa.addStretch()
        quien = QLabel(f"{api.usuario['nombre']}\n{ROLES.get(api.usuario['rol'], '')}")
        quien.setWordWrap(True)
        capa.addWidget(quien)
        capa.addSpacing(6)
        salir = QPushButton("Cerrar sesión")
        salir.setObjectName("salir")
        salir.clicked.connect(self.cerrar_sesion.emit)
        capa.addWidget(salir)

        raiz.addWidget(lateral)
        raiz.addWidget(self.pila, 1)

        primero = self.grupo.button(0)
        primero.setChecked(True)
        self._mostrar(0)

    def _mostrar(self, indice: int):
        self.pila.setCurrentIndex(indice)
        self.pantallas[indice].actualizar()
