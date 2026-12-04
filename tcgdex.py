"""Acceso a TCGdex (https://tcgdex.dev), una base de datos abierta de cartas Pokémon.

Solo este archivo habla con internet; el resto del sistema lo llama como funciones normales,
y las pruebas lo reemplazan por datos de ejemplo.
"""
import httpx

API = "https://api.tcgdex.net/v2"
HOST_IMAGENES = "assets.tcgdex.net"
IDIOMA = "es"


class TcgdexError(Exception):
    pass


def _pedir(ruta: str, params: dict | None = None):
    try:
        r = httpx.get(f"{API}/{IDIOMA}{ruta}", params=params, timeout=20, follow_redirects=True)
    except httpx.HTTPError:
        raise TcgdexError("No se pudo conectar con TCGdex. Revisa la conexión a internet del servidor.")
    if r.status_code == 404:
        raise TcgdexError("TCGdex no tiene esa expansión o carta.")
    if r.status_code != 200:
        raise TcgdexError("TCGdex respondió con un error. Inténtalo más tarde.")
    return r.json()


def listar_sets() -> list[dict]:
    return _pedir("/sets")


def detalle_set(set_id: str) -> dict:
    return _pedir(f"/sets/{set_id}")


def buscar_cartas(nombre: str) -> list[dict]:
    return _pedir("/cards", {"name": nombre})


def detalle_carta(card_id: str) -> dict:
    return _pedir(f"/cards/{card_id}")


def descargar_imagen(base: str) -> bytes:
    """Baja la imagen en calidad alta (webp). Solo acepta direcciones de assets.tcgdex.net."""
    if not base.startswith(f"https://{HOST_IMAGENES}/"):
        raise TcgdexError("Dirección de imagen no permitida.")
    try:
        r = httpx.get(f"{base}/high.webp", timeout=30, follow_redirects=False)
    except httpx.HTTPError:
        raise TcgdexError("No se pudo descargar la imagen.")
    if r.status_code != 200:
        raise TcgdexError("La carta no tiene imagen en TCGdex.")
    return r.content
