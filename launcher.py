"""IngTransportes Hub - Lanzador modular estilo ArtCraft con auto-actualización desde GitHub.

Usa exclusivamente la biblioteca estándar de Python 3 y Tkinter nativo (Tk 8.6+ con PNG).
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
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
import webbrowser
import zipfile

# ==============================================================================
# CONFIGURACIÓN PRINCIPAL (EDITABLE)
# ==============================================================================
REPO_URL = "https://github.com/larrysanchezca-ship-it/ingtransportes-hub"
MANIFEST_URL = "https://raw.githubusercontent.com/larrysanchezca-ship-it/ingtransportes-hub/main/manifest.json"
LOCAL_TEST_MODE = False  # True = lee manifest.json local y .zip desde dist/ sin subir a GitHub

REQUEST_TIMEOUT = 10
DOWNLOAD_CHUNK_SIZE = 8192
USER_AGENT = "IngTransportesHub/2.0 (Python-urllib)"

# ==============================================================================
# RUTAS DEL PROYECTO
# ==============================================================================
BASE_DIR = Path(__file__).resolve().parent
ASSETS_ICONS_DIR = BASE_DIR / "assets" / "icons"
DIST_DIR = BASE_DIR / "dist"
INSTALLED_DIR = BASE_DIR / "installed"
TMP_DIR = INSTALLED_DIR / "_tmp"
ICON_CACHE_DIR = INSTALLED_DIR / "_icons_cache"
LOCAL_STATE_FILE = BASE_DIR / "local_state.json"

# ==============================================================================
# PALETA ESTILO ARTCRAFT (OSCURO PLANO DE ALTO CONTRASTE)
# ==============================================================================
COLORS = {
    "bg": "#0A0C10",
    "header": "#0A0C10",
    "bar": "#0E1117",
    "card": "#0E1117",
    "card_hover": "#131722",
    "border": "#232832",
    "border_strong": "#363D4E",
    "btn_white": "#FFFFFF",
    "btn_white_hover": "#E2E8F0",
    "btn_white_fg": "#0A0C10",
    "btn_dark": "#141821",
    "btn_dark_hover": "#1E2430",
    "text_primary": "#F8FAFC",
    "text_secondary": "#9CA3AF",
    "text_muted": "#6B7280",
    "badge_avail_bg": "#111A2C",
    "badge_avail_fg": "#60A5FA",
    "badge_avail_bd": "#1D3557",
    "badge_ok_bg": "#0C211A",
    "badge_ok_fg": "#34D399",
    "badge_ok_bd": "#164234",
    "badge_upd_bg": "#241A0B",
    "badge_upd_fg": "#FBBF24",
    "badge_upd_bd": "#523B13",
    "badge_busy_bg": "#142038",
    "badge_busy_fg": "#7DD3FC",
    "badge_busy_bd": "#1E40AF",
    "dot_online": "#22C55E",
    "dot_local": "#38BDF8",
    "dot_offline": "#EF4444",
    "dot_checking": "#F59E0B",
}

MONTHS_ES = {
    1: "ene.", 2: "feb.", 3: "mar.", 4: "abr.",
    5: "may.", 6: "jun.", 7: "jul.", 8: "ago.",
    9: "sep.", 10: "oct.", 11: "nov.", 12: "dic.",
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


def format_date_es(iso_date: str | None) -> str:
    """Convierte 'YYYY-MM-DD' en '18 dic. 2026'."""
    if not iso_date:
        return ""
    try:
        dt = datetime.strptime(iso_date[:10], "%Y-%m-%d")
        return f"{dt.day} {MONTHS_ES.get(dt.month, '')} {dt.year}"
    except ValueError:
        return iso_date[:10]


def build_cache_busted_url(url: str) -> str:
    """Agrega `?t=<timestamp>` (o `&t=<timestamp>`) para evitar respuestas cacheadas."""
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
    """Extrae un ZIP validando que ninguna ruta escape del directorio destino."""
    dest_resolved = destination.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            member_path = (dest_resolved / member.filename).resolve()
            if member_path != dest_resolved and dest_resolved not in member_path.parents:
                raise ValueError(f"Ruta insegura detectada en el ZIP: {member.filename}")
        zf.extractall(dest_resolved)


def open_folder_in_os(path: Path) -> None:
    """Abre una carpeta en el explorador del sistema operativo."""
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except OSError:
        pass


class IngTransportesHubApp:
    """Lanzador modular estilo ArtCraft para IngTransportes Hub."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.remote_manifest: dict[str, dict] = {}
        self.local_state: dict[str, dict] = {}
        self.busy_apps: dict[str, float] = {}
        self.is_checking_updates = False
        self._closing = False
        self._last_checked_time: datetime | None = None
        self._connection_mode = "checking"

        # Estado visual de filtros, vista y orden
        self.view_mode = "grid"  # "grid" | "table"
        self.filter_mode = "all"  # "all" | "installed" | "updates" | "not_installed"
        self.sort_var = tk.StringVar(value="Orden de la suite")
        self.search_var = tk.StringVar(value="")
        self._current_cols = 0

        # Caché en memoria de iconos Tk (evita recolección de basura)
        self._icon_full: dict[str, tk.PhotoImage] = {}
        self._icon_small: dict[str, tk.PhotoImage] = {}
        self._icon_fetching: set[str] = set()

        INSTALLED_DIR.mkdir(parents=True, exist_ok=True)
        TMP_DIR.mkdir(parents=True, exist_ok=True)
        ICON_CACHE_DIR.mkdir(parents=True, exist_ok=True)

        self._configure_styles()
        self._build_ui()
        self._load_local_state()
        self._render_all()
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
        self.root.geometry("1120x660")
        self.root.minsize(720, 480)
        self.root.configure(bg=COLORS["bg"])
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(
            "ArtCraft.Horizontal.TProgressbar",
            troughcolor="#161B24",
            background="#FFFFFF",
            bordercolor="#232832",
            lightcolor="#FFFFFF",
            darkcolor="#E2E8F0",
            thickness=4,
        )

    def _build_ui(self) -> None:
        # 1. CABECERA SUPERIOR
        header = tk.Frame(self.root, bg=COLORS["header"], height=56, padx=20)
        header.pack(side=tk.TOP, fill=tk.X)
        header.pack_propagate(False)

        brand = tk.Frame(header, bg=COLORS["header"])
        brand.pack(side=tk.LEFT, fill=tk.Y)

        tk.Label(
            brand,
            text="INGTRANSPORTES",
            bg=COLORS["header"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 13, "bold"),
        ).pack(side=tk.LEFT, pady=12)

        tk.Label(
            brand,
            text="HUB",
            bg=COLORS["btn_white"],
            fg=COLORS["btn_white_fg"],
            font=("Segoe UI", 8, "bold"),
            padx=9,
            pady=3,
        ).pack(side=tk.LEFT, padx=(10, 10))

        tk.Label(
            brand,
            text="INGTRANSPORTES APP SUITE",
            bg=COLORS["header"],
            fg=COLORS["text_muted"],
            font=("Segoe UI", 8, "bold"),
        ).pack(side=tk.LEFT)

        # Controles derecha de cabecera
        header_right = tk.Frame(header, bg=COLORS["header"])
        header_right.pack(side=tk.RIGHT, fill=tk.Y)

        self.refresh_btn = tk.Button(
            header_right,
            text="↻",
            bg=COLORS["btn_dark"],
            fg=COLORS["text_primary"],
            activebackground=COLORS["btn_dark_hover"],
            activeforeground="#FFFFFF",
            font=("Segoe UI", 12, "bold"),
            relief=tk.FLAT,
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            width=3,
            cursor="hand2",
            command=self.check_updates_async,
        )
        self.refresh_btn.pack(side=tk.RIGHT, pady=11, padx=(8, 0))

        tk.Button(
            header_right,
            text="GITHUB ↗",
            bg=COLORS["header"],
            fg=COLORS["text_secondary"],
            activebackground=COLORS["btn_dark"],
            activeforeground="#FFFFFF",
            font=("Segoe UI", 8, "bold"),
            relief=tk.FLAT,
            padx=10,
            pady=6,
            cursor="hand2",
            command=lambda: webbrowser.open(REPO_URL),
        ).pack(side=tk.RIGHT, pady=11, padx=(8, 0))

        # Selector CUADRÍCULA | TABLA
        view_box = tk.Frame(
            header_right,
            bg=COLORS["bar"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        view_box.pack(side=tk.RIGHT, pady=12, padx=(0, 8))

        self.view_grid_btn = tk.Button(
            view_box,
            text="CUADRÍCULA",
            font=("Segoe UI", 8, "bold"),
            relief=tk.FLAT,
            padx=11,
            pady=4,
            cursor="hand2",
            command=lambda: self.set_view_mode("grid"),
        )
        self.view_grid_btn.pack(side=tk.LEFT)

        self.view_table_btn = tk.Button(
            view_box,
            text="TABLA",
            font=("Segoe UI", 8, "bold"),
            relief=tk.FLAT,
            padx=11,
            pady=4,
            cursor="hand2",
            command=lambda: self.set_view_mode("table"),
        )
        self.view_table_btn.pack(side=tk.LEFT)

        # Línea divisoria
        tk.Frame(self.root, bg=COLORS["border"], height=1).pack(side=tk.TOP, fill=tk.X)

        # 2. BARRA DE FILTROS, BÚSQUEDA, ORDEN Y ACTUALIZACIÓN MASIVA
        ctrl_bar = tk.Frame(self.root, bg=COLORS["bar"], height=54, padx=20)
        ctrl_bar.pack(side=tk.TOP, fill=tk.X)
        ctrl_bar.pack_propagate(False)

        tabs_box = tk.Frame(
            ctrl_bar,
            bg=COLORS["bg"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        tabs_box.pack(side=tk.LEFT, pady=10)

        self.filter_buttons: dict[str, tk.Button] = {}
        for key, label in [
            ("all", "TODAS"),
            ("installed", "INSTALADAS"),
            ("updates", "ACTUALIZACIONES"),
            ("not_installed", "NO INSTALADAS"),
        ]:
            btn = tk.Button(
                tabs_box,
                text=f"{label} 0",
                font=("Segoe UI", 8, "bold"),
                relief=tk.FLAT,
                padx=11,
                pady=5,
                cursor="hand2",
                command=lambda k=key: self.set_filter_mode(k),
            )
            btn.pack(side=tk.LEFT)
            self.filter_buttons[key] = btn

        # Controles derecha de la barra
        ctrl_right = tk.Frame(ctrl_bar, bg=COLORS["bar"])
        ctrl_right.pack(side=tk.RIGHT, pady=10)

        self.update_all_btn = tk.Button(
            ctrl_right,
            text="TODO AL DÍA",
            font=("Segoe UI", 8, "bold"),
            relief=tk.FLAT,
            padx=14,
            pady=6,
            cursor="hand2",
            command=self.update_all_async,
        )
        self.update_all_btn.pack(side=tk.RIGHT, padx=(10, 0))

        search_wrap = tk.Frame(
            ctrl_right,
            bg=COLORS["bg"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        search_wrap.pack(side=tk.RIGHT, padx=(8, 0))

        self.search_entry = tk.Entry(
            search_wrap,
            textvariable=self.search_var,
            width=20,
            bg=COLORS["bg"],
            fg=COLORS["text_primary"],
            insertbackground=COLORS["text_primary"],
            relief=tk.FLAT,
            font=("Segoe UI", 9),
        )
        self.search_entry.pack(side=tk.LEFT, padx=8, pady=5)
        self.search_var.trace_add("write", lambda *_: self._render_apps())

        tk.Label(
            search_wrap,
            text="⌕",
            bg=COLORS["bg"],
            fg=COLORS["text_muted"],
            font=("Segoe UI", 10),
        ).pack(side=tk.RIGHT, padx=(0, 7))

        # Ordenar
        sort_menu = tk.OptionMenu(
            ctrl_right,
            self.sort_var,
            "Orden de la suite",
            "Nombre (A-Z)",
            "Actualizaciones primero",
            command=lambda _v: self._render_apps(),
        )
        sort_menu.config(
            bg=COLORS["bg"],
            fg=COLORS["text_primary"],
            activebackground=COLORS["btn_dark_hover"],
            activeforeground="#FFFFFF",
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            relief=tk.FLAT,
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=4,
            indicatoron=True,
        )
        sort_menu["menu"].config(
            bg=COLORS["card"],
            fg=COLORS["text_primary"],
            activebackground=COLORS["btn_white"],
            activeforeground=COLORS["btn_white_fg"],
            font=("Segoe UI", 8),
        )
        sort_menu.pack(side=tk.RIGHT, padx=(6, 0))

        tk.Label(
            ctrl_right,
            text="ORDENAR",
            bg=COLORS["bar"],
            fg=COLORS["text_muted"],
            font=("Segoe UI", 8, "bold"),
        ).pack(side=tk.RIGHT, padx=(6, 0))

        # Línea divisoria + barra de progreso fina
        tk.Frame(self.root, bg=COLORS["border"], height=1).pack(side=tk.TOP, fill=tk.X)

        self.progress_var = tk.DoubleVar(value=0.0)
        self.progress_bar = ttk.Progressbar(
            self.root,
            style="ArtCraft.Horizontal.TProgressbar",
            orient=tk.HORIZONTAL,
            mode="determinate",
            maximum=100.0,
            variable=self.progress_var,
        )
        self.progress_bar.pack(side=tk.TOP, fill=tk.X)

        # 3. ÁREA PRINCIPAL DESPLAZABLE
        body = tk.Frame(self.root, bg=COLORS["bg"])
        body.pack(fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(body, bg=COLORS["bg"], highlightthickness=0, bd=0)
        scrollbar = tk.Scrollbar(
            body,
            orient=tk.VERTICAL,
            command=self.canvas.yview,
            bg=COLORS["bar"],
            troughcolor=COLORS["bg"],
            activebackground=COLORS["border_strong"],
            relief=tk.FLAT,
            width=10,
        )
        self.content_frame = tk.Frame(self.canvas, bg=COLORS["bg"], padx=16, pady=16)

        self.content_frame.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas_window = self.canvas.create_window((0, 0), window=self.content_frame, anchor="nw")
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.configure(yscrollcommand=scrollbar.set)

        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.root.bind_all("<MouseWheel>", self._on_mousewheel)
        self.root.bind_all("<Button-4>", lambda _e: self.canvas.yview_scroll(-1, "units"))
        self.root.bind_all("<Button-5>", lambda _e: self.canvas.yview_scroll(1, "units"))

        # 4. BARRA INFERIOR DE ESTADO
        tk.Frame(self.root, bg=COLORS["border"], height=1).pack(side=tk.BOTTOM, fill=tk.X)
        footer = tk.Frame(self.root, bg=COLORS["header"], height=34, padx=20)
        footer.pack(side=tk.BOTTOM, fill=tk.X)
        footer.pack_propagate(False)

        footer_left = tk.Frame(footer, bg=COLORS["header"])
        footer_left.pack(side=tk.LEFT, fill=tk.Y)

        self.status_dot = tk.Label(
            footer_left,
            text="●",
            bg=COLORS["header"],
            fg=COLORS["dot_checking"],
            font=("Segoe UI", 9),
        )
        self.status_dot.pack(side=tk.LEFT)

        self.status_label = tk.Label(
            footer_left,
            text="COMPROBANDO CONEXIÓN...",
            bg=COLORS["header"],
            fg=COLORS["text_muted"],
            font=("Segoe UI", 8, "bold"),
        )
        self.status_label.pack(side=tk.LEFT, padx=(6, 0))

        self.activity_label = tk.Label(
            footer_left,
            text="",
            bg=COLORS["header"],
            fg=COLORS["text_secondary"],
            font=("Segoe UI", 8),
        )
        self.activity_label.pack(side=tk.LEFT, padx=(14, 0))

        footer_right = tk.Frame(footer, bg=COLORS["header"])
        footer_right.pack(side=tk.RIGHT, fill=tk.Y)

        tk.Label(
            footer_right,
            text=f"PYTHON · TKINTER {tk.TkVersion}",
            bg=COLORS["header"],
            fg=COLORS["text_muted"],
            font=("Segoe UI", 8, "bold"),
        ).pack(side=tk.RIGHT, padx=(14, 0))

        tk.Button(
            footer_right,
            text="CARPETA INSTALADOS",
            bg=COLORS["header"],
            fg=COLORS["text_muted"],
            activebackground=COLORS["btn_dark"],
            activeforeground="#FFFFFF",
            font=("Segoe UI", 8, "bold"),
            relief=tk.FLAT,
            cursor="hand2",
            command=lambda: open_folder_in_os(INSTALLED_DIR),
        ).pack(side=tk.RIGHT, padx=(14, 0))

        tk.Button(
            footer_right,
            text="GITHUB ↗",
            bg=COLORS["header"],
            fg=COLORS["text_muted"],
            activebackground=COLORS["btn_dark"],
            activeforeground="#FFFFFF",
            font=("Segoe UI", 8, "bold"),
            relief=tk.FLAT,
            cursor="hand2",
            command=lambda: webbrowser.open(REPO_URL),
        ).pack(side=tk.RIGHT)

    def _on_canvas_configure(self, event: tk.Event) -> None:
        self.canvas.itemconfigure(self.canvas_window, width=event.width)
        cols = self._calc_columns(event.width)
        if self.view_mode == "grid" and cols != self._current_cols:
            self._current_cols = cols
            self._render_apps()

    @staticmethod
    def _calc_columns(width: int) -> int:
        if width >= 1060:
            return 4
        if width >= 800:
            return 3
        if width >= 540:
            return 2
        return 1

    def _on_mousewheel(self, event: tk.Event) -> None:
        if self._closing:
            return
        delta = -1 if event.delta > 0 else 1
        self.canvas.yview_scroll(delta, "units")

    # --------------------------------------------------------------------------
    # ICONOS PNG NATIVOS (TKINTER PHOTOIMAGE)
    # --------------------------------------------------------------------------
    def _get_icon(self, app_id: str, meta: dict, small: bool = False) -> tk.PhotoImage | None:
        cache = self._icon_small if small else self._icon_full
        if app_id in cache:
            return cache[app_id]

        candidates: list[Path] = [
            INSTALLED_DIR / app_id / f"{app_id}.png",
            ASSETS_ICONS_DIR / f"{app_id}.png",
            ICON_CACHE_DIR / f"{app_id}.png",
        ]
        if meta.get("icon"):
            candidates.insert(1, BASE_DIR / str(meta["icon"]))

        for path in candidates:
            if path.is_file():
                try:
                    full_img = tk.PhotoImage(file=str(path))
                    # Ajustar si fuese más grande de 96px
                    if full_img.width() > 96:
                        factor = max(1, full_img.width() // 64)
                        full_img = full_img.subsample(factor, factor)
                    self._icon_full[app_id] = full_img
                    self._icon_small[app_id] = full_img.subsample(2, 2) if full_img.width() >= 48 else full_img
                    return self._icon_small[app_id] if small else self._icon_full[app_id]
                except tk.TclError:
                    pass

        # Si falta localmente y estamos online, descargar icono en segundo plano
        icon_url = meta.get("icon_url")
        if icon_url and not LOCAL_TEST_MODE and app_id not in self._icon_fetching:
            self._icon_fetching.add(app_id)
            threading.Thread(
                target=self._download_icon_worker,
                args=(app_id, str(icon_url)),
                daemon=True,
            ).start()
        return None

    def _download_icon_worker(self, app_id: str, icon_url: str) -> None:
        dest = ICON_CACHE_DIR / f"{app_id}.png"
        try:
            req = urllib.request.Request(
                build_cache_busted_url(icon_url),
                headers={"User-Agent": USER_AGENT},
            )
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
                data = resp.read()
            if data.startswith(b"\x89PNG"):
                dest.write_bytes(data)
                self._safe_ui(self._on_icon_downloaded, app_id)
        except (OSError, urllib.error.URLError):
            pass
        finally:
            self._icon_fetching.discard(app_id)

    def _on_icon_downloaded(self, app_id: str) -> None:
        self._icon_full.pop(app_id, None)
        self._icon_small.pop(app_id, None)
        self._render_apps()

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
    # CONSULTA DE ACTUALIZACIONES (API GITHUB + FALLBACK RAW)
    # --------------------------------------------------------------------------
    def check_updates_async(self) -> None:
        if self.is_checking_updates:
            return
        self.is_checking_updates = True
        self.refresh_btn.config(state=tk.DISABLED)
        self._set_connection_status("checking", "COMPROBANDO ACTUALIZACIONES...")
        self._set_activity("Consultando manifest.json...", 15.0)
        threading.Thread(target=self._check_updates_worker, daemon=True).start()

    def _check_updates_worker(self) -> None:
        try:
            if LOCAL_TEST_MODE:
                manifest_data = self._read_local_manifest()
                mode_key = "local"
                status_text = "MODO LOCAL · LEYENDO MANIFEST.JSON Y DIST/"
            else:
                manifest_data = self._fetch_remote_manifest()
                mode_key = "online"
                status_text = "COMPROBADO AHORA · CON GITHUB"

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
        for path in (BASE_DIR / "manifest.json", DIST_DIR / "manifest.json"):
            if path.is_file():
                return json.loads(path.read_text(encoding="utf-8"))
        raise FileNotFoundError("No se encontró manifest.json local.")

    def _on_manifest_success(
        self,
        parsed_manifest: dict[str, dict],
        mode_key: str,
        status_text: str,
    ) -> None:
        self.remote_manifest = parsed_manifest
        self.is_checking_updates = False
        self._last_checked_time = datetime.now()
        self.refresh_btn.config(state=tk.NORMAL)
        self._set_connection_status(mode_key, status_text)
        self._set_activity(f"{len(parsed_manifest)} aplicaciones sincronizadas", 0.0)
        self._render_all()

    def _on_manifest_error(self, error_detail: str) -> None:
        self.is_checking_updates = False
        self.refresh_btn.config(state=tk.NORMAL)
        self._set_connection_status("offline", "SIN CONEXIÓN · MODO OFFLINE")
        self._set_activity(f"Aviso: {error_detail[:65]}", 0.0)
        self._render_all()

    # --------------------------------------------------------------------------
    # DESCARGA, VALIDACIÓN SHA-256 E INSTALACIÓN / ACTUALIZACIÓN
    # --------------------------------------------------------------------------
    def update_all_async(self) -> None:
        pending = [
            app_id
            for app_id in self._ordered_app_ids()
            if self._app_state(app_id) == "update" and app_id not in self.busy_apps
        ]
        if not pending:
            return
        threading.Thread(target=self._update_all_worker, args=(pending,), daemon=True).start()

    def _update_all_worker(self, app_ids: list[str]) -> None:
        for app_id in app_ids:
            remote_app = self.remote_manifest.get(app_id)
            if not remote_app:
                continue
            self.busy_apps[app_id] = 0.0
            self._safe_ui(self._render_all)
            self._install_worker(remote_app)

    def install_or_update_async(self, app_id: str) -> None:
        if app_id in self.busy_apps:
            return
        remote_app = self.remote_manifest.get(app_id)
        if not remote_app:
            messagebox.showerror(
                "IngTransportes Hub",
                "No hay metadatos remotos disponibles para esta aplicación.",
                parent=self.root,
            )
            return

        self.busy_apps[app_id] = 0.0
        self._render_all()
        self._set_activity(f"Preparando {remote_app.get('name', app_id)}...", 0.0)
        threading.Thread(target=self._install_worker, args=(remote_app,), daemon=True).start()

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
            if LOCAL_TEST_MODE:
                source_zip = self._resolve_local_zip(remote_app)
                self._copy_chunked(source_zip, tmp_zip, app_id, app_name)
            else:
                self._download_chunked(str(remote_app["url"]), tmp_zip, app_id, app_name)

            self._safe_ui(self._set_activity, f"Verificando SHA-256 de {app_name}...", 88.0)
            if not expected_sha:
                raise ValueError("El manifiesto no contiene hash SHA-256; instalación cancelada.")

            actual_sha = compute_sha256(tmp_zip).lower()
            if actual_sha != expected_sha:
                raise ValueError(
                    f"El hash SHA-256 no coincide para {app_name}.\n"
                    f"Esperado: {expected_sha}\nObtenido: {actual_sha}"
                )

            self._safe_ui(self._set_activity, f"Extrayendo {app_name} v{version}...", 95.0)
            if stage_dir.exists():
                shutil.rmtree(stage_dir)
            stage_dir.mkdir(parents=True, exist_ok=True)

            safe_extract_zip(tmp_zip, stage_dir)
            if not (stage_dir / entry_point).is_file():
                raise FileNotFoundError(f"El paquete ZIP no contiene '{entry_point}'.")

            target_dir = INSTALLED_DIR / app_id
            if target_dir.exists():
                shutil.rmtree(target_dir)
            shutil.move(str(stage_dir), str(target_dir))

            installed_record = {
                "id": app_id,
                "order": remote_app.get("order", 99),
                "name": app_name,
                "short_name": remote_app.get("short_name", app_name),
                "accent": remote_app.get("accent", "#60A5FA"),
                "description": remote_app.get("description", ""),
                "version": version,
                "released_at": remote_app.get("released_at", ""),
                "entry_point": entry_point,
                "icon": remote_app.get("icon", ""),
                "icon_url": remote_app.get("icon_url", ""),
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
        raise FileNotFoundError(f"No se encontró el .zip en dist/ para '{remote_app.get('id')}'.")

    def _copy_chunked(self, src: Path, dst: Path, app_id: str, app_name: str) -> None:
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
                self.busy_apps[app_id] = pct
                self._safe_ui(self._set_activity, f"Copiando {app_name}... {int(pct)}%", pct)

    def _download_chunked(self, url: str, dst: Path, app_id: str, app_name: str) -> None:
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
                        msg = f"Descargando {app_name}... {int((downloaded / total_bytes) * 100)}%"
                    else:
                        pct = 50.0
                        msg = f"Descargando {app_name}... {downloaded // 1024} KB"
                    self.busy_apps[app_id] = pct
                    self._safe_ui(self._set_activity, msg, pct)

    def _on_install_success(self, app_id: str, record: dict) -> None:
        self.busy_apps.pop(app_id, None)
        self.local_state[app_id] = record
        self._save_local_state()
        self._icon_full.pop(app_id, None)
        self._icon_small.pop(app_id, None)
        self._set_activity(f"{record['name']} v{record['version']} lista", 100.0)
        self._render_all()
        self.root.after(1400, lambda: self.progress_var.set(0.0) if not self.busy_apps else None)

    def _on_install_error(self, app_id: str, app_name: str, error_msg: str) -> None:
        self.busy_apps.pop(app_id, None)
        self._set_activity(f"Error en {app_name}", 0.0)
        self._render_all()
        messagebox.showerror(
            "Error de instalación",
            f"No se pudo completar la operación para {app_name}:\n\n{error_msg}",
            parent=self.root,
        )

    # --------------------------------------------------------------------------
    # LANZAMIENTO, DESINSTALACIÓN Y MENÚ CONTEXTUAL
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
            self._render_all()
            return
        try:
            subprocess.Popen([sys.executable, str(entry_path)], cwd=str(app_dir))
            self._set_activity(f"Iniciada {local_app.get('name', app_id)} v{local_app.get('version')}", 0.0)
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
        if not messagebox.askyesno(
            "Desinstalar aplicación",
            f"¿Seguro que deseas desinstalar {app_name} v{local_app.get('version')}?",
            parent=self.root,
        ):
            return
        target_dir = INSTALLED_DIR / app_id
        if target_dir.exists():
            shutil.rmtree(target_dir, ignore_errors=True)
        self.local_state.pop(app_id, None)
        self._save_local_state()
        self._set_activity(f"{app_name} desinstalada", 0.0)
        self._render_all()

    def _show_card_menu(self, widget: tk.Widget, app_id: str) -> None:
        menu = tk.Menu(
            self.root,
            tearoff=0,
            bg=COLORS["card_hover"],
            fg=COLORS["text_primary"],
            activebackground=COLORS["btn_white"],
            activeforeground=COLORS["btn_white_fg"],
            font=("Segoe UI", 9),
        )
        state = self._app_state(app_id)
        if state in ("ok", "update"):
            menu.add_command(label="Abrir", command=lambda: self.launch_app(app_id))
            menu.add_command(label="Abrir carpeta local", command=lambda: open_folder_in_os(INSTALLED_DIR / app_id))
            menu.add_command(label="Ver en GitHub", command=lambda: webbrowser.open(REPO_URL))
            menu.add_separator()
            menu.add_command(label="Desinstalar", command=lambda: self.uninstall_app(app_id))
        else:
            if app_id in self.remote_manifest:
                menu.add_command(label="Instalar", command=lambda: self.install_or_update_async(app_id))
            menu.add_command(label="Ver en GitHub", command=lambda: webbrowser.open(REPO_URL))

        x = widget.winfo_rootx()
        y = widget.winfo_rooty() + widget.winfo_height()
        menu.tk_popup(x, y)

    # --------------------------------------------------------------------------
    # FILTROS, ORDEN Y RENDERIZADO
    # --------------------------------------------------------------------------
    def set_view_mode(self, mode: str) -> None:
        if self.view_mode != mode:
            self.view_mode = mode
            self._render_all()

    def set_filter_mode(self, mode: str) -> None:
        if self.filter_mode != mode:
            self.filter_mode = mode
            self._render_all()

    def _set_connection_status(self, state: str, text: str) -> None:
        self._connection_mode = state
        color_map = {
            "online": COLORS["dot_online"],
            "local": COLORS["dot_local"],
            "offline": COLORS["dot_offline"],
            "checking": COLORS["dot_checking"],
        }
        self.status_dot.config(fg=color_map.get(state, COLORS["dot_checking"]))
        self.status_label.config(text=text)

    def _set_activity(self, message: str, progress: float) -> None:
        self.activity_label.config(text=message)
        self.progress_var.set(progress)

    def _merged_meta(self, app_id: str) -> dict:
        meta = dict(self.local_state.get(app_id, {}))
        meta.update(self.remote_manifest.get(app_id, {}))
        return meta

    def _app_state(self, app_id: str) -> str:
        if app_id in self.busy_apps:
            return "busy"
        local_app = self.local_state.get(app_id)
        remote_app = self.remote_manifest.get(app_id)
        if not local_app:
            return "not_installed"
        if remote_app and is_newer_version(remote_app.get("version"), local_app.get("version")):
            return "update"
        return "ok"

    def _ordered_app_ids(self) -> list[str]:
        all_ids = list(dict.fromkeys(list(self.remote_manifest.keys()) + list(self.local_state.keys())))
        sort_choice = self.sort_var.get()
        if sort_choice == "Nombre (A-Z)":
            return sorted(all_ids, key=lambda aid: str(self._merged_meta(aid).get("name", aid)).lower())
        if sort_choice == "Actualizaciones primero":
            rank = {"update": 0, "busy": 1, "not_installed": 2, "ok": 3}
            return sorted(
                all_ids,
                key=lambda aid: (rank.get(self._app_state(aid), 9), int(self._merged_meta(aid).get("order", 99))),
            )
        return sorted(
            all_ids,
            key=lambda aid: (int(self._merged_meta(aid).get("order", 99)), str(self._merged_meta(aid).get("name", aid)).lower()),
        )

    def _render_all(self) -> None:
        self._update_controls()
        self._render_apps()

    def _update_controls(self) -> None:
        # Toggle vista CUADRÍCULA | TABLA
        for btn, mode in ((self.view_grid_btn, "grid"), (self.view_table_btn, "table")):
            active = self.view_mode == mode
            btn.config(
                bg=COLORS["btn_white"] if active else COLORS["bar"],
                fg=COLORS["btn_white_fg"] if active else COLORS["text_secondary"],
                activebackground=COLORS["btn_white_hover"] if active else COLORS["btn_dark_hover"],
                activeforeground=COLORS["btn_white_fg"] if active else "#FFFFFF",
            )

        # Contadores de filtros
        all_ids = self._ordered_app_ids()
        installed_cnt = sum(1 for aid in all_ids if aid in self.local_state)
        updates_cnt = sum(1 for aid in all_ids if self._app_state(aid) == "update")
        not_inst_cnt = len(all_ids) - installed_cnt

        labels = {
            "all": f"TODAS  {len(all_ids)}",
            "installed": f"INSTALADAS  {installed_cnt}",
            "updates": f"ACTUALIZACIONES  {updates_cnt}",
            "not_installed": f"NO INSTALADAS  {not_inst_cnt}",
        }
        for key, btn in self.filter_buttons.items():
            active = self.filter_mode == key
            btn.config(
                text=labels[key],
                bg=COLORS["btn_white"] if active else COLORS["bg"],
                fg=COLORS["btn_white_fg"] if active else COLORS["text_secondary"],
                activebackground=COLORS["btn_white_hover"] if active else COLORS["btn_dark_hover"],
                activeforeground=COLORS["btn_white_fg"] if active else "#FFFFFF",
            )

        # Botón masivo de actualización
        if updates_cnt > 0:
            noun = "APLICACIÓN" if updates_cnt == 1 else "APLICACIONES"
            self.update_all_btn.config(
                text=f"ACTUALIZAR {updates_cnt} {noun}",
                bg=COLORS["btn_white"],
                fg=COLORS["btn_white_fg"],
                activebackground=COLORS["btn_white_hover"],
                activeforeground=COLORS["btn_white_fg"],
                state=tk.NORMAL,
            )
        else:
            self.update_all_btn.config(
                text="TODO AL DÍA",
                bg=COLORS["btn_dark"],
                fg=COLORS["text_muted"],
                state=tk.DISABLED,
            )

    def _filtered_app_ids(self) -> list[str]:
        query = self.search_var.get().strip().lower()
        result: list[str] = []
        for aid in self._ordered_app_ids():
            state = self._app_state(aid)
            if self.filter_mode == "installed" and aid not in self.local_state:
                continue
            if self.filter_mode == "updates" and state != "update":
                continue
            if self.filter_mode == "not_installed" and aid in self.local_state:
                continue
            if query:
                meta = self._merged_meta(aid)
                haystack = f"{meta.get('name', '')} {meta.get('short_name', '')} {meta.get('description', '')} {aid}".lower()
                if query not in haystack:
                    continue
            result.append(aid)
        return result

    def _render_apps(self) -> None:
        for child in self.content_frame.winfo_children():
            child.destroy()

        app_ids = self._filtered_app_ids()
        if not app_ids:
            empty = tk.Frame(
                self.content_frame,
                bg=COLORS["card"],
                highlightbackground=COLORS["border"],
                highlightthickness=1,
                padx=24,
                pady=28,
            )
            empty.pack(fill=tk.X)
            tk.Label(
                empty,
                text="NO HAY APLICACIONES PARA MOSTRAR",
                bg=COLORS["card"],
                fg=COLORS["text_primary"],
                font=("Segoe UI", 11, "bold"),
            ).pack(anchor="w")
            tk.Label(
                empty,
                text="Ajusta el filtro o la búsqueda, o pulsa el botón ↻ para consultar GitHub.",
                bg=COLORS["card"],
                fg=COLORS["text_secondary"],
                font=("Segoe UI", 9),
                pady=6,
            ).pack(anchor="w")
            return

        if self.view_mode == "table":
            self._render_table_view(app_ids)
        else:
            self._render_grid_view(app_ids)

    def _render_grid_view(self, app_ids: list[str]) -> None:
        canvas_w = self.canvas.winfo_width()
        cols = self._calc_columns(canvas_w if canvas_w > 100 else 1120)
        self._current_cols = cols

        for c in range(cols):
            self.content_frame.columnconfigure(c, weight=1, uniform="cards")

        for idx, app_id in enumerate(app_ids):
            r = idx // cols
            c = idx % cols
            card = self._build_grid_card(self.content_frame, app_id, idx + 1)
            card.grid(row=r, column=c, sticky="nsew", padx=5, pady=5)

    def _build_grid_card(self, parent: tk.Widget, app_id: str, display_idx: int) -> tk.Frame:
        meta = self._merged_meta(app_id)
        remote_app = self.remote_manifest.get(app_id)
        local_app = self.local_state.get(app_id)
        state = self._app_state(app_id)

        order_num = int(meta.get("order", display_idx))
        accent = str(meta.get("accent", "#60A5FA"))
        full_name = str(meta.get("name", app_id))
        short_name = str(meta.get("short_name", "") or full_name.replace("IngTransportes ", ""))
        prefix_name = full_name[:-len(short_name)].strip() if full_name.endswith(short_name) and full_name != short_name else ""
        description = str(meta.get("description", ""))
        local_ver = local_app.get("version") if local_app else None
        remote_ver = remote_app.get("version") if remote_app else None
        released_txt = format_date_es(str(meta.get("released_at", "")))

        card = tk.Frame(
            parent,
            bg=COLORS["card"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            padx=14,
            pady=12,
        )

        # Fila superior: insignia numérica 01 + enlace GITHUB
        top_row = tk.Frame(card, bg=COLORS["card"])
        top_row.pack(fill=tk.X, pady=(0, 12))

        tk.Label(
            top_row,
            text=f"{order_num:02d}",
            bg=accent,
            fg="#0A0C10",
            font=("Consolas", 8, "bold"),
            padx=6,
            pady=2,
        ).pack(side=tk.LEFT)

        tk.Button(
            top_row,
            text="GITHUB ↗",
            bg=COLORS["card"],
            fg=COLORS["text_muted"],
            activebackground=COLORS["card"],
            activeforeground=COLORS["text_primary"],
            font=("Segoe UI", 8, "bold"),
            relief=tk.FLAT,
            bd=0,
            cursor="hand2",
            command=lambda: webbrowser.open(REPO_URL),
        ).pack(side=tk.RIGHT)

        # Fila icono + título bicolor + descripción
        head_row = tk.Frame(card, bg=COLORS["card"])
        head_row.pack(fill=tk.X, pady=(0, 12))

        icon_img = self._get_icon(app_id, meta, small=False)
        if icon_img is not None:
            tk.Label(
                head_row,
                image=icon_img,
                bg=COLORS["card"],
                bd=0,
            ).pack(side=tk.LEFT, padx=(0, 12))
        else:
            initials = short_name[:2].upper()
            tk.Label(
                head_row,
                text=initials,
                bg=accent,
                fg="#0A0C10",
                font=("Segoe UI", 16, "bold"),
                width=4,
                height=2,
            ).pack(side=tk.LEFT, padx=(0, 12))

        text_col = tk.Frame(head_row, bg=COLORS["card"])
        text_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        if prefix_name:
            tk.Label(
                text_col,
                text=prefix_name.upper(),
                bg=COLORS["card"],
                fg=COLORS["text_secondary"],
                font=("Segoe UI", 7, "bold"),
                anchor="w",
            ).pack(anchor="w")

        tk.Label(
            text_col,
            text=short_name,
            bg=COLORS["card"],
            fg=accent,
            font=("Segoe UI", 15, "bold"),
            anchor="w",
        ).pack(anchor="w")

        tk.Label(
            text_col,
            text=description,
            bg=COLORS["card"],
            fg=COLORS["text_secondary"],
            font=("Segoe UI", 8),
            wraplength=155,
            justify=tk.LEFT,
            anchor="w",
        ).pack(anchor="w", pady=(2, 0))

        # Etiqueta de estado
        if state == "busy":
            pct = int(self.busy_apps.get(app_id, 0.0))
            st_txt = f"INSTALANDO · {pct}%"
            st_bg, st_fg, st_bd = COLORS["badge_busy_bg"], COLORS["badge_busy_fg"], COLORS["badge_busy_bd"]
        elif state == "update":
            st_txt = "ACTUALIZACIÓN DISPONIBLE"
            st_bg, st_fg, st_bd = COLORS["badge_upd_bg"], COLORS["badge_upd_fg"], COLORS["badge_upd_bd"]
        elif state == "ok":
            st_txt = "AL DÍA"
            st_bg, st_fg, st_bd = COLORS["badge_ok_bg"], COLORS["badge_ok_fg"], COLORS["badge_ok_bd"]
        else:
            st_txt = "DISPONIBLE PARA INSTALAR"
            st_bg, st_fg, st_bd = COLORS["badge_avail_bg"], COLORS["badge_avail_fg"], COLORS["badge_avail_bd"]

        badge_wrap = tk.Frame(card, bg=st_bd, padx=1, pady=1)
        badge_wrap.pack(anchor="w", pady=(0, 8))
        tk.Label(
            badge_wrap,
            text=st_txt,
            bg=st_bg,
            fg=st_fg,
            font=("Segoe UI", 7, "bold"),
            padx=8,
            pady=3,
        ).pack()

        # Línea de versión + fecha
        if state == "update":
            ver_line = f"{local_ver} instalada → {remote_ver} publicada"
        elif local_ver:
            ver_line = f"Versión {local_ver} instalada"
        elif remote_ver:
            ver_line = f"Versión {remote_ver}"
        else:
            ver_line = "Sin conexión"
        if released_txt:
            ver_line += f" · {released_txt}"

        tk.Label(
            card,
            text=ver_line,
            bg=COLORS["card"],
            fg=COLORS["text_muted"],
            font=("Segoe UI", 8),
            anchor="w",
        ).pack(anchor="w", pady=(0, 14))

        # Fila inferior: botón principal blanco de alto contraste + menú '...'
        btn_row = tk.Frame(card, bg=COLORS["card"])
        btn_row.pack(side=tk.BOTTOM, fill=tk.X)

        more_btn = tk.Button(
            btn_row,
            text="⋯",
            bg=COLORS["btn_dark"],
            fg=COLORS["text_primary"],
            activebackground=COLORS["btn_dark_hover"],
            activeforeground="#FFFFFF",
            font=("Segoe UI", 10, "bold"),
            relief=tk.FLAT,
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            width=3,
            pady=6,
            cursor="hand2",
        )
        more_btn.config(command=lambda w=more_btn, aid=app_id: self._show_card_menu(w, aid))
        more_btn.pack(side=tk.RIGHT, padx=(6, 0))

        if state == "busy":
            tk.Button(
                btn_row,
                text="PROCESANDO...",
                bg=COLORS["btn_dark"],
                fg=COLORS["text_secondary"],
                font=("Segoe UI", 8, "bold"),
                relief=tk.FLAT,
                pady=8,
                state=tk.DISABLED,
            ).pack(side=tk.LEFT, fill=tk.X, expand=True)
        elif state == "update":
            tk.Button(
                btn_row,
                text=f"ACTUALIZAR A v{remote_ver}",
                bg=COLORS["btn_white"],
                fg=COLORS["btn_white_fg"],
                activebackground=COLORS["btn_white_hover"],
                activeforeground=COLORS["btn_white_fg"],
                font=("Segoe UI", 8, "bold"),
                relief=tk.FLAT,
                pady=8,
                cursor="hand2",
                command=lambda aid=app_id: self.install_or_update_async(aid),
            ).pack(side=tk.LEFT, fill=tk.X, expand=True)

            tk.Button(
                btn_row,
                text="ABRIR",
                bg=COLORS["btn_dark"],
                fg=COLORS["text_primary"],
                activebackground=COLORS["btn_dark_hover"],
                activeforeground="#FFFFFF",
                font=("Segoe UI", 8, "bold"),
                relief=tk.FLAT,
                highlightbackground=COLORS["border"],
                highlightthickness=1,
                padx=10,
                pady=7,
                cursor="hand2",
                command=lambda aid=app_id: self.launch_app(aid),
            ).pack(side=tk.RIGHT, padx=(6, 0))
        elif state == "ok":
            tk.Button(
                btn_row,
                text="ABRIR",
                bg=COLORS["btn_white"],
                fg=COLORS["btn_white_fg"],
                activebackground=COLORS["btn_white_hover"],
                activeforeground=COLORS["btn_white_fg"],
                font=("Segoe UI", 8, "bold"),
                relief=tk.FLAT,
                pady=8,
                cursor="hand2",
                command=lambda aid=app_id: self.launch_app(aid),
            ).pack(side=tk.LEFT, fill=tk.X, expand=True)
        else:
            can_install = remote_app is not None
            tk.Button(
                btn_row,
                text="INSTALAR",
                bg=COLORS["btn_white"] if can_install else COLORS["btn_dark"],
                fg=COLORS["btn_white_fg"] if can_install else COLORS["text_muted"],
                activebackground=COLORS["btn_white_hover"],
                activeforeground=COLORS["btn_white_fg"],
                font=("Segoe UI", 8, "bold"),
                relief=tk.FLAT,
                pady=8,
                cursor="hand2" if can_install else "arrow",
                state=tk.NORMAL if can_install else tk.DISABLED,
                command=lambda aid=app_id: self.install_or_update_async(aid),
            ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        return card

    def _render_table_view(self, app_ids: list[str]) -> None:
        self.content_frame.columnconfigure(0, weight=1)
        table = tk.Frame(
            self.content_frame,
            bg=COLORS["card"],
            highlightbackground=COLORS["border"],
            highlightthickness=1,
        )
        table.grid(row=0, column=0, sticky="nsew")

        for idx, app_id in enumerate(app_ids):
            if idx > 0:
                tk.Frame(table, bg=COLORS["border"], height=1).pack(fill=tk.X)
            self._build_table_row(table, app_id, idx + 1)

    def _build_table_row(self, parent: tk.Widget, app_id: str, display_idx: int) -> None:
        meta = self._merged_meta(app_id)
        remote_app = self.remote_manifest.get(app_id)
        local_app = self.local_state.get(app_id)
        state = self._app_state(app_id)

        order_num = int(meta.get("order", display_idx))
        accent = str(meta.get("accent", "#60A5FA"))
        short_name = str(meta.get("short_name", app_id))
        local_ver = local_app.get("version") if local_app else "—"
        remote_ver = remote_app.get("version") if remote_app else "Offline"

        row = tk.Frame(parent, bg=COLORS["card"], padx=14, pady=10)
        row.pack(fill=tk.X)

        tk.Label(
            row,
            text=f"{order_num:02d}",
            bg=accent,
            fg="#0A0C10",
            font=("Consolas", 8, "bold"),
            padx=6,
            pady=2,
        ).pack(side=tk.LEFT, padx=(0, 12))

        icon_img = self._get_icon(app_id, meta, small=True)
        if icon_img is not None:
            tk.Label(row, image=icon_img, bg=COLORS["card"]).pack(side=tk.LEFT, padx=(0, 12))

        name_col = tk.Frame(row, bg=COLORS["card"])
        name_col.pack(side=tk.LEFT, fill=tk.X, expand=True)

        title_line = tk.Frame(name_col, bg=COLORS["card"])
        title_line.pack(anchor="w")
        tk.Label(title_line, text="IngTransportes ", bg=COLORS["card"], fg=COLORS["text_primary"], font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT)
        tk.Label(title_line, text=short_name, bg=COLORS["card"], fg=accent, font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT)

        tk.Label(
            name_col,
            text=str(meta.get("description", "")),
            bg=COLORS["card"],
            fg=COLORS["text_secondary"],
            font=("Segoe UI", 8),
        ).pack(anchor="w")

        tk.Label(
            row,
            text=f"Local: {local_ver}  ·  Remota: {remote_ver}",
            bg=COLORS["card"],
            fg=COLORS["text_muted"],
            font=("Consolas", 8),
            width=28,
            anchor="e",
        ).pack(side=tk.LEFT, padx=10)

        more_btn = tk.Button(
            row,
            text="⋯",
            bg=COLORS["btn_dark"],
            fg=COLORS["text_primary"],
            font=("Segoe UI", 9, "bold"),
            relief=tk.FLAT,
            highlightbackground=COLORS["border"],
            highlightthickness=1,
            width=3,
            pady=5,
            cursor="hand2",
        )
        more_btn.config(command=lambda w=more_btn, aid=app_id: self._show_card_menu(w, aid))
        more_btn.pack(side=tk.RIGHT, padx=(6, 0))

        if state == "update":
            tk.Button(
                row,
                text=f"ACTUALIZAR A v{remote_ver}",
                bg=COLORS["btn_white"],
                fg=COLORS["btn_white_fg"],
                font=("Segoe UI", 8, "bold"),
                relief=tk.FLAT,
                padx=14,
                pady=6,
                cursor="hand2",
                command=lambda aid=app_id: self.install_or_update_async(aid),
            ).pack(side=tk.RIGHT)
        elif state == "ok":
            tk.Button(
                row,
                text="ABRIR",
                bg=COLORS["btn_white"],
                fg=COLORS["btn_white_fg"],
                font=("Segoe UI", 8, "bold"),
                relief=tk.FLAT,
                padx=18,
                pady=6,
                cursor="hand2",
                command=lambda aid=app_id: self.launch_app(aid),
            ).pack(side=tk.RIGHT)
        elif state == "busy":
            tk.Button(
                row,
                text="PROCESANDO...",
                bg=COLORS["btn_dark"],
                fg=COLORS["text_secondary"],
                font=("Segoe UI", 8, "bold"),
                relief=tk.FLAT,
                padx=14,
                pady=6,
                state=tk.DISABLED,
            ).pack(side=tk.RIGHT)
        else:
            can_install = remote_app is not None
            tk.Button(
                row,
                text="INSTALAR",
                bg=COLORS["btn_white"] if can_install else COLORS["btn_dark"],
                fg=COLORS["btn_white_fg"] if can_install else COLORS["text_muted"],
                font=("Segoe UI", 8, "bold"),
                relief=tk.FLAT,
                padx=18,
                pady=6,
                cursor="hand2" if can_install else "arrow",
                state=tk.NORMAL if can_install else tk.DISABLED,
                command=lambda aid=app_id: self.install_or_update_async(aid),
            ).pack(side=tk.RIGHT)


def main() -> None:
    root = tk.Tk()
    IngTransportesHubApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
