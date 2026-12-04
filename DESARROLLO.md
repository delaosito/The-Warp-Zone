# Resumen del desarrollo — The Warp Zone

**Autor:** Miguel Angel de la O Ruvalcaba · Ingeniería en Sistemas Computacionales, Universidad Autónoma de la Laguna (UAL)

Sistema para una tienda real de juegos de cartas coleccionables (Pokémon, Yu-Gi-Oh!, One Piece, Palworld) y mercancía. Nació como proyecto escolar y se construyó para usarse en la tienda.

## Objetivo
Que la tienda administre su inventario, apartados y ventas desde una aplicación de escritorio, y que los clientes consulten el catálogo y aparten productos desde una página web, con todo sincronizado en tiempo real.

## Arquitectura
Tres partes que se comunican por una sola API; la página y el panel nunca tocan la base de datos directamente:

| Parte | Tecnología |
|---|---|
| API y base de datos | Python, FastAPI, SQLAlchemy 2.0, SQLite |
| Página pública | HTML, CSS y JavaScript sin frameworks (SPA con rutas por hash) |
| Panel de escritorio | Python con PySide6 (Qt) |
| Asistente «Monito» | Módulo propio incluido en la página |

Seguridad: sesiones con JWT, contraseñas con PBKDF2, tres roles (cliente, empleado, dueño) y permisos verificados en el servidor.

## Etapas del desarrollo
1. **Base:** modelo de datos (juegos, expansiones, cartas, versiones o «artes», condiciones y precios, productos, apartados, ventas, usuarios) y API con roles.
2. **Página pública:** elección de juego, catálogo de productos, cartas sueltas, preventas, cuentas de cliente y apartados.
3. **Panel de escritorio:** apartados, inventario, venta en mostrador, catálogo, empleados y reportes.
4. **Finanzas:** corte y reporte semanal de ventas.
5. **Mejoras de uso:** ventanas con desplazamiento para pantallas chicas y botones adaptados a distintos tamaños.
6. **Cartas:** imagen trasera, visor 3D que gira la carta con el mouse y esquinas redondeadas como las reales.
7. **Apariencia:** tema claro y nocturno y fondo configurable por juego.
8. **Integración con TCGdex:** importación de expansiones y cartas de Pokémon con su imagen en alta calidad, y búsqueda de artes alternos.
9. **Despliegue:** scripts para instalarlo en un servidor Ubuntu (VPS) con HTTPS, de modo que los empleados lo usen desde cualquier red.
10. **Pruebas:** 22 pruebas automáticas de la API y 18 del panel (`pytest`), y verificación visual de la página.

## Decisiones técnicas
- **SQLite** por simplicidad y porque un archivo es fácil de respaldar; las migraciones son idempotentes (`migrar()`).
- **Una sola API** para que web y panel siempre muestren los mismos datos.
- **Imágenes guardadas en el servidor**, no en cada computadora; los clientes solo necesitan Python y el panel.
- **Tema claro/oscuro** con variables CSS, y **visor 3D** con transformaciones CSS (sin librerías).
- **TCGdex aislado en un módulo** (`tcgdex.py`) para poder probarlo sin internet y limitar de dónde se descargan imágenes.

## Cómo ejecutarlo
Ver [README.md](README.md). Para publicarlo en un servidor, ver [DESPLIEGUE.md](DESPLIEGUE.md).

## Notas
- Las imágenes de cartas importadas de TCGdex pertenecen a The Pokémon Company; TCGdex no publica una licencia de uso comercial.
- `seed.py` crea usuarios de demostración con contraseña conocida: no usarlo en un servidor real.
