import ast
from pathlib import Path


APP_ROOT = Path(__file__).parents[1] / "app"


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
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