"""Mede acoplamento (Ca, Ce, I, A, D) dos componentes de um pacote Python.

Régua (requisito 3 do desafio):
- componente: cada módulo .py do pacote, incluindo subpastas, exceto __init__.py,
  identificado pelo caminho com pontos relativo à raiz do pacote (ex.: adapters.gateway);
- dependência: import (relativo ou absoluto) que resolve para outro componente;
  bibliotecas externas e da biblioteca padrão não contam;
- Ca: quantos componentes importam este; Ce: quantos componentes este importa;
- I = Ce / (Ce + Ca), ou 0 quando ambos são 0;
- A = classes abstratas (herdam de typing.Protocol ou abc.ABC) / total de classes, ou 0 sem classes;
- D = |A + I - 1|; valores arredondados para 2 casas.

Uso:
    python metrics/coupling.py <caminho/para/app/helpdesk> --name <nome>
Grava metrics/results/<nome>.csv e metrics/results/<nome>.png.
"""

from __future__ import annotations

import argparse
import ast
import csv
from dataclasses import dataclass
from pathlib import Path

RESULTS_DIR = Path(__file__).resolve().parent / "results"
ABSTRACT_BASES = {"Protocol", "ABC"}
ABSTRACT_QUALIFIED = {("typing", "Protocol"), ("typing_extensions", "Protocol"), ("abc", "ABC")}


@dataclass
class Metrics:
    component: str
    ca: int
    ce: int
    i: float
    a: float
    d: float


def discover(root: Path) -> dict[str, Path]:
    """Mapeia nome com pontos -> arquivo, para todo .py do pacote exceto __init__.py."""
    components = {}
    for path in sorted(root.rglob("*.py")):
        if path.name == "__init__.py":
            continue
        rel = path.relative_to(root).with_suffix("")
        components[".".join(rel.parts)] = path
    return components


def resolve_import(node: ast.AST, current: str, root_name: str, components: set[str]) -> set[str]:
    """Devolve os componentes para os quais um nó de import resolve."""
    found: set[str] = set()

    def strip_root(dotted: str) -> str | None:
        # Import absoluto: só conta se começar pelo nome do pacote medido.
        if dotted == root_name:
            return ""
        if dotted.startswith(root_name + "."):
            return dotted[len(root_name) + 1:]
        return None

    def add_target(base: str, names: list[str]) -> None:
        # "from base import x": x pode ser um submódulo (componente base.x)
        # ou um nome definido no módulo base (componente base).
        for name in names:
            candidate = f"{base}.{name}" if base else name
            if candidate in components:
                found.add(candidate)
            elif base in components:
                found.add(base)

    if isinstance(node, ast.Import):
        for alias in node.names:
            rel = strip_root(alias.name)
            if rel is None:
                continue
            # "import helpdesk.a.b" depende de a.b (ou do módulo mais longo que existir).
            parts = rel.split(".") if rel else []
            while parts:
                candidate = ".".join(parts)
                if candidate in components:
                    found.add(candidate)
                    break
                parts.pop()
    elif isinstance(node, ast.ImportFrom):
        names = [alias.name for alias in node.names]
        if node.level:
            package_parts = current.split(".")[:-1]  # pacote do módulo atual
            up = node.level - 1
            if up > len(package_parts):
                return found
            base_parts = package_parts[: len(package_parts) - up] if up else package_parts
            if node.module:
                base_parts = base_parts + node.module.split(".")
            add_target(".".join(base_parts), names)
        elif node.module:
            rel = strip_root(node.module)
            if rel is not None:
                add_target(rel, names)

    found.discard(current)
    return found


def is_abstract(cls: ast.ClassDef) -> bool:
    for base in cls.bases:
        target = base.value if isinstance(base, ast.Subscript) else base  # Protocol[T]
        if isinstance(target, ast.Name) and target.id in ABSTRACT_BASES:
            return True
        if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
            if (target.value.id, target.attr) in ABSTRACT_QUALIFIED:
                return True
    return False


def measure(root: Path) -> list[Metrics]:
    root = root.resolve()
    components = discover(root)
    names = set(components)
    efferent: dict[str, set[str]] = {name: set() for name in names}
    abstractness: dict[str, float] = {}

    for name, path in components.items():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        classes = []
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                efferent[name] |= resolve_import(node, name, root.name, names)
            elif isinstance(node, ast.ClassDef):
                classes.append(node)
        abstract = sum(1 for cls in classes if is_abstract(cls))
        abstractness[name] = abstract / len(classes) if classes else 0.0

    afferent = {name: {other for other in names if name in efferent[other]} for name in names}

    result = []
    for name in sorted(names):
        ca, ce = len(afferent[name]), len(efferent[name])
        instability = ce / (ce + ca) if (ce + ca) else 0.0
        a = abstractness[name]
        result.append(Metrics(name, ca, ce, round(instability, 2), round(a, 2),
                              round(abs(a + instability - 1), 2)))
    return result


def write_csv(rows: list[Metrics], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["component", "ca", "ce", "i", "a", "d"])
        for r in rows:
            writer.writerow([r.component, r.ca, r.ce, f"{r.i:.2f}", f"{r.a:.2f}", f"{r.d:.2f}"])


def plot(rows: list[Metrics], path: Path, title: str) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(8, 8))
    ax.plot([0, 1], [1, 0], color="tab:green", label="Main Sequence (A + I = 1)")
    ax.fill([0, 0.5, 0], [0, 0, 0.5], color="tab:red", alpha=0.12, label="Zona de dor")
    ax.fill([1, 0.5, 1], [1, 1, 0.5], color="tab:orange", alpha=0.12, label="Zona de inutilidade")
    # Componentes no mesmo ponto recebem um rótulo só, um nome por linha.
    groups: dict[tuple[float, float], list[Metrics]] = {}
    for r in rows:
        groups.setdefault((r.i, r.a), []).append(r)
    for index, ((i, a), members) in enumerate(sorted(groups.items())):
        in_pain = a < 0.5 and i < 0.5 and members[0].d >= 0.5
        ax.scatter(i, a, color="tab:red" if in_pain else "tab:blue")
        label = "\n".join(m.component for m in members) + f"\n(D={members[0].d:.2f})"
        ax.annotate(label, (i, a), textcoords="offset points", xytext=(5, 4 if index % 2 == 0 else -30), fontsize=8)
    ax.set_xlim(-0.05, 1.1)
    ax.set_ylim(-0.15, 1.1)
    ax.set_xlabel("Instabilidade I = Ce / (Ce + Ca)")
    ax.set_ylabel("Abstração A")
    ax.set_title(f"A × I — {title}")
    ax.grid(alpha=0.3)
    ax.legend(loc="upper right", fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", type=Path, help="pasta do pacote a medir (ex.: app/helpdesk)")
    parser.add_argument("--name", required=True, help="nome do resultado (ex.: v1-coupled)")
    parser.add_argument("--no-plot", action="store_true", help="grava só o CSV")
    args = parser.parse_args()

    rows = measure(args.path)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    write_csv(rows, RESULTS_DIR / f"{args.name}.csv")
    if not args.no_plot:
        plot(rows, RESULTS_DIR / f"{args.name}.png", args.name)

    print(f"{'component':<28}{'ca':>4}{'ce':>4}{'i':>6}{'a':>6}{'d':>6}")
    for r in rows:
        pain = "  <- zona de dor" if (r.a < 0.5 and r.i < 0.5 and r.d >= 0.5) else ""
        print(f"{r.component:<28}{r.ca:>4}{r.ce:>4}{r.i:>6.2f}{r.a:>6.2f}{r.d:>6.2f}{pain}")


if __name__ == "__main__":
    main()
