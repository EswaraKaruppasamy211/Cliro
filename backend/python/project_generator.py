from __future__ import annotations

import ast
import builtins
import json
from pathlib import PurePosixPath
import re
import sys
import symtable
from typing import Any, Callable

from ai_providers import AIProviderError, OllamaProvider
from project_workspace import ProjectWorkspaceError, create_project, open_registered_project


_PROJECT_PLAN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "architecture": {"type": "array", "items": {"type": "string"}},
        "directories": {"type": "array", "items": {"type": "string"}},
        "files": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "purpose": {"type": "string"},
                },
                "required": ["path", "purpose"],
                "additionalProperties": False,
            },
        },
        "dependencies": {"type": "array", "items": {"type": "string"}},
        "runInstructions": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "summary",
        "architecture",
        "directories",
        "files",
        "dependencies",
        "runInstructions",
    ],
    "additionalProperties": False,
}
_FILES_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "files": {
            "type": "object",
            "additionalProperties": {"type": "string"},
        },
    },
    "required": ["files"],
    "additionalProperties": False,
}
_SOURCE_SUFFIXES = {".py", ".js", ".jsx", ".ts", ".tsx", ".html", ".css", ".java"}
_PLACEHOLDER_PATTERN = re.compile(
    r"\b(?:todo|fixme|placeholder|project ready|coming soon|lorem ipsum|NotImplementedError|"
    r"runnable entry point|run the application using)\b",
    re.IGNORECASE,
)
_REQUIRED_FILES: dict[str, tuple[tuple[str, str], ...]] = {
    "python": (
        ("main.py", "Runnable application entry point."),
        ("requirements.txt", "Python runtime dependencies."),
        ("README.md", "Project overview, setup, and run instructions."),
    ),
    "java": (
        ("pom.xml", "Maven project configuration and dependencies."),
        ("src/main/java/Main.java", "Runnable Java application entry point."),
        ("README.md", "Project overview, setup, and run instructions."),
    ),
    "node": (
        ("package.json", "Node.js package metadata, dependencies, and scripts."),
        ("README.md", "Project overview, setup, and run instructions."),
    ),
    "typescript": (
        ("package.json", "TypeScript package metadata, dependencies, and scripts."),
        ("tsconfig.json", "TypeScript compiler configuration."),
        ("README.md", "Project overview, setup, and run instructions."),
    ),
    "react": (
        ("package.json", "React package metadata, dependencies, and scripts."),
        ("index.html", "HTML entry document."),
        ("README.md", "Project overview, setup, and run instructions."),
    ),
    "html": (
        ("index.html", "Application page and user interface."),
        ("style.css", "Responsive application styling."),
        ("script.js", "Application interactions and state."),
        ("README.md", "Project overview and local usage instructions."),
    ),
}
_REQUIRED_SOURCE_SUFFIXES: dict[str, set[str]] = {
    "python": {".py"},
    "java": {".java"},
    "node": {".js", ".mjs", ".cjs"},
    "typescript": {".ts"},
    "react": {".js", ".jsx", ".ts", ".tsx"},
    "html": {".html", ".js"},
}
ProgressCallback = Callable[[dict[str, Any]], None]


class ProjectGenerationError(RuntimeError):
    pass


def _emit(progress: ProgressCallback | None, stage: str, status: str, message: str, **details: Any) -> None:
    if progress is not None:
        progress({"stage": stage, "status": status, "message": message, **details})


def _call_with_retry(
    provider: OllamaProvider,
    prompt: str,
    response_schema: dict[str, Any],
    model: str | None,
    num_predict: int,
) -> dict[str, Any]:
    failure: AIProviderError | None = None
    for attempt in range(2):
        try:
            return provider.generate_json(prompt, response_schema, model, num_predict)
        except AIProviderError as error:
            failure = error
    if failure is None:
        raise ProjectGenerationError("Ollama did not return a project-generation response.")
    raise ProjectGenerationError(str(failure)) from failure


def _safe_relative_path(raw_path: object) -> str:
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ProjectGenerationError("The project plan contains an empty file path.")
    value = raw_path.strip()
    path = PurePosixPath(value)
    if (
        "\\" in value
        or "\x00" in value
        or value.startswith("/")
        or re.match(r"^[A-Za-z]:", value)
        or any(part in ("", ".", "..") for part in value.split("/"))
        or path.is_absolute()
    ):
        raise ProjectGenerationError(f"The project plan contains an unsafe file path: {value}")
    parts = path.parts
    if parts and parts[0].casefold() == "project_root":
        parts = parts[1:]
        if not parts:
            raise ProjectGenerationError("The project plan contains a project-root directory without a file.")
    return PurePosixPath(*parts).as_posix()


def _validated_plan(raw_plan: dict[str, Any], language: str) -> dict[str, Any]:
    files = raw_plan.get("files")
    if not isinstance(files, list) or not files:
        raise ProjectGenerationError("Ollama returned a project plan without any files.")
    if len(files) > 40:
        raise ProjectGenerationError("The project plan contains more than 40 files.")
    normalized_files: list[dict[str, str]] = []
    seen_paths: set[str] = set()
    for entry in files:
        if not isinstance(entry, dict):
            raise ProjectGenerationError("Ollama returned an invalid file entry in the project plan.")
        file_path = _safe_relative_path(entry.get("path"))
        purpose = entry.get("purpose")
        if not isinstance(purpose, str) or not purpose.strip():
            raise ProjectGenerationError(f"Ollama did not describe the purpose of {file_path}.")
        key = file_path.casefold()
        if key in seen_paths:
            raise ProjectGenerationError(f"The project plan contains duplicate file paths: {file_path}")
        seen_paths.add(key)
        normalized_files.append({"path": file_path, "purpose": purpose.strip()})

    template = language.lower()
    required = list(_REQUIRED_FILES.get(template, ()))
    if template == "react":
        required.append(("src/main.jsx", "React application entry point."))
    for path, purpose in required:
        if path.casefold() not in seen_paths:
            normalized_files.append({"path": path, "purpose": purpose})
            seen_paths.add(path.casefold())

    source_suffixes = _REQUIRED_SOURCE_SUFFIXES.get(template)
    if source_suffixes and not any(
        PurePosixPath(entry["path"]).suffix.lower() in source_suffixes
        for entry in normalized_files
    ):
        raise ProjectGenerationError(f"The {template} project plan does not include an application source file.")
    if template == "python" and "main.py" not in {entry["path"] for entry in normalized_files}:
        normalized_files.append({"path": "main.py", "purpose": "Runnable Python application entry point."})

    if len(normalized_files) > 40:
        raise ProjectGenerationError("The completed project plan contains more than 40 files.")
    return {
        "summary": str(raw_plan.get("summary", "")).strip(),
        "architecture": _string_list(raw_plan.get("architecture"), "architecture"),
        "directories": _string_list(raw_plan.get("directories"), "directories"),
        "files": normalized_files,
        "dependencies": _string_list(raw_plan.get("dependencies"), "dependencies"),
        "runInstructions": _string_list(raw_plan.get("runInstructions"), "run instructions"),
    }


def _string_list(value: object, label: str) -> list[str]:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ProjectGenerationError(f"Ollama returned invalid {label} in the project plan.")
    return [item.strip() for item in value if item.strip()]


def _project_plan_prompt(name: str, description: str, language: str) -> str:
    return (
        "Analyze this application request and return a complete, practical project plan as JSON. "
        "Choose file paths and modules based on the actual features; do not force a fixed file count. "
        "All paths must be relative to the project root and must not start with a project_root or project-name directory. "
        "Include all source files, a runnable entry point, configuration/dependency manifests, and README.md. "
        "For Python, use a modular structure appropriate to the request and include main.py and requirements.txt. "
        "The root main.py must launch the actual application; if application logic is under src/, it must import "
        "and call that module's main() function. "
        "For Java, include Maven configuration and runnable Java source files. "
        "For web applications include all required HTML, CSS, JavaScript and framework files. "
        "Keep dependencies minimal, use local storage/files or a clearly documented local database when appropriate, "
        "and describe exact setup/run steps. Do not include generated binaries, secrets, environment files, or "
        "files outside the project. For Python projects, document `python main.py` as the run command. "
        "Never list Python standard-library modules such as sqlite3, re, or typing in requirements.txt; "
        "when no third-party packages are needed, use a comment explaining that the standard library is sufficient. "
        f"\nProject name: {name}\nSelected language: {language}\nRequirements:\n{description}"
    )


def create_project_plan(
    provider: OllamaProvider,
    name: str,
    description: str,
    language: str,
    model: str | None = None,
) -> dict[str, Any]:
    raw_plan = _call_with_retry(
        provider,
        _project_plan_prompt(name, description, language),
        _PROJECT_PLAN_SCHEMA,
        model,
        1800,
    )
    return _validated_plan(raw_plan, language)


def _generate_files(
    provider: OllamaProvider,
    plan: dict[str, Any],
    name: str,
    description: str,
    language: str,
    model: str | None,
    progress: ProgressCallback | None,
) -> dict[str, str]:
    plan_files = sorted(plan["files"], key=lambda entry: _generation_order(entry["path"], language))
    generated: dict[str, str] = {}
    batch_size = 2
    batches = [plan_files[index:index + batch_size] for index in range(0, len(plan_files), batch_size)]
    for batch_index, batch in enumerate(batches, start=1):
        wanted = [entry["path"] for entry in batch]
        prompt = (
            "Write complete, runnable implementation content for exactly the requested project files. "
            "Return a JSON object with a `files` object whose keys are exactly the requested relative paths. "
            "Do not return markdown fences, explanations, TODOs, stubs, empty functions, or placeholder UI. "
            "Do not repeat a file's purpose as source code, print instructions instead of running the application, "
            "or tell the user to run a different file. For Python, root main.py must import and invoke the real "
            "application entry point (for example, src.main.main()). "
            "Keep imports, filenames, APIs, and configuration consistent with the complete project plan. "
            "The README must include exact install/setup and run commands. "
            "Do not include secrets or files not listed in this batch.\n"
            f"Project: {name}\nLanguage: {language}\nRequirements:\n{description}\n"
            f"Plan:\n{json.dumps(plan, ensure_ascii=False)}\n"
            "Previously generated project file contents (use these exact APIs and names for consistency):\n"
            f"{json.dumps(_bounded_generated_context(generated), ensure_ascii=False)}\n"
            f"Files to generate now:\n{json.dumps(batch, ensure_ascii=False)}"
        )
        _emit(
            progress,
            "GENERATING_FILES",
            "RUNNING",
            f"Generating source and support files ({batch_index}/{len(batches)}).",
            files=wanted,
        )
        result = _call_with_retry(provider, prompt, _FILES_SCHEMA, model, 3072)
        returned = result.get("files")
        if not isinstance(returned, dict):
            raise ProjectGenerationError("Ollama returned an invalid file-content map.")
        if any(path not in wanted for path in returned):
            raise ProjectGenerationError("Ollama returned files that were not requested in this generation batch.")
        missing = [path for path in wanted if not isinstance(returned.get(path), str) or not returned[path].strip()]
        if missing:
            retry_prompt = (
                f"{prompt}\n\nRETRY: the following requested files were missing or empty: "
                f"{json.dumps(missing)}. Return complete contents for every file in this batch."
            )
            result = _call_with_retry(provider, retry_prompt, _FILES_SCHEMA, model, 3072)
            returned = result.get("files")
            if not isinstance(returned, dict):
                raise ProjectGenerationError("Ollama returned an invalid file-content map after retry.")
            if any(path not in wanted for path in returned):
                raise ProjectGenerationError("Ollama returned unrequested files after retry.")
            missing = [path for path in wanted if not isinstance(returned.get(path), str) or not returned[path].strip()]
            if missing:
                raise ProjectGenerationError(f"Ollama did not generate complete contents for: {', '.join(missing)}")
        _normalize_python_requirements_in_batch(wanted, returned, language)
        quality_errors = _quality_errors(wanted, returned, language)
        for quality_attempt in range(2):
            if not quality_errors:
                break
            previous_invalid_files = {
                path: returned[path][:4000]
                for path in quality_errors
                if isinstance(returned.get(path), str)
            }
            retry_prompt = (
                f"{prompt}\n\nQUALITY RETRY: attempt {quality_attempt + 1}/2. Your previous source output was incomplete or invalid. "
                f"Fix these problems and regenerate every file in this batch: {json.dumps(quality_errors)}. "
                f"Previous invalid file contents:\n{json.dumps(previous_invalid_files, ensure_ascii=False)}\n"
                "Do not use TODOs, placeholders, empty functions, `pass` function bodies, NotImplementedError, "
                "or instruction-only entry points."
            )
            result = _call_with_retry(provider, retry_prompt, _FILES_SCHEMA, model, 3072)
            returned = result.get("files")
            if not isinstance(returned, dict) or any(path not in wanted for path in returned):
                raise ProjectGenerationError("Ollama returned an invalid quality-retry file map.")
            missing = [path for path in wanted if not isinstance(returned.get(path), str) or not returned[path].strip()]
            if missing:
                raise ProjectGenerationError(f"Ollama did not generate complete contents for: {', '.join(missing)}")
            _normalize_python_requirements_in_batch(wanted, returned, language)
            quality_errors = _quality_errors(wanted, returned, language)
        if quality_errors:
            details = "; ".join(f"{path}: {error}" for path, error in quality_errors.items())
            raise ProjectGenerationError(f"Ollama generated incomplete source after two retries: {details}")
        generated.update({path: returned[path] for path in wanted})
    if language.lower() == "python":
        try:
            _validate_python_imports(generated)
        except ProjectGenerationError as error:
            match = re.search(r"\bin ([^:]+):", str(error))
            file_path = match.group(1) if match else None
            if file_path not in generated:
                raise
            available_modules = sorted({
                ".".join(PurePosixPath(path).with_suffix("").parts)
                for path in generated
                if PurePosixPath(path).suffix.lower() == ".py"
                and PurePosixPath(path).name != "__init__.py"
            })
            retry_prompt = (
                "Correct every inconsistent project import in this Python file. Use the exact generated module paths "
                "listed below; never import a nested module using only its short basename. For example, if the "
                "available path is `src.student`, replace `from student import Student` with "
                "`from src.student import Student`. Use the complete current project files as the source of truth. "
                "Keep the requested features and return only the corrected file contents in the JSON schema.\n"
                f"\nConsistency error: {error}\n"
                f"Available project module paths: {json.dumps(available_modules)}\n"
                f"Project files:\n{json.dumps(_bounded_generated_context(generated), ensure_ascii=False)}\n"
                f"File to regenerate: {file_path}"
            )
            result = _call_with_retry(provider, retry_prompt, _FILES_SCHEMA, model, 3072)
            corrected = result.get("files")
            if not isinstance(corrected, dict) or set(corrected) != {file_path}:
                raise ProjectGenerationError(f"Ollama returned an invalid import-correction response for {file_path}.")
            content = corrected[file_path]
            if not isinstance(content, str) or not content.strip():
                raise ProjectGenerationError(f"Ollama returned empty corrected source for {file_path}.")
            quality_error = _source_validation_error(file_path, content, language)
            if quality_error:
                raise ProjectGenerationError(f"Ollama returned invalid corrected source for {file_path}: {quality_error}")
            generated[file_path] = content
            try:
                _validate_python_imports(generated)
            except ProjectGenerationError as retry_error:
                raise ProjectGenerationError(
                    f"Python imports remain inconsistent after correction: {retry_error}"
                ) from retry_error
    return generated


def _generation_order(file_path: str, language: str) -> tuple[int, str]:
    path = PurePosixPath(file_path)
    name = path.name.lower()
    if name == "readme.md":
        return (5, file_path.casefold())
    if name in {"requirements.txt", "package.json", "pom.xml", "tsconfig.json"}:
        return (0, file_path.casefold())
    if language.lower() == "python" and path.suffix.lower() == ".py":
        if name in {"main.py", "app.py", "cli.py"}:
            return (4, file_path.casefold())
        if re.search(r"(?:student|model|entity|schema)", name):
            return (1, file_path.casefold())
        return (2, file_path.casefold())
    return (3, file_path.casefold())


def _bounded_generated_context(files: dict[str, str]) -> list[dict[str, str]]:
    context: list[dict[str, str]] = []
    total_chars = 0
    for path in reversed(list(files.keys())):
        content = files[path]
        if total_chars + len(content) > 12_000:
            continue
        context.append({"path": path, "content": content})
        total_chars += len(content)
    context.reverse()
    return context


def _source_validation_error(file_path: str, content: str, language: str) -> str | None:
    suffix = PurePosixPath(file_path).suffix.lower()
    if suffix not in _SOURCE_SUFFIXES:
        return None
    if language.lower() == "python" and suffix == ".py":
        try:
            tree = ast.parse(content, filename=file_path)
        except SyntaxError as error:
            line = (error.text or "").strip()[:160]
            context = f" near {line!r}" if line else ""
            return f"Python syntax error at line {error.lineno}: {error.msg}{context}"
    else:
        tree = None
    if len(content.strip()) < 30:
        return "source content is too short to be a complete implementation"
    marker = _PLACEHOLDER_PATTERN.search(content)
    if marker:
        return f"placeholder marker found: {marker.group(0)}"
    if tree is not None:
        undefined_names = _undefined_python_globals(tree, content, file_path)
        if undefined_names:
            return f"undefined Python name(s): {', '.join(undefined_names)}"
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and len(node.body) == 1:
                statement = node.body[0]
                if isinstance(statement, ast.Pass):
                    return f"function {node.name} has an empty pass body"
                if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant) and statement.value.value is Ellipsis:
                    return f"function {node.name} has an empty ellipsis body"
                if isinstance(statement, ast.Raise) and isinstance(statement.exc, ast.Call):
                    if isinstance(statement.exc.func, ast.Name) and statement.exc.func.id == "NotImplementedError":
                        return f"function {node.name} is not implemented"
    return None


def _undefined_python_globals(tree: ast.Module, content: str, file_path: str) -> list[str]:
    root = symtable.symtable(content, file_path, "exec")
    available = {
        symbol.get_name()
        for symbol in root.get_symbols()
        if symbol.is_assigned() or symbol.is_imported()
    }
    known_module_globals = {
        "__builtins__",
        "__cached__",
        "__doc__",
        "__file__",
        "__loader__",
        "__name__",
        "__package__",
        "__spec__",
    }
    unknown: set[str] = set()
    builtin_names = builtins.__dict__

    def inspect_scope(scope: symtable.SymbolTable) -> None:
        for symbol in scope.get_symbols():
            name = symbol.get_name()
            if (
                symbol.is_global()
                and symbol.is_referenced()
                and name not in available
                and name not in known_module_globals
                and name not in builtin_names
            ):
                unknown.add(name)
        for child in scope.get_children():
            inspect_scope(child)

    inspect_scope(root)
    if any(
        isinstance(node, ast.ImportFrom)
        and node.module == "__future__"
        and any(alias.name == "annotations" for alias in node.names)
        for node in tree.body
    ):
        annotation_names: set[str] = set()
        for node in ast.walk(tree):
            annotation = None
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                annotation_names.update(
                    name.id
                    for arg in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs)
                    if arg.annotation is not None
                    for name in ast.walk(arg.annotation)
                    if isinstance(name, ast.Name)
                )
                if node.args.vararg and node.args.vararg.annotation:
                    annotation_names.update(
                        name.id for name in ast.walk(node.args.vararg.annotation) if isinstance(name, ast.Name)
                    )
                if node.args.kwarg and node.args.kwarg.annotation:
                    annotation_names.update(
                        name.id for name in ast.walk(node.args.kwarg.annotation) if isinstance(name, ast.Name)
                    )
                annotation = node.returns
            elif isinstance(node, ast.AnnAssign):
                annotation = node.annotation
            if annotation is not None:
                annotation_names.update(
                    name.id for name in ast.walk(annotation) if isinstance(name, ast.Name)
                )
        unknown.difference_update(annotation_names)
    return sorted(unknown)


def _python_requirements_error(content: str) -> str | None:
    for line in content.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", "-")):
            continue
        match = re.match(r"([A-Za-z0-9_.-]+)", stripped)
        if match and _is_invalid_python_requirement(match.group(1)):
            return f"{match.group(1)} is not a third-party Python package and must not be listed as a pip dependency"
    return None


def _is_python_standard_library_module(name: str) -> bool:
    standard_library_names = {
        re.sub(r"[-_.]+", "", module).casefold()
        for module in sys.stdlib_module_names
    }
    return re.sub(r"[-_.]+", "", name).casefold() in standard_library_names


def _is_invalid_python_requirement(name: str) -> bool:
    normalized = re.sub(r"[-_.]+", "", name).casefold()
    return (
        _is_python_standard_library_module(name)
        or normalized in {"python", "python2", "python3"}
        or bool(re.fullmatch(r"python(?:2|3)\d+", normalized))
    )


def _normalize_python_requirements(content: str) -> str:
    lines = content.splitlines()
    filtered = [
        line
        for line in lines
        if not (
            (match := re.match(r"\s*([A-Za-z0-9_.-]+)", line))
            and not line.lstrip().startswith(("#", "-"))
            and _is_invalid_python_requirement(match.group(1))
        )
    ]
    if len(filtered) == len(lines):
        return content
    remaining_dependencies = [
        line for line in filtered
        if line.strip() and not line.lstrip().startswith(("#", "-"))
    ]
    if not remaining_dependencies:
        return "# Uses only the Python standard library.\n"
    return "\n".join(filtered).rstrip() + "\n"


def _normalize_python_requirements_in_batch(
    paths: list[str],
    files: dict[str, Any],
    language: str,
) -> None:
    if language.lower() != "python":
        return
    for path in paths:
        content = files.get(path)
        if not isinstance(content, str):
            continue
        name = PurePosixPath(path).name.lower()
        if name == "requirements.txt":
            files[path] = _normalize_python_requirements(content)
        elif name == "readme.md":
            files[path] = _normalize_python_readme(content)


def _normalize_python_readme(content: str) -> str:
    sections: list[str] = []
    if not re.search(r"\b(?:install|setup|requirements)\b", content, re.IGNORECASE):
        sections.append(
            "## Setup\n"
            "From the project root, install dependencies with `python -m pip install -r requirements.txt`."
        )
    if not re.search(r"\bpython(?:3(?:\.\d+)?)?\s+main\.py\b", content, re.IGNORECASE):
        sections.append("## Run\nRun `python main.py` from the project root.")
    if not sections:
        return content
    section_text = "\n\n".join(sections)
    return f"{content.rstrip()}\n\n{section_text}\n"


def _quality_errors(paths: list[str], files: dict[str, str], language: str) -> dict[str, str]:
    errors: dict[str, str] = {}
    for path in paths:
        content = files[path]
        error = _source_validation_error(path, content, language)
        if (
            error is None
            and language.lower() == "python"
            and PurePosixPath(path).name.lower() == "requirements.txt"
        ):
            error = _python_requirements_error(content)
        if error is None and language.lower() == "python" and PurePosixPath(path).name.lower() == "readme.md":
            if not re.search(r"\b(?:install|setup|requirements)\b", content, re.IGNORECASE):
                error = "README is missing dependency setup instructions"
            elif not re.search(r"\bpython(?:3(?:\.\d+)?)?\s+main\.py\b", content, re.IGNORECASE):
                error = "README must include the `python main.py` run command"
        if error:
            errors[path] = error
    return errors


def _validate_python_imports(files: dict[str, str]) -> None:
    python_paths = {path for path in files if PurePosixPath(path).suffix.lower() == ".py"}
    modules = {
        ".".join(PurePosixPath(path).with_suffix("").parts)
        for path in python_paths
        if PurePosixPath(path).name != "__init__.py"
    }
    packages = {
        ".".join(PurePosixPath(path).parent.parts)
        for path in python_paths
        if PurePosixPath(path).name == "__init__.py" and PurePosixPath(path).parent.parts
    }
    local_namespaces = modules | packages
    exported_names: dict[str, set[str]] = {}
    module_paths = {
        ".".join(PurePosixPath(path).with_suffix("").parts): path
        for path in python_paths
        if PurePosixPath(path).name != "__init__.py"
    }
    package_paths = {
        ".".join(PurePosixPath(path).parent.parts): path
        for path in python_paths
        if PurePosixPath(path).name == "__init__.py" and PurePosixPath(path).parent.parts
    }

    def exports(path: str) -> set[str]:
        if path not in exported_names:
            tree = ast.parse(files[path], filename=path)
            names: set[str] = set()
            for statement in tree.body:
                if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    names.add(statement.name)
                elif isinstance(statement, (ast.Assign, ast.AnnAssign)):
                    targets = statement.targets if isinstance(statement, ast.Assign) else [statement.target]
                    names.update(target.id for target in targets if isinstance(target, ast.Name))
                elif isinstance(statement, (ast.Import, ast.ImportFrom)):
                    names.update(alias.asname or alias.name.split(".", maxsplit=1)[0] for alias in statement.names)
            exported_names[path] = names
        return exported_names[path]

    declared_dependencies = set()
    for path, content in files.items():
        if PurePosixPath(path).name.lower() != "requirements.txt":
            continue
        requirement_error = _python_requirements_error(content)
        if requirement_error:
            raise ProjectGenerationError(f"Invalid Python requirements file {path}: {requirement_error}.")
        for line in content.splitlines():
            dependency = re.match(r"\s*([A-Za-z0-9_.-]+)", line)
            if dependency and not line.lstrip().startswith("#"):
                declared_dependencies.add(re.sub(r"[-_.]+", "", dependency.group(1)).casefold())

    for file_path in sorted(python_paths):
        try:
            tree = ast.parse(files[file_path], filename=file_path)
        except SyntaxError:
            continue
        current_package = list(PurePosixPath(file_path).parent.parts)
        for node in ast.walk(tree):
            imported: list[tuple[str, list[str] | None]] = []
            if isinstance(node, ast.Import):
                imported.extend((alias.name, None) for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    relative_base = current_package[:max(0, len(current_package) - node.level + 1)]
                    base = ".".join(relative_base + (node.module.split(".") if node.module else []))
                    if base:
                        imported.append((base, [alias.name for alias in node.names]))
                elif node.module:
                    imported.append((node.module, [alias.name for alias in node.names]))

            for module, names in imported:
                root_module = module.split(".", maxsplit=1)[0]
                local_module_path = module_paths.get(module)
                local_package_path = package_paths.get(module)
                if local_module_path:
                    if names is not None:
                        missing_names = set(names) - exports(local_module_path)
                        if missing_names:
                            missing = ", ".join(sorted(missing_names))
                            raise ProjectGenerationError(
                                f"Python import '{missing}' from '{module}' in {file_path}: "
                                "the generated module does not export that name."
                            )
                    continue
                if local_package_path:
                    if names is not None:
                        package_exports = exports(local_package_path)
                        missing_names = {
                            name for name in names
                            if name not in package_exports and f"{module}.{name}" not in modules | packages
                        }
                        if missing_names:
                            missing = ", ".join(sorted(missing_names))
                            raise ProjectGenerationError(
                                f"Python import '{missing}' from package '{module}' in {file_path}: "
                                "the generated package does not provide that name."
                            )
                    continue
                if module in packages or root_module in sys.stdlib_module_names:
                    continue
                if any(name.startswith(f"{module}.") for name in modules | packages):
                    continue
                basename_matches = sorted(
                    candidate
                    for candidate in modules | packages
                    if candidate.rsplit(".", maxsplit=1)[-1] == module
                )
                if len(basename_matches) == 1:
                    raise ProjectGenerationError(
                        f"Python import '{module}' in {file_path}: use the generated module path "
                        f"'{basename_matches[0]}' instead of this unqualified basename."
                    )
                if root_module in {name.split(".", maxsplit=1)[0] for name in local_namespaces}:
                    raise ProjectGenerationError(
                        f"Python import '{module}' in {file_path}: it does not match a generated project module."
                    )
                if re.sub(r"[-_.]+", "", root_module).casefold() not in declared_dependencies:
                    raise ProjectGenerationError(
                        f"Python import '{module}' in {file_path}: it is neither a project module nor a declared dependency."
                    )


def _validate_generated_files(files: dict[str, str], language: str) -> None:
    if len(files) > 40:
        raise ProjectGenerationError("The generated project contains more than 40 files.")
    total_bytes = 0
    source_files: list[str] = []
    for file_path, content in files.items():
        _safe_relative_path(file_path)
        if not content.strip():
            raise ProjectGenerationError(f"Ollama generated an empty file: {file_path}")
        if len(content.encode("utf-8")) > 100_000:
            raise ProjectGenerationError(f"Generated file exceeds the 100 KB limit: {file_path}")
        total_bytes += len(content.encode("utf-8"))
        suffix = PurePosixPath(file_path).suffix.lower()
        source_error = _quality_errors([file_path], {file_path: content}, language).get(file_path)
        if source_error:
            raise ProjectGenerationError(f"Generated source file is incomplete or invalid: {file_path}: {source_error}")
        if suffix in _SOURCE_SUFFIXES:
            source_files.append(file_path)
    if total_bytes > 2_000_000:
        raise ProjectGenerationError("Generated project files exceed the 2 MB size limit.")
    if not source_files:
        raise ProjectGenerationError("Ollama did not generate any substantive application source files.")
    readme = next((content for path, content in files.items() if PurePosixPath(path).name.lower() == "readme.md"), None)
    if readme is None or not re.search(r"\b(?:run|start|execute)\b", readme, re.IGNORECASE):
        raise ProjectGenerationError("Generated README.md is missing clear application run instructions.")
    if language.lower() == "python":
        _validate_python_imports(files)


def generate_and_create_project(
    provider: OllamaProvider,
    name: str,
    folder_name: str,
    description: str,
    language: str,
    model: str | None = None,
    progress: ProgressCallback | None = None,
    project_plan: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not name.strip() or len(name) > 100:
        raise ProjectGenerationError("Project name must contain 1 to 100 characters.")
    if not folder_name.strip() or len(folder_name) > 80:
        raise ProjectGenerationError("Folder name must contain 1 to 80 characters.")
    if len(description) > 8_000:
        raise ProjectGenerationError("Project requirements must be 8,000 characters or fewer.")
    normalized_language = language.strip().lower()
    _emit(progress, "PLANNING", "RUNNING", "Asking Ollama to design the project architecture.")
    if project_plan is None:
        plan = create_project_plan(provider, name, description, normalized_language, model)
    else:
        plan = _validated_plan(project_plan, normalized_language)
    files = _generate_files(
        provider,
        plan,
        name,
        description,
        normalized_language,
        model,
        progress,
    )
    _validate_generated_files(files, normalized_language)
    _emit(progress, "WRITING_FILES", "RUNNING", f"Writing {len(files)} verified project files to the workspace.")
    written: list[dict[str, Any]] = []

    def report_file_created(relative_path: str) -> None:
        entry = {
            "path": relative_path,
            "status": "POPULATED",
            "bytes": len((files.get(relative_path) or "").encode("utf-8")),
        }
        written.append(entry)
        _emit(progress, "WRITING_FILES", "RUNNING", f"Created and verified {relative_path}.", file=entry)

    project = create_project(
        name,
        normalized_language,
        confirmed=True,
        description=description,
        custom_files=files,
        folder_name=folder_name,
        on_file_created=report_file_created,
    )
    snapshot = open_registered_project(project["id"])
    report = {
        "status": "COMPLETED",
        "model": model or provider.configured_model,
        "projectPath": project["path"],
        "filesCreated": [entry["path"] for entry in written],
        "filesPopulated": [entry["path"] for entry in written],
        "files": written,
        "errors": [],
        "plan": plan,
    }
    _emit(
        progress,
        "VERIFICATION",
        "COMPLETED",
        f"Verified {len(written)} populated project files.",
        generation=report,
    )
    return {"project": project, "snapshot": snapshot, "generation": report}


__all__ = [
    "ProjectGenerationError",
    "generate_and_create_project",
]
