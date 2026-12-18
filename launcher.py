"""IngTransportes Hub - Lanzador modular con instalación y actualización automática desde GitHub.

Usa exclusivamente la biblioteca estándar de Python 3 y Tkinter nativo.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk
import urllib.error
import urllib.request
import zipfile

# ==============================================================================
# CONFIGURACIÓN PRINCIPAL (EDITABLE)
# ==============================================================================
MANIFEST_URL = "https://raw.githubusercontent.com/larrysanchezca-ship-it/ingtransportes-hub/main/manifest.json"
LOCAL_TEST_MODE = False  # True = lee manifest.json local y .zip desde dist/ sin subir a GitHub

REQUEST_TIMEOUT = 10
DOWNLOAD_CHUNK_SIZE = 8192
USER_AGENT = "IngTransportesHub/1.0 (Python-urllib)"

# ==============================================================================
# RUTAS DEL PROYECTO
# ==============================================================================
BASE_DIR = Path(__file__).resolve().parent
DIST_DIR = BASE_DIR / "dist"
INSTALLED_DIR = BASE_DIR / "installed"
TMP_DIR = INSTALLED_DIR / "_tmp"
LOCAL_STATE_FILE = BASE_DIR / "local_state.json"

# ==============================================================================
# PALETA DE COLORES (MODO OSCURO)
# ==============================================================================
COLORS = {
    "bg": "#0B1120",
    "header": "#111827",
    "card": "#1E293B",
    "card_border": "#334155",
    "text_primary": "#F8FAFC",
    "text_secondary": "#94A3B8",
    "text_muted": "#64748B",
    "blue": "#2563EB",
    "blue_hover": "#1D4ED8",
    "green": "#16A34A",
    "green_hover": "#15803D",
    "orange": "#EA580C",
    "orange_hover": "#C2410C",
    "slate": "#334155",
    "slate_hover": "#475569",
    "danger": "#DC2626",
    "badge_not_installed_bg": "#334155",
    "badge_not_installed_fg": "#E2E8F0",
    "badge_up_to_date_bg": "#064E3B",
    "badge_up_to_date_fg": "#6EE7B7",
    "badge_update_bg": "#7C2D12",
    "badge_update_fg": "#FDBA74",
    "status_online": "#22C55E",
    "status_local": "#38BDF8",
    "status_offline": "#EF4444",
    "status_checking": "#F59E0B",
}


def parse_semver(version_str: str | None) -> tuple[int, ...]:
    """Convierte una versión semántica (ej. '1.1.0') en tupla numérica comparable."""
    if not version_str:
        return (0, 0, 0)
    cleaned = version_str.strip().lstrip("vV")
    numbers = re.findall(r"\d+", cleaned)
    if not numbers:
        return (0, 0, 0)
    parts = [int(n) for n in numbers[:3]]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def is_newer_version(remote_version: str | None, local_version: str | None) -> bool:
    """Compara versiones mediante tuplas numéricas semánticas."""
    if not remote_version:
        return False
    if not local_version:
        return True
    return parse_semver(remote_version) > parse_semver(local_version)


def build_cache_busted_url(url: str) -> str:
    """Agrega `?t=<timestamp>` (o `&t=<timestamp>`) para evitar caché en GitHub Raw."""
    separator = "&" if "?" in url else "?"
    return f"{url}{separator}t={int(time.time())}"


def compute_sha256(file_path: Path) -> str:
    """Calcula el digest SHA-256 hexadecimal de un archivo."""
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_extract_zip(zip_path: Path, destination: Path) -> None:
    """Extrae un ZIP validando que no existan rutas fuera del directorio destino."""
    dest_resolved = destination.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            member_path = (dest_resolved / member.filename).resolve()
            if member_path != dest_resolved and dest_resolved not in member_path.parents:
                raise ValueError(f"Ruta insegura detectada en el ZIP: {member.filename}")
        zf.extractall(dest_resolved)


class IngTransportesHubApp:
    """Interfaz principal y gestor de descargas/actualizaciones de IngTransportes Hub."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.remote_manifest: dict[str, dict] = {}
        self.local_state: dict[str, dict] = {}
        self.busy_apps: set[str] = set()
        self.is_checking_updates = False
        self._closing = False

        INSTALLED_DIR.mkdir(parents=True, exist_ok=True)
        TMP_DIR.mkdir(parents=True, exist_ok=True)

        self._configure_styles()
        self._build_ui()
        self._load_local_state()
        self._render_cards()
        self.check_updates_async()

    def _safe_ui(self, callback, *args) -> None:
        """Programa una actualización en el hilo UI ignorando cierres en curso."""
        if self._closing:
            return
        try:
            self.root.after(0, callback, *args)
        except (RuntimeError, tk.TclError):
            pass

    def _on_close(self) -> None:
        self._closing = True
        self.root.destroy()

    def _configure_styles(self) -> None:
        self.root.title("IngTransportes Hub")
        self.root.geometry("860x700")
        self.root.minsize(700, 480)
        self.root.configure(bg=COLORS["bg"])
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(
            "Hub.Horizontal.TProgressbar",
            troughcolor="#1E293B",
            background="#38BDF8",
            bordercolor="#334155",
            lightcolor="#38BDF8",
            darkcolor="#0284C7",
            thickness=8,
        )

    def _build_ui(self) -> None:
        # Cabecera principal
        header = tk.Frame(self.root, bg=COLORS["header"], padx=24, pady=18)
        header.pack(side=tk.TOP, fill=tk.X)

        left_col = tk.Frame(header, bg=COLORS["header"])
        left_col.pack(side=tk.LEFT, fill=tk.X, expand=True)

        tk.Label(
            left_col,
            text="IngTransportes Hub",
            bg=COLORS["header"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 19, "bold"),
        ).pack(anchor="w")

        tk.Label(
            left_col,
            text="Lanzador modular con actualizaciones automáticas",
            bg=COLORS["header"],
            fg=COLORS["text_secondary"],
            font=("Segoe UI", 10),
        ).pack(anchor="w", pady=(2, 8))

        status_row = tk.Frame(left_col, bg=COLORS["header"])
        status_row.pack(anchor="w")

        self.status_dot = tk.Label(
            status_row,
            text="●",
            bg=COLORS["header"],
            fg=COLORS["status_checking"],
            font=("Segoe UI", 11),
        )
        self.status_dot.pack(side=tk.LEFT)

        self.status_label = tk.Label(
            status_row,
            text="Consultando estado...",
            bg=COLORS["header"],
            fg=COLORS["text_secondary"],
            font=("Segoe UI", 9, "bold"),
        )
        self.status_label.pack(side=tk.LEFT, padx=(6, 0))

        self.refresh_btn = tk.Button(
            header,
            text="Buscar actualizaciones",
            bg=COLORS["blue"],
            fg="#FFFFFF",
            activebackground=COLORS["blue_hover"],
            activeforeground="#FFFFFF",
            font=("Segoe UI", 10, "bold"),
            relief=tk.FLAT,
            padx=16,
            pady=9,
            cursor="hand2",
            command=self.check_updates_async,
        )
        self.refresh_btn.pack(side=tk.RIGHT, anchor="center")

        # Barra de progreso determinista y actividad
        progress_panel = tk.Frame(self.root, bg=COLORS["bg"], padx=24, pady=10)
        progress_panel.pack(side=tk.TOP, fill=tk.X)

        self.activity_label = tk.Label(
            progress_panel,
            text="Listo.",
            bg=COLORS["bg"],
            fg=COLORS["text_secondary"],
            font=("Segoe UI", 9),
            anchor="w",
        )
        self.activity_label.pack(fill=tk.X, pady=(0, 5))

        self.progress_var = tk.DoubleVar(value=0.0)
        self.progress_bar = ttk.Progressbar(
            progress_panel,
            style="Hub.Horizontal.TProgressbar",
            orient=tk.HORIZONTAL,
            mode="determinate",
            maximum=100.0,
            variable=self.progress_var,
        )
        self.progress_bar.pack(fill=tk.X)

        # Lista desplazable de tarjetas
        body_frame = tk.Frame(self.root, bg=COLORS["bg"], padx=24, pady=6)
        body_frame.pack(fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(body_frame, bg=COLORS["bg"], highlightthickness=0)
        scrollbar = tk.Scrollbar(body_frame, orient=tk.VERTICAL, command=self.canvas.yview)
        self.cards_container = tk.Frame(self.canvas, bg=COLORS["bg"])

        self.cards_container.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas_window = self.canvas.create_window((0, 0), window=self.cards_container, anchor="nw")
        self.canvas.bind(
            "<Configure>",
            lambda event: self.canvas.itemconfigure(self.canvas_window, width=event.width),
        )
        self.canvas.configure(yscrollcommand=scrollbar.set)

        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.root.bind_all("<MouseWheel>", self._on_mousewheel)
        self.root.bind_all("<Button-4>", lambda _e: self.canvas.yview_scroll(-1, "units"))
        self.root.bind_all("<Button-5>", lambda _e: self.canvas.yview_scroll(1, "units"))

        # Pie de ventana
        footer = tk.Frame(self.root, bg=COLORS["header"], padx=24, pady=8)
        footer.pack(side=tk.BOTTOM, fill=tk.X)
        tk.Label(
            footer,
            text=f"Carpeta de instalación: {INSTALLED_DIR}",
            bg=COLORS["header"],
            fg=COLORS["text_muted"],
            font=("Segoe UI", 8),
        ).pack(side=tk.LEFT)

    def _on_mousewheel(self, event: tk.Event) -> None:
        if self._closing:
            return
        delta = -1 if event.delta > 0 else 1
        self.canvas.yview_scroll(delta, "units")

    # --------------------------------------------------------------------------
    # ESTADO LOCAL
    # --------------------------------------------------------------------------
    def _load_local_state(self) -> None:
        if not LOCAL_STATE_FILE.is_file():
            self.local_state = {}
            return

        try:
            raw = json.loads(LOCAL_STATE_FILE.read_text(encoding="utf-8"))
            apps = raw.get("apps", {}) if isinstance(raw, dict) else {}
        except (OSError, json.JSONDecodeError):
            self.local_state = {}
            return

        valid_apps: dict[str, dict] = {}
        changed = False
        for app_id, info in apps.items():
            entry_point = info.get("entry_point", "") if isinstance(info, dict) else ""
            if entry_point and (INSTALLED_DIR / app_id / entry_point).is_file():
                valid_apps[app_id] = info
            else:
                changed = True

        self.local_state = valid_apps
        if changed:
            self._save_local_state()

    def _save_local_state(self) -> None:
        payload = {
            "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "apps": self.local_state,
        }
        LOCAL_STATE_FILE.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    # --------------------------------------------------------------------------
    # CONSULTA DE ACTUALIZACIONES (HILOS + root.after)
    # --------------------------------------------------------------------------
    def check_updates_async(self) -> None:
        if self.is_checking_updates:
            return

        self.is_checking_updates = True
        self.refresh_btn.config(state=tk.DISABLED)
        self._set_connection_status("checking", "Buscando actualizaciones...")
        self._set_activity("Consultando manifest.json...", 15.0)

        thread = threading.Thread(target=self._check_updates_worker, daemon=True)
        thread.start()

    def _check_updates_worker(self) -> None:
        try:
            if LOCAL_TEST_MODE:
                manifest_data = self._read_local_manifest()
                mode_key = "local"
                status_text = "Modo local (leyendo manifest.json y dist/)"
            else:
                manifest_data = self._fetch_remote_manifest()
                mode_key = "online"
                status_text = "En línea (conectado a GitHub)"

            apps_list = manifest_data.get("apps", [])
            if not isinstance(apps_list, list):
                raise ValueError("El archivo manifest.json no contiene una lista válida en 'apps'.")

            parsed_manifest = {
                str(app["id"]): app
                for app in apps_list
                if isinstance(app, dict) and app.get("id")
            }
            self._safe_ui(self._on_manifest_success, parsed_manifest, mode_key, status_text)
        except (OSError, urllib.error.URLError, json.JSONDecodeError, ValueError) as exc:
            self._safe_ui(self._on_manifest_error, str(exc))

    def _fetch_remote_manifest(self) -> dict:
        """Obtiene manifest.json evitando el caché de 5 min del CDN de raw.githubusercontent."""
        api_url = self._derive_github_api_url(MANIFEST_URL)
        if api_url:
            try:
                req = urllib.request.Request(
                    build_cache_busted_url(api_url),
                    headers={
                        "User-Agent": USER_AGENT,
                        "Accept": "application/vnd.github.raw+json",
                        "Cache-Control": "no-cache",
                    },
                )
                with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as response:
                    return json.loads(response.read().decode("utf-8"))
            except (OSError, urllib.error.URLError, json.JSONDecodeError):
                pass

        req = urllib.request.Request(
            build_cache_busted_url(MANIFEST_URL),
            headers={"User-Agent": USER_AGENT, "Cache-Control": "no-cache"},
        )
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as response:
            return json.loads(response.read().decode("utf-8"))

    @staticmethod
    def _derive_github_api_url(raw_url: str) -> str | None:
        prefix = "https://raw.githubusercontent.com/"
        if not raw_url.startswith(prefix):
            return None
        parts = raw_url[len(prefix):].split("/", 3)
        if len(parts) < 4:
            return None
        owner, repo, branch, file_path = parts
        return f"https://api.github.com/repos/{owner}/{repo}/contents/{file_path}?ref={branch}"

    def _read_local_manifest(self) -> dict:
        candidates = [BASE_DIR / "manifest.json", DIST_DIR / "manifest.json"]
        for path in candidates:
            if path.is_file():
                return json.loads(path.read_text(encoding="utf-8"))
        raise FileNotFoundError(
            "No se encontró manifest.json local. Ejecuta primero: python build_release.py --tag v1.0.0"
        )

    def _on_manifest_success(
        self,
        parsed_manifest: dict[str, dict],
        mode_key: str,
        status_text: str,
    ) -> None:
        self.remote_manifest = parsed_manifest
        self.is_checking_updates = False
        self.refresh_btn.config(state=tk.NORMAL)
        self._set_connection_status(mode_key, status_text)
        self._set_activity(
            f"Catálogo sincronizado ({len(parsed_manifest)} aplicaciones en el manifiesto).",
            0.0,
        )
        self._render_cards()

    def _on_manifest_error(self, error_detail: str) -> None:
        self.is_checking_updates = False
        self.refresh_btn.config(state=tk.NORMAL)
        self._set_connection_status(
            "offline",
            "Sin conexión (puedes abrir las apps instaladas)",
        )
        self._set_activity(
            f"Aviso: No se pudo conectar con GitHub ({error_detail}). Modo sin conexión activo.",
            0.0,
        )
        self._render_cards()

    # --------------------------------------------------------------------------
    # DESCARGA, VALIDACIÓN SHA-256 E INSTALACIÓN / ACTUALIZACIÓN
    # --------------------------------------------------------------------------
    def install_or_update_async(self, app_id: str) -> None:
        if app_id in self.busy_apps:
            return
        remote_app = self.remote_manifest.get(app_id)
        if not remote_app:
            messagebox.showerror(
                "IngTransportes Hub",
                "No hay metadatos remotos disponibles para instalar esta aplicación.",
                parent=self.root,
            )
            return

        self.busy_apps.add(app_id)
        self._render_cards()
        self._set_activity(f"Preparando descarga de {remote_app['name']}...", 0.0)

        thread = threading.Thread(
            target=self._install_worker,
            args=(remote_app,),
            daemon=True,
        )
        thread.start()

    def _install_worker(self, remote_app: dict) -> None:
        app_id = str(remote_app["id"])
        app_name = str(remote_app.get("name", app_id))
        version = str(remote_app["version"])
        expected_sha = str(remote_app.get("sha256", "")).strip().lower()
        entry_point = str(remote_app["entry_point"])

        TMP_DIR.mkdir(parents=True, exist_ok=True)
        tmp_zip = TMP_DIR / f"{app_id}_v{version}.zip"
        stage_dir = TMP_DIR / f"stage_{app_id}"

        try:
            # 1. Descarga por bloques en installed/_tmp/
            if LOCAL_TEST_MODE:
                source_zip = self._resolve_local_zip(remote_app)
                self._copy_chunked(source_zip, tmp_zip, app_name)
            else:
                download_url = str(remote_app["url"])
                self._download_chunked(download_url, tmp_zip, app_name)

            # 2. Validación SHA-256 contra manifest.json
            self._safe_ui(self._set_activity, f"Validando hash SHA-256 de {app_name}...", 88.0)
            if not expected_sha:
                raise ValueError("El manifiesto no contiene hash SHA-256; instalación cancelada.")

            actual_sha = compute_sha256(tmp_zip).lower()
            if actual_sha != expected_sha:
                raise ValueError(
                    f"El hash SHA-256 no coincide para {app_name}.\n"
                    f"Esperado: {expected_sha}\nObtenido: {actual_sha}"
                )

            # 3. Extracción en carpeta temporal y reemplazo limpio de installed/<app_id>/
            self._safe_ui(self._set_activity, f"Instalando {app_name} v{version}...", 95.0)
            if stage_dir.exists():
                shutil.rmtree(stage_dir)
            stage_dir.mkdir(parents=True, exist_ok=True)

            safe_extract_zip(tmp_zip, stage_dir)
            if not (stage_dir / entry_point).is_file():
                raise FileNotFoundError(
                    f"El paquete ZIP no contiene el punto de entrada '{entry_point}'."
                )

            target_dir = INSTALLED_DIR / app_id
            if target_dir.exists():
                shutil.rmtree(target_dir)
            shutil.move(str(stage_dir), str(target_dir))

            installed_record = {
                "id": app_id,
                "name": app_name,
                "description": remote_app.get("description", ""),
                "version": version,
                "entry_point": entry_point,
                "sha256": actual_sha,
                "installed_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            self._safe_ui(self._on_install_success, app_id, installed_record)
        except Exception as exc:
            self._safe_ui(self._on_install_error, app_id, app_name, str(exc))
        finally:
            if tmp_zip.exists():
                try:
                    tmp_zip.unlink()
                except OSError:
                    pass
            if stage_dir.exists():
                shutil.rmtree(stage_dir, ignore_errors=True)

    def _resolve_local_zip(self, remote_app: dict) -> Path:
        candidates: list[Path] = []
        if remote_app.get("zip_filename"):
            candidates.append(DIST_DIR / str(remote_app["zip_filename"]))
        if remote_app.get("url"):
            candidates.append(DIST_DIR / Path(str(remote_app["url"])).name)
        for path in candidates:
            if path.is_file():
                return path
        raise FileNotFoundError(
            f"No se encontró el paquete .zip en dist/ para '{remote_app.get('id')}'."
        )

    def _copy_chunked(self, src: Path, dst: Path, app_name: str) -> None:
        total_bytes = src.stat().st_size or 1
        copied = 0
        with src.open("rb") as fsrc, dst.open("wb") as fdst:
            while True:
                chunk = fsrc.read(DOWNLOAD_CHUNK_SIZE)
                if not chunk:
                    break
                fdst.write(chunk)
                copied += len(chunk)
                pct = min(85.0, (copied / total_bytes) * 85.0)
                self._safe_ui(
                    self._set_activity,
                    f"Copiando {app_name} desde dist/... ({int((copied / total_bytes) * 100)}%)",
                    pct,
                )

    def _download_chunked(self, url: str, dst: Path, app_name: str) -> None:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as response:
            content_len = response.headers.get("Content-Length")
            total_bytes = int(content_len) if content_len and content_len.isdigit() else 0
            downloaded = 0

            with dst.open("wb") as fdst:
                while True:
                    chunk = response.read(DOWNLOAD_CHUNK_SIZE)
                    if not chunk:
                        break
                    fdst.write(chunk)
                    downloaded += len(chunk)
                    if total_bytes > 0:
                        pct = min(85.0, (downloaded / total_bytes) * 85.0)
                        msg = f"Descargando {app_name}... ({int((downloaded / total_bytes) * 100)}%)"
                    else:
                        pct = 50.0
                        msg = f"Descargando {app_name}... ({downloaded // 1024} KB)"
                    self._safe_ui(self._set_activity, msg, pct)

    def _on_install_success(self, app_id: str, record: dict) -> None:
        self.busy_apps.discard(app_id)
        self.local_state[app_id] = record
        self._save_local_state()
        self._set_activity(
            f"{record['name']} v{record['version']} instalada y verificada correctamente.",
            100.0,
        )
        self._render_cards()
        self.root.after(1500, lambda: self.progress_var.set(0.0))

    def _on_install_error(self, app_id: str, app_name: str, error_msg: str) -> None:
        self.busy_apps.discard(app_id)
        self._set_activity(f"Error al instalar {app_name}: {error_msg}", 0.0)
        self._render_cards()
        messagebox.showerror(
            "Error de instalación",
            f"No se pudo completar la operación para {app_name}:\n\n{error_msg}",
            parent=self.root,
        )

    # --------------------------------------------------------------------------
    # LANZAMIENTO Y DESINSTALACIÓN
    # --------------------------------------------------------------------------
    def launch_app(self, app_id: str) -> None:
        local_app = self.local_state.get(app_id)
        if not local_app:
            return
        app_dir = INSTALLED_DIR / app_id
        entry_path = app_dir / local_app["entry_point"]
        if not entry_path.is_file():
            messagebox.showerror(
                "Archivo no encontrado",
                f"No se encontró el archivo principal en:\n{entry_path}",
                parent=self.root,
            )
            self._load_local_state()
            self._render_cards()
            return

        try:
            subprocess.Popen([sys.executable, str(entry_path)], cwd=str(app_dir))
            self._set_activity(
                f"Ejecutando {local_app.get('name', app_id)} v{local_app.get('version')}.",
                0.0,
            )
        except OSError as exc:
            messagebox.showerror(
                "Error al abrir aplicación",
                f"No se pudo iniciar {local_app.get('name', app_id)}:\n{exc}",
                parent=self.root,
            )

    def uninstall_app(self, app_id: str) -> None:
        local_app = self.local_state.get(app_id)
        if not local_app:
            return
        app_name = local_app.get("name", app_id)
        confirmed = messagebox.askyesno(
            "Desinstalar aplicación",
            f"¿Seguro que deseas desinstalar {app_name} v{local_app.get('version')}?",
            parent=self.root,
        )
        if not confirmed:
            return

        target_dir = INSTALLED_DIR / app_id
        if target_dir.exists():
            shutil.rmtree(target_dir, ignore_errors=True)
        self.local_state.pop(app_id, None)
        self._save_local_state()
        self._set_activity(f"{app_name} fue desinstalada.", 0.0)
        self._render_cards()

    # --------------------------------------------------------------------------
    # UI HELPERS Y TARJETAS
    # --------------------------------------------------------------------------
    def _set_connection_status(self, state: str, text: str) -> None:
        color_map = {
            "online": COLORS["status_online"],
            "local": COLORS["status_local"],
            "offline": COLORS["status_offline"],
            "checking": COLORS["status_checking"],
        }
        self.status_dot.config(fg=color_map.get(state, COLORS["status_checking"]))
        self.status_label.config(text=text)

    def _set_activity(self, message: str, progress: float) -> None:
        self.activity_label.config(text=message)
        self.progress_var.set(progress)

    def _merged_app_ids(self) -> list[str]:
        ordered: list[str] = list(self.remote_manifest.keys())
        for app_id in self.local_state.keys():
            if app_id not in ordered:
                ordered.append(app_id)
        return ordered

    def _render_cards(self) -> None:
        for widget in self.cards_container.winfo_children():
            widget.destroy()

        app_ids = self._merged_app_ids()
        if not app_ids:
            empty_card = tk.Frame(
                self.cards_container,
                bg=COLORS["card"],
                highlightbackground=COLORS["card_border"],
                highlightthickness=1,
                padx=20,
                pady=22,
            )
            empty_card.pack(fill=tk.X, pady=8)
            tk.Label(
                empty_card,
                text="Sin aplicaciones en el catálogo todavía",
                bg=COLORS["card"],
                fg=COLORS["text_primary"],
                font=("Segoe UI", 11, "bold"),
            ).pack(anchor="w")
            tk.Label(
                empty_card,
                text=(
                    "Verifica tu conexión a GitHub y que manifest.json esté publicado en 'main', "
                    "o activa LOCAL_TEST_MODE = True para probar con dist/."
                ),
                bg=COLORS["card"],
                fg=COLORS["text_secondary"],
                font=("Segoe UI", 9),
                wraplength=680,
                justify=tk.LEFT,
                pady=4,
            ).pack(anchor="w")
            return

        for app_id in app_ids:
            self._build_app_card(app_id)

    def _build_app_card(self, app_id: str) -> None:
        remote_app = self.remote_manifest.get(app_id)
        local_app = self.local_state.get(app_id)

        meta = remote_app or local_app or {}
        app_name = str(meta.get("name", app_id))
        description = str(meta.get("description", ""))
        local_version = local_app.get("version") if local_app else None
        remote_version = remote_app.get("version") if remote_app else None
        is_busy = app_id in self.busy_apps

        if not local_version:
            state_label = "No instalada"
            badge_bg = COLORS["badge_not_installed_bg"]
            badge_fg = COLORS["badge_not_installed_fg"]
            has_update = False
        elif is_newer_version(remote_version, local_version):
            state_label = "Actualización disponible"
            badge_bg = COLORS["badge_update_bg"]
            badge_fg = COLORS["badge_update_fg"]
            has_update = True
        else:
            state_label = "Al día"
            badge_bg = COLORS["badge_up_to_date_bg"]
            badge_fg = COLORS["badge_up_to_date_fg"]
            has_update = False

        card = tk.Frame(
            self.cards_container,
            bg=COLORS["card"],
            highlightbackground=COLORS["card_border"],
            highlightthickness=1,
            padx=18,
            pady=16,
        )
        card.pack(fill=tk.X, pady=7)

        info_col = tk.Frame(card, bg=COLORS["card"])
        info_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        title_row = tk.Frame(info_col, bg=COLORS["card"])
        title_row.pack(anchor="w", fill=tk.X)

        tk.Label(
            title_row,
            text=app_name,
            bg=COLORS["card"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 13, "bold"),
        ).pack(side=tk.LEFT)

        tk.Label(
            title_row,
            text=state_label,
            bg=badge_bg,
            fg=badge_fg,
            font=("Segoe UI", 8, "bold"),
            padx=9,
            pady=2,
        ).pack(side=tk.LEFT, padx=(10, 0))

        tk.Label(
            info_col,
            text=description,
            bg=COLORS["card"],
            fg=COLORS["text_secondary"],
            font=("Segoe UI", 9),
            wraplength=470,
            justify=tk.LEFT,
            pady=6,
        ).pack(anchor="w")

        local_ver_txt = f"v{local_version}" if local_version else "No instalada"
        remote_ver_txt = f"v{remote_version}" if remote_version else "No disponible (sin conexión)"
        tk.Label(
            info_col,
            text=f"Instalada: {local_ver_txt}   |   Disponible: {remote_ver_txt}",
            bg=COLORS["card"],
            fg=COLORS["text_muted"],
            font=("Segoe UI", 9),
        ).pack(anchor="w")

        actions_col = tk.Frame(card, bg=COLORS["card"])
        actions_col.pack(side=tk.RIGHT, padx=(16, 0))

        if is_busy:
            tk.Button(
                actions_col,
                text="Procesando...",
                bg=COLORS["slate"],
                fg=COLORS["text_secondary"],
                font=("Segoe UI", 9, "bold"),
                relief=tk.FLAT,
                padx=14,
                pady=8,
                state=tk.DISABLED,
            ).pack(side=tk.RIGHT)
            return

        if not local_version:
            can_install = remote_app is not None
            tk.Button(
                actions_col,
                text="Instalar",
                bg=COLORS["blue"] if can_install else COLORS["slate"],
                fg="#FFFFFF",
                activebackground=COLORS["blue_hover"],
                activeforeground="#FFFFFF",
                font=("Segoe UI", 10, "bold"),
                relief=tk.FLAT,
                padx=18,
                pady=8,
                cursor="hand2" if can_install else "arrow",
                state=tk.NORMAL if can_install else tk.DISABLED,
                command=lambda aid=app_id: self.install_or_update_async(aid),
            ).pack(side=tk.RIGHT)
        elif has_update:
            tk.Button(
                actions_col,
                text=f"Actualizar a v{remote_version}",
                bg=COLORS["orange"],
                fg="#FFFFFF",
                activebackground=COLORS["orange_hover"],
                activeforeground="#FFFFFF",
                font=("Segoe UI", 10, "bold"),
                relief=tk.FLAT,
                padx=14,
                pady=8,
                cursor="hand2",
                command=lambda aid=app_id: self.install_or_update_async(aid),
            ).pack(side=tk.LEFT, padx=(0, 8))

            tk.Button(
                actions_col,
                text="Abrir",
                bg=COLORS["slate"],
                fg=COLORS["text_primary"],
                activebackground=COLORS["slate_hover"],
                activeforeground="#FFFFFF",
                font=("Segoe UI", 9, "bold"),
                relief=tk.FLAT,
                padx=12,
                pady=8,
                cursor="hand2",
                command=lambda aid=app_id: self.launch_app(aid),
            ).pack(side=tk.LEFT)
        else:
            tk.Button(
                actions_col,
                text="Abrir",
                bg=COLORS["green"],
                fg="#FFFFFF",
                activebackground=COLORS["green_hover"],
                activeforeground="#FFFFFF",
                font=("Segoe UI", 10, "bold"),
                relief=tk.FLAT,
                padx=18,
                pady=8,
                cursor="hand2",
                command=lambda aid=app_id: self.launch_app(aid),
            ).pack(side=tk.LEFT, padx=(0, 8))

            tk.Button(
                actions_col,
                text="Desinstalar",
                bg=COLORS["slate"],
                fg=COLORS["text_secondary"],
                activebackground=COLORS["danger"],
                activeforeground="#FFFFFF",
                font=("Segoe UI", 8, "bold"),
                relief=tk.FLAT,
                padx=10,
                pady=8,
                cursor="hand2",
                command=lambda aid=app_id: self.uninstall_app(aid),
            ).pack(side=tk.LEFT)


def main() -> None:
    root = tk.Tk()
    IngTransportesHubApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
