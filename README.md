# IngTransportes Hub

Lanzador modular de aplicaciones en Python 3 y Tkinter, inspirado en ArtCraft, con instalación, verificación SHA-256 y actualización automática desde GitHub Releases.

Usa **exclusivamente la biblioteca estándar de Python 3 y Tkinter nativo** (sin `pip` ni dependencias externas).

## Estructura del proyecto

```text
├── apps_src/
│   ├── notepad_app.py   # IngTransportes Notes (Tkinter)
│   └── paint_app.py     # IngTransportes Paint (Tkinter Canvas)
├── build_release.py     # Empaqueta apps en dist/ y actualiza manifest.json
├── launcher.py          # Lanzador principal ("IngTransportes Hub")
├── .gitignore
└── README.md
```

Repositorio preconfigurado: `https://github.com/larrysanchezca-ship-it/ingtransportes-hub` (rama `main`).

---

## Flujo completo paso a paso

### 1. Empaquetar la versión inicial (`v1.0.0`)
Ejecuta en la raíz del proyecto:
```bash
python build_release.py --tag v1.0.0
```
Esto generará `dist/notepad_v1.0.0.zip`, `dist/paint_v1.0.0.zip` y el archivo `manifest.json` con los hashes SHA-256 y las URLs apuntando al Release `v1.0.0`.

### 2. Publicar el Release `v1.0.0` en GitHub
1. En GitHub (`larrysanchezca-ship-it/ingtransportes-hub`), crea un nuevo **Release** con el tag `v1.0.0`.
2. Sube los dos archivos `.zip` de la carpeta `dist/` (`notepad_v1.0.0.zip` y `paint_v1.0.0.zip`) como adjuntos (*assets*) del Release `v1.0.0` y publícalo.
3. Haz commit y push de `manifest.json` en la rama `main`:
   ```bash
   git add .
   git commit -m "Release v1.0.0"
   git push origin main
   ```

### 3. Instalar y abrir las aplicaciones con el lanzador
Ejecuta:
```bash
python launcher.py
```
- Con `LOCAL_TEST_MODE = False` (valor por defecto), **IngTransportes Hub** consultará `manifest.json` desde GitHub Raw con `?t=<timestamp>` anti-caché.
- Pulsa **"Instalar"** en **IngTransportes Notes** y **IngTransportes Paint**.
- Cuando pasen a estado **"Al día"**, pulsa **"Abrir"** en cada tarjeta para comprobar visualmente que ambas muestran `1.0.0`.

> **Prueba local sin subir nada a GitHub:** si deseas probar todo el ciclo localmente antes de publicar, cambia temporalmente `LOCAL_TEST_MODE = True` al inicio de `launcher.py`.

### 4. Lanzar una actualización parcial (`v1.1.0`) solo para Notes
1. Abre `apps_src/notepad_app.py` y cambia únicamente su versión:
   ```python
   APP_VERSION = "1.1.0"
   ```
   *(No modifiques `apps_src/paint_app.py`.)*
2. Ejecuta:
   ```bash
   python build_release.py --tag v1.1.0
   ```
   Verás en consola que `IngTransportes Paint` se marca `[SIN CAMBIOS]` (conservando su URL de `v1.0.0`) y únicamente se genera `dist/notepad_v1.1.0.zip`.
3. Crea el Release `v1.1.0` en GitHub adjuntando **solo** `dist/notepad_v1.1.0.zip`, y haz commit/push del `manifest.json` actualizado a `main`.
4. En `launcher.py`, pulsa **"Buscar actualizaciones"**: verás que **IngTransportes Paint** continúa **"Al día"** mientras que **IngTransportes Notes** cambia a **"Actualización disponible"** con el botón naranja **"Actualizar a v1.1.0"**.
5. Pulsa **"Actualizar a v1.1.0"** y luego **"Abrir"** para confirmar que Notes ya muestra `1.1.0`.
