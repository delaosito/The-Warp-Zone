# The Warp Zone — Sistema de la tienda

Sistema completo en Python para la tienda de cartas TCG. Resumen de cómo se desarrolló: [DESARROLLO.md](DESARROLLO.md).


| Parte | Qué es | Dónde está |
|---|---|---|
| **API (el "cerebro")** | Base de datos, usuarios con roles, catálogo, apartados y ventas | `main.py`, `models.py`, `schemas.py`, `security.py`, `database.py` |
| **Página pública** | Primero se elige el juego; dentro de cada juego: productos, cartas sueltas, preventas, cuentas y apartados | carpeta `web/` |
| **Panel de escritorio** | Para dueño y empleados: apartados, inventario, ventas, catálogo, empleados | carpeta `panel/` |

La página y el panel no tocan la base de datos directamente: ambos hablan con la API. Por eso todo
queda sincronizado (si el empleado cambia un stock en el panel, la página lo muestra al instante).

## Abrir en Visual Studio Code

1. *Archivo → Abrir carpeta…* y elige la carpeta `tienda_tcg`.
2. Instala la extensión **Python** (VS Code te lo sugiere solo).
3. Abre una terminal (*Terminal → Nueva terminal*) y prepara el entorno:
   ```
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```
   Luego, *Ctrl+Shift+P → Python: Select Interpreter* y elige el que está en `venv`.
4. Crea tu usuario dueño (una sola vez):
   ```
   python crear_usuario.py
   ```
   (Opcional: `python seed.py` carga datos de ejemplo con usuarios `dueno@demo.mx`,
   `empleado@demo.mx` y `cliente@demo.mx`, contraseña `demo12345`. Bórralos antes de abrir la tienda.)

## Encender todo (F5)

En la pestaña **Ejecutar y depurar** (▶ a la izquierda) hay tres opciones:

- **1) Servidor (API + página)**: enciende el sistema. La página queda en http://127.0.0.1:8000
- **2) Panel de escritorio**: abre la aplicación para dueño y empleados.
- **Todo junto**: enciende las dos cosas a la vez.

Sin VS Code, en dos terminales:
```
uvicorn main:app --reload
python iniciar_panel.py
```

## Qué hace cada pantalla del panel

| Pantalla | Quién | Para qué |
|---|---|---|
| Apartados | Empleado y dueño | Ver lo que reservaron los clientes; **Entregar y cobrar** (registra la venta) o **Cancelar** (devuelve las piezas) |
| Inventario | Empleado y dueño | Ajustar cuántas piezas hay (−1, +1 o número exacto) de productos y cartas |
| Venta en mostrador | Empleado y dueño | Registrar ventas de quien llega a la tienda; descuenta el inventario |
| Catálogo de la tienda | Solo dueño | Productos, cartas (artes, condiciones y precios), juegos y sets, con imágenes |
| Empleados | Solo dueño | Dar de alta personal y activar o desactivar accesos |

## Estructura del código

```
main.py              API: todas las rutas (auth, catálogo, apartados, ventas, dueño)
models.py            Tablas de la base de datos
schemas.py           Forma de los datos que entran y salen de la API
security.py          Contraseñas, sesiones y permisos por rol
database.py          Conexión a la base de datos (SQLite)
web/                 Página pública (index.html, styles.css, app.js, assets/)
panel/
  api_client.py      Todo lo que habla con la API (un solo lugar)
  estilos.py         Colores y apariencia
  utiles.py          Tablas, mensajes y formatos que usan todas las pantallas
  dialogos.py        Formularios (nuevo producto, nuevo empleado, etc.)
  ventana_login.py   Inicio de sesión
  ventana_principal.py  Menú lateral y cambio de pantallas
  main.py            Arranque de la aplicación
  pantallas/         Una pantalla por archivo (apartados, inventario, venta, catalogo, usuarios)
test_api.py          Pruebas de la API
test_panel.py        Pruebas del panel (manejan las pantallas contra la API real)
```

## Pruebas

Se ejecutan por separado:
```
python -m pytest test_api.py -q
python -m pytest test_panel.py -q
```

## Cómo funciona el catálogo

- **Juegos primero**: la página abre con los juegos; al elegir uno se ve su página base (preventas, lo más vendido, novedades) y su menú propio. Por eso todo producto necesita un juego.
- **Productos sellados** tienen dos modos independientes, cada uno con su precio y sus piezas: **venta libre** (se compra en tienda) y **preventa** (precio y cupo propios; el cliente aparta y paga al recoger). Puede estar solo en uno o en los dos. El precio del apartado se congela al reservar.
- **Cartas sueltas**: juego → set → carta base → (clic) artes → condición y precio. No hay campo de rareza: el arte (p. ej. «Secret Rare») y la condición ya la distinguen.
- En el panel, Inventario tiene pestañas *Venta libre*, *Preventas* (cupo) y *Cartas sueltas*.
- Si ya tenías `tienda.db`, se actualiza sola al iniciar; las preventas anteriores quedan como solo-preventa.

- **Productos para todos los juegos** (tazas, playeras…): en el formulario de producto deja el juego en «Todos los juegos». Se ven en la página de cualquier juego y solo se venden en venta libre (sin preventa).
- **Eventos**: en Catálogo → Eventos agregas juego, tipo (torneo, liga, draft, prerelease, juego casual), día y hora, y opcionalmente flyer y costo de entrada. Se ven como tarjetas; al tocar una se abre su ficha con el flyer grande. Cada evento sale solo en la página de su juego y desaparece 3 horas después de empezar.
- **Monito** (esquina inferior derecha): responde con lo más vendido, lo más nuevo, preventas, eventos y búsqueda de productos, usando los datos reales de la tienda.

- **Reportes (solo dueño)**: en el panel, *Reportes → Compras* anotas lo que gastas en mercancía (y, si quieres, suma las piezas al inventario). *Reportes semanales* → **Simular fin de semana** calcula la semana actual (lunes a domingo): dinero vendido, piezas vendidas, gastado en compras y **ganancia real = vendido − gastado**. Ejemplos: gastas $1,000 y vendes $1,300 → +$300; vendes $500 → −$500. Si pulsas el botón otra vez en la misma semana, el reporte se actualiza (no se duplica). Más adelante este cierre puede hacerse solo cada domingo.

## Reverso de las cartas, tema claro y fondos

- **Visor 3D de cartas:** en la página, al abrir una carta se puede girar arrastrándola con el mouse (o el dedo en celular); también con las flechas del teclado. En el panel, *Catálogo → Cartas*, cada arte tiene el campo **"Imagen trasera (reverso)"**: con reverso la carta da vueltas completas y hay un botón **"Ver reverso / Ver frente"** (un toque sin arrastrar también la voltea); sin reverso, la carta solo se inclina un poco y regresa de frente.
- **Tema nocturno / claro:** botón arriba a la derecha de la página. La elección se recuerda en ese navegador. Los colores de ambos temas son variables al inicio de `web/styles.css` (`:root` y `:root[data-theme="claro"]`).
- **Fondos:** la página usa `web/assets/fondo.jpg` como fondo general. Cada juego puede tener el suyo: *Catálogo → Juegos y sets → Editar juego → "Fondo de la página"*. Al elegir ese juego, el fondo cambia; si no tiene, se usa el general.
- Una base de datos anterior se actualiza sola al iniciar (agrega las columnas nuevas sin borrar datos).

## Roles

| Rol | Puede |
|---|---|
| Cliente | Ver catálogo, crear cuenta, apartar preventas, cancelar sus apartados |
| Empleado | Todo lo anterior + ajustar stock, ver/cerrar apartados, registrar ventas |
| Dueño | Todo + crear/editar/borrar productos, cartas, precios, imágenes y empleados |

## Antes de publicar en internet

- Define `TIENDA_SECRET` con una clave larga y propia (en `.vscode/launch.json` hay una de ejemplo: cámbiala).
- Limita `TIENDA_CORS` a tu dominio (por defecto acepta cualquiera).
- Usa HTTPS y respalda `tienda.db` y la carpeta `media/` con regularidad.

## Importar cartas Pokémon desde TCGdex

En el panel: **Catálogo → Cartas → TCGdex**. Elige la expansión, marca las cartas (o «Marcar todas»),
opcionalmente sube un reverso genérico y pulsa Importar. El **servidor** descarga cada imagen en calidad alta
(`high.webp`, ~600×825) a su carpeta de medios (`media/tcgdex-<id>.webp`), crea la expansión si no existe y cada carta
con un arte «Normal». Lo ya existente no se duplica; después solo agregas condición, precio y cantidad.

- Solo Pokémon. El servidor necesita internet para hablar con `api.tcgdex.net` y `assets.tcgdex.net`.
- Las imágenes viven en el servidor: las demás computadoras no necesitan copiarlas.
- Las imágenes son de The Pokémon Company; TCGdex no publica licencia de uso comercial.

**Artes de una carta:** al crear o editar un arte hay un botón «Buscar este arte en TCGdex…». Busca por nombre en todas las
expansiones (ya viene con el nombre de la carta), eliges la impresión y el servidor descarga la imagen y rellena el
nombre del arte («Set Base 4», por ejemplo). Así puedes agregar versiones alternas o de otros sets en el mismo proceso.
