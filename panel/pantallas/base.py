"""Molde común de todas las pantallas: título, texto de ayuda y un área de contenido."""
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from panel.api_client import Api


class Pantalla(QWidget):
    titulo = ""
    subtitulo = ""
    ayuda = ""

    def __init__(self, api: Api):
        super().__init__()
        self.api = api
        self.raiz = QVBoxLayout(self)
        self.raiz.setContentsMargins(28, 24, 28, 24)
        self.raiz.setSpacing(12)

        if self.titulo:
            t = QLabel(self.titulo)
            t.setObjectName("titulo")
            self.raiz.addWidget(t)
        if self.subtitulo:
            s = QLabel(self.subtitulo)
            s.setObjectName("subtitulo")
            s.setWordWrap(True)
            self.raiz.addWidget(s)
        if self.ayuda:
            a = QLabel(self.ayuda)
            a.setObjectName("ayuda")
            a.setWordWrap(True)
            self.raiz.addWidget(a)

    def actualizar(self):
        """Se llama cada vez que la pantalla se muestra. Cada pantalla recarga sus datos."""
