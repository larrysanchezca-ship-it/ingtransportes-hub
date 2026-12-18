"""IngTransportes Notes - Editor de texto ligero para IngTransportes Hub."""

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox

APP_VERSION = "1.0.0"
APP_TITLE = "IngTransportes Notes"


class IngTransportesNotesApp:
    """Aplicación tipo Bloc de notas hecha exclusivamente con Tkinter."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.current_file: Path | None = None
        self.is_modified = False

        self._build_ui()
        self._bind_shortcuts()
        self._update_title()
        self._update_status()

    def _build_ui(self) -> None:
        self.root.geometry("760x520")
        self.root.minsize(480, 320)
        self.root.protocol("WM_DELETE_WINDOW", self._on_exit)

        # Menú Archivo
        menubar = tk.Menu(self.root)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Nuevo", accelerator="Ctrl+N", command=self.new_file)
        file_menu.add_command(label="Abrir...", accelerator="Ctrl+O", command=self.open_file)
        file_menu.add_command(label="Guardar", accelerator="Ctrl+S", command=self.save_file)
        file_menu.add_command(label="Guardar como...", command=self.save_file_as)
        file_menu.add_separator()
        file_menu.add_command(label="Salir", command=self._on_exit)
        menubar.add_cascade(label="Archivo", menu=file_menu)
        self.root.config(menu=menubar)

        # Área de texto con barra de desplazamiento
        editor_frame = tk.Frame(self.root)
        editor_frame.pack(fill=tk.BOTH, expand=True)

        scrollbar_y = tk.Scrollbar(editor_frame, orient=tk.VERTICAL)
        scrollbar_y.pack(side=tk.RIGHT, fill=tk.Y)

        self.text_area = tk.Text(
            editor_frame,
            wrap=tk.WORD,
            undo=True,
            font=("Consolas", 11),
            padx=12,
            pady=10,
            yscrollcommand=scrollbar_y.set,
            bg="#FFFFFF",
            fg="#1E293B",
            insertbackground="#0F172A",
        )
        self.text_area.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar_y.config(command=self.text_area.yview)

        self.text_area.bind("<<Modified>>", self._on_text_modified)
        self.text_area.bind("<KeyRelease>", lambda _e: self._update_status())
        self.text_area.bind("<ButtonRelease-1>", lambda _e: self._update_status())

        # Barra de estado inferior con versión visible
        status_frame = tk.Frame(self.root, bg="#1E293B", height=26)
        status_frame.pack(side=tk.BOTTOM, fill=tk.X)

        self.version_label = tk.Label(
            status_frame,
            text=f"{APP_TITLE}  |  Versión {APP_VERSION}",
            bg="#1E293B",
            fg="#38BDF8",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
            padx=10,
            pady=4,
        )
        self.version_label.pack(side=tk.LEFT)

        self.status_label = tk.Label(
            status_frame,
            text="",
            bg="#1E293B",
            fg="#CBD5E1",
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
        file_info = str(self.current_file) if self.current_file else "Documento nuevo"
        self.status_label.config(text=f"{file_info}  |  Línea {line}, Col {int(col) + 1}")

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
