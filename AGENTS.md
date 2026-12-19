---
description: Reglas obligatorias de arquitectura, diseño visual estilo ArtCraft, iconos, GitHub Releases y protocolo de actualización para IngTransportes Hub.
---

# Reglas Obligatorias de Arquitectura y Actualización — IngTransportes Hub

Este archivo define la estructura **mandatoria** del proyecto **IngTransportes Hub**. Cualquier agente o desarrollador que cree nuevas aplicaciones, agregue iconos, modifique el lanzador o prepare futuras versiones debe respetar estas reglas sin excepción.

---

## 1. Configuración Obligatoria de GitHub

Todo el sistema de distribución y actualización está vinculado a este repositorio:

- **Repositorio:** `https://github.com/larrysanchezca-ship-it/ingtransportes-hub`
- **Rama principal:** `main`
- **URL Raw del manifiesto:** `https://raw.githubusercontent.com/larrysanchezca-ship-it/ingtransportes-hub/main/manifest.json`
- **URL Raw base de iconos:** `https://raw.githubusercontent.com/larrysanchezca-ship-it/ingtransportes-hub/main/assets/icons/`
- **URL base de Releases:** `https://github.com/larrysanchezca-ship-it/ingtransportes-hub/releases/download/`
- **Formato obligatorio de URL de descarga de cada paquete:**
  `https://github.com/larrysanchezca-ship-it/ingtransportes-hub/releases/download/<tag>/<app_id>_v<version>.zip`

---

## 2. Restricciones Técnicas Mandatorias

1. **Cero dependencias externas:** Usar **exclusivamente** la biblioteca estándar de Python 3 y `tkinter` nativo (Tk 8.6+ con soporte PNG nativo vía `tk.PhotoImage`). Prohibido agregar `pip`, `requests`, `Pillow` o paquetes de terceros.
2. **Módulos estándar requeridos:** `urllib.request`, `json`, `hashlib`, `zipfile`, `shutil`, `subprocess`, `threading`, `time`, `argparse`, `pathlib`, `webbrowser`.
3. **Multiplataforma:** Todas las rutas deben construirse con `pathlib.Path` y las aplicaciones deben lanzarse con `[sys.executable, str(entry_path)]`.
4. **Concurrencia segura en Tkinter:** Toda consulta HTTP y descarga (manifiesto, iconos, paquetes `.zip`) debe ejecutarse en `threading.Thread(..., daemon=True)` y actualizar la UI únicamente mediante `root.after(...)` protegido contra el cierre de ventana (`_safe_ui`).
5. **Anti-caché y User-Agent:** Toda consulta a `manifest.json` debe anexar `?t=<timestamp>` (o `&t=<timestamp>`) y enviar un encabezado `User-Agent` válido. Si `MANIFEST_URL` apunta a `raw.githubusercontent.com`, el lanzador debe consultar primero `api.github.com/repos/<owner>/<repo>/contents/<path>?ref=<branch>` para evitar el caché de 5 minutos del CDN, manteniendo `raw.githubusercontent.com` como respaldo.
6. **Tolerancia a fallos (Modo Offline):** Si GitHub no responde o no hay internet, `launcher.py` nunca debe cerrarse con error; debe pasar a estado *Sin conexión* y permitir abrir las aplicaciones ya registradas en `local_state.json`.

---

## 3. Estructura de Archivos Obligatoria

```text
├── AGENTS.md                  # Este contrato obligatorio (cargado automáticamente)
├── apps_src/                  # Código fuente de todas las mini-aplicaciones
│   ├── notepad_app.py         # id: "notepad"    (01) -> IngTransportes Notes
│   ├── paint_app.py           # id: "paint"      (02) -> IngTransportes Paint
│   ├── calculator_app.py      # id: "calculator" (03) -> IngTransportes Calculator
│   └── cad_app.py             # id: "cad"        (04) -> IngTransportes CAD
├── assets/
│   └── icons/                 # Iconos PNG 64x64 de cada app (versionados en main)
│       ├── notepad.png
│       ├── paint.png
│       ├── calculator.png
│       └── cad.png
├── build_release.py           # Empaquetador inteligente + inclusión de iconos + manifest.json
├── launcher.py                # Lanzador "IngTransportes Hub" estilo ArtCraft
├── manifest.json              # Manifiesto oficial en la raíz (versionado en main)
├── .gitignore                 # Ignora dist/, installed/, local_state.json, __pycache__/
└── README.md                  # Guía de uso y publicación
```

### Reglas para `dist/`, `installed/`, `local_state.json` y `assets/icons/`
- **Nunca** hacer commit de `dist/`, `installed/`, `local_state.json`, `__pycache__/` ni `*.pyc` (deben permanecer en `.gitignore`).
- **Siempre** versionar `manifest.json`, `apps_src/` y `assets/icons/*.png` en la rama `main`.
- El icono de cada app vive en `assets/icons/<app_id>.png` **y** `build_release.py` lo empaqueta automáticamente dentro de `dist/<app_id>_v<version>.zip` para que viaje junto con el programa.

---

## 4. Contrato Obligatorio para Nuevas Aplicaciones en `apps_src/`

Toda aplicación nueva o existente dentro de `apps_src/` **debe**:

1. Nombrarse como `apps_src/<app_id>_app.py` y registrarse en `APP_CATALOG` dentro de `build_release.py` con:
   - `id`: identificador corto (`notepad`, `paint`, `calculator`, `cad`, ...)
   - `order`: número entero de orden en la suite (`1`, `2`, `3`, ... mostrado como `01`, `02`, `03`, ...)
   - `name`: nombre completo (`IngTransportes <Nombre>`)
   - `short_name`: nombre corto en color de acento (`<Nombre>`)
   - `accent`: color hexadecimal de acento para insignia numérica y título bicolor
   - `description`: descripción concisa en 1 línea (máx. ~55 caracteres)
2. Incluir su icono PNG cuadrado de `64×64` px en `assets/icons/<app_id>.png` (bordes redondeados, color coherente con `accent`).
3. Declarar en sus primeras líneas la constante de nivel superior con formato SemVer (`MAJOR.MINOR.PATCH`):
   ```python
   APP_VERSION = "1.0.0"
   ```
4. Mostrar `APP_VERSION` de manera visible en el título de la ventana y en una barra o etiqueta de estado dentro de la interfaz para validar visualmente cada actualización.
5. Ser ejecutable de forma independiente mediante `if __name__ == "__main__": main()` sin depender de módulos externos a su propio archivo (o al paquete contenido dentro de su `.zip`).

---

## 5. Contrato del Sistema de Empaquetado (`build_release.py`)

1. Aceptar `--tag <tag>` (por ejemplo `--tag v1.5.0`; por defecto `v1.0.0`).
2. Extraer `APP_VERSION` de cada script en `apps_src/` usando `ast`.
3. Incluir en `manifest.json` (`schema_version: 2`) por cada app: `id`, `order`, `name`, `short_name`, `accent`, `description`, `version`, `released_at`, `entry_point`, `zip_filename`, `url`, `sha256`, `size_bytes`, y si existe el PNG: `icon` y `icon_url`.
4. **Actualización incremental inteligente de `manifest.json`:**
   - Si `manifest.json` ya existe y una app **no cambió** de `version`, debe **conservar su `url`, `sha256` y `released_at` anteriores** para no romper enlaces de Releases previos.
   - Si una app es **nueva** o su `version` **cambió**, debe generar `dist/<app_id>_v<version>.zip` (incluyendo `assets/icons/<app_id>.png` si existe), calcular su `sha256` y asignar la URL `https://github.com/larrysanchezca-ship-it/ingtransportes-hub/releases/download/<tag>/<app_id>_v<version>.zip`.
5. Imprimir al finalizar la lista exacta de archivos `.zip` de `dist/` que deben subirse al Release `<tag>` en GitHub y recordar el push de `manifest.json` y `assets/icons/` a `main`.

---

## 6. Contrato Visual y Funcional del Lanzador (`launcher.py`) — Estilo ArtCraft

1. **Estética obligatoria:** Tema oscuro plano de alto contraste inspirado en ArtCraft:
   - Fondo `#0A0C10`, tarjetas `#0F1218`, bordes finos `#22262E` (`1px`), tipografía limpia sin sombras difusas.
   - Botones primarios de alto contraste (blanco `#FFFFFF` con texto `#0A0C10`) y botón auxiliar `...` para menú contextual (*Desinstalar*, *Abrir carpeta*, *Ver en GitHub*).
2. **Cabecera superior:** Marca `INGTRANSPORTES` + píldora `HUB` + subtítulo `INGTRANSPORTES APP SUITE`, conmutador `CUADRÍCULA | TABLA`, botón `GITHUB ↗` y botón de recarga `↻`.
3. **Barra de filtros y controles:**
   - Pestañas con contadores dinámicos: `TODAS N`, `INSTALADAS N`, `ACTUALIZACIONES N`, `NO INSTALADAS N`.
   - Selector `ORDENAR` (*Orden de la suite*, *Nombre A-Z*, *Actualizaciones primero*).
   - Buscador en tiempo real (`Buscar aplicaciones`).
   - Botón masivo `ACTUALIZAR N APLICACIÓN(ES)` cuando existan actualizaciones pendientes.
4. **Tarjetas en `CUADRÍCULA` (responsiva) y filas en `TABLA`:**
   - Insignia numérica con color `accent` (`01`, `02`, ...) + enlace `GITHUB ↗`.
   - Icono PNG `64×64` (con descarga automática en caché `installed/_icons_cache/` si falta localmente, y fallback con iniciales).
   - Título bicolor (`IngTransportes` en blanco + `short_name` en `accent`) y descripción breve.
   - Etiqueta de estado (`DISPONIBLE PARA INSTALAR`, `AL DÍA`, `ACTUALIZACIÓN DISPONIBLE`, `INSTALANDO...`).
   - Línea de versión y fecha (`released_at`).
   - Botones dinámicos por comparación SemVer: `INSTALAR`, `ABRIR`, o `ACTUALIZAR A vX.Y.Z` + `ABRIR`.
5. **Constantes configurables al inicio:**
   - `MANIFEST_URL = "https://raw.githubusercontent.com/larrysanchezca-ship-it/ingtransportes-hub/main/manifest.json"`
   - `LOCAL_TEST_MODE = False`
6. **Instalación/actualización segura:**
   - Descarga por bloques en `installed/_tmp/` actualizando la barra de progreso.
   - Verifica `sha256` contra `manifest.json`; si falla, elimina el temporal y aborta.
   - Extrae con protección contra *Zip Slip*, verifica `entry_point`, reemplaza limpiamente `installed/<app_id>/` (quedando el icono junto al ejecutable) y actualiza `local_state.json`.
   - Lanza cada app con `subprocess.Popen([sys.executable, str(entry_path)], cwd=str(app_dir))`.

---

## 7. Protocolo Obligatorio para Publicar una Nueva Versión

1. Modificar el código fuente en `apps_src/` e incrementar `APP_VERSION` **solo** en las apps que cambiaron (si es app nueva, añadir también `assets/icons/<app_id>.png` y su entrada en `APP_CATALOG`).
2. Ejecutar:
   ```bash
   python build_release.py --tag vX.Y.Z
   ```
3. Crear el Release `vX.Y.Z` en `https://github.com/larrysanchezca-ship-it/ingtransportes-hub/releases` (o `gh release create vX.Y.Z dist/<zip>`) adjuntando **únicamente** los `.zip` listados por `build_release.py`.
4. Hacer commit y push de `apps_src/`, `assets/icons/`, `build_release.py` (si cambió) y `manifest.json` a la rama `main`:
   ```bash
   git add apps_src/ assets/icons/ build_release.py manifest.json
   git commit -m "Release vX.Y.Z"
   git push origin main
   ```
