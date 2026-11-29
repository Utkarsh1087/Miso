"""Safe Sandboxed Micro-Script Generator and Runner for Miso."""
import ast
from pathlib import Path
import subprocess
import sys
from typing import Tuple
from riko.config import ROOT

SANDBOX_DIR = ROOT / "sandbox"
SANDBOX_DIR.mkdir(parents=True, exist_ok=True)

# Disallowed imports and dangerous builtins
FORBIDDEN_MODULES = frozenset({
    "os", "subprocess", "socket", "http", "urllib", "requests", "shutil",
    "ctypes", "winreg", "webbrowser", "pty", "posix"
})

FORBIDDEN_CALLS = frozenset({
    "eval", "exec", "__import__", "open", "compile", "breakpoint"
})


class SafetyChecker(ast.NodeVisitor):
    def __init__(self):
        self.errors: list[str] = []

    def visit_Import(self, node: ast.Import):
        for alias in node.names:
            base_mod = alias.name.split(".")[0].lower()
            if base_mod in FORBIDDEN_MODULES:
                self.errors.append(f"Importing module '{base_mod}' is not permitted in sandbox.")
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom):
        if node.module:
            base_mod = node.module.split(".")[0].lower()
            if base_mod in FORBIDDEN_MODULES:
                self.errors.append(f"Importing from module '{base_mod}' is not permitted in sandbox.")
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call):
        if isinstance(node.func, ast.Name):
            if node.func.id in FORBIDDEN_CALLS:
                self.errors.append(f"Calling dangerous function '{node.func.id}()' is forbidden in sandbox.")
        elif isinstance(node.func, ast.Attribute):
            if node.func.attr in ("system", "popen", "remove", "unlink", "rmdir"):
                self.errors.append(f"Method '{node.func.attr}()' is forbidden in sandbox.")
        self.generic_visit(node)


def validate_script(code_str: str) -> Tuple[bool, str]:
    """Parses code AST and validates that no forbidden libraries or dangerous calls exist."""
    try:
        tree = ast.parse(code_str)
    except SyntaxError as e:
        return False, f"Syntax error in script: {e}"

    checker = SafetyChecker()
    checker.visit(tree)
    if checker.errors:
        return False, "; ".join(checker.errors)
    return True, ""


def execute_script(script_name: str, code_str: str, timeout_seconds: float = 10.0) -> str:
    """Safely saves and executes a micro-script inside the sandbox/ directory."""
    from riko import memory
    is_safe, error_msg = validate_script(code_str)
    if not is_safe:
        return f"Sandbox safety violation: {error_msg}. Miso refused to run unsafe code."

    safe_name = "".join(c for c in script_name if c.isalnum() or c in ("_", "-")).strip()
    if not safe_name:
        safe_name = "utility"
    if not safe_name.endswith(".py"):
        safe_name += ".py"

    target_path = SANDBOX_DIR / safe_name
    target_path.write_text(code_str, encoding="utf-8")

    try:
        proc = subprocess.run(
            [sys.executable, str(target_path)],
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            cwd=str(SANDBOX_DIR)
        )
        out = proc.stdout.strip()
        err = proc.stderr.strip()

        memory.add_episode(
            f"Ran sandboxed micro-utility '{safe_name}' (exit code: {proc.returncode}).",
            emotion="smug",
            tags=["sandbox", "code", "utility"]
        )

        if proc.returncode != 0:
            return f"Script executed with error (exit code {proc.returncode}):\n{err or out}"
        return f"Script '{safe_name}' executed successfully:\n{out if out else '(No output produced)'}"
    except subprocess.TimeoutExpired:
        return f"Execution timed out: Script '{safe_name}' exceeded the {timeout_seconds}s limit."
    except Exception as e:
        return f"Failed to execute sandbox script: {e}"
