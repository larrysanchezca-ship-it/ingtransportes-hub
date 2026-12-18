"""IngTransportes Calculator - Calculadora moderna para IngTransportes Hub."""

import ast
import operator
import tkinter as tk

APP_VERSION = "1.0.0"
APP_TITLE = "IngTransportes Calculator"

BINARY_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
}
UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def safe_eval_expression(expr: str) -> float:
    """Evalúa expresiones aritméticas de forma segura usando AST (sin `eval`)."""
    normalized = expr.replace("×", "*").replace("÷", "/").strip()
    if not normalized:
        raise ValueError("Expresión vacía")
    tree = ast.parse(normalized, mode="eval")
    return float(_eval_ast_node(tree.body))


def _eval_ast_node(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in BINARY_OPS:
        left = _eval_ast_node(node.left)
        right = _eval_ast_node(node.right)
        if isinstance(node.op, (ast.Div, ast.Mod)) and right == 0:
            raise ZeroDivisionError("División entre cero")
        return float(BINARY_OPS[type(node.op)](left, right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in UNARY_OPS:
        return float(UNARY_OPS[type(node.op)](_eval_ast_node(node.operand)))
    raise ValueError("Operación no permitida")


def format_result(value: float) -> str:
    """Formatea un resultado numérico eliminando decimales '.0' innecesarios."""
    if value == 0:
        return "0"
    if value.is_integer() and abs(value) < 1e15:
        return str(int(value))
    return f"{value:.10g}"


class IngTransportesCalculatorApp:
    """Calculadora aritmética hecha exclusivamente con Tkinter."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.expression = ""
        self.just_evaluated = False
        self.expr_var = tk.StringVar(value="")
        self.display_var = tk.StringVar(value="0")

        self._build_ui()
        self._bind_keyboard()

    def _build_ui(self) -> None:
        self.root.title(f"{APP_TITLE} v{APP_VERSION}")
        self.root.geometry("360x520")
        self.root.minsize(320, 460)
        self.root.configure(bg="#0B1120")

        # Pantalla superior
        display_frame = tk.Frame(self.root, bg="#111827", padx=16, pady=14)
        display_frame.pack(side=tk.TOP, fill=tk.X)

        tk.Label(
            display_frame,
            textvariable=self.expr_var,
            bg="#111827",
            fg="#94A3B8",
            font=("Segoe UI", 11),
            anchor="e",
        ).pack(fill=tk.X)

        tk.Label(
            display_frame,
            textvariable=self.display_var,
            bg="#111827",
            fg="#F8FAFC",
            font=("Segoe UI", 26, "bold"),
            anchor="e",
            pady=4,
        ).pack(fill=tk.X)

        # Teclado de botones
        grid_frame = tk.Frame(self.root, bg="#0B1120", padx=12, pady=12)
        grid_frame.pack(fill=tk.BOTH, expand=True)

        layout = [
            [("C", "clear"), ("(", "char"), (")", "char"), ("⌫", "back")],
            [("7", "num"), ("8", "num"), ("9", "num"), ("÷", "op")],
            [("4", "num"), ("5", "num"), ("6", "num"), ("×", "op")],
            [("1", "num"), ("2", "num"), ("3", "num"), ("-", "op")],
            [("±", "sign"), ("0", "num"), (".", "num"), ("+", "op")],
            [("%", "op"), ("=", "eq")],
        ]

        style_map = {
            "num": ("#1E293B", "#334155", "#F8FAFC"),
            "char": ("#334155", "#475569", "#E2E8F0"),
            "sign": ("#334155", "#475569", "#E2E8F0"),
            "op": ("#1E3A8A", "#2563EB", "#FFFFFF"),
            "clear": ("#991B1B", "#DC2626", "#FFFFFF"),
            "back": ("#334155", "#475569", "#FDBA74"),
            "eq": ("#16A34A", "#15803D", "#FFFFFF"),
        }

        for r_idx, row in enumerate(layout):
            grid_frame.rowconfigure(r_idx, weight=1)
            for c_idx, (label, kind) in enumerate(row):
                grid_frame.columnconfigure(c_idx, weight=1)
                bg, active_bg, fg = style_map[kind]
                colspan = 3 if label == "=" else 1
                col = 1 if label == "=" else c_idx

                btn = tk.Button(
                    grid_frame,
                    text=label,
                    bg=bg,
                    fg=fg,
                    activebackground=active_bg,
                    activeforeground="#FFFFFF",
                    font=("Segoe UI", 13, "bold"),
                    relief=tk.FLAT,
                    cursor="hand2",
                    command=lambda lbl=label, k=kind: self._on_button(lbl, k),
                )
                btn.grid(
                    row=r_idx,
                    column=col,
                    columnspan=colspan,
                    sticky="nsew",
                    padx=4,
                    pady=4,
                )

        # Barra de estado inferior con versión visible
        status_bar = tk.Frame(self.root, bg="#1E293B", height=26)
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)

        tk.Label(
            status_bar,
            text=f"{APP_TITLE}  |  Versión {APP_VERSION}",
            bg="#1E293B",
            fg="#38BDF8",
            font=("Segoe UI", 9, "bold"),
            anchor="w",
            padx=10,
            pady=4,
        ).pack(side=tk.LEFT)

        tk.Label(
            status_bar,
            text="Enter = Calcular  |  Esc = Limpiar",
            bg="#1E293B",
            fg="#94A3B8",
            font=("Segoe UI", 8),
            anchor="e",
            padx=10,
            pady=4,
        ).pack(side=tk.RIGHT)

    def _bind_keyboard(self) -> None:
        self.root.bind("<Key>", self._on_key_press)
        self.root.bind("<Return>", lambda _e: self.evaluate())
        self.root.bind("<KP_Enter>", lambda _e: self.evaluate())
        self.root.bind("<BackSpace>", lambda _e: self.backspace())
        self.root.bind("<Escape>", lambda _e: self.clear())

    def _on_key_press(self, event: tk.Event) -> None:
        char = event.char
        if not char:
            return
        if char in "0123456789.()%":
            self._append_token(char, kind="num" if char in "0123456789." else "op")
        elif char in "+-":
            self._append_token(char, kind="op")
        elif char == "*":
            self._append_token("×", kind="op")
        elif char == "/":
            self._append_token("÷", kind="op")
        elif char == "=":
            self.evaluate()

    def _on_button(self, label: str, kind: str) -> None:
        if kind == "clear":
            self.clear()
        elif kind == "back":
            self.backspace()
        elif kind == "eq":
            self.evaluate()
        elif kind == "sign":
            self.toggle_sign()
        else:
            self._append_token(label, kind)

    def _append_token(self, token: str, kind: str) -> None:
        if self.just_evaluated:
            if kind == "num":
                self.expression = ""
                self.expr_var.set("")
            self.just_evaluated = False

        self.expression += token
        self.display_var.set(self.expression or "0")

    def toggle_sign(self) -> None:
        if not self.expression:
            return
        if self.expression.startswith("-(") and self.expression.endswith(")"):
            self.expression = self.expression[2:-1]
        elif self.expression.startswith("-"):
            self.expression = self.expression[1:]
        else:
            self.expression = f"-({self.expression})"
        self.just_evaluated = False
        self.display_var.set(self.expression or "0")

    def backspace(self) -> None:
        self.just_evaluated = False
        self.expression = self.expression[:-1]
        self.display_var.set(self.expression or "0")

    def clear(self) -> None:
        self.expression = ""
        self.just_evaluated = False
        self.expr_var.set("")
        self.display_var.set("0")

    def evaluate(self) -> None:
        if not self.expression.strip():
            return
        try:
            result = safe_eval_expression(self.expression)
            formatted = format_result(result)
            self.expr_var.set(f"{self.expression} =")
            self.display_var.set(formatted)
            self.expression = formatted
            self.just_evaluated = True
        except ZeroDivisionError:
            self.expr_var.set(f"{self.expression} =")
            self.display_var.set("División entre 0")
            self.expression = ""
            self.just_evaluated = True
        except (SyntaxError, ValueError):
            self.expr_var.set(f"{self.expression} =")
            self.display_var.set("Error de sintaxis")
            self.expression = ""
            self.just_evaluated = True


def main() -> None:
    root = tk.Tk()
    IngTransportesCalculatorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
