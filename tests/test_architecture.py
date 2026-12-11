"""The layer rules from CLAUDE.md: imports only point downwards."""

import ast
from pathlib import Path

import pytest

PACKAGE = Path(__file__).parents[1] / "src" / "flaskehals"

ALLOWED = {
    "domain": {"domain"},
    "repositories": {"repositories", "domain"},
    "integrations": {"integrations", "domain"},
    "services": {"services", "repositories", "integrations", "domain"},
    "frontend": {"frontend", "services", "domain"},
}


def layers_imported_by(path: Path) -> set[str]:
    layers = set()
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, ast.ImportFrom) and node.module:
            parts = node.module.split(".")
            if parts[0] == "flaskehals" and len(parts) > 1:
                layers.add(parts[1])
    return layers


@pytest.mark.parametrize("layer", ALLOWED)
def test_a_layer_only_imports_from_the_layers_below_it(layer: str) -> None:
    for path in (PACKAGE / layer).glob("*.py"):
        too_high = layers_imported_by(path) - ALLOWED[layer]
        assert not too_high, f"{path.name} imports from {sorted(too_high)}"
