"""Ventana de inicio de sesión del panel."""
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QApplication, QFrame, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from panel.api_client import URL_POR_DEFECTO, Api, ApiError

RAIZ = Path(__file__).resolve().parent.parent
LOGO = RAIZ / "web" / "assets" / "logo-full.png"


class VentanaLogin(QWidget):
    sesion_iniciada = Signal(object)  # envía el objeto Api ya autenticado

    def __init__(self):
        super().__init__()
        self.setWindowTitle("The Warp Zone · Panel de la tienda")
        self.resize(520, 680)
        self.ajustes = QSettings("TheWarpZone", "Panel")

        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(40, 30, 40, 30)
        raiz.addStretch()

        if LOGO.exists():
            logo = QLabel()
            logo.setAlignment(Qt.AlignCenter)
            logo.setPixmap(QPixmap(str(LOGO)).scaledToWidth(190, Qt.SmoothTransformation))
            raiz.addWidget(logo)
            raiz.addSpacing(16)

        titulo = QLabel("Panel de la tienda")
        titulo.setObjectName("titulo")
        titulo.setAlignment(Qt.AlignCenter)
        raiz.addWidget(titulo)
        sub = QLabel("Inicia sesión con tu correo y contraseña")
        sub.setObjectName("subtitulo")
        sub.setAlignment(Qt.AlignCenter)
        raiz.addWidget(sub)
        raiz.addSpacing(18)

        tarjeta = QFrame()
        tarjeta.setStyleSheet("QFrame#tarjeta { background: #151517; border: 1px solid #2b2b30; border-radius: 16px; }"
                              "QFrame#tarjeta QLabel { color: #f5f5f6; font-weight: 600; }")
        tarjeta.setObjectName("tarjeta")
        capa = QVBoxLayout(tarjeta)
        capa.setContentsMargins(26, 24, 26, 24)
        capa.setSpacing(8)

        capa.addWidget(QLabel("Correo"))
        self.correo = QLineEdit(self.ajustes.value("correo", ""))
        self.correo.setPlaceholderText("tu@correo.com")
        capa.addWidget(self.correo)
        capa.addSpacing(6)
        capa.addWidget(QLabel("Contraseña"))
        self.contrasena = QLineEdit()
        self.contrasena.setEchoMode(QLineEdit.Password)
        self.contrasena.setPlaceholderText("Tu contraseña")
        capa.addWidget(self.contrasena)

        self.error = QLabel("")
        self.error.setObjectName("error")
        self.error.setWordWrap(True)
        capa.addWidget(self.error)

        self.boton = QPushButton("Entrar")
        self.boton.setObjectName("principal")
        self.boton.setMinimumHeight(44)
        self.boton.setDefault(True)
        self.boton.clicked.connect(self._entrar)
        capa.addWidget(self.boton)
        raiz.addWidget(tarjeta)

        # Dirección del servidor: oculta por defecto, solo se toca si el sistema está en otra computadora
        self.enlace = QPushButton("Cambiar dirección del servidor")
        self.enlace.setFlat(True)
        self.enlace.setStyleSheet("border: none; color: #a3a3ab; background: transparent; text-decoration: underline;")
        self.enlace.setCursor(Qt.PointingHandCursor)
        self.enlace.clicked.connect(self._mostrar_url)
        raiz.addWidget(self.enlace, 0, Qt.AlignCenter)
        self.url = QLineEdit(self.ajustes.value("url", URL_POR_DEFECTO))
        self.url.setVisible(False)
        raiz.addWidget(self.url)
        raiz.addStretch()

        self.correo.returnPressed.connect(self.contrasena.setFocus)
        self.contrasena.returnPressed.connect(self._entrar)
        (self.contrasena if self.correo.text() else self.correo).setFocus()

    def _mostrar_url(self):
        self.url.setVisible(True)
        self.enlace.setVisible(False)

    def _entrar(self):
        correo = self.correo.text().strip()
        if not correo or not self.contrasena.text():
            self.error.setText("Escribe tu correo y tu contraseña.")
            return
        self.error.setText("")
        self.boton.setEnabled(False)
        self.boton.setText("Entrando…")
        QApplication.setOverrideCursor(Qt.WaitCursor)
        api = Api(self.url.text().strip() or URL_POR_DEFECTO)
        try:
            usuario = api.iniciar_sesion(correo, self.contrasena.text())
        except ApiError as e:
            self.error.setText("Correo o contraseña incorrectos." if e.status == 401 else e.mensaje)
            return
        finally:
            QApplication.restoreOverrideCursor()
            self.boton.setEnabled(True)
            self.boton.setText("Entrar")

        if usuario["rol"] not in ("empleado", "dueno"):
            self.error.setText("Este panel es solo para el personal de la tienda.")
            return
        self.ajustes.setValue("correo", correo)
        self.ajustes.setValue("url", api.url)
        self.contrasena.clear()
        self.sesion_iniciada.emit(api)
