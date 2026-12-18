"""IngTransportes Paint - Aplicación de dibujo ligero para IngTransportes Hub."""

from pathlib import Path
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox
from xml.sax.saxutils import escape

APP_VERSION = "1.1.0"
APP_TITLE = "IngTransportes Paint"

PALETTE_COLORS = [
    ("Negro", "#111827"),
    ("Gris", "#64748B"),
    ("Rojo", "#EF4444"),
    ("Naranja", "#F97316"),
    ("Amarillo", "#EAB308"),
    ("Verde", "#22C55E"),
    ("Celeste", "#06B6D4"),
    ("Azul", "#3B82F6"),
    ("Morado", "#8B5CF6"),
    ("Rosa", "#EC4899"),
]
CANVAS_BG = "#FFFFFF"

TOOLS = [
    ("brush", "Pincel"),
    ("line", "Línea"),
    ("rect", "Rectángulo"),
    ("oval", "Óvalo"),
    ("eraser", "Borrador"),
]


class IngTransportesPaintApp:
    """Lienzo de dibujo con herramientas de trazos, figuras, deshacer y exportación SVG."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.current_color = PALETTE_COLORS[0][1]
        self.current_color_name = PALETTE_COLORS[0][0]
        self.current_tool = "brush"
        self.brush_size = 4

        self.start_x: int | None = None
        self.start_y: int | None = None
        self.last_x: int | None = None
        self.last_y: int | None = None

        self.preview_item: int | None = None
        self.current_stroke_items: list[int] = []
        self.current_stroke_points: list[tuple[int, int]] = []
        self.history: list[dict] = []

        self.color_buttons: dict[str, tk.Button] = {}
        self.tool_buttons: dict[str, tk.Button] = {}

        self._build_ui()
        self._bind_shortcuts()
        self._refresh_tool_state()

    def _build_ui(self) -> None:
        self.root.title(f"{APP_TITLE} v{APP_VERSION}")
        self.root.geometry("980x660")
        self.root.minsize(760, 480)
        self.root.configure(bg="#0F172A")

        # Fila 1: Versión, herramientas y acciones rápidas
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
            fg="#E2E8F0",
            font=("Segoe UI", 9),
        ).pack(side=tk.LEFT, padx=(14, 4))

        self.size_scale = tk.Scale(
            top_bar,
            from_=1,
            to=28,
            orient=tk.HORIZONTAL,
            length=110,
            bg="#1E293B",
            fg="#F8FAFC",
            highlightthickness=0,
            troughcolor="#334155",
            command=self._on_size_change,
        )
        self.size_scale.set(self.brush_size)
        self.size_scale.pack(side=tk.LEFT, padx=(0, 10))

        clear_btn = tk.Button(
            top_bar,
            text="Limpiar lienzo",
            bg="#DC2626",
            fg="#FFFFFF",
            activebackground="#B91C1C",
            activeforeground="#FFFFFF",
            font=("Segoe UI", 9, "bold"),
            relief=tk.FLAT,
            padx=10,
            pady=4,
            cursor="hand2",
            command=self.clear_canvas,
        )
        clear_btn.pack(side=tk.RIGHT, padx=(4, 0))

        save_btn = tk.Button(
            top_bar,
            text="Guardar SVG",
            bg="#16A34A",
            fg="#FFFFFF",
            activebackground="#15803D",
            activeforeground="#FFFFFF",
            font=("Segoe UI", 9, "bold"),
            relief=tk.FLAT,
            padx=10,
            pady=4,
            cursor="hand2",
            command=self.save_svg,
        )
        save_btn.pack(side=tk.RIGHT, padx=4)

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

        # Fila 2: Paleta ampliada y selector personalizado
        color_bar = tk.Frame(self.root, bg="#162032", padx=12, pady=6)
        color_bar.pack(side=tk.TOP, fill=tk.X)

        tk.Label(
            color_bar,
            text="Paleta:",
            bg="#162032",
            fg="#CBD5E1",
            font=("Segoe UI", 9),
        ).pack(side=tk.LEFT, padx=(0, 8))

        for name, hex_color in PALETTE_COLORS:
            btn = tk.Button(
                color_bar,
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

        self.custom_color_btn = tk.Button(
            color_bar,
            text="Color personalizado...",
            bg="#334155",
            fg="#F8FAFC",
            activebackground="#475569",
            activeforeground="#FFFFFF",
            font=("Segoe UI", 8, "bold"),
            relief=tk.FLAT,
            padx=10,
            pady=3,
            cursor="hand2",
            command=self.pick_custom_color,
        )
        self.custom_color_btn.pack(side=tk.LEFT, padx=(10, 8))

        self.active_color_preview = tk.Label(
            color_bar,
            text="  ",
            bg=self.current_color,
            relief=tk.SOLID,
            bd=1,
            width=3,
        )
        self.active_color_preview.pack(side=tk.LEFT, padx=(4, 0))

        # Área de dibujo
        canvas_container = tk.Frame(self.root, bg="#0F172A", padx=10, pady=10)
        canvas_container.pack(fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(
            canvas_container,
            bg=CANVAS_BG,
            cursor="crosshair",
            highlightthickness=1,
            highlightbackground="#475569",
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)

        self.canvas.bind("<Button-1>", self._start_action)
        self.canvas.bind("<B1-Motion>", self._move_action)
        self.canvas.bind("<ButtonRelease-1>", self._end_action)
        self.canvas.bind("<Motion>", self._track_cursor)

        # Barra de estado inferior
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
            text="X: —, Y: —",
            bg="#1E293B",
            fg="#94A3B8",
            font=("Segoe UI", 9),
            padx=10,
            pady=4,
        )
        self.coords_label.pack(side=tk.RIGHT)

        self.version_footer = tk.Label(
            status_bar,
            text=f"{APP_TITLE}  |  Versión {APP_VERSION}",
            bg="#1E293B",
            fg="#38BDF8",
            font=("Segoe UI", 9, "bold"),
            padx=10,
            pady=4,
        )
        self.version_footer.pack(side=tk.RIGHT)

    def _bind_shortcuts(self) -> None:
        self.root.bind("<Control-z>", lambda _e: self.undo_last())
        self.root.bind("<Control-s>", lambda _e: self.save_svg())

    def select_tool(self, tool_id: str) -> None:
        self.current_tool = tool_id
        self._refresh_tool_state()

    def select_color(self, name: str, hex_color: str) -> None:
        self.current_color = hex_color
        self.current_color_name = name
        if self.current_tool == "eraser":
            self.current_tool = "brush"
        self._refresh_tool_state()

    def pick_custom_color(self) -> None:
        chosen = colorchooser.askcolor(
            color=self.current_color,
            title="Elegir color personalizado",
            parent=self.root,
        )
        if chosen and chosen[1]:
            self.select_color(chosen[1].upper(), chosen[1])

    def _on_size_change(self, value: str) -> None:
        self.brush_size = int(value)
        self._refresh_tool_state()

    def _refresh_tool_state(self) -> None:
        for tool_id, btn in self.tool_buttons.items():
            if tool_id == self.current_tool:
                bg = "#F59E0B" if tool_id == "eraser" else "#2563EB"
                fg = "#0F172A" if tool_id == "eraser" else "#FFFFFF"
                btn.config(bg=bg, fg=fg)
            else:
                btn.config(bg="#334155", fg="#F8FAFC")

        for hex_color, btn in self.color_buttons.items():
            if self.current_tool != "eraser" and hex_color.lower() == self.current_color.lower():
                btn.config(relief=tk.SUNKEN, bd=3)
            else:
                btn.config(relief=tk.RAISED, bd=2)

        self.active_color_preview.config(bg=self.current_color)
        self.undo_btn.config(state=tk.NORMAL if self.history else tk.DISABLED)

        tool_names = dict(TOOLS)
        active_name = tool_names.get(self.current_tool, self.current_tool)
        if self.current_tool == "eraser":
            desc = f"Herramienta: {active_name}  |  Grosor: {self.brush_size}px"
        else:
            desc = (
                f"Herramienta: {active_name} ({self.current_color_name})  |  "
                f"Grosor: {self.brush_size}px  |  Ctrl+Z deshacer"
            )
        self.status_label.config(text=desc)

    def _active_ink(self) -> str:
        return CANVAS_BG if self.current_tool == "eraser" else self.current_color

    def _track_cursor(self, event: tk.Event) -> None:
        self.coords_label.config(text=f"X: {event.x}, Y: {event.y}")

    def _start_action(self, event: tk.Event) -> None:
        self.start_x = event.x
        self.start_y = event.y
        self.last_x = event.x
        self.last_y = event.y

        if self.current_tool in ("brush", "eraser"):
            radius = max(1, self.brush_size / 2)
            color = self._active_ink()
            dot_id = self.canvas.create_oval(
                event.x - radius,
                event.y - radius,
                event.x + radius,
                event.y + radius,
                fill=color,
                outline=color,
            )
            self.current_stroke_items = [dot_id]
            self.current_stroke_points = [(event.x, event.y)]
        else:
            self.preview_item = None

    def _move_action(self, event: tk.Event) -> None:
        self._track_cursor(event)
        if self.start_x is None or self.start_y is None:
            return

        if self.current_tool in ("brush", "eraser"):
            if self.last_x is not None and self.last_y is not None:
                seg_id = self.canvas.create_line(
                    self.last_x,
                    self.last_y,
                    event.x,
                    event.y,
                    fill=self._active_ink(),
                    width=self.brush_size,
                    capstyle=tk.ROUND,
                    smooth=True,
                )
                self.current_stroke_items.append(seg_id)
                self.current_stroke_points.append((event.x, event.y))
            self.last_x = event.x
            self.last_y = event.y
            return

        if self.preview_item is not None:
            self.canvas.delete(self.preview_item)
            self.preview_item = None

        color = self.current_color
        if self.current_tool == "line":
            self.preview_item = self.canvas.create_line(
                self.start_x,
                self.start_y,
                event.x,
                event.y,
                fill=color,
                width=self.brush_size,
                capstyle=tk.ROUND,
            )
        elif self.current_tool == "rect":
            self.preview_item = self.canvas.create_rectangle(
                self.start_x,
                self.start_y,
                event.x,
                event.y,
                outline=color,
                width=self.brush_size,
            )
        elif self.current_tool == "oval":
            self.preview_item = self.canvas.create_oval(
                self.start_x,
                self.start_y,
                event.x,
                event.y,
                outline=color,
                width=self.brush_size,
            )

    def _end_action(self, event: tk.Event) -> None:
        if self.current_tool in ("brush", "eraser"):
            if self.current_stroke_items:
                self.history.append(
                    {
                        "kind": "stroke",
                        "items": list(self.current_stroke_items),
                        "points": list(self.current_stroke_points),
                        "color": self._active_ink(),
                        "width": self.brush_size,
                    }
                )
            self.current_stroke_items = []
            self.current_stroke_points = []
        elif self.preview_item is not None and self.start_x is not None and self.start_y is not None:
            self.history.append(
                {
                    "kind": self.current_tool,
                    "items": [self.preview_item],
                    "coords": (self.start_x, self.start_y, event.x, event.y),
                    "color": self.current_color,
                    "width": self.brush_size,
                }
            )
            self.preview_item = None

        self.start_x = None
        self.start_y = None
        self.last_x = None
        self.last_y = None
        self._refresh_tool_state()

    def undo_last(self) -> None:
        if not self.history:
            return
        last_action = self.history.pop()
        for item_id in last_action["items"]:
            self.canvas.delete(item_id)
        self._refresh_tool_state()

    def clear_canvas(self) -> None:
        self.canvas.delete("all")
        self.history.clear()
        self._refresh_tool_state()

    def save_svg(self) -> None:
        selected = filedialog.asksaveasfilename(
            parent=self.root,
            title="Guardar dibujo como SVG",
            defaultextension=".svg",
            filetypes=[("Imagen vectorial SVG", "*.svg"), ("Todos los archivos", "*.*")],
        )
        if not selected:
            return

        width = max(1, self.canvas.winfo_width())
        height = max(1, self.canvas.winfo_height())
        lines = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">',
            f'  <rect width="100%" height="100%" fill="{CANVAS_BG}" />',
        ]

        for op in self.history:
            color = escape(str(op["color"]))
            stroke_w = int(op["width"])
            kind = op["kind"]
            if kind == "stroke":
                pts = op["points"]
                if len(pts) == 1:
                    cx, cy = pts[0]
                    r = max(1.0, stroke_w / 2.0)
                    lines.append(f'  <circle cx="{cx}" cy="{cy}" r="{r}" fill="{color}" />')
                else:
                    pts_str = " ".join(f"{x},{y}" for x, y in pts)
                    lines.append(
                        f'  <polyline fill="none" stroke="{color}" stroke-width="{stroke_w}" '
                        f'stroke-linecap="round" stroke-linejoin="round" points="{pts_str}" />'
                    )
            elif kind == "line":
                x1, y1, x2, y2 = op["coords"]
                lines.append(
                    f'  <line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
                    f'stroke="{color}" stroke-width="{stroke_w}" stroke-linecap="round" />'
                )
            elif kind == "rect":
                x1, y1, x2, y2 = op["coords"]
                rx, ry = min(x1, x2), min(y1, y2)
                rw, rh = abs(x2 - x1), abs(y2 - y1)
                lines.append(
                    f'  <rect x="{rx}" y="{ry}" width="{rw}" height="{rh}" '
                    f'fill="none" stroke="{color}" stroke-width="{stroke_w}" />'
                )
            elif kind == "oval":
                x1, y1, x2, y2 = op["coords"]
                cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
                rx, ry = abs(x2 - x1) / 2.0, abs(y2 - y1) / 2.0
                lines.append(
                    f'  <ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" '
                    f'fill="none" stroke="{color}" stroke-width="{stroke_w}" />'
                )

        lines.append("</svg>")
        try:
            Path(selected).write_text("\n".join(lines) + "\n", encoding="utf-8")
            messagebox.showinfo(APP_TITLE, f"Dibujo guardado en:\n{selected}", parent=self.root)
        except OSError as exc:
            messagebox.showerror(APP_TITLE, f"No se pudo guardar el archivo:\n{exc}", parent=self.root)


def main() -> None:
    root = tk.Tk()
    IngTransportesPaintApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
