import ast
from pathlib import Path


APP_ROOT = Path(__file__).parents[1] / "app"


def module_sources() -> dict[str, Path]:
    modules = {}
    for path in APP_ROOT.rglob("*.py"):
        parts = path.relative_to(APP_ROOT.parent).with_suffix("").parts
        if parts[-1] == "__init__":
            parts = parts[:-1]
        modules[".".join(parts)] = path
    return modules


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
    return imports


def local_imports(path: Path, sources: dict[str, Path]) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    module_name = next(name for name, source in sources.items() if source == path)
    package_name = module_name if path.name == "__init__.py" else module_name.rpartition(".")[0]
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names if alias.name in sources)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                package_parts = package_name.split(".")
                base_parts = package_parts[: len(package_parts) - node.level + 1]
                base = ".".join(base_parts)
                if node.module:
                    base = f"{base}.{node.module}" if base else node.module
            else:
                base = node.module or ""
            if base in sources:
                imports.add(base)
            for alias in node.names:
                child = f"{base}.{alias.name}" if base else alias.name
                if child in sources:
                    imports.add(child)
    return imports


def test_route_adapters_do_not_import_each_other():
    route_root = APP_ROOT / "api" / "routes"
    for path in route_root.glob("*.py"):
        if path.name == "__init__.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        assert not any(
            isinstance(node, ast.ImportFrom) and node.level > 0
            for node in ast.walk(tree)
        ), path
        assert not any(
            module == "app.api.routes" or module.startswith("app.api.routes.")
            for module in imported_modules(path)
        ), path


def test_shared_infrastructure_does_not_import_feature_modules():
    for filename in (
        "config.py",
        "db.py",
        "email.py",
        "worker.py",
        "security.py",
        "dependencies.py",
    ):
        path = APP_ROOT / filename
        assert not any(
            module.startswith("app.modules.")
            for module in imported_modules(path)
        ), path


def test_feature_modules_do_not_import_routes_or_sibling_modules():
    module_root = APP_ROOT / "modules"
    if not module_root.exists():
        return

    for module_path in module_root.iterdir():
        if not module_path.is_dir():
            continue
        module_name = module_path.name
        for path in module_path.rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            assert not any(
                isinstance(node, ast.ImportFrom) and node.level > 1
                for node in ast.walk(tree)
            ), path
            imports = imported_modules(path)
            assert not any(
                module.startswith("app.api.routes") for module in imports
            ), path
            assert not any(
                module.startswith("app.modules.")
                and module.split(".")[2] != module_name
                for module in imports
            ), path


def test_backend_import_graph_has_no_cycles():
    sources = module_sources()
    graph = {
        module: local_imports(path, sources)
        for module, path in sources.items()
    }
    complete: set[str] = set()
    active: list[str] = []

    def visit(module: str) -> None:
        if module in active:
            cycle = " -> ".join([*active[active.index(module):], module])
            raise AssertionError(f"Backend import cycle: {cycle}")
        if module in complete:
            return
        active.append(module)
        for dependency in sorted(graph[module]):
            visit(dependency)
        active.pop()
        complete.add(module)

    for module in sorted(graph):
        visit(module)


def test_backend_does_not_import_ctfd_runtime_or_database_configuration():
    for path in APP_ROOT.rglob("*.py"):
        assert not any(
            module == "CTFd" or module.startswith("CTFd.")
            for module in imported_modules(path)
        ), path
        assert "CTFD_DATABASE_URL" not in path.read_text(encoding="utf-8"), path


def test_ctf_upstream_transform_services_do_not_access_orm_models():
    ctf_root = APP_ROOT / "modules" / "ctf"
    for filename in ("challenges.py", "statistics.py"):
        path = ctf_root / filename
        imports = imported_modules(path)
        assert "app.models" not in imports, path
        assert not any(module == "sqlalchemy" or module.startswith("sqlalchemy.") for module in imports), path