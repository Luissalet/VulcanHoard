"""Every child process starts through the shared boundary, so no console window opens on Windows."""

import ast
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "vulcan"
# (file, function, call, command): what the person asks to open on the desktop, and one worker that cannot import Vulcan.
PERMITTED = {
    # The slicer is a windowed desktop app the person opens; it must outlive Vulcan.
    ("slicers.py", "launch", "subprocess.Popen", "command"),
    # The standalone launcher opens the browser on request (--no-browser turns it off).
    ("studio_native/daedalus/daedalus/__main__.py", "main", "webbrowser.open", "f'http://127.0.0.1:{args.port}'"),
    # Runs inside the Blender interpreter, which has no access to the shared package. It passes CREATE_NO_WINDOW itself.
    ("studio_native/gepetto/pose_engine/core/card_pose_vision.py", "run_codex", "subprocess.Popen", "cmd"),
    # The same for the denoiser of the photo session.
    ("product/blender/shoot.py", "clean", "subprocess.run", "args + ['-o', done]"),
}
LAUNCHERS = {
    "subprocess.run", "subprocess.Popen", "subprocess.call", "subprocess.check_call",
    "subprocess.check_output", "subprocess.getoutput", "subprocess.getstatusoutput",
    "os.system", "os.popen", "os.startfile", "webbrowser.open", "webbrowser.open_new", "webbrowser.open_new_tab",
    "_winapi.CreateProcess", "pty.spawn",
}
LAUNCH_PREFIXES = ("asyncio.create_subprocess_", "asyncio.subprocess.create_subprocess_",
                   "os.exec", "os.spawn", "os.posix_spawn")
PROCESS_MODULES = {"subprocess", "asyncio", "os", "webbrowser", "_winapi", "pty"}
BOUNDARY_MODULES = {"_process", "hoard_link._process", "vulcan.hoard_link._process"}
IMPORTERS = {"__import__", "builtins.__import__", "importlib.import_module"}
GETTERS = {"getattr", "builtins.getattr"}


def _standard_name(name):
    for module in BOUNDARY_MODULES:
        if name.startswith(module + ".subprocess"):
            return name.removeprefix(module + ".")
    return name


def _is_standard_launcher(name):
    return name in LAUNCHERS or any(name.startswith(prefix) and "." not in name[len(prefix):]
                                    for prefix in LAUNCH_PREFIXES)


def _is_launcher(name):
    return (_is_standard_launcher(name)
            or name.endswith((".subprocess_exec", ".subprocess_shell")))


def _direct_launches(source, path):
    tree = ast.parse(source, filename=path)
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    annotations = set()
    aliases = {}
    imports = {}
    assignments = []

    def bind(identifier, names):
        if not names:
            return False
        bound = aliases.setdefault(identifier, set())
        added = names - bound
        bound.update(added)
        return bool(added)

    for node in ast.walk(tree):
        for value in (getattr(node, "annotation", None), getattr(node, "returns", None)):
            if value is not None:
                annotations.update(ast.walk(value))
        if isinstance(node, ast.Import):
            for item in node.names:
                root = item.name.split(".")[0]
                bind(item.asname or root, {item.name if item.asname else root})
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level and module not in ("", "_process", "hoard_link._process"):
                continue
            imported = set()
            for item in node.names:
                name = _standard_name(f"{module}.{item.name}" if module else item.name)
                imported.add(name)
                if item.name != "*":
                    bind(item.asname or item.name, {name})
            imports[node] = imported
        elif isinstance(node, ast.Assign):
            assignments.extend((target, node.value) for target in node.targets)
        elif isinstance(node, (ast.AnnAssign, ast.NamedExpr)) and node.value is not None:
            assignments.append((node.target, node.value))

    def qualified(node):
        if isinstance(node, ast.Name):
            return aliases.get(node.id, {node.id})
        if isinstance(node, ast.Attribute):
            return {_standard_name(f"{base}.{node.attr}") for base in qualified(node.value)}
        if isinstance(node, ast.NamedExpr):
            return qualified(node.value)
        if isinstance(node, ast.Call):
            func = qualified(node.func)
            if func & GETTERS and len(node.args) >= 2 and isinstance(node.args[1], ast.Constant):
                return {_standard_name(f"{base}.{node.args[1].value}") for base in qualified(node.args[0])}
            imported = dynamic_import(node, func)
            if imported:
                return {imported}
        return set()

    def dynamic_import(node, func):
        if not (func & IMPORTERS):
            return None
        module = node.args[0] if node.args else next(
            (kw.value for kw in node.keywords if kw.arg == "name"), None)
        if isinstance(module, ast.Constant) and isinstance(module.value, str):
            return module.value
        return None

    # Only track names that can reach a process launcher. This also bounds
    # the fixed point for ordinary assignments such as value = value.field.
    tracked_modules = PROCESS_MODULES | BOUNDARY_MODULES | {
        "asyncio.subprocess", "hoard_link", "importlib", "builtins",
    }
    changed = True
    while changed:
        changed = False
        for target, value in assignments:
            if isinstance(target, ast.Name):
                names = {name for name in qualified(value)
                         if name in tracked_modules or name in IMPORTERS or name in GETTERS
                         or _is_standard_launcher(name)}
                changed |= bind(target.id, names)

    for node in ast.walk(tree):
        if node in annotations:
            continue
        names = imports[node] if node in imports else qualified(node)
        names = {name for name in names if _is_launcher(name) or (
            name.endswith(".*") and name[:-2] in tracked_modules)}
        if isinstance(node, ast.Call):
            imported = dynamic_import(node, qualified(node.func))
            if imported and (imported.split(".")[0] in PROCESS_MODULES or imported in BOUNDARY_MODULES):
                names.add(f"dynamic import of {imported}")
        for name in sorted(names):
            parent = parents.get(node)
            command = ""
            if isinstance(parent, ast.Call) and parent.func is node and parent.args:
                argv = parent.args[0]
                if isinstance(argv, (ast.List, ast.Tuple)) and argv.elts:
                    argv = argv.elts[0]
                command = argv.value if isinstance(argv, ast.Constant) else ast.unparse(argv)
            while parent is not None and not isinstance(parent, (ast.FunctionDef, ast.AsyncFunctionDef)):
                parent = parents.get(parent)
            yield (path, parent.name if parent else "", name, command), node.lineno


def _sources():
    for file in sorted(SOURCE.rglob("*.py")):
        path = file.relative_to(SOURCE).as_posix()
        if "hoard_link/" in path or path.startswith("studio_native/daedalus/tools/"):
            continue  # The shared package has its own guard; the engine installers run in a terminal and show pip there.
        yield path, file.read_text(encoding="utf-8-sig")


def test_process_launches_use_the_shared_boundary():
    pending, violations = PERMITTED.copy(), []
    for path, source in _sources():
        if not re.search(r"subprocess|asyncio|webbrowser|\bos\b|_winapi|\bpty\b|importlib|__import__", source):
            continue
        for site, line in _direct_launches(source, path):
            if site[2].startswith("dynamic import of "):
                continue
            if site in pending:
                pending.remove(site)
            else:
                violations.append(f"{site[0]}:{line}: {site[1]} {site[2]} {site[3]}")
    assert not violations, "Launch through hoard_link.proc or hoard_link._process:\n" + "\n".join(violations)
    assert not pending, f"Remove obsolete process exceptions: {sorted(pending)}"


def test_node_scripts_do_not_start_visible_children():
    """No script of the app starts a process; one that did would need windowsHide and no detached."""
    for file in (*(ROOT / "scripts").glob("*.mjs"), *(ROOT / "vulcan/studio_native").glob("*/ui/*.js")):
        source = file.read_text(encoding="utf-8")
        assert "child_process" not in source or ("windowsHide: true" in source and "detached: true" not in source), file.name


def test_the_worker_inside_blender_hides_its_own_console():
    source = (SOURCE / "studio_native/gepetto/pose_engine/core/card_pose_vision.py").read_text(encoding="utf-8")
    assert "creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)" in source


@pytest.mark.parametrize(("snippet", "name"), [
    ("import subprocess as sp\nsp.check_output(['git'])", "subprocess.check_output"),
    ("from subprocess import run as launch\nlaunch(['git'])", "subprocess.run"),
    ("import subprocess\nrunner = subprocess.Popen", "subprocess.Popen"),
    ("import subprocess\ngetattr(subprocess, 'run')(['git'])", "subprocess.run"),
    ("import asyncio\nasyncio.create_subprocess_exec('git')", "asyncio.create_subprocess_exec"),
    ("from os import system\nsystem('git')", "os.system"),
    ("from subprocess import *\nrun(['git'])", "subprocess.*"),
    ("from os import *\nsystem('git')", "os.*"),
    ("from asyncio import *\ncreate_subprocess_exec('git')", "asyncio.*"),
    ("from asyncio.subprocess import *", "asyncio.subprocess.*"),
    ("import subprocess\nS = subprocess\nT = S\nT.run(['git'])", "subprocess.run"),
    ("import os\nO: object = os\nO.system('git')", "os.system"),
    ("import asyncio\n(A := asyncio).create_subprocess_exec('git')", "asyncio.create_subprocess_exec"),
    ("__import__('subprocess').run(['git'])", "subprocess.run"),
    ("import importlib\nimportlib.import_module('subprocess')", "dynamic import of subprocess"),
    ("from importlib import import_module as load\nI = load\nI(name='os')", "dynamic import of os"),
    ("from hoard_link import _process\n_process.subprocess.run(['git'])", "subprocess.run"),
    ("from ._process import subprocess as sp\nsp.Popen(['git'])", "subprocess.Popen"),
    ("import hoard_link._process as p\ngetattr(p, 'subprocess').call(['git'])", "subprocess.call"),
])
def test_static_guard_detects_direct_and_aliased_launches(snippet, name):
    assert name in {site[2] for site, _ in _direct_launches(snippet, "injected.py")}
