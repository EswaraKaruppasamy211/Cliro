from __future__ import annotations

import json
import os
import re
from html import escape as escape_html
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4


_INITIAL_PROJECTS_ROOT = Path(os.environ.get("CLIRO_PROJECTS_ROOT") or r"E:\CLIROProjects")
CLIRO_PROJECTS_ROOT = _INITIAL_PROJECTS_ROOT


def get_projects_root() -> Path:
    if CLIRO_PROJECTS_ROOT != _INITIAL_PROJECTS_ROOT:
        return CLIRO_PROJECTS_ROOT
    configured = os.environ.get("CLIRO_PROJECTS_ROOT", "").strip()
    if configured:
        return Path(configured)
    return Path(r"E:\CLIROProjects")


def _validate_projects_root(root: Path) -> None:
    if os.name == "nt" and root.resolve().drive.upper() != "E:":
        raise ProjectWorkspaceError("Project creation is restricted to the configured E: workspace.")


REGISTRY_NAME = "projects.json"
TEMPLATES = ("blank", "basic", "node", "typescript", "python", "java", "html", "react")
_IGNORED_DIRECTORIES = {
    ".git", ".hg", ".svn", ".venv", "venv", "node_modules", "dist", "build",
    "__pycache__", ".next", ".cache", "coverage",
}
_SENSITIVE_NAMES = {
    ".env", ".env.local", ".npmrc", ".pypirc", "id_rsa", "id_ed25519",
    "credentials", "secrets", "secrets.json", "service-account.json",
}
_SOURCE_SUFFIXES = {".py", ".js", ".jsx", ".ts", ".tsx", ".json", ".html", ".css", ".md"}
_MAX_PROJECT_FILES = 500
_MAX_ANALYSIS_FILE_BYTES = 1_000_000
_MAX_ASSISTANT_FILES = 8
_MAX_ASSISTANT_CONTEXT_CHARS = 32_000


class ProjectWorkspaceError(RuntimeError):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def _registry_path() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base) / "CLIRO" / "projects.json"
    return Path.home() / ".local" / "share" / "cliro" / "projects.json"


def _load_registry() -> dict[str, Any]:
    path = _registry_path()
    if not path.exists():
        return {"projects": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and isinstance(data.get("projects"), list) else {"projects": []}
    except (OSError, json.JSONDecodeError):
        return {"projects": []}


def _save_registry(data: dict[str, Any]) -> None:
    path = _registry_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def list_projects() -> list[dict[str, Any]]:
    return _load_registry()["projects"]


def get_project(project_id: str) -> dict[str, Any]:
    for project in list_projects():
        if project.get("id") == project_id:
            return project
    raise ProjectWorkspaceError("Project not found.", 404)


def open_project(directory: object) -> dict[str, Any]:
    if not isinstance(directory, str) or not directory.strip():
        raise ProjectWorkspaceError("A project directory is required.")
    path = Path(directory).expanduser().resolve()
    if not path.is_dir():
        raise ProjectWorkspaceError("The project directory does not exist.", 404)
    project = {
        "id": str(uuid4()),
        "name": path.name,
        "path": str(path),
        "createdAt": _now(),
        "lastOpenedAt": _now(),
        "status": "ready",
    }
    registry = _load_registry()
    projects = registry["projects"]
    existing = next((item for item in projects if item.get("path") == str(path)), None)
    if existing:
        existing["lastOpenedAt"] = _now()
        project = existing
    else:
        projects.append(project)
    _save_registry(registry)
    return project


def _sanitize_custom_files(custom_files: dict[str, str] | None) -> dict[str, str]:
    if not custom_files:
        return {}
    sanitized: dict[str, str] = {}
    total_bytes = 0
    seen_paths: set[str] = set()
    for raw_path, content in custom_files.items():
        if not isinstance(raw_path, str) or not isinstance(content, str) or not content.strip():
            raise ProjectWorkspaceError("Generated project files must have a relative path and non-empty content.")
        normalized_path = raw_path.strip().replace("\\", "/")
        rel = Path(normalized_path)
        if (
            not normalized_path
            or normalized_path.startswith("/")
            or re.match(r"^[A-Za-z]:", normalized_path)
            or "\x00" in normalized_path
            or any(part in ("", ".", "..") for part in normalized_path.split("/"))
            or rel.is_absolute()
        ):
            raise ProjectWorkspaceError(f"Generated file path is not a safe project-relative path: {raw_path}")
        if any(part.lower() in _IGNORED_DIRECTORIES for part in rel.parts) or _is_sensitive_name(rel.name):
            raise ProjectWorkspaceError(f"Generated file path is not allowed: {raw_path}")
        path_key = rel.as_posix().casefold()
        if path_key in seen_paths:
            raise ProjectWorkspaceError(f"Generated project contains duplicate file paths: {raw_path}")
        seen_paths.add(path_key)
        encoded = content.encode("utf-8")
        if total_bytes + len(encoded) > 2_000_000:
            raise ProjectWorkspaceError("Generated project files exceed the 2 MB size limit.")
        sanitized[rel.as_posix()] = content
        total_bytes += len(encoded)
        if len(sanitized) > 40:
            raise ProjectWorkspaceError("Generated project contains more than 40 files.")
    return sanitized


def build_project_wireframe(
    name: str,
    template: str,
    description: str,
    files: dict[str, str],
) -> str:
    goal = description.strip() or f"{template.upper()} starter project for {name}"
    file_lines = "\n".join(f"- `{path}`" for path in sorted(files.keys())) or "- (empty folder)"
    if template in ("html", "react"):
        layout_art = (
            "+--------------------------------------------------+\n"
            f"|  {name[:44]:<44}  |\n"
            "+--------------------------------------------------+\n"
            "|  [ Header / Navigation ]                         |\n"
            "+--------------------------+-----------------------+\n"
            "|                          |                       |\n"
            "|  Primary Workspace / UI  |  Controls & Output    |\n"
            "|                          |                       |\n"
            "+--------------------------+-----------------------+\n"
            "|  Status Bar / Actions                            |\n"
            "+--------------------------------------------------+"
        )
    else:
        layout_art = (
            "+--------------------------------------------------+\n"
            f"|  {name[:44]:<44}  |\n"
            "+--------------------------------------------------+\n"
            "|  1. Input / Configuration                        |\n"
            "|  2. Core Processing Module                       |\n"
            "|  3. Verified Output / Logging                    |\n"
            "+--------------------------------------------------+"
        )
    return (
        f"# {name} — Wireframe & Architecture\n\n"
        f"**Goal:** {goal}\n"
        f"**Stack Template:** `{template}`\n\n"
        "## Visual Wireframe\n\n"
        "```text\n"
        f"{layout_art}\n"
        "```\n\n"
        "## Generated Files\n\n"
        f"{file_lines}\n"
    )


def create_project(
    name: object,
    template: object = "blank",
    confirmed: bool = False,
    description: str = "",
    custom_files: dict[str, str] | None = None,
    folder_name: str | None = None,
    on_file_created: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    if not confirmed:
        raise ProjectWorkspaceError("Project creation requires an explicit confirmation.")
    if not isinstance(name, str) or not name.strip():
        raise ProjectWorkspaceError("A project name is required.")
    if template not in TEMPLATES:
        template = "blank"
    safe_name = "".join(ch for ch in name.strip() if ch not in '<>:"/\\|?*').strip().rstrip(".")
    if not safe_name:
        raise ProjectWorkspaceError("The project name is invalid.")
    root = get_projects_root()
    _validate_projects_root(root)
    safe_folder = folder_name.strip() if isinstance(folder_name, str) and folder_name.strip() else safe_name
    if (
        safe_folder in {".", ".."}
        or any(character in safe_folder for character in '<>:"/\\|?*')
        or safe_folder.endswith((".", " "))
        or re.match(r"^(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)", safe_folder, re.IGNORECASE)
    ):
        raise ProjectWorkspaceError("The project folder name is invalid.")
    root_path = root.resolve()
    path = (root_path / safe_folder).resolve()
    if root_path not in path.parents:
        raise ProjectWorkspaceError("The project path escapes the trusted CLIRO project root.")
    if path.exists():
        raise ProjectWorkspaceError("A project already exists at that path.", 409)
    validated_custom = _sanitize_custom_files(custom_files)
    files = validated_custom if custom_files is not None else _template_files(str(template), safe_name, description)
    if custom_files is None and (description.strip() or validated_custom) and "WIREFRAME.md" not in files:
        files["WIREFRAME.md"] = build_project_wireframe(safe_name, str(template), description, files)
    try:
        root.mkdir(parents=True, exist_ok=True)
        path.mkdir()
        for relative, content in files.items():
            target = path / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("x", encoding="utf-8", newline="") as output:
                output.write(content)
            if target.read_text(encoding="utf-8") != content:
                raise ProjectWorkspaceError(f"Created project file failed verification: {relative}")
            if on_file_created is not None:
                on_file_created(relative)
    except (OSError, UnicodeError, ProjectWorkspaceError):
        if path.exists():
            for item in sorted(path.rglob("*"), reverse=True):
                if item.is_file() or item.is_symlink():
                    item.unlink(missing_ok=True)
                elif item.is_dir():
                    item.rmdir()
            path.rmdir()
        raise
    project = {
        "id": str(uuid4()),
        "name": safe_name,
        "path": str(path),
        "createdAt": _now(),
        "lastOpenedAt": _now(),
        "status": "ready",
        "template": template,
        "language": str(template),
        "buildStatus": "NOT_RUN",
        "testStatus": "NOT_RUN",
        "runStatus": "STOPPED",
    }
    registry = _load_registry()
    registry["projects"].append(project)
    _save_registry(registry)
    return project


def open_registered_project(project_id: str) -> dict[str, Any]:
    project = get_project(project_id)
    path = Path(project["path"])
    if not path.is_dir():
        raise ProjectWorkspaceError("The registered project directory is unavailable.", 404)
    files: list[dict[str, Any]] = []
    file_count = 0
    folder_count = 0
    for current, directories, filenames in os.walk(path, followlinks=False):
        current_path = Path(current)
        directories[:] = [
            name for name in directories
            if name.lower() not in _IGNORED_DIRECTORIES
            and not (current_path / name).is_symlink()
        ]
        folder_count += len(directories)
        for filename in filenames:
            item = current_path / filename
            if item.is_symlink() or _is_sensitive_name(filename):
                continue
            file_count += 1
            if len(files) < _MAX_PROJECT_FILES:
                relative = item.relative_to(path)
                files.append({
                    "path": str(relative),
                    "type": "file",
                    "depth": len(relative.parts),
                })
    return {
        "project": project,
        "fileCount": file_count,
        "folderCount": folder_count,
        "languages": [],
        "dependencyFiles": [],
        "dependencies": [],
        "dependencyDiagnostics": [],
        "entryPoints": [],
        "files": files,
        "bounded": file_count > _MAX_PROJECT_FILES,
        "gitStatus": "unavailable",
        "scannedAt": _now(),
    }


def analyze_project(project_id: str) -> dict[str, Any]:
    project = get_project(project_id)
    path = Path(project["path"])
    findings: list[dict[str, Any]] = []
    files_scanned: list[str] = []
    for item in _project_files(path):
        if item.suffix.lower() in {".py", ".js", ".ts", ".tsx", ".jsx"}:
            relative = str(item.relative_to(path))
            files_scanned.append(relative)
            if item.suffix.lower() == ".py" and item.stat().st_size <= _MAX_ANALYSIS_FILE_BYTES:
                import ast

                try:
                    ast.parse(item.read_text(encoding="utf-8"))
                except (SyntaxError, UnicodeDecodeError) as error:
                    findings.append({
                        "file": relative,
                        "line": getattr(error, "lineno", None),
                        "severity": "error",
                        "type": "PYTHON_SYNTAX",
                        "message": str(error),
                    })
            if len(files_scanned) >= _MAX_PROJECT_FILES:
                break
    return {
        "type": "CODE_ANALYSIS",
        "project": project["name"],
        "success": True,
        "message": "Static analysis completed.",
        "analysisMethod": "Python bounded static scan",
        "durationMs": 0,
        "filesScanned": files_scanned,
        "filesSkipped": [],
        "skippedCount": 0,
        "excludedDirectories": [],
        "bounded": len(files_scanned) >= 500,
        "findingsTruncated": False,
        "errors": findings,
        "warnings": [],
        "informationalFindings": [],
    }


def analyze_project_file(project_id: str, relative_path: object) -> dict[str, Any]:
    project = get_project(project_id)
    target = _resolve_project_file(Path(project["path"]), relative_path)
    if target.suffix.lower() not in {".py", ".js", ".ts", ".tsx", ".jsx"}:
        raise ProjectWorkspaceError("This file type is not supported for static analysis.")
    if target.stat().st_size > _MAX_ANALYSIS_FILE_BYTES:
        raise ProjectWorkspaceError("The selected source file exceeds the 1 MB analysis limit.")
    findings: list[dict[str, Any]] = []
    if target.suffix.lower() == ".py":
        import ast

        try:
            ast.parse(target.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError) as error:
            findings.append({
                "file": str(target.relative_to(Path(project["path"]))),
                "line": getattr(error, "lineno", None),
                "severity": "error",
                "type": "PYTHON_SYNTAX",
                "message": str(error),
            })
    relative = str(target.relative_to(Path(project["path"])))
    errors = findings
    return {
        "type": "CODE_ANALYSIS",
        "project": project["name"],
        "success": True,
        "message": f"Static analysis completed for {relative}.",
        "analysisMethod": "Python AST syntax validation" if target.suffix.lower() == ".py" else "Bounded source inspection",
        "durationMs": 0,
        "filesScanned": [relative],
        "filesSkipped": [],
        "skippedCount": 0,
        "excludedDirectories": sorted(_IGNORED_DIRECTORIES),
        "bounded": False,
        "findingsTruncated": False,
        "errors": errors,
        "warnings": [],
        "informationalFindings": [],
    }


def assistant_context(project_id: str, question: object) -> tuple[dict[str, Any], str]:
    project = get_project(project_id)
    if not isinstance(question, str) or not question.strip():
        raise ProjectWorkspaceError("A project question is required.")
    if len(question) > 2_000:
        raise ProjectWorkspaceError("The project question exceeds the 2,000 character limit.")
    root = Path(project["path"])
    sections: list[str] = []
    total = 0
    for item in _project_files(root):
        if item.suffix.lower() not in _SOURCE_SUFFIXES:
            continue
        try:
            if item.stat().st_size > _MAX_ANALYSIS_FILE_BYTES:
                continue
            content = item.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            continue
        relative = str(item.relative_to(root))
        section = f"--- {relative} ---\n{content}"
        if total + len(section) > _MAX_ASSISTANT_CONTEXT_CHARS:
            remaining = _MAX_ASSISTANT_CONTEXT_CHARS - total
            if remaining > 100:
                sections.append(section[:remaining])
            break
        sections.append(section)
        total += len(section)
        if len(sections) >= _MAX_ASSISTANT_FILES:
            break
    if not sections:
        raise ProjectWorkspaceError("No readable, non-sensitive source files were found in this project.", 404)
    context = (
        "Answer the user's question about this project using only the bounded source excerpts below. "
        "Do not claim to run the project or modify files.\n\n"
        + "\n\n".join(sections)
        + f"\n\nUser question:\n{question.strip()}"
    )
    return project, context


def read_project_file(project_id: str, relative_path: object) -> dict[str, Any]:
    project = get_project(project_id)
    root = Path(project["path"]).resolve()
    target = _resolve_project_file(root, relative_path)
    if target.stat().st_size > _MAX_ANALYSIS_FILE_BYTES:
        raise ProjectWorkspaceError("The requested file exceeds the 1 MB read limit.")
    return {
        "projectId": project_id,
        "path": str(target.relative_to(root)),
        "content": target.read_text(encoding="utf-8", errors="replace"),
    }


def _is_sensitive_name(filename: str) -> bool:
    normalized = filename.lower()
    return (
        normalized in _SENSITIVE_NAMES
        or normalized.startswith(".env.")
        or any(term in normalized for term in ("secret", "credential", "private_key", "id_rsa", "id_ed25519"))
    )


def _resolve_project_file(root: Path, relative_path: object) -> Path:
    if not isinstance(relative_path, str) or not relative_path.strip():
        raise ProjectWorkspaceError("A project file path is required.")
    root = root.resolve()
    relative = Path(relative_path)
    if relative.is_absolute() or any(part == ".." for part in relative.parts):
        raise ProjectWorkspaceError("The requested file path must stay inside the project.", 403)
    unresolved = root / relative
    if any(item.is_symlink() for item in (unresolved, *unresolved.parents) if item != root.parent):
        raise ProjectWorkspaceError("Linked project paths cannot be read.", 403)
    target = unresolved.resolve()
    if root not in target.parents or not target.is_file():
        raise ProjectWorkspaceError("The requested file is outside the project or unavailable.", 404)
    if target.is_symlink() or _is_sensitive_name(target.name):
        raise ProjectWorkspaceError("The requested file is sensitive or linked and cannot be read.", 403)
    if any(part.lower() in _IGNORED_DIRECTORIES for part in target.relative_to(root).parts):
        raise ProjectWorkspaceError("Generated or dependency directories are not available for project reads.", 403)
    return target


def _project_files(root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    items: list[Path] = []
    for current, directories, filenames in os.walk(root, followlinks=False):
        current_path = Path(current)
        directories[:] = [
            name for name in directories
            if name.lower() not in _IGNORED_DIRECTORIES
            and not (current_path / name).is_symlink()
        ]
        for filename in filenames:
            item = current_path / filename
            if not item.is_symlink() and not _is_sensitive_name(filename):
                items.append(item)
            if len(items) >= _MAX_PROJECT_FILES:
                return items
    return sorted(items)


def _now() -> str:
    from datetime import datetime

    return datetime.now().astimezone().isoformat()


def _online_food_project_files(name: str) -> dict[str, str]:
    project_title = escape_html(name or "Online Food", quote=True)
    return {
        "index.html": f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="Browse a fresh menu, build your cart, and place a demo food order.">
  <title>FreshBite | {project_title}</title>
  <link rel="stylesheet" href="style.css">
  <script src="script.js" defer></script>
</head>
<body>
  <header class="site-header">
    <a class="brand" href="#" aria-label="FreshBite home">FreshBite<span>.</span></a>
    <nav aria-label="Main navigation">
      <a href="#menu">Menu</a>
      <a href="#about">How it works</a>
    </nav>
    <button class="cart-jump" id="view-cart" type="button">Your cart <span id="cart-count">0</span></button>
  </header>

  <main>
    <section class="hero" id="about">
      <div>
        <p class="eyebrow">FRESH FOOD · SIMPLE ORDERING</p>
        <h1>Fresh meals,<br>delivered to you.</h1>
        <p class="hero-copy">Choose a favorite, add it to your cart, and place a demo order in seconds.</p>
        <a class="primary-link" href="#menu">Explore the menu</a>
      </div>
      <div class="hero-card" aria-label="Today's featured meal">
        <span class="hero-card-label">TODAY'S PICK</span>
        <strong>Garden harvest bowl</strong>
        <span>Fresh greens · roasted vegetables · house dressing</span>
        <span class="hero-price">$12.50</span>
      </div>
    </section>

    <section class="ordering-layout" id="menu">
      <div class="menu-section">
        <div class="section-heading">
          <div>
            <p class="eyebrow">MADE FRESH DAILY</p>
            <h2>Popular dishes</h2>
          </div>
          <span class="menu-note">Sample menu · demo prices</span>
        </div>
        <div class="menu-filters" role="group" aria-label="Filter menu">
          <button class="filter-button active" type="button" data-category="all">All</button>
          <button class="filter-button" type="button" data-category="mains">Mains</button>
          <button class="filter-button" type="button" data-category="sides">Sides</button>
          <button class="filter-button" type="button" data-category="desserts">Desserts</button>
        </div>
        <div class="menu-grid" id="menu-grid" aria-live="polite"></div>
      </div>

      <aside class="cart-panel" id="cart-panel" aria-labelledby="cart-title">
        <div class="cart-heading">
          <div>
            <p class="eyebrow">YOUR ORDER</p>
            <h2 id="cart-title">Shopping cart</h2>
          </div>
          <span class="cart-badge" id="cart-count-label">0 items</span>
        </div>
        <ul class="cart-items" id="cart-items"></ul>
        <p class="empty-cart" id="empty-cart">Your cart is empty. Add a dish to get started.</p>
        <div class="cart-total"><span>Total</span><strong id="cart-total">$0.00</strong></div>
        <form class="checkout-form" id="checkout-form">
          <label for="customer-name">Name for this demo order</label>
          <input id="customer-name" name="customerName" autocomplete="name" required maxlength="60" placeholder="Your name">
          <button class="checkout-button" type="submit">Place demo order</button>
        </form>
        <p class="order-message" id="order-message" role="status" aria-live="polite"></p>
        <p class="demo-note">Demo only: no payment is collected and no order is sent to a restaurant.</p>
      </aside>
    </section>
  </main>

  <footer>FreshBite demo · Built for {project_title}</footer>
</body>
</html>
""",
        "style.css": """:root {
  color-scheme: light;
  font-family: system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  color: #233128;
  background: #f7f8f3;
  font-synthesis: none;
  text-rendering: optimizeLegibility;
  --green: #27734c;
  --green-dark: #18583a;
  --muted: #718078;
  --line: #e4e9e1;
  --surface: #fff;
}

* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body { margin: 0; min-width: 320px; }
button, input { font: inherit; }
button, a { -webkit-tap-highlight-color: transparent; }
a { color: inherit; text-decoration: none; }
.site-header { display: flex; align-items: center; justify-content: space-between; gap: 24px; padding: 18px max(5vw, 20px); background: var(--surface); border-bottom: 1px solid var(--line); }
.brand { font-size: 1.4rem; font-weight: 700; letter-spacing: -.06em; }
.brand span { color: var(--green); }
.site-header nav { display: flex; gap: 28px; color: var(--muted); font-size: .92rem; }
.site-header nav a:hover { color: var(--green); }
.cart-jump, .primary-link, .checkout-button { border: 0; border-radius: 999px; background: var(--green); color: white; font-weight: 700; cursor: pointer; }
.cart-jump { padding: 10px 16px; }
.cart-jump span, .cart-badge { margin-left: 8px; padding: 3px 8px; border-radius: 999px; background: #eaf3ec; color: var(--green-dark); }
main { width: min(1120px, 90vw); margin: 0 auto; }
.hero { display: grid; grid-template-columns: 1.2fr .8fr; align-items: center; gap: 50px; padding: 72px 0 64px; }
.eyebrow { margin: 0 0 10px; color: var(--green); font-size: .72rem; font-weight: 700; letter-spacing: .14em; }
h1, h2, p { margin-top: 0; }
h1, h2 { font-family: Georgia, 'Times New Roman', serif; }
h1 { margin-bottom: 18px; font-size: clamp(2.8rem, 6vw, 5rem); line-height: 1.03; letter-spacing: -.045em; }
.hero-copy { max-width: 470px; margin-bottom: 26px; color: var(--muted); line-height: 1.7; }
.primary-link { display: inline-block; padding: 12px 20px; }
.hero-card { display: grid; gap: 14px; min-height: 230px; align-content: end; padding: 28px; border-radius: 22px; background: linear-gradient(145deg, #dcebd8, #b6d2b1); box-shadow: 0 18px 45px #365b3d18; }
.hero-card-label { color: var(--green-dark); font-size: .7rem; font-weight: 700; letter-spacing: .15em; }
.hero-card strong { max-width: 270px; font-family: Georgia, 'Times New Roman', serif; font-size: 1.8rem; }
.hero-card span:not(.hero-card-label) { color: #4f6857; line-height: 1.5; }
.hero-card .hero-price { color: var(--green-dark); font-size: 1.3rem; font-weight: 700; }
.ordering-layout { display: grid; grid-template-columns: minmax(0, 1fr) 330px; align-items: start; gap: 34px; padding-bottom: 70px; }
.section-heading, .cart-heading { display: flex; align-items: end; justify-content: space-between; gap: 12px; }
.section-heading h2, .cart-heading h2 { margin: 0; font-size: 1.8rem; }
.menu-note, .cart-badge { color: var(--muted); font-size: .78rem; }
.menu-filters { display: flex; flex-wrap: wrap; gap: 8px; margin: 22px 0; }
.filter-button { padding: 8px 15px; border: 1px solid var(--line); border-radius: 999px; background: white; color: var(--muted); cursor: pointer; }
.filter-button.active, .filter-button:hover { border-color: var(--green); background: var(--green); color: white; }
.menu-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
.menu-card { display: flex; flex-direction: column; min-height: 220px; padding: 20px; border: 1px solid var(--line); border-radius: 16px; background: var(--surface); box-shadow: 0 5px 18px #23312808; }
.dish-tag { align-self: flex-start; margin-bottom: 22px; padding: 5px 9px; border-radius: 999px; background: #eef5eb; color: var(--green); font-size: .67rem; font-weight: 700; text-transform: uppercase; }
.menu-card h3 { margin: 0 0 8px; font-size: 1.05rem; }
.menu-card p { margin-bottom: 16px; color: var(--muted); font-size: .83rem; line-height: 1.5; }
.dish-footer { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: auto; }
.dish-price { font-weight: 700; }
.add-to-cart { padding: 8px 12px; border: 0; border-radius: 8px; background: #eaf3ec; color: var(--green-dark); font-size: .8rem; font-weight: 700; cursor: pointer; }
.add-to-cart:hover { background: var(--green); color: white; }
.cart-panel { position: sticky; top: 20px; padding: 22px; border: 1px solid var(--line); border-radius: 18px; background: var(--surface); box-shadow: 0 10px 35px #2331280b; }
.cart-heading { align-items: center; margin-bottom: 20px; }
.cart-heading h2 { font-size: 1.45rem; }
.cart-badge { margin: 0; padding: 6px 9px; border-radius: 999px; background: #f1f4ef; white-space: nowrap; }
.cart-items { display: grid; gap: 12px; margin: 0; padding: 0; list-style: none; }
.cart-row { display: grid; grid-template-columns: 1fr auto; gap: 5px 10px; padding-bottom: 12px; border-bottom: 1px solid var(--line); }
.cart-row-name { font-size: .84rem; font-weight: 600; }
.cart-row-price { font-size: .84rem; font-weight: 700; }
.quantity-controls { display: flex; align-items: center; gap: 8px; color: var(--muted); font-size: .8rem; }
.quantity-controls button { width: 24px; height: 24px; border: 1px solid var(--line); border-radius: 50%; background: white; cursor: pointer; }
.empty-cart { margin: 0 0 18px; color: var(--muted); font-size: .84rem; line-height: 1.5; }
.cart-total { display: flex; justify-content: space-between; margin: 18px 0; padding-top: 14px; border-top: 1px solid var(--line); }
.checkout-form { display: grid; gap: 9px; }
.checkout-form label { font-size: .8rem; font-weight: 600; }
.checkout-form input { width: 100%; padding: 11px 12px; border: 1px solid var(--line); border-radius: 9px; outline-color: var(--green); }
.checkout-button { padding: 12px; }
.checkout-button:hover, .primary-link:hover, .cart-jump:hover { background: var(--green-dark); }
.order-message { min-height: 1.5em; margin: 12px 0 0; color: var(--green-dark); font-size: .84rem; line-height: 1.5; }
.demo-note { margin: 8px 0 0; color: var(--muted); font-size: .72rem; line-height: 1.5; }
footer { padding: 22px; border-top: 1px solid var(--line); color: var(--muted); text-align: center; font-size: .8rem; }

@media (max-width: 760px) {
  .site-header { gap: 10px; padding-inline: 5vw; }
  .site-header nav { gap: 12px; font-size: .82rem; }
  .hero { grid-template-columns: 1fr; gap: 28px; padding: 48px 0; }
  .hero-card { min-height: 190px; }
  .ordering-layout { grid-template-columns: 1fr; }
  .cart-panel { position: static; }
}

@media (max-width: 480px) {
  .site-header nav { display: none; }
  .menu-grid { grid-template-columns: 1fr; }
  .section-heading { align-items: start; flex-direction: column; }
  main { width: min(calc(100% - 32px), 1120px); }
}
""",
        "script.js": """const menu = [
  { id: "garden-bowl", name: "Garden Harvest Bowl", category: "mains", description: "Seasonal greens, roasted vegetables, grains, and lemon dressing.", price: 12.5, tag: "Fresh favorite" },
  { id: "margherita", name: "Classic Margherita Pizza", category: "mains", description: "Tomato, mozzarella, basil, and a crisp stone-baked crust.", price: 14, tag: "Popular" },
  { id: "chicken-wrap", name: "Spiced Chicken Wrap", category: "mains", description: "Grilled chicken, crunchy slaw, and creamy herb sauce.", price: 11.25, tag: "Bestseller" },
  { id: "crispy-potatoes", name: "Crispy Herb Potatoes", category: "sides", description: "Golden potatoes tossed with herbs and a pinch of sea salt.", price: 5.5, tag: "Side" },
  { id: "brownie", name: "Chocolate Brownie", category: "desserts", description: "Rich chocolate brownie served with a light cocoa dusting.", price: 6, tag: "Dessert" },
  { id: "fruit-cup", name: "Seasonal Fruit Cup", category: "sides", description: "A colorful cup of fresh, cut seasonal fruit.", price: 4.75, tag: "Fresh" }
];

const cart = new Map();
const menuGrid = document.querySelector("#menu-grid");
const cartItems = document.querySelector("#cart-items");
const cartCount = document.querySelector("#cart-count");
const cartCountLabel = document.querySelector("#cart-count-label");
const cartTotal = document.querySelector("#cart-total");
const emptyCart = document.querySelector("#empty-cart");
const orderMessage = document.querySelector("#order-message");
const checkoutForm = document.querySelector("#checkout-form");
const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

function renderMenu(category = "all") {
  menuGrid.replaceChildren();
  for (const dish of menu.filter(item => category === "all" || item.category === category)) {
    const card = document.createElement("article");
    card.className = "menu-card";

    const tag = document.createElement("span");
    tag.className = "dish-tag";
    tag.textContent = dish.tag;

    const title = document.createElement("h3");
    title.textContent = dish.name;

    const description = document.createElement("p");
    description.textContent = dish.description;

    const footer = document.createElement("div");
    footer.className = "dish-footer";
    const price = document.createElement("span");
    price.className = "dish-price";
    price.textContent = money.format(dish.price);

    const addButton = document.createElement("button");
    addButton.type = "button";
    addButton.className = "add-to-cart";
    addButton.textContent = "Add to cart";
    addButton.setAttribute("aria-label", `Add ${dish.name} to cart`);
    addButton.addEventListener("click", () => {
      cart.set(dish.id, (cart.get(dish.id) || 0) + 1);
      orderMessage.textContent = `${dish.name} added to your cart.`;
      renderCart();
    });

    footer.append(price, addButton);
    card.append(tag, title, description, footer);
    menuGrid.append(card);
  }
}

function renderCart() {
  cartItems.replaceChildren();
  let itemCount = 0;
  let total = 0;

  for (const [dishId, quantity] of cart) {
    const dish = menu.find(item => item.id === dishId);
    if (!dish) continue;
    itemCount += quantity;
    total += dish.price * quantity;

    const row = document.createElement("li");
    row.className = "cart-row";
    const name = document.createElement("span");
    name.className = "cart-row-name";
    name.textContent = dish.name;
    const price = document.createElement("span");
    price.className = "cart-row-price";
    price.textContent = money.format(dish.price * quantity);
    const controls = document.createElement("div");
    controls.className = "quantity-controls";

    const removeOne = document.createElement("button");
    removeOne.type = "button";
    removeOne.textContent = "-";
    removeOne.setAttribute("aria-label", `Remove one ${dish.name}`);
    removeOne.addEventListener("click", () => {
      const nextQuantity = (cart.get(dish.id) || 0) - 1;
      if (nextQuantity <= 0) cart.delete(dish.id);
      else cart.set(dish.id, nextQuantity);
      renderCart();
    });

    const quantityLabel = document.createElement("span");
    quantityLabel.textContent = String(quantity);
    const addOne = document.createElement("button");
    addOne.type = "button";
    addOne.textContent = "+";
    addOne.setAttribute("aria-label", `Add one ${dish.name}`);
    addOne.addEventListener("click", () => {
      cart.set(dish.id, (cart.get(dish.id) || 0) + 1);
      renderCart();
    });

    controls.append(removeOne, quantityLabel, addOne);
    row.append(name, price, controls);
    cartItems.append(row);
  }

  cartCount.textContent = String(itemCount);
  cartCountLabel.textContent = `${itemCount} ${itemCount === 1 ? "item" : "items"}`;
  cartTotal.textContent = money.format(total);
  emptyCart.hidden = itemCount > 0;
}

document.querySelectorAll(".filter-button").forEach(button => {
  button.addEventListener("click", () => {
    document.querySelector(".filter-button.active")?.classList.remove("active");
    button.classList.add("active");
    renderMenu(button.dataset.category || "all");
  });
});

document.querySelector("#view-cart").addEventListener("click", () => {
  document.querySelector("#cart-panel").scrollIntoView({ behavior: "smooth", block: "center" });
});

checkoutForm.addEventListener("submit", event => {
  event.preventDefault();
  if (cart.size === 0) {
    orderMessage.textContent = "Add at least one dish before placing a demo order.";
    return;
  }
  const customerName = String(new FormData(checkoutForm).get("customerName") || "").trim();
  if (!customerName) {
    orderMessage.textContent = "Enter a name before placing your demo order.";
    return;
  }
  const total = [...cart].reduce((sum, [dishId, quantity]) => {
    const dish = menu.find(item => item.id === dishId);
    return sum + (dish ? dish.price * quantity : 0);
  }, 0);
  orderMessage.textContent = `Thanks, ${customerName}! Your demo order for ${money.format(total)} is ready. No payment was collected.`;
  cart.clear();
  checkoutForm.reset();
  renderCart();
});

renderMenu();
renderCart();
""",
        "README.md": f"""# FreshBite — {project_title}

A working, responsive food-ordering demo with menu filters, a shopping cart, quantity controls, and a demo checkout.

## Run it

Open `index.html` in a modern browser. No package installation or server is required.

## Included behavior

- Filter dishes by category.
- Add dishes to the cart and change quantities.
- See the cart total update automatically.
- Submit a demo order with a name.

This is a front-end demo only. It does not collect payment or send orders to a restaurant.
""",
    }


def _daily_task_project_files(name: str) -> dict[str, str]:
    project_title = escape_html(name or "Daily Task", quote=True)
    index_html = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="Plan your day, track progress, and keep your daily tasks organized.">
  <meta name="theme-color" content="#f5f6f2">
  <title>__PROJECT_TITLE__ | Daily planner</title>
  <link rel="stylesheet" href="style.css">
  <script src="script.js" defer></script>
</head>
<body>
  <header class="site-header">
    <a class="brand" href="#" aria-label="Daily Task home"><span class="brand-mark">D</span><span>daybook<span class="brand-dot">.</span></span></a>
    <p class="header-date" id="current-date"></p>
    <span class="local-badge"><span></span> Saved on this device</span>
  </header>
  <main>
    <section class="welcome">
      <div>
        <p class="eyebrow">YOUR PERSONAL DAILY PLANNER</p>
        <h1>A little progress<br><span>every day.</span></h1>
        <p class="welcome-copy">Make space for what matters. Add your tasks, set a date, and enjoy checking them off.</p>
      </div>
      <div class="welcome-card" aria-label="Daily progress summary">
        <span class="welcome-card-label">YOUR PROGRESS</span>
        <strong id="progress-value">0%</strong>
        <span id="progress-caption">A fresh start. Add your first task.</span>
        <div class="progress-track"><span id="progress-bar"></span></div>
      </div>
    </section>

    <section class="stats" aria-label="Task summary">
      <article class="stat-card"><span class="stat-icon total-icon">01</span><span class="stat-label">Total tasks</span><strong id="total-count">0</strong></article>
      <article class="stat-card"><span class="stat-icon pending-icon">02</span><span class="stat-label">Still to do</span><strong id="pending-count">0</strong></article>
      <article class="stat-card"><span class="stat-icon done-icon">03</span><span class="stat-label">Completed</span><strong id="completed-count">0</strong></article>
    </section>

    <section class="task-entry" aria-labelledby="add-task-title">
      <div class="entry-heading">
        <div><p class="eyebrow">MAKE IT HAPPEN</p><h2 id="add-task-title">Add a task</h2></div>
        <span class="entry-decoration" aria-hidden="true">+</span>
      </div>
      <form id="task-form" class="task-form">
        <div class="field task-title-field">
          <label for="task-title">What needs to get done?</label>
          <input id="task-title" name="title" type="text" maxlength="100" placeholder="e.g. Plan the week" required>
        </div>
        <div class="field">
          <label for="task-date">Due date</label>
          <input id="task-date" name="dueDate" type="date" required>
        </div>
        <div class="field">
          <label for="task-priority">Priority</label>
          <select id="task-priority" name="priority">
            <option value="normal">Normal</option>
            <option value="high">High</option>
            <option value="low">Low</option>
          </select>
        </div>
        <button class="add-button" type="submit"><span aria-hidden="true">+</span> Add task</button>
      </form>
      <p class="form-message" id="form-message" role="status" aria-live="polite"></p>
    </section>

    <section class="tasks-section" aria-labelledby="tasks-heading">
      <div class="tasks-heading">
        <div><p class="eyebrow">ONE STEP AT A TIME</p><h2 id="tasks-heading">Your tasks</h2></div>
        <button class="clear-button" id="clear-completed" type="button" disabled>Clear completed</button>
      </div>
      <div class="task-filters" role="group" aria-label="Filter tasks">
        <button class="filter-button active" type="button" data-filter="all" aria-pressed="true">All <span id="all-filter-count">0</span></button>
        <button class="filter-button" type="button" data-filter="today" aria-pressed="false">Today</button>
        <button class="filter-button" type="button" data-filter="pending" aria-pressed="false">Pending</button>
        <button class="filter-button" type="button" data-filter="completed" aria-pressed="false">Completed</button>
      </div>
      <ul class="task-list" id="task-list" aria-live="polite"></ul>
      <div class="empty-state" id="empty-state">
        <span class="empty-icon" aria-hidden="true">✓</span>
        <strong id="empty-title">Your day is a blank page.</strong>
        <p id="empty-copy">Add a task above and start building momentum.</p>
      </div>
    </section>
    <p class="storage-note" id="storage-note" role="status" aria-live="polite">Your tasks are saved privately in this browser.</p>
  </main>
  <footer><span>daybook.</span> A calmer way to get things done.</footer>
</body>
</html>
""".replace("__PROJECT_TITLE__", project_title)
    return {
        "index.html": index_html,
        "style.css": """:root {
  color-scheme: light;
  font-family: Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  color: #242d2a;
  background: #f5f6f2;
  font-synthesis: none;
  text-rendering: optimizeLegibility;
  --ink: #242d2a;
  --muted: #78827d;
  --green: #376c57;
  --green-dark: #28523f;
  --mint: #e5eee7;
  --line: #e4e9e3;
  --paper: #fff;
}

* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body { min-width: 320px; margin: 0; }
button, input, select { font: inherit; }
button { cursor: pointer; }
a { color: inherit; text-decoration: none; }
.site-header { display: flex; align-items: center; justify-content: space-between; gap: 20px; padding: 18px max(5vw, 22px); border-bottom: 1px solid var(--line); background: var(--paper); }
.brand { display: flex; align-items: center; gap: 10px; font-size: 1.1rem; font-weight: 800; letter-spacing: -.05em; }
.brand-mark { display: grid; width: 38px; height: 38px; place-items: center; border-radius: 12px; background: var(--green); color: white; font-family: Georgia, serif; font-size: 1.3rem; }
.brand-dot { color: #e7a264; }
.header-date { margin: 0; color: var(--muted); font-size: .82rem; }
.local-badge { display: flex; align-items: center; gap: 7px; color: var(--green); font-size: .72rem; font-weight: 700; }
.local-badge span { width: 7px; height: 7px; border-radius: 50%; background: #71a87c; }
main { width: min(940px, calc(100% - 40px)); margin: 0 auto; }
.welcome { display: grid; grid-template-columns: 1fr 270px; align-items: center; gap: 32px; padding: 56px 0 32px; }
.eyebrow { margin: 0 0 10px; color: var(--green); font-size: .65rem; font-weight: 800; letter-spacing: .16em; }
h1, h2, p { margin-top: 0; }
h1, h2 { font-family: Georgia, "Times New Roman", serif; }
h1 { margin-bottom: 14px; font-size: clamp(2.7rem, 6vw, 4.1rem); line-height: 1.03; letter-spacing: -.055em; }
h1 span { color: var(--green); font-style: italic; font-weight: 400; }
.welcome-copy { max-width: 450px; margin: 0; color: var(--muted); font-size: .9rem; line-height: 1.7; }
.welcome-card { display: grid; gap: 9px; padding: 19px; border: 1px solid #dfe9e1; border-radius: 16px; background: var(--mint); }
.welcome-card-label { color: var(--green); font-size: .62rem; font-weight: 800; letter-spacing: .14em; }
.welcome-card strong { font-family: Georgia, serif; font-size: 2rem; }
.welcome-card > span:last-of-type { color: var(--muted); font-size: .72rem; }
.progress-track { height: 7px; overflow: hidden; border-radius: 999px; background: #ffffffb8; }
.progress-track span { display: block; width: 0; height: 100%; border-radius: inherit; background: var(--green); transition: width .2s ease; }
.stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 13px; margin-bottom: 24px; }
.stat-card { display: grid; grid-template-columns: 38px 1fr; align-items: center; gap: 3px 11px; padding: 16px; border: 1px solid var(--line); border-radius: 12px; background: var(--paper); }
.stat-icon { display: grid; grid-row: span 2; width: 36px; height: 36px; place-items: center; border-radius: 10px; background: #f0eee3; color: #95834e; font-size: .62rem; font-weight: 800; }
.pending-icon { background: #f7eee2; color: #b27642; }
.done-icon { background: #e7f0e9; color: var(--green); }
.stat-label { color: var(--muted); font-size: .7rem; }
.stat-card strong { font-size: 1.1rem; }
.task-entry, .tasks-section { padding: 21px; border: 1px solid var(--line); border-radius: 14px; background: var(--paper); }
.task-entry { margin-bottom: 22px; }
.entry-heading, .tasks-heading { display: flex; align-items: center; justify-content: space-between; gap: 14px; }
.entry-heading h2, .tasks-heading h2 { margin: 0; font-size: 1.7rem; letter-spacing: -.03em; }
.entry-decoration { color: #d7e4d9; font-family: Georgia, serif; font-size: 3rem; line-height: .8; }
.task-form { display: grid; grid-template-columns: minmax(180px, 1fr) 160px 125px auto; align-items: end; gap: 11px; margin-top: 20px; }
.field { display: grid; gap: 7px; }
.field label { color: var(--muted); font-size: .68rem; font-weight: 700; }
.field input, .field select { width: 100%; min-width: 0; height: 42px; padding: 0 11px; border: 1px solid var(--line); border-radius: 8px; outline-color: var(--green); background: white; color: var(--ink); font-size: .76rem; }
.add-button { display: flex; align-items: center; justify-content: center; gap: 7px; height: 42px; padding: 0 15px; border: 0; border-radius: 8px; background: var(--green); color: white; font-size: .76rem; font-weight: 700; white-space: nowrap; }
.add-button:hover { background: var(--green-dark); }
.add-button span { font-size: 1.1rem; }
.form-message { min-height: 1.2em; margin: 8px 0 0; color: var(--green); font-size: .72rem; }
.tasks-heading { margin-bottom: 17px; }
.clear-button { padding: 8px 11px; border: 1px solid var(--line); border-radius: 7px; background: white; color: var(--muted); font-size: .7rem; }
.clear-button:hover:not(:disabled) { border-color: #dfcbc4; color: #a64e3f; }
.clear-button:disabled { cursor: not-allowed; opacity: .48; }
.task-filters { display: flex; flex-wrap: wrap; gap: 7px; margin-bottom: 14px; }
.filter-button { display: flex; align-items: center; gap: 6px; padding: 7px 11px; border: 1px solid transparent; border-radius: 999px; background: transparent; color: var(--muted); font-size: .72rem; }
.filter-button span { display: grid; min-width: 18px; height: 18px; place-items: center; border-radius: 50%; background: #eef0ec; font-size: .62rem; }
.filter-button:hover, .filter-button.active { background: var(--mint); color: var(--green-dark); }
.filter-button.active { border-color: #d9e7dc; font-weight: 700; }
.task-list { display: grid; gap: 9px; margin: 0; padding: 0; list-style: none; }
.task-row { display: grid; grid-template-columns: 22px minmax(0, 1fr) auto 34px; align-items: center; gap: 12px; padding: 12px; border: 1px solid var(--line); border-radius: 10px; }
.task-check { width: 17px; height: 17px; margin: 0; accent-color: var(--green); cursor: pointer; }
.task-content { min-width: 0; }
.task-title { display: block; overflow-wrap: anywhere; font-size: .82rem; font-weight: 700; }
.task-row.completed .task-title { color: #929a95; text-decoration: line-through; }
.task-meta { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 5px; color: var(--muted); font-size: .65rem; }
.priority { padding: 3px 7px; border-radius: 999px; background: #edf0ea; color: var(--muted); font-size: .6rem; font-weight: 700; text-transform: capitalize; }
.priority-high { background: #f8e9e5; color: #ad5144; }
.priority-low { background: #edf2e8; color: #647d4d; }
.overdue-label { color: #ad5144; font-weight: 700; }
.delete-button { display: grid; width: 30px; height: 30px; place-items: center; border: 0; border-radius: 7px; background: transparent; color: #929a95; font-size: 1rem; }
.delete-button:hover { background: #f8e9e5; color: #ad5144; }
.empty-state { display: grid; justify-items: center; gap: 8px; padding: 34px 14px 28px; color: var(--muted); text-align: center; }
.empty-state[hidden] { display: none; }
.empty-icon { display: grid; width: 42px; height: 42px; place-items: center; margin-bottom: 3px; border-radius: 50%; background: var(--mint); color: var(--green); font-size: 1.1rem; }
.empty-state strong { color: var(--ink); font-family: Georgia, serif; font-size: 1.1rem; }
.empty-state p { margin: 0; font-size: .75rem; }
.storage-note { min-height: 1.4em; margin: 15px 0 35px; color: var(--muted); font-size: .68rem; text-align: center; }
footer { padding: 20px; border-top: 1px solid var(--line); background: white; color: var(--muted); font-size: .7rem; text-align: center; }
footer span { color: var(--green); font-weight: 800; }

@media (max-width: 760px) {
  .welcome { grid-template-columns: 1fr; gap: 20px; padding-top: 40px; }
  .welcome-card { grid-template-columns: 1fr auto; align-items: center; }
  .welcome-card-label, .welcome-card > span:last-of-type { grid-column: 1; }
  .welcome-card strong { grid-column: 2; grid-row: 1 / span 2; }
  .progress-track { grid-column: 1 / -1; }
  .task-form { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .task-title-field { grid-column: 1 / -1; }
}

@media (max-width: 480px) {
  .site-header { flex-wrap: wrap; padding-inline: 18px; }
  .header-date { order: 3; width: 100%; }
  .local-badge { font-size: .65rem; }
  main { width: calc(100% - 28px); }
  .stats { gap: 7px; }
  .stat-card { grid-template-columns: 1fr; gap: 5px; padding: 11px; }
  .stat-icon { grid-row: auto; width: 29px; height: 29px; }
  .stat-label { font-size: .61rem; }
  .task-entry, .tasks-section { padding: 15px; }
  .task-form { grid-template-columns: 1fr; }
  .task-title-field { grid-column: auto; }
  .task-row { grid-template-columns: 20px minmax(0, 1fr) 30px; gap: 9px; }
  .task-meta { grid-column: 2; }
  .delete-button { grid-column: 3; grid-row: 1 / span 2; }
  .clear-button { padding: 7px; font-size: .62rem; }
}
""",
        "script.js": """const storageKey = "cliro-daily-task-manager-v1";
const taskForm = document.querySelector("#task-form");
const taskTitleInput = document.querySelector("#task-title");
const taskDateInput = document.querySelector("#task-date");
const taskPriorityInput = document.querySelector("#task-priority");
const taskList = document.querySelector("#task-list");
const emptyState = document.querySelector("#empty-state");
const emptyTitle = document.querySelector("#empty-title");
const emptyCopy = document.querySelector("#empty-copy");
const formMessage = document.querySelector("#form-message");
const storageNote = document.querySelector("#storage-note");
const clearCompletedButton = document.querySelector("#clear-completed");
const progressValue = document.querySelector("#progress-value");
const progressCaption = document.querySelector("#progress-caption");
const progressBar = document.querySelector("#progress-bar");
const dateFormatter = new Intl.DateTimeFormat("en", { weekday: "short", month: "short", day: "numeric" });

let activeFilter = "all";
let storageAvailable = true;
let tasks = loadTasks();

function todayString() {
  const today = new Date();
  const month = String(today.getMonth() + 1).padStart(2, "0");
  const day = String(today.getDate()).padStart(2, "0");
  return `${today.getFullYear()}-${month}-${day}`;
}

function loadTasks() {
  try {
    const saved = localStorage.getItem(storageKey);
    if (!saved) return [];
    const parsed = JSON.parse(saved);
    if (!Array.isArray(parsed)) throw new Error("Saved tasks are not a list.");
    return parsed.filter(task =>
      task &&
      typeof task.id === "string" &&
      typeof task.title === "string" &&
      typeof task.dueDate === "string" &&
      typeof task.completed === "boolean"
    );
  } catch {
    storageAvailable = false;
    storageNote.textContent = "Saved tasks could not be read. New tasks will stay only until this page is closed.";
    return [];
  }
}

function saveTasks() {
  if (!storageAvailable) return;
  try {
    localStorage.setItem(storageKey, JSON.stringify(tasks));
    storageNote.textContent = "Your tasks are saved privately in this browser.";
  } catch {
    storageAvailable = false;
    storageNote.textContent = "Browser storage is unavailable. Tasks will stay only until this page is closed.";
  }
}

function formatDueDate(value) {
  if (value === todayString()) return "Today";
  const [year, month, day] = value.split("-").map(Number);
  return dateFormatter.format(new Date(year, month - 1, day));
}

function visibleTasks() {
  const today = todayString();
  return tasks
    .filter(task => {
      if (activeFilter === "today") return task.dueDate === today;
      if (activeFilter === "pending") return !task.completed;
      if (activeFilter === "completed") return task.completed;
      return true;
    })
    .sort((first, second) =>
      Number(first.completed) - Number(second.completed) ||
      first.dueDate.localeCompare(second.dueDate)
    );
}

function renderTask(task) {
  const row = document.createElement("li");
  row.className = `task-row${task.completed ? " completed" : ""}`;
  const checkbox = document.createElement("input");
  checkbox.type = "checkbox";
  checkbox.className = "task-check";
  checkbox.checked = task.completed;
  checkbox.setAttribute("aria-label", `Mark ${task.title} as ${task.completed ? "pending" : "completed"}`);
  checkbox.addEventListener("change", () => {
    task.completed = checkbox.checked;
    saveTasks();
    render();
  });

  const content = document.createElement("div");
  content.className = "task-content";
  const title = document.createElement("span");
  title.className = "task-title";
  title.textContent = task.title;
  const meta = document.createElement("div");
  meta.className = "task-meta";
  const due = document.createElement("span");
  due.textContent = formatDueDate(task.dueDate);
  if (!task.completed && task.dueDate < todayString()) due.className = "overdue-label";
  const priority = document.createElement("span");
  priority.className = `priority priority-${task.priority || "normal"}`;
  priority.textContent = `${task.priority || "normal"} priority`;
  meta.append(due, priority);
  content.append(title, meta);

  const removeButton = document.createElement("button");
  removeButton.type = "button";
  removeButton.className = "delete-button";
  removeButton.textContent = "×";
  removeButton.setAttribute("aria-label", `Delete ${task.title}`);
  removeButton.addEventListener("click", () => {
    tasks = tasks.filter(item => item.id !== task.id);
    saveTasks();
    formMessage.textContent = "Task deleted.";
    render();
  });

  row.append(checkbox, content, removeButton);
  taskList.append(row);
}

function render() {
  taskList.replaceChildren();
  const shown = visibleTasks();
  const completed = tasks.filter(task => task.completed).length;
  const pending = tasks.length - completed;
  const progress = tasks.length === 0 ? 0 : Math.round((completed / tasks.length) * 100);
  document.querySelector("#current-date").textContent = new Intl.DateTimeFormat("en", {
    weekday: "long", month: "long", day: "numeric", year: "numeric"
  }).format(new Date());
  document.querySelector("#total-count").textContent = String(tasks.length);
  document.querySelector("#pending-count").textContent = String(pending);
  document.querySelector("#completed-count").textContent = String(completed);
  document.querySelector("#all-filter-count").textContent = String(tasks.length);
  progressValue.textContent = `${progress}%`;
  progressCaption.textContent = tasks.length === 0
    ? "A fresh start. Add your first task."
    : pending === 0 ? "Everything is done. Nice work!" : `${pending} task${pending === 1 ? "" : "s"} left to go.`;
  progressBar.style.width = `${progress}%`;
  clearCompletedButton.disabled = completed === 0;

  for (const task of shown) renderTask(task);
  emptyState.hidden = shown.length > 0;
  if (shown.length === 0) {
    emptyTitle.textContent = activeFilter === "completed" ? "No completed tasks yet." : "Your day is a blank page.";
    emptyCopy.textContent = activeFilter === "today"
      ? "No tasks are due today. Add one above when you're ready."
      : activeFilter === "pending"
        ? "You're all caught up. Enjoy the breathing room."
        : "Add a task above and start building momentum.";
  }
}

function setFilter(filter) {
  activeFilter = filter;
  document.querySelectorAll(".filter-button").forEach(button => {
    const selected = button.dataset.filter === filter;
    button.classList.toggle("active", selected);
    button.setAttribute("aria-pressed", String(selected));
  });
  render();
}

taskForm.addEventListener("submit", event => {
  event.preventDefault();
  const title = taskTitleInput.value.trim();
  if (!title) {
    formMessage.textContent = "Enter a task before adding it.";
    taskTitleInput.focus();
    return;
  }
  tasks.push({
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    title,
    dueDate: taskDateInput.value || todayString(),
    priority: taskPriorityInput.value,
    completed: false
  });
  saveTasks();
  taskForm.reset();
  taskDateInput.value = todayString();
  formMessage.textContent = "Task added to your day.";
  setFilter("all");
  taskTitleInput.focus();
});

document.querySelectorAll(".filter-button").forEach(button => {
  button.addEventListener("click", () => setFilter(button.dataset.filter || "all"));
});

clearCompletedButton.addEventListener("click", () => {
  const previousCount = tasks.length;
  tasks = tasks.filter(task => !task.completed);
  if (tasks.length !== previousCount) {
    saveTasks();
    formMessage.textContent = "Completed tasks cleared.";
    render();
  }
});

taskDateInput.value = todayString();
render();
""",
        "README.md": f"""# {name or "Daily Task"}

A responsive daily task manager built with plain HTML, CSS, and JavaScript.

## Run it

Open `index.html` in a modern browser. No installation, backend, or external service is required.

## Features

- Add tasks with a due date and priority.
- Mark tasks complete, delete tasks, or clear completed tasks.
- Filter by all tasks, today, pending, or completed.
- View total, pending, completed, and overall progress.
- Automatically save tasks in browser local storage so they remain after refresh.
- Responsive layout for desktop, tablet, and mobile.

Tasks remain in the browser on this device only; no task data is sent to a server.
""",
    }


def _template_files(template: str, name: str = "", description: str = "") -> dict[str, str]:
    if template == "html" and re.search(
        r"\b(?:daily\s+tasks?|task\s*manager|task\s+(?:tracker|planner|list)|to[\s-]?do(?:\s+list)?)\b",
        f"{name} {description}",
        re.IGNORECASE,
    ):
        return _daily_task_project_files(name)
    if template == "html" and re.search(
        r"\b(?:food|restaurant|meal|menu|delivery|takeaway|takeout)\b",
        f"{name} {description}",
        re.IGNORECASE,
    ):
        return _online_food_project_files(name)
    if template == "python":
        return {"main.py": "def main():\n    print('Python project ready')\n\n\nif __name__ == '__main__':\n    main()\n", "README.md": "# Python Project\n"}
    if template == "node":
        return {"package.json": '{\"name\":\"cliro-node-project\",\"private\":true,\"scripts\":{\"start\":\"node index.js\"}}\\n', "index.js": "console.log('Node.js project ready');\n", "README.md": "# Node.js Project\n"}
    if template == "typescript":
        return {"package.json": '{\"name\":\"cliro-typescript-project\",\"private\":true,\"scripts\":{\"build\":\"tsc\"}}\\n', "tsconfig.json": '{\"compilerOptions\":{\"target\":\"ES2022\",\"outDir\":\"dist\"},\"include\":[\"src/**/*.ts\"]}\\n', "src/index.ts": "console.log('TypeScript project ready');\n", "README.md": "# TypeScript Project\n"}
    if template == "html":
        return {"index.html": "<!doctype html><html><body><h1>Web project ready</h1></body></html>\n", "style.css": "body { font-family: system-ui, sans-serif; }\n", "script.js": "console.log('Web project ready');\n", "README.md": "# Web Project\n"}
    if template == "react":
        return {"package.json": '{\"name\":\"cliro-react-project\",\"private\":true,\"scripts\":{\"dev\":\"vite\",\"build\":\"vite build\"}}\\n', "index.html": '<div id="root"></div><script type="module" src="/src/main.jsx"></script>\n', "src/main.jsx": "console.log('React project ready');\n", "README.md": "# React Project\n"}
    if template == "basic":
        return {"README.md": "# Project\n", "src/main.js": "console.log('Project ready');\n"}
    return {}
