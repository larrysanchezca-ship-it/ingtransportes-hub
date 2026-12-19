"""Utilidad de empaquetado inteligente para IngTransportes Hub.

Empaqueta las aplicaciones de `apps_src/` (y su icono en `assets/icons/<app_id>.png`)
en `dist/<app_id>_v<version>.zip`, calcula su hash SHA-256 y actualiza `manifest.json`
conservando las URLs y hashes de aplicaciones cuya versión no cambió.
"""

from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import zipfile

# ==============================================================================
# CONFIGURACIÓN DEL REPOSITORIO GITHUB
# ==============================================================================
GITHUB_REPO_URL = "https://github.com/larrysanchezca-ship-it/ingtransportes-hub"
RAW_BASE_URL = "https://raw.githubusercontent.com/larrysanchezca-ship-it/ingtransportes-hub/main/"
RELEASES_BASE_URL = f"{GITHUB_REPO_URL}/releases/download/"
DEFAULT_TAG = "v1.0.0"

BASE_DIR = Path(__file__).resolve().parent
APPS_SRC_DIR = BASE_DIR / "apps_src"
ICONS_DIR = BASE_DIR / "assets" / "icons"
DIST_DIR = BASE_DIR / "dist"
MANIFEST_PATH = BASE_DIR / "manifest.json"

APP_CATALOG: dict[str, dict[str, object]] = {
    "notepad_app.py": {
        "id": "notepad",
        "order": 1,
        "name": "IngTransportes Notes",
        "short_name": "Notes",
        "accent": "#60A5FA",
        "description": "Editor de texto con temas, búsqueda y conteo en vivo",
    },
    "paint_app.py": {
        "id": "paint",
        "order": 2,
        "name": "IngTransportes Paint",
        "short_name": "Paint",
        "accent": "#F06A52",
        "description": "Dibujo a mano alzada, figuras y exportación SVG",
    },
    "calculator_app.py": {
        "id": "calculator",
        "order": 3,
        "name": "IngTransportes Calculator",
        "short_name": "Calculator",
        "accent": "#9D78F5",
        "description": "Calculadora aritmética con teclado y evaluación segura",
    },
    "cad_app.py": {
        "id": "cad",
        "order": 4,
        "name": "IngTransportes CAD",
        "short_name": "CAD",
        "accent": "#F4B835",
        "description": "Dibujo técnico 2D con grilla, snap, cotas y DXF",
    },
}

DEFAULT_ACCENTS = ["#34D399", "#38BDF8", "#F472B6", "#A3E635", "#2DD4BF", "#FB923C"]


def extract_app_version(script_path: Path) -> str:
    """Lee la constante `APP_VERSION` de un archivo Python usando AST."""
    source = script_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(script_path))

    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "APP_VERSION":
                    value = ast.literal_eval(node.value)
                    if isinstance(value, str) and value.strip():
                        return value.strip()
        elif isinstance(node, ast.AnnAssign):
            target = node.target
            if isinstance(target, ast.Name) and target.id == "APP_VERSION" and node.value is not None:
                value = ast.literal_eval(node.value)
                if isinstance(value, str) and value.strip():
                    return value.strip()

    raise ValueError(f"No se encontró una constante válida APP_VERSION en {script_path}")


def compute_sha256(file_path: Path) -> str:
    """Calcula el hash SHA-256 hexadecimal de un archivo."""
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_zip_package(script_path: Path, zip_path: Path, icon_path: Path | None = None) -> None:
    """Empaqueta el script fuente y, si existe, su icono PNG dentro del ZIP."""
    with zipfile.ZipFile(zip_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(script_path, arcname=script_path.name)
        if icon_path is not None and icon_path.is_file():
            zf.write(icon_path, arcname=icon_path.name)


def load_existing_manifest() -> dict[str, dict]:
    """Carga el `manifest.json` actual si existe, indexado por `id`."""
    if not MANIFEST_PATH.is_file():
        return {}
    try:
        data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}

    apps = data.get("apps", []) if isinstance(data, dict) else []
    return {
        str(app["id"]): app
        for app in apps
        if isinstance(app, dict) and app.get("id")
    }


def discover_app_sources() -> list[Path]:
    """Obtiene los scripts fuente en `apps_src/`."""
    if not APPS_SRC_DIR.exists():
        raise FileNotFoundError(f"No existe la carpeta de fuentes: {APPS_SRC_DIR}")
    sources = sorted(
        p for p in APPS_SRC_DIR.glob("*.py")
        if p.name != "__init__.py"
    )
    if not sources:
        raise FileNotFoundError(f"No se encontraron archivos .py en {APPS_SRC_DIR}")
    return sources


def build_release(tag: str = DEFAULT_TAG) -> tuple[dict, list[Path], list[str]]:
    """Empaqueta apps nuevas o actualizadas y actualiza `manifest.json`."""
    cleaned_tag = tag.strip()
    if not cleaned_tag:
        raise ValueError("El argumento --tag no puede estar vacío.")

    DIST_DIR.mkdir(parents=True, exist_ok=True)
    existing_apps = load_existing_manifest()
    sources = discover_app_sources()
    today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    apps_manifest: list[dict[str, object]] = []
    zips_to_upload: list[Path] = []
    status_lines: list[str] = []

    next_order = max(
        (int(meta.get("order", 0)) for meta in APP_CATALOG.values()),
        default=0,
    ) + 1

    for idx, script_path in enumerate(sources):
        meta = APP_CATALOG.get(script_path.name)
        if meta is None:
            app_id = script_path.stem.removesuffix("_app")
            short_name = app_id.replace("_", " ").title()
            prev_existing = existing_apps.get(app_id, {})
            order = int(prev_existing.get("order", next_order))
            if order >= next_order:
                next_order = order + 1
            meta = {
                "id": app_id,
                "order": order,
                "name": f"IngTransportes {short_name}",
                "short_name": short_name,
                "accent": DEFAULT_ACCENTS[idx % len(DEFAULT_ACCENTS)],
                "description": f"Aplicación {short_name} incluida en IngTransportes Hub.",
            }

        app_id = str(meta["id"])
        version = extract_app_version(script_path)
        zip_filename = f"{app_id}_v{version}.zip"
        zip_path = DIST_DIR / zip_filename
        icon_path = ICONS_DIR / f"{app_id}.png"
        icon_rel = f"assets/icons/{app_id}.png" if icon_path.is_file() else ""
        icon_url = f"{RAW_BASE_URL}{icon_rel}" if icon_rel else ""

        prev = existing_apps.get(app_id)

        version_unchanged = (
            prev is not None
            and prev.get("version") == version
            and bool(prev.get("url"))
            and bool(prev.get("sha256"))
        )

        if version_unchanged:
            preserved_url = str(prev["url"])
            preserved_sha = str(prev["sha256"])
            released_at = str(prev.get("released_at") or today_iso)
            if not zip_path.is_file():
                build_zip_package(script_path, zip_path, icon_path if icon_path.is_file() else None)
            size_bytes = prev.get("size_bytes") or zip_path.stat().st_size

            entry: dict[str, object] = {
                "id": app_id,
                "order": int(meta["order"]),
                "name": str(meta["name"]),
                "short_name": str(meta["short_name"]),
                "accent": str(meta["accent"]),
                "description": str(meta["description"]),
                "version": version,
                "released_at": released_at,
                "entry_point": script_path.name,
                "zip_filename": zip_filename,
                "url": preserved_url,
                "sha256": preserved_sha,
                "size_bytes": size_bytes,
            }
            if icon_rel:
                entry["icon"] = icon_rel
                entry["icon_url"] = icon_url

            apps_manifest.append(entry)
            status_lines.append(
                f"[SIN CAMBIOS] {meta['name']} ({app_id}) v{version} -> URL conservada: {preserved_url}"
            )
        else:
            build_zip_package(script_path, zip_path, icon_path if icon_path.is_file() else None)
            sha256_hash = compute_sha256(zip_path)
            size_bytes = zip_path.stat().st_size
            release_url = f"{RELEASES_BASE_URL.rstrip('/')}/{cleaned_tag}/{zip_filename}"

            entry = {
                "id": app_id,
                "order": int(meta["order"]),
                "name": str(meta["name"]),
                "short_name": str(meta["short_name"]),
                "accent": str(meta["accent"]),
                "description": str(meta["description"]),
                "version": version,
                "released_at": today_iso,
                "entry_point": script_path.name,
                "zip_filename": zip_filename,
                "url": release_url,
                "sha256": sha256_hash,
                "size_bytes": size_bytes,
            }
            if icon_rel:
                entry["icon"] = icon_rel
                entry["icon_url"] = icon_url

            apps_manifest.append(entry)
            zips_to_upload.append(zip_path)
            action_tag = "NUEVA" if prev is None else f"ACTUALIZADA {prev.get('version')} -> {version}"
            icon_note = " + icono" if icon_rel else ""
            status_lines.append(
                f"[{action_tag}] {meta['name']} ({app_id}) v{version} -> dist/{zip_filename}{icon_note} "
                f"(SHA-256: {sha256_hash[:12]}...)"
            )

    apps_manifest.sort(key=lambda item: (int(item.get("order", 999)), str(item.get("name", ""))))

    manifest = {
        "hub_name": "IngTransportes Hub",
        "repository": GITHUB_REPO_URL,
        "schema_version": 2,
        "latest_tag": cleaned_tag,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "apps": apps_manifest,
    }

    MANIFEST_PATH.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    return manifest, zips_to_upload, status_lines


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Empaqueta aplicaciones de apps_src/ y actualiza manifest.json para GitHub Releases."
    )
    parser.add_argument(
        "--tag",
        default=DEFAULT_TAG,
        help=f"Tag del Release en GitHub (por defecto: {DEFAULT_TAG}). Ejemplo: --tag v1.1.0",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    _, zips_to_upload, status_lines = build_release(tag=args.tag)

    print("=== IngTransportes Hub - Release Builder ===")
    print(f"Tag objetivo: {args.tag}")
    print("-" * 60)
    for line in status_lines:
        print(line)

    print("-" * 60)
    if zips_to_upload:
        print(f"Archivos .zip de dist/ que DEBES subir al Release '{args.tag}':")
        for zp in zips_to_upload:
            print(f"  * {zp.relative_to(BASE_DIR)}")
    else:
        print(f"Ninguna aplicación cambió de versión; no hace falta subir nuevos .zip al Release '{args.tag}'.")

    print("\nRecuerda hacer commit y push de 'manifest.json' (y 'assets/icons/' si agregaste iconos) a 'main':")
    print("  git add apps_src/ assets/icons/ build_release.py manifest.json && git commit -m \"Release " + args.tag + "\" && git push origin main")


if __name__ == "__main__":
    main()
