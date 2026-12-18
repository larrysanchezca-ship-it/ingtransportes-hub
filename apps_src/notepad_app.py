"""IngTransportes Notes - Editor de texto ligero para IngTransportes Hub."""

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

APP_VERSION = "1.1.0"
APP_TITLE = "IngTransportes Notes"

THEMES = {
    "light": {
        "toolbar_bg": "#1E293B",
        "toolbar_fg": "#F8FAFC",
        "btn_bg": "#334155",
        "btn_active": "#475569",
        "editor_bg": "#FFFFFF",
        "editor_fg": "#1E293B",
        "cursor": "#0F172A",
        "select_bg": "#BFDBFE",
        "highlight_bg": "#FDE047",
        "highlight_fg": "#0F172A",
        "status_bg": "#1E293B",
        "status_fg": "#CBD5E1",
        "accent": "#38BDF8",
    },
    "dark": {
        "toolbar_bg": "#111827",
        "toolbar_fg": "#F8FAFC",
        "btn_bg": "#1E293B",
        "btn_active": "#334155",
        "editor_bg": "#0F172A",
        "editor_fg": "#E2E8F0",
        "cursor": "#38BDF8",
        "select_bg": "#1D4ED8",
        "highlight_bg": "#CA8A04",
        "highlight_fg": "#FFFFFF",
        "status_bg": "#111827",
        "status_fg": "#94A3B8",
        "accent": "#38BDF8",
    },
}


class IngTransportesNotesApp:
    """Bloc de notas con búsqueda, temas, zoom de fuente y conteo de palabras."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.current_file: Path | None = None
        self.is_modified = False
        self.font_size = 11
        self.theme_name = "dark"
        self.word_wrap = True
        self.search_dialog: tk.Toplevel | None = None

        self._build_ui()
        self._bind_shortcuts()
        self._apply_theme()
        self._update_title()
        self._update_status()

    def _build_ui(self) -> None:
        self.root.geometry("860x580")
        self.root.minsize(560, 360)
        self.root.protocol("WM_DELETE_WINDOW", self._on_exit)

        # Barra de menús
        menubar = tk.Menu(self.root)

        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Nuevo", accelerator="Ctrl+N", command=self.new_file)
        file_menu.add_command(label="Abrir...", accelerator="Ctrl+O", command=self.open_file)
        file_menu.add_command(label="Guardar", accelerator="Ctrl+S", command=self.save_file)
        file_menu.add_command(label="Guardar como...", command=self.save_file_as)
        file_menu.add_separator()
        file_menu.add_command(label="Salir", command=self._on_exit)
        menubar.add_cascade(label="Archivo", menu=file_menu)

        edit_menu = tk.Menu(menubar, tearoff=0)
        edit_menu.add_command(label="Deshacer", accelerator="Ctrl+Z", command=self._undo)
        edit_menu.add_command(label="Rehacer", accelerator="Ctrl+Y", command=self._redo)
        edit_menu.add_separator()
        edit_menu.add_command(label="Buscar y reemplazar...", accelerator="Ctrl+F", command=self.open_search_dialog)
        menubar.add_cascade(label="Editar", menu=edit_menu)

        view_menu = tk.Menu(menubar, tearoff=0)
        view_menu.add_command(label="Aumentar fuente", accelerator="Ctrl++", command=lambda: self.change_font_size(1))
        view_menu.add_command(label="Reducir fuente", accelerator="Ctrl+-", command=lambda: self.change_font_size(-1))
        view_menu.add_separator()
        view_menu.add_command(label="Alternar ajuste de línea", command=self.toggle_wrap)
        view_menu.add_command(label="Cambiar tema (Oscuro/Claro)", command=self.toggle_theme)
        menubar.add_cascade(label="Ver", menu=view_menu)

        self.root.config(menu=menubar)

        # Barra de herramientas rápida
        self.toolbar = tk.Frame(self.root, padx=10, pady=6)
        self.toolbar.pack(side=tk.TOP, fill=tk.X)

        self.toolbar_buttons: list[tk.Button] = []
        actions = [
            ("Nuevo", self.new_file),
            ("Abrir", self.open_file),
            ("Guardar", self.save_file),
            ("Buscar", self.open_search_dialog),
            ("A-", lambda: self.change_font_size(-1)),
            ("A+", lambda: self.change_font_size(1)),
        ]
        for label, cmd in actions:
            btn = tk.Button(
                self.toolbar,
                text=label,
                font=("Segoe UI", 9, "bold"),
                relief=tk.FLAT,
                padx=10,
                pady=4,
                cursor="hand2",
                command=cmd,
            )
            btn.pack(side=tk.LEFT, padx=2)
            self.toolbar_buttons.append(btn)

        self.theme_btn = tk.Button(
            self.toolbar,
            text="Tema: Oscuro",
            font=("Segoe UI", 9, "bold"),
            relief=tk.FLAT,
            padx=10,
            pady=4,
            cursor="hand2",
            command=self.toggle_theme,
        )
        self.theme_btn.pack(side=tk.RIGHT, padx=2)
        self.toolbar_buttons.append(self.theme_btn)

        # Área de texto con scroll
        editor_frame = tk.Frame(self.root)
        editor_frame.pack(fill=tk.BOTH, expand=True)

        scrollbar_y = tk.Scrollbar(editor_frame, orient=tk.VERTICAL)
        scrollbar_y.pack(side=tk.RIGHT, fill=tk.Y)

        self.text_area = tk.Text(
            editor_frame,
            wrap=tk.WORD,
            undo=True,
            font=("Consolas", self.font_size),
            padx=14,
            pady=12,
            yscrollcommand=scrollbar_y.set,
            borderwidth=0,
            highlightthickness=0,
        )
        self.text_area.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar_y.config(command=self.text_area.yview)

        self.text_area.bind("<<Modified>>", self._on_text_modified)
        self.text_area.bind("<KeyRelease>", lambda _e: self._update_status())
        self.text_area.bind("<ButtonRelease-1>", lambda _e: self._update_status())

        # Barra de estado inferior con versión visible y métricas
        self.status_frame = tk.Frame(self.root, height=26)
        self.status_frame.pack(side=tk.BOTTOM, fill=tk.X)

        self.version_label = tk.Label(
            self.status_frame,
            text=f"{APP_TITLE}  |  Versión {APP_VERSION}",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
            padx=10,
            pady=4,
        )
        self.version_label.pack(side=tk.LEFT)

        self.status_label = tk.Label(
            self.status_frame,
            text="",
            font=("Segoe UI", 9),
            anchor="e",
            padx=10,
            pady=4,
        )
        self.status_label.pack(side=tk.RIGHT)

    def _bind_shortcuts(self) -> None:
        self.root.bind("<Control-n>", lambda _e: self.new_file())
        self.root.bind("<Control-o>", lambda _e: self.open_file())
        self.root.bind("<Control-s>", lambda _e: self.save_file())
        self.root.bind("<Control-f>", lambda _e: self.open_search_dialog())
        self.root.bind("<Control-h>", lambda _e: self.open_search_dialog())
        self.root.bind("<Control-plus>", lambda _e: self.change_font_size(1))
        self.root.bind("<Control-equal>", lambda _e: self.change_font_size(1))
        self.root.bind("<Control-minus>", lambda _e: self.change_font_size(-1))

    def _apply_theme(self) -> None:
        palette = THEMES[self.theme_name]
        self.toolbar.config(bg=palette["toolbar_bg"])
        for btn in self.toolbar_buttons:
            btn.config(
                bg=palette["btn_bg"],
                fg=palette["toolbar_fg"],
                activebackground=palette["btn_active"],
                activeforeground="#FFFFFF",
            )
        self.theme_btn.config(text="Tema: Oscuro" if self.theme_name == "dark" else "Tema: Claro")

        self.text_area.config(
            bg=palette["editor_bg"],
            fg=palette["editor_fg"],
            insertbackground=palette["cursor"],
            selectbackground=palette["select_bg"],
        )
        self.text_area.tag_configure(
            "search_match",
            background=palette["highlight_bg"],
            foreground=palette["highlight_fg"],
        )

        self.status_frame.config(bg=palette["status_bg"])
        self.version_label.config(bg=palette["status_bg"], fg=palette["accent"])
        self.status_label.config(bg=palette["status_bg"], fg=palette["status_fg"])

    def toggle_theme(self) -> None:
        self.theme_name = "light" if self.theme_name == "dark" else "dark"
        self._apply_theme()

    def toggle_wrap(self) -> None:
        self.word_wrap = not self.word_wrap
        self.text_area.config(wrap=tk.WORD if self.word_wrap else tk.NONE)

    def change_font_size(self, delta: int) -> None:
        new_size = max(8, min(28, self.font_size + delta))
        if new_size != self.font_size:
            self.font_size = new_size
            self.text_area.config(font=("Consolas", self.font_size))
            self._update_status()

    def _undo(self) -> None:
        try:
            self.text_area.edit_undo()
        except tk.TclError:
            pass

    def _redo(self) -> None:
        try:
            self.text_area.edit_redo()
        except tk.TclError:
            pass

    def open_search_dialog(self) -> None:
        if self.search_dialog and self.search_dialog.winfo_exists():
            self.search_dialog.lift()
            return

        dlg = tk.Toplevel(self.root)
        dlg.title("Buscar y reemplazar")
        dlg.geometry("380x165")
        dlg.resizable(False, False)
        dlg.configure(bg="#1E293B")
        dlg.transient(self.root)
        self.search_dialog = dlg

        tk.Label(dlg, text="Buscar:", bg="#1E293B", fg="#F8FAFC", font=("Segoe UI", 9)).grid(
            row=0, column=0, padx=10, pady=(12, 6), sticky="w"
        )
        find_entry = tk.Entry(dlg, width=32, bg="#0F172A", fg="#F8FAFC", insertbackground="#38BDF8")
        find_entry.grid(row=0, column=1, columnspan=2, padx=10, pady=(12, 6), sticky="ew")
        find_entry.focus_set()

        tk.Label(dlg, text="Reemplazar:", bg="#1E293B", fg="#F8FAFC", font=("Segoe UI", 9)).grid(
            row=1, column=0, padx=10, pady=6, sticky="w"
        )
        replace_entry = tk.Entry(dlg, width=32, bg="#0F172A", fg="#F8FAFC", insertbackground="#38BDF8")
        replace_entry.grid(row=1, column=1, columnspan=2, padx=10, pady=6, sticky="ew")

        result_lbl = tk.Label(dlg, text="", bg="#1E293B", fg="#38BDF8", font=("Segoe UI", 8))
        result_lbl.grid(row=2, column=0, columnspan=3, padx=10, pady=2, sticky="w")

        def do_find() -> None:
            count = self.highlight_matches(find_entry.get())
            result_lbl.config(text=f"Coincidencias encontradas: {count}")

        def do_replace_all() -> None:
            replaced = self.replace_all(find_entry.get(), replace_entry.get())
            result_lbl.config(text=f"Reemplazos realizados: {replaced}")

        btn_frame = tk.Frame(dlg, bg="#1E293B")
        btn_frame.grid(row=3, column=0, columnspan=3, pady=10, padx=10, sticky="e")

        tk.Button(
            btn_frame,
            text="Buscar todo",
            bg="#2563EB",
            fg="#FFFFFF",
            relief=tk.FLAT,
            padx=10,
            pady=4,
            cursor="hand2",
            command=do_find,
        ).pack(side=tk.LEFT, padx=4)

        tk.Button(
            btn_frame,
            text="Reemplazar todo",
            bg="#EA580C",
            fg="#FFFFFF",
            relief=tk.FLAT,
            padx=10,
            pady=4,
            cursor="hand2",
            command=do_replace_all,
        ).pack(side=tk.LEFT, padx=4)

        def close_dlg() -> None:
            self.text_area.tag_remove("search_match", "1.0", tk.END)
            dlg.destroy()

        dlg.protocol("WM_DELETE_WINDOW", close_dlg)

    def highlight_matches(self, query: str) -> int:
        self.text_area.tag_remove("search_match", "1.0", tk.END)
        if not query:
            return 0
        start = "1.0"
        count = 0
        while True:
            pos = self.text_area.search(query, start, stopindex=tk.END, nocase=True)
            if not pos:
                break
            end = f"{pos}+{len(query)}c"
            self.text_area.tag_add("search_match", pos, end)
            if count == 0:
                self.text_area.see(pos)
            start = end
            count += 1
        return count

    def replace_all(self, query: str, replacement: str) -> int:
        if not query:
            return 0
        content = self.text_area.get("1.0", "end-1c")
        count = content.count(query)
        if count == 0:
            return 0
        updated = content.replace(query, replacement)
        self.text_area.delete("1.0", tk.END)
        self.text_area.insert("1.0", updated)
        self.is_modified = True
        self._update_title()
        self._update_status()
        return count

    def _on_text_modified(self, _event: tk.Event) -> None:
        if self.text_area.edit_modified():
            self.is_modified = True
            self.text_area.edit_modified(False)
            self._update_title()
            self._update_status()

    def _update_title(self) -> None:
        name = self.current_file.name if self.current_file else "Sin título"
        dirty = " *" if self.is_modified else ""
        self.root.title(f"{APP_TITLE} v{APP_VERSION} - {name}{dirty}")

    def _update_status(self) -> None:
        cursor_index = self.text_area.index(tk.INSERT)
        line, col = cursor_index.split(".")
        content = self.text_area.get("1.0", "end-1c")
        words = len(content.split()) if content.strip() else 0
        chars = len(content)
        file_info = self.current_file.name if self.current_file else "Documento nuevo"
        self.status_label.config(
            text=(
                f"{file_info}  |  Línea {line}, Col {int(col) + 1}  |  "
                f"{words} palabras, {chars} car.  |  Fuente {self.font_size}pt"
            )
        )

    def _confirm_discard_changes(self) -> bool:
        if not self.is_modified:
            return True
        answer = messagebox.askyesnocancel(
            APP_TITLE,
            "Tienes cambios sin guardar. ¿Deseas guardarlos antes de continuar?",
            parent=self.root,
        )
        if answer is None:
            return False
        if answer:
            return self.save_file()
        return True

    def new_file(self) -> None:
        if not self._confirm_discard_changes():
            return
        self.text_area.delete("1.0", tk.END)
        self.current_file = None
        self.is_modified = False
        self.text_area.edit_modified(False)
        self._update_title()
        self._update_status()

    def open_file(self) -> None:
        if not self._confirm_discard_changes():
            return
        selected = filedialog.askopenfilename(
            parent=self.root,
            title="Abrir archivo de texto",
            filetypes=[("Archivos de texto", "*.txt"), ("Todos los archivos", "*.*")],
        )
        if not selected:
            return
        path = Path(selected)
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            content = path.read_text(encoding="latin-1")
        except OSError as exc:
            messagebox.showerror(APP_TITLE, f"No se pudo abrir el archivo:\n{exc}", parent=self.root)
            return

        self.text_area.delete("1.0", tk.END)
        self.text_area.insert("1.0", content)
        self.current_file = path
        self.is_modified = False
        self.text_area.edit_modified(False)
        self._update_title()
        self._update_status()

    def save_file(self) -> bool:
        if self.current_file is None:
            return self.save_file_as()
        return self._write_to_path(self.current_file)

    def save_file_as(self) -> bool:
        selected = filedialog.asksaveasfilename(
            parent=self.root,
            title="Guardar archivo",
            defaultextension=".txt",
            filetypes=[("Archivos de texto", "*.txt"), ("Todos los archivos", "*.*")],
        )
        if not selected:
            return False
        path = Path(selected)
        if self._write_to_path(path):
            self.current_file = path
            self._update_title()
            self._update_status()
            return True
        return False

    def _write_to_path(self, path: Path) -> bool:
        try:
            content = self.text_area.get("1.0", "end-1c")
            path.write_text(content, encoding="utf-8")
            self.is_modified = False
            self.text_area.edit_modified(False)
            self._update_title()
            return True
        except OSError as exc:
            messagebox.showerror(APP_TITLE, f"No se pudo guardar el archivo:\n{exc}", parent=self.root)
            return False

    def _on_exit(self) -> None:
        if self._confirm_discard_changes():
            self.root.destroy()


def main() -> None:
    root = tk.Tk()
    IngTransportesNotesApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
