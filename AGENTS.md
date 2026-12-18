---
description: Reglas obligatorias de arquitectura, integración con GitHub Releases y protocolo de actualización para IngTransportes Hub.
---

# Reglas Obligatorias de Arquitectura y Actualización — IngTransportes Hub

Este archivo define la estructura **mandatoria** del proyecto **IngTransportes Hub**. Cualquier agente o desarrollador que cree nuevas aplicaciones, modifique el lanzador o prepare futuras versiones debe respetar estas reglas sin excepción.

---

## 1. Configuración Obligatoria de GitHub

Todo el sistema de distribución y actualización está vinculado a este repositorio:

- **Repositorio:** `https://github.com/larrysanchezca-ship-it/ingtransportes-hub`
- **Rama principal:** `main`
- **URL Raw del manifiesto:** `https://raw.githubusercontent.com/larrysanchezca-ship-it/ingtransportes-hub/main/manifest.json`
- **URL base de Releases:** `https://github.com/larrysanchezca-ship-it/ingtransportes-hub/releases/download/`
- **Formato obligatorio de URL de descarga de cada paquete:**
  `https://github.com/larrysanchezca-ship-it/ingtransportes-hub/releases/download/<tag>/<app_id>_v<version>.zip`

---

## 2. Restricciones Técnicas Mandatorias

1. **Cero dependencias externas:** Usar **exclusivamente** la biblioteca estándar de Python 3 y `tkinter` nativo. Prohibido agregar `pip`, `requests`, `Pillow` o paquetes de terceros.
2. **Módulos estándar requeridos:** `urllib.request`, `json`, `hashlib`, `zipfile`, `shutil`, `subprocess`, `threading`, `time`, `argparse`, `pathlib`.
3. **Multiplataforma:** Todas las rutas deben construirse con `pathlib.Path` y las aplicaciones deben lanzarse con `[sys.executable, str(entry_path)]`.
4. **Concurrencia segura en Tkinter:** Toda consulta HTTP y descarga debe ejecutarse en `threading.Thread(..., daemon=True)` y actualizar la UI únicamente mediante `root.after(...)` protegido contra el cierre de ventana.
5. **Anti-caché y User-Agent:** Toda petición a `MANIFEST_URL` debe anexar `?t=<timestamp>` (o `&t=<timestamp>`) y enviar un encabezado `User-Agent` válido.
6. **Tolerancia a fallos (Modo Offline):** Si GitHub no responde o no hay internet, `launcher.py` nunca debe cerrarse con error; debe pasar a estado *Sin conexión* y permitir abrir las aplicaciones ya registradas en `local_state.json`.

---

## 3. Estructura de Archivos Obligatoria

```text
├── AGENTS.md              # Este contrato obligatorio (cargado automáticamente)
├── apps_src/              # Código fuente de todas las mini-aplicaciones
│   ├── notepad_app.py     # id: "notepad" -> IngTransportes Notes
│   └── paint_app.py       # id: "paint"   -> IngTransportes Paint
├── build_release.py       # Empaquetador inteligente y generador de manifest.json
├── launcher.py            # Lanzador "IngTransportes Hub" con auto-actualización
├── manifest.json          # Manifiesto oficial en la raíz (versionado en main)
├── .gitignore             # Ignora dist/, installed/, local_state.json, __pycache__/
└── README.md              # Guía de uso y publicación
```

### Reglas para `dist/`, `installed/` y `local_state.json`
- **Nunca** hacer commit de `dist/`, `installed/`, `local_state.json`, `__pycache__/` ni `*.pyc` (deben permanecer en `.gitignore`).
- **Siempre** mantener `manifest.json` en la raíz del repositorio y subirlo a la rama `main` tras cada release.

---

## 4. Contrato Obligatorio para Nuevas Aplicaciones en `apps_src/`

Toda aplicación nueva o existente dentro de `apps_src/` **debe**:

1. Nombrarse como `apps_src/<app_id>_app.py` (y, si requiere nombre/descripción personalizados, registrarse en `APP_CATALOG` dentro de `build_release.py`).
2. Declarar en sus primeras líneas la constante de nivel superior con formato SemVer (`MAJOR.MINOR.PATCH`):
   ```python
   APP_VERSION = "1.0.0"
   ```
3. Mostrar `APP_VERSION` de manera visible en el título de la ventana y en una barra o etiqueta de estado dentro de la interfaz para validar visualmente cada actualización.
4. Ser ejecutable de forma independiente mediante `if __name__ == "__main__": main()` sin depender de módulos externos a su propio archivo (o al paquete contenido dentro de su `.zip`).

---

## 5. Contrato del Sistema de Empaquetado (`build_release.py`)

1. Aceptar `--tag <tag>` (por ejemplo `--tag v1.1.0`; por defecto `v1.0.0`).
2. Extraer `APP_VERSION` de cada script en `apps_src/` usando `ast`.
3. **Actualización incremental inteligente de `manifest.json`:**
   - Si `manifest.json` ya existe y una app **no cambió** de `version`, debe **conservar su `url` y `sha256` anteriores** para no romper enlaces de Releases previos.
   - Si una app es **nueva** o su `version` **cambió**, debe generar `dist/<app_id>_v<version>.zip`, calcular su `sha256` y asignar la URL `https://github.com/larrysanchezca-ship-it/ingtransportes-hub/releases/download/<tag>/<app_id>_v<version>.zip`.
4. Imprimir al finalizar la lista exacta de archivos `.zip` de `dist/` que deben subirse al Release `<tag>` en GitHub y recordar el push de `manifest.json` a `main`.

---

## 6. Contrato del Lanzador y Flujo de Actualización (`launcher.py`)

1. Mantener al inicio del archivo las constantes configurables:
   - `MANIFEST_URL = "https://raw.githubusercontent.com/larrysanchezca-ship-it/ingtransportes-hub/main/manifest.json"`
   - `LOCAL_TEST_MODE = False` (en `True`, lee `manifest.json` local y copia los `.zip` desde `dist/` para pruebas sin subir a GitHub).
2. Comparar versiones mediante tuplas numéricas semánticas `(major, minor, patch)`.
3. Flujo obligatorio de instalación/actualización segura:
   - Descargar por bloques en `installed/_tmp/` actualizando la barra de progreso determinista.
   - Verificar el hash `sha256` contra `manifest.json`; si no coincide, eliminar el temporal y abortar sin tocar la instalación previa.
   - Extraer en carpeta temporal validando rutas (protección contra *Zip Slip*), verificar la existencia del `entry_point`, reemplazar limpiamente `installed/<app_id>/` y actualizar `local_state.json`.
4. Lanzar cada aplicación instalada como proceso independiente con `subprocess.Popen([sys.executable, str(entry_path)], cwd=str(app_dir))`.

---

## 7. Protocolo Obligatorio para Publicar una Nueva Versión

1. Modificar el código fuente en `apps_src/` e incrementar `APP_VERSION` **solo** en las apps que cambiaron.
2. Ejecutar:
   ```bash
   python build_release.py --tag vX.Y.Z
   ```
3. Crear el Release `vX.Y.Z` en `https://github.com/larrysanchezca-ship-it/ingtransportes-hub/releases` y adjuntar **únicamente** los `.zip` de `dist/` listados por `build_release.py`.
4. Hacer commit y push de los cambios en `apps_src/` y `manifest.json` a la rama `main`:
   ```bash
   git add apps_src/ manifest.json
   git commit -m "Release vX.Y.Z"
   git push origin main
   ```
