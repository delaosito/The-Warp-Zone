"""Comunicación con la API de la tienda.

Todo el panel habla con el servidor a través de esta clase, así el resto del código
no se preocupa por URLs, tokens ni errores técnicos: solo llama a get/post/patch/delete.
"""
from pathlib import Path

import httpx

URL_POR_DEFECTO = "http://127.0.0.1:8000"


class ApiError(Exception):
    """Error con un mensaje ya escrito en español sencillo, listo para mostrarse."""

    def __init__(self, mensaje: str, status: int | None = None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.status = status


class SesionExpirada(ApiError):
    """El servidor ya no reconoce la sesión (pasaron las 12 horas o se reinició)."""


def _mensaje_de_error(respuesta: httpx.Response) -> str:
    try:
        detalle = respuesta.json().get("detail")
    except ValueError:
        detalle = None
    if isinstance(detalle, str):
        return detalle
    if isinstance(detalle, list) and detalle:
        campo = str((detalle[0].get("loc") or ["dato"])[-1])
        return f"Revisa el dato «{campo}»: no es válido."
    if respuesta.status_code >= 500:
        return "El servidor tuvo un problema. Inténtalo de nuevo en un momento."
    return "No se pudo completar la acción."


class Api:
    def __init__(self, url: str = URL_POR_DEFECTO):
        self.url = url.rstrip("/")
        self.token: str | None = None
        self.usuario: dict | None = None
        self._cliente = httpx.Client(timeout=40)

    # ---------- base ----------
    def _pedir(self, metodo: str, ruta: str, **kwargs):
        cabeceras = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        try:
            r = self._cliente.request(metodo, self.url + ruta, headers=cabeceras, **kwargs)
        except httpx.ConnectError:
            raise ApiError(
                "No se pudo conectar con el sistema. Revisa que el servidor esté encendido "
                f"({self.url})."
            )
        except httpx.TimeoutException:
            raise ApiError("El sistema tardó demasiado en responder. Inténtalo de nuevo.")
        except httpx.HTTPError:
            raise ApiError("Hubo un problema de conexión con el sistema.")
        if r.status_code == 401 and self.token:
            raise SesionExpirada("Tu sesión expiró. Vuelve a iniciar sesión.", 401)
        if r.status_code >= 400:
            raise ApiError(_mensaje_de_error(r), r.status_code)
        return None if r.status_code == 204 else r.json()

    def get(self, ruta: str, **params):
        params = {k: v for k, v in params.items() if v is not None}
        return self._pedir("GET", ruta, params=params)

    def post(self, ruta: str, datos: dict | None = None):
        return self._pedir("POST", ruta, json=datos)

    def patch(self, ruta: str, datos: dict | None = None, **params):
        return self._pedir("PATCH", ruta, json=datos, params=params or None)

    def delete(self, ruta: str):
        return self._pedir("DELETE", ruta)

    # ---------- sesión ----------
    def iniciar_sesion(self, correo: str, contrasena: str) -> dict:
        datos = self._pedir("POST", "/auth/login", json={"email": correo, "password": contrasena})
        self.token = datos["token"]
        self.usuario = datos["usuario"]
        return self.usuario

    def cerrar_sesion(self):
        self.token = None
        self.usuario = None

    # ---------- imágenes ----------
    def subir_imagen(self, ruta_local: str) -> str:
        """Sube un archivo de imagen y devuelve su URL (por ejemplo /media/abc.png)."""
        archivo = Path(ruta_local)
        with archivo.open("rb") as f:
            datos = self._pedir("POST", "/imagenes", files={"archivo": (archivo.name, f)})
        return datos["url"]

    def descargar(self, ruta: str) -> bytes | None:
        """Descarga una imagen del servidor para mostrarla; si falla devuelve None."""
        try:
            r = self._cliente.get(self.url + ruta)
            return r.content if r.status_code == 200 else None
        except httpx.HTTPError:
            return None
