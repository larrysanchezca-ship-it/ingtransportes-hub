"""IngTransportes CAD - Dibujo técnico 2D básico para IngTransportes Hub."""

import math
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
from xml.sax.saxutils import escape

APP_VERSION = "1.0.0"
APP_TITLE = "IngTransportes CAD"

CAD_BG = "#0B1324"
GRID_MINOR = "#17233B"
GRID_MAJOR = "#243554"
GRID_STEP = 20

CAD_COLORS = [
    ("Cian", "#38BDF8"),
    ("Blanco", "#F8FAFC"),
    ("Amarillo", "#FACC15"),
    ("Verde", "#4ADE80"),
    ("Rojo", "#F87171"),
    ("Naranja", "#FB923C"),
]

TOOLS = [
    ("line", "Línea"),
    ("rect", "Rectángulo"),
    ("circle", "Círculo"),
    ("dim", "Cota"),
    ("text", "Texto"),
]


class IngTransportesCadApp:
    """Aplicación CAD 2D básica con grilla, snap, ortho, cotas y exportación SVG/DXF."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.current_tool = "line"
        self.current_color = CAD_COLORS[0][1]
        self.current_color_name = CAD_COLORS[0][0]
        self.line_width = 2

        self.show_grid = True
        self.snap_enabled = True
        self.ortho_enabled = False

        self.start_pt: tuple[int, int] | None = None
        self.preview_items: list[int] = []
        self.entities: list[dict] = []

        self.tool_buttons: dict[str, tk.Button] = {}
        self.color_buttons: dict[str, tk.Button] = {}

        self._build_ui()
        self._bind_shortcuts()
        self._draw_grid()
        self._refresh_ui_state()

    def _build_ui(self) -> None:
        self.root.title(f"{APP_TITLE} v{APP_VERSION}")
        self.root.geometry("1040x700")
        self.root.minsize(800, 520)
        self.root.configure(bg="#0F172A")

        # Barra 1: Herramientas de dibujo y exportación
        top_bar = tk.Frame(self.root, bg="#1E293B", padx=12, pady=8)
        top_bar.pack(side=tk.TOP, fill=tk.X)

        tk.Label(
            top_bar,
            text=f"{APP_TITLE} v{APP_VERSION}",
            bg="#0284C7",
            fg="#FFFFFF",
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=4,
        ).pack(side=tk.LEFT, padx=(0, 12))

        for tool_id, label in TOOLS:
            btn = tk.Button(
                top_bar,
                text=label,
                bg="#334155",
                fg="#F8FAFC",
                activebackground="#475569",
                activeforeground="#FFFFFF",
                font=("Segoe UI", 9, "bold"),
                relief=tk.FLAT,
                padx=10,
                pady=4,
                cursor="hand2",
                command=lambda tid=tool_id: self.select_tool(tid),
            )
            btn.pack(side=tk.LEFT, padx=2)
            self.tool_buttons[tool_id] = btn

        tk.Label(
            top_bar,
            text="Grosor:",
            bg="#1E293B",
            fg="#CBD5E1",
            font=("Segoe UI", 9),
        ).pack(side=tk.LEFT, padx=(12, 4))

        self.width_spin = tk.Spinbox(
            top_bar,
            from_=1,
            to=6,
            width=3,
            font=("Segoe UI", 9, "bold"),
            bg="#0F172A",
            fg="#F8FAFC",
            buttonbackground="#334155",
            command=self._on_width_change,
        )
        self.width_spin.delete(0, tk.END)
        self.width_spin.insert(0, str(self.line_width))
        self.width_spin.pack(side=tk.LEFT, padx=(0, 8))

        tk.Button(
            top_bar,
            text="Limpiar",
            bg="#DC2626",
            fg="#FFFFFF",
            activebackground="#B91C1C",
            activeforeground="#FFFFFF",
            font=("Segoe UI", 9, "bold"),
            relief=tk.FLAT,
            padx=10,
            pady=4,
            cursor="hand2",
            command=self.clear_drawing,
        ).pack(side=tk.RIGHT, padx=(4, 0))

        tk.Button(
            top_bar,
            text="Exportar DXF/SVG",
            bg="#16A34A",
            fg="#FFFFFF",
            activebackground="#15803D",
            activeforeground="#FFFFFF",
            font=("Segoe UI", 9, "bold"),
            relief=tk.FLAT,
            padx=10,
            pady=4,
            cursor="hand2",
            command=self.export_drawing,
        ).pack(side=tk.RIGHT, padx=4)

        self.undo_btn = tk.Button(
            top_bar,
            text="Deshacer",
            bg="#334155",
            fg="#F8FAFC",
            activebackground="#475569",
            activeforeground="#FFFFFF",
            font=("Segoe UI", 9, "bold"),
            relief=tk.FLAT,
            padx=10,
            pady=4,
            cursor="hand2",
            command=self.undo_last,
        )
        self.undo_btn.pack(side=tk.RIGHT, padx=4)

        # Barra 2: Colores de capa y ayudas CAD (Grilla, Snap, Ortho)
        aux_bar = tk.Frame(self.root, bg="#162032", padx=12, pady=6)
        aux_bar.pack(side=tk.TOP, fill=tk.X)

        tk.Label(
            aux_bar,
            text="Capa:",
            bg="#162032",
            fg="#CBD5E1",
            font=("Segoe UI", 9),
        ).pack(side=tk.LEFT, padx=(0, 6))

        for name, hex_color in CAD_COLORS:
            btn = tk.Button(
                aux_bar,
                bg=hex_color,
                activebackground=hex_color,
                width=3,
                relief=tk.RAISED,
                bd=2,
                cursor="hand2",
                command=lambda n=name, c=hex_color: self.select_color(n, c),
            )
            btn.pack(side=tk.LEFT, padx=2)
            self.color_buttons[hex_color] = btn

        self.grid_btn = tk.Button(
            aux_bar,
            text="Grilla: ON",
            font=("Segoe UI", 8, "bold"),
            relief=tk.FLAT,
            padx=10,
            pady=3,
            cursor="hand2",
            command=self.toggle_grid,
        )
        self.grid_btn.pack(side=tk.LEFT, padx=(18, 4))

        self.snap_btn = tk.Button(
            aux_bar,
            text="Snap: ON",
            font=("Segoe UI", 8, "bold"),
            relief=tk.FLAT,
            padx=10,
            pady=3,
            cursor="hand2",
            command=self.toggle_snap,
        )
        self.snap_btn.pack(side=tk.LEFT, padx=4)

        self.ortho_btn = tk.Button(
            aux_bar,
            text="Ortho: OFF",
            font=("Segoe UI", 8, "bold"),
            relief=tk.FLAT,
            padx=10,
            pady=3,
            cursor="hand2",
            command=self.toggle_ortho,
        )
        self.ortho_btn.pack(side=tk.LEFT, padx=4)

        self.measure_label = tk.Label(
            aux_bar,
            text="",
            bg="#162032",
            fg="#FACC15",
            font=("Consolas", 9, "bold"),
        )
        self.measure_label.pack(side=tk.RIGHT, padx=6)

        # Lienzo CAD
        canvas_frame = tk.Frame(self.root, bg="#0F172A", padx=10, pady=10)
        canvas_frame.pack(fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(
            canvas_frame,
            bg=CAD_BG,
            cursor="crosshair",
            highlightthickness=1,
            highlightbackground="#334155",
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)

        self.canvas.bind("<Configure>", lambda _e: self._draw_grid())
        self.canvas.bind("<Motion>", self._on_mouse_move)
        self.canvas.bind("<Button-1>", self._on_mouse_down)
        self.canvas.bind("<B1-Motion>", self._on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_mouse_up)
        self.canvas.bind("<Button-3>", lambda _e: self._cancel_preview())

        # Barra de estado inferior con versión visible
        status_bar = tk.Frame(self.root, bg="#1E293B", height=26)
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)

        self.status_label = tk.Label(
            status_bar,
            text="",
            bg="#1E293B",
            fg="#CBD5E1",
            font=("Segoe UI", 9),
            anchor="w",
            padx=10,
            pady=4,
        )
        self.status_label.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.coords_label = tk.Label(
            status_bar,
            text="X: 0  Y: 0",
            bg="#1E293B",
            fg="#4ADE80",
            font=("Consolas", 9, "bold"),
            padx=10,
            pady=4,
        )
        self.coords_label.pack(side=tk.RIGHT)

        tk.Label(
            status_bar,
            text=f"{APP_TITLE}  |  Versión {APP_VERSION}",
            bg="#1E293B",
            fg="#38BDF8",
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=4,
        ).pack(side=tk.RIGHT)

    def _bind_shortcuts(self) -> None:
        self.root.bind("<Control-z>", lambda _e: self.undo_last())
        self.root.bind("<Control-s>", lambda _e: self.export_drawing())
        self.root.bind("<Escape>", lambda _e: self._cancel_preview())
        self.root.bind("<F8>", lambda _e: self.toggle_ortho())
        self.root.bind("<F9>", lambda _e: self.toggle_snap())

    def select_tool(self, tool_id: str) -> None:
        self._cancel_preview()
        self.current_tool = tool_id
        self._refresh_ui_state()

    def select_color(self, name: str, hex_color: str) -> None:
        self.current_color = hex_color
        self.current_color_name = name
        self._refresh_ui_state()

    def _on_width_change(self) -> None:
        try:
            self.line_width = max(1, min(6, int(self.width_spin.get())))
        except ValueError:
            self.line_width = 2
        self._refresh_ui_state()

    def toggle_grid(self) -> None:
        self.show_grid = not self.show_grid
        self._draw_grid()
        self._refresh_ui_state()

    def toggle_snap(self) -> None:
        self.snap_enabled = not self.snap_enabled
        self._refresh_ui_state()

    def toggle_ortho(self) -> None:
        self.ortho_enabled = not self.ortho_enabled
        self._refresh_ui_state()

    def _refresh_ui_state(self) -> None:
        for tid, btn in self.tool_buttons.items():
            if tid == self.current_tool:
                btn.config(bg="#2563EB", fg="#FFFFFF")
            else:
                btn.config(bg="#334155", fg="#F8FAFC")

        for hex_color, btn in self.color_buttons.items():
            if hex_color.lower() == self.current_color.lower():
                btn.config(relief=tk.SUNKEN, bd=3)
            else:
                btn.config(relief=tk.RAISED, bd=2)

        for btn, enabled, label in [
            (self.grid_btn, self.show_grid, "Grilla"),
            (self.snap_btn, self.snap_enabled, "Snap"),
            (self.ortho_btn, self.ortho_enabled, "Ortho"),
        ]:
            btn.config(
                text=f"{label}: {'ON' if enabled else 'OFF'}",
                bg="#0F766E" if enabled else "#334155",
                fg="#FFFFFF" if enabled else "#CBD5E1",
            )

        self.undo_btn.config(state=tk.NORMAL if self.entities else tk.DISABLED)
        tool_name = dict(TOOLS).get(self.current_tool, self.current_tool)
        self.status_label.config(
            text=(
                f"Herramienta: {tool_name} ({self.current_color_name}, {self.line_width}px)  |  "
                f"Entidades: {len(self.entities)}  |  F8 Ortho, F9 Snap, Ctrl+Z Deshacer"
            )
        )

    def _draw_grid(self) -> None:
        self.canvas.delete("cad_grid")
        if not self.show_grid:
            return
        w = max(self.canvas.winfo_width(), 900)
        h = max(self.canvas.winfo_height(), 600)

        for x in range(0, w + GRID_STEP, GRID_STEP):
            color = GRID_MAJOR if x % (GRID_STEP * 5) == 0 else GRID_MINOR
            self.canvas.create_line(x, 0, x, h, fill=color, tags="cad_grid")
        for y in range(0, h + GRID_STEP, GRID_STEP):
            color = GRID_MAJOR if y % (GRID_STEP * 5) == 0 else GRID_MINOR
            self.canvas.create_line(0, y, w, y, fill=color, tags="cad_grid")
        self.canvas.tag_lower("cad_grid")

    def _snap_point(self, x: int, y: int) -> tuple[int, int]:
        if not self.snap_enabled:
            return x, y
        return round(x / GRID_STEP) * GRID_STEP, round(y / GRID_STEP) * GRID_STEP

    def _apply_ortho(self, x1: int, y1: int, x2: int, y2: int) -> tuple[int, int]:
        if not self.ortho_enabled:
            return x2, y2
        if abs(x2 - x1) >= abs(y2 - y1):
            return x2, y1
        return x1, y2

    def _on_mouse_move(self, event: tk.Event) -> None:
        sx, sy = self._snap_point(event.x, event.y)
        self.coords_label.config(text=f"X: {sx}  Y: {sy}")

    def _on_mouse_down(self, event: tk.Event) -> None:
        sx, sy = self._snap_point(event.x, event.y)
        if self.current_tool == "text":
            text_val = simpledialog.askstring(
                APP_TITLE,
                "Texto o anotación técnica:",
                parent=self.root,
            )
            if text_val and text_val.strip():
                item_id = self.canvas.create_text(
                    sx,
                    sy,
                    text=text_val.strip(),
                    fill=self.current_color,
                    font=("Consolas", 11, "bold"),
                    anchor="sw",
                )
                self.entities.append(
                    {
                        "kind": "text",
                        "items": [item_id],
                        "coords": (sx, sy),
                        "text": text_val.strip(),
                        "color": self.current_color,
                        "width": self.line_width,
                    }
                )
                self._refresh_ui_state()
            return

        self.start_pt = (sx, sy)
        self._clear_preview()

    def _on_mouse_drag(self, event: tk.Event) -> None:
        if self.start_pt is None:
            return
        x1, y1 = self.start_pt
        sx, sy = self._snap_point(event.x, event.y)
        if self.current_tool in ("line", "dim"):
            sx, sy = self._apply_ortho(x1, y1, sx, sy)
        self.coords_label.config(text=f"X: {sx}  Y: {sy}")

        self._clear_preview()
        items, measure_txt = self._render_entity(
            self.current_tool,
            x1,
            y1,
            sx,
            sy,
            self.current_color,
            self.line_width,
            is_preview=True,
        )
        self.preview_items = items
        self.measure_label.config(text=measure_txt)

    def _on_mouse_up(self, event: tk.Event) -> None:
        if self.start_pt is None:
            return
        x1, y1 = self.start_pt
        sx, sy = self._snap_point(event.x, event.y)
        if self.current_tool in ("line", "dim"):
            sx, sy = self._apply_ortho(x1, y1, sx, sy)

        self._clear_preview()
        self.start_pt = None
        self.measure_label.config(text="")

        if x1 == sx and y1 == sy:
            return

        items, _ = self._render_entity(
            self.current_tool,
            x1,
            y1,
            sx,
            sy,
            self.current_color,
            self.line_width,
            is_preview=False,
        )
        self.entities.append(
            {
                "kind": self.current_tool,
                "items": items,
                "coords": (x1, y1, sx, sy),
                "color": self.current_color,
                "width": self.line_width,
            }
        )
        self._refresh_ui_state()

    def _render_entity(
        self,
        kind: str,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        color: str,
        width: int,
        is_preview: bool,
    ) -> tuple[list[int], str]:
        dash = (4, 4) if is_preview else ()
        if kind == "line":
            item = self.canvas.create_line(x1, y1, x2, y2, fill=color, width=width, dash=dash)
            dist = math.hypot(x2 - x1, y2 - y1)
            angle = math.degrees(math.atan2(-(y2 - y1), x2 - x1))
            return [item], f"L: {dist:.1f} px  |  ∠ {angle:.1f}°"

        if kind == "rect":
            item = self.canvas.create_rectangle(x1, y1, x2, y2, outline=color, width=width, dash=dash)
            return [item], f"W: {abs(x2 - x1)} px  |  H: {abs(y2 - y1)} px"

        if kind == "circle":
            radius = math.hypot(x2 - x1, y2 - y1)
            item = self.canvas.create_oval(
                x1 - radius,
                y1 - radius,
                x1 + radius,
                y1 + radius,
                outline=color,
                width=width,
                dash=dash,
            )
            center_mark = self.canvas.create_oval(
                x1 - 2,
                y1 - 2,
                x1 + 2,
                y1 + 2,
                fill=color,
                outline=color,
            )
            return [item, center_mark], f"R: {radius:.1f} px  |  D: {radius * 2:.1f} px"

        if kind == "dim":
            dist = math.hypot(x2 - x1, y2 - y1)
            line_id = self.canvas.create_line(
                x1,
                y1,
                x2,
                y2,
                fill=color,
                width=max(1, width),
                arrow=tk.BOTH,
                dash=dash,
            )
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            lbl_id = self.canvas.create_text(
                mx,
                my - 10,
                text=f"{dist:.1f}",
                fill=color,
                font=("Consolas", 9, "bold"),
            )
            return [line_id, lbl_id], f"Cota: {dist:.1f} px"

        return [], ""

    def _clear_preview(self) -> None:
        for item_id in self.preview_items:
            self.canvas.delete(item_id)
        self.preview_items.clear()

    def _cancel_preview(self) -> None:
        self._clear_preview()
        self.start_pt = None
        self.measure_label.config(text="")

    def undo_last(self) -> None:
        if not self.entities:
            return
        last = self.entities.pop()
        for item_id in last["items"]:
            self.canvas.delete(item_id)
        self._refresh_ui_state()

    def clear_drawing(self) -> None:
        self._cancel_preview()
        for ent in self.entities:
            for item_id in ent["items"]:
                self.canvas.delete(item_id)
        self.entities.clear()
        self._refresh_ui_state()

    def export_drawing(self) -> None:
        if not self.entities:
            messagebox.showinfo(APP_TITLE, "No hay entidades dibujadas para exportar.", parent=self.root)
            return

        selected = filedialog.asksaveasfilename(
            parent=self.root,
            title="Exportar plano CAD",
            defaultextension=".svg",
            filetypes=[
                ("Plano SVG (*.svg)", "*.svg"),
                ("AutoCAD DXF R12 (*.dxf)", "*.dxf"),
            ],
        )
        if not selected:
            return

        path = Path(selected)
        try:
            if path.suffix.lower() == ".dxf":
                path.write_text(self._build_dxf(), encoding="utf-8")
            else:
                path.write_text(self._build_svg(), encoding="utf-8")
            messagebox.showinfo(APP_TITLE, f"Plano exportado correctamente:\n{path}", parent=self.root)
        except OSError as exc:
            messagebox.showerror(APP_TITLE, f"Error al exportar:\n{exc}", parent=self.root)

    def _build_svg(self) -> str:
        w = max(800, self.canvas.winfo_width())
        h = max(600, self.canvas.winfo_height())
        lines = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
            f'  <rect width="100%" height="100%" fill="{CAD_BG}" />',
        ]
        for ent in self.entities:
            kind = ent["kind"]
            color = escape(str(ent["color"]))
            sw = int(ent["width"])
            if kind in ("line", "dim"):
                x1, y1, x2, y2 = ent["coords"]
                lines.append(f'  <line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{sw}" />')
                if kind == "dim":
                    dist = math.hypot(x2 - x1, y2 - y1)
                    lines.append(
                        f'  <text x="{(x1 + x2) / 2}" y="{(y1 + y2) / 2 - 10}" fill="{color}" '
                        f'font-family="Consolas" font-size="11" text-anchor="middle">{dist:.1f}</text>'
                    )
            elif kind == "rect":
                x1, y1, x2, y2 = ent["coords"]
                lines.append(
                    f'  <rect x="{min(x1, x2)}" y="{min(y1, y2)}" '
                    f'width="{abs(x2 - x1)}" height="{abs(y2 - y1)}" '
                    f'fill="none" stroke="{color}" stroke-width="{sw}" />'
                )
            elif kind == "circle":
                x1, y1, x2, y2 = ent["coords"]
                r = math.hypot(x2 - x1, y2 - y1)
                lines.append(f'  <circle cx="{x1}" cy="{y1}" r="{r:.2f}" fill="none" stroke="{color}" stroke-width="{sw}" />')
            elif kind == "text":
                tx, ty = ent["coords"]
                txt = escape(str(ent["text"]))
                lines.append(f'  <text x="{tx}" y="{ty}" fill="{color}" font-family="Consolas" font-size="13">{txt}</text>')
        lines.append("</svg>")
        return "\n".join(lines) + "\n"

    def _build_dxf(self) -> str:
        """Genera un archivo DXF ASCII compatible con lectores CAD estándar."""
        h = max(600, self.canvas.winfo_height())
        out = ["0", "SECTION", "2", "ENTITIES"]

        def add_line(x1: float, y1: float, x2: float, y2: float) -> None:
            out.extend(["0", "LINE", "8", "0", "10", f"{x1}", "20", f"{h - y1}", "11", f"{x2}", "21", f"{h - y2}"])

        for ent in self.entities:
            kind = ent["kind"]
            if kind in ("line", "dim"):
                x1, y1, x2, y2 = ent["coords"]
                add_line(x1, y1, x2, y2)
            elif kind == "rect":
                x1, y1, x2, y2 = ent["coords"]
                add_line(x1, y1, x2, y1)
                add_line(x2, y1, x2, y2)
                add_line(x2, y2, x1, y2)
                add_line(x1, y2, x1, y1)
            elif kind == "circle":
                x1, y1, x2, y2 = ent["coords"]
                r = math.hypot(x2 - x1, y2 - y1)
                out.extend(["0", "CIRCLE", "8", "0", "10", f"{x1}", "20", f"{h - y1}", "40", f"{r:.4f}"])
            elif kind == "text":
                tx, ty = ent["coords"]
                out.extend(["0", "TEXT", "8", "0", "10", f"{tx}", "20", f"{h - ty}", "40", "12.0", "1", str(ent["text"])])

        out.extend(["0", "ENDSEC", "0", "EOF"])
        return "\n".join(out) + "\n"


def main() -> None:
    root = tk.Tk()
    IngTransportesCadApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
