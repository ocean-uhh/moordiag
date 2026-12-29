#!/usr/bin/env python3
"""Check a package's names, module layout and packaging against the conventions.

The same file is committed in each package as ``scripts/check_names.py``. It
reads source files and never imports the package. Standard library only; Python
3.11 or later.

It reports only what a script can decide. Whether a name describes what the code
does needs a reader.

Run from the repository root::

    python scripts/check_names.py            # counts per rule
    python scripts/check_names.py --list     # each finding, with file and line
    python scripts/check_names.py --check    # exit 1 if a rule is over its limit

Settings are in ``pyproject.toml``. ``package`` is the package folder. A rule in
``limits`` may have that many findings, so existing code passes and new code
cannot add to the count; lower the number when a branch removes some. A rule
without a limit allows none. ``ignore`` holds ``"rule:name"`` entries::

    [tool.check-names]
    package = "src/mypackage"
    exclude = ["_vendored", "legacy"]
    ignore = ["retired-name:temp -> temperature"]
    limits = { loop-letter = 12 }

Rules marked "proposed" are counted but never make ``--check`` fail.
"""

from __future__ import annotations

import argparse
import ast
import fnmatch
import sys
import tomllib
from pathlib import Path
from typing import NamedTuple

#: Rule -> (what it reports, whether ``--check`` enforces it).
RULES: dict[str, tuple[str, bool]] = {
    "all-in-module": ("__all__ outside a package's __init__.py", True),
    "all-unknown": ("name in __all__ that the __init__.py does not define", True),
    "module-name": ("module or folder named *tools, *utils or *helpers", True),
    "reader-file": ("file in readers/ or writers/ named read_* or write_*", True),
    "not-packaged": ("folder with Python files that the built wheel leaves out", True),
    "loop-letter": ("one-letter variable in a for statement", True),
    "comprehension-letter": ("one-letter variable in a comprehension (use vv)", True),
    "retired-name": ("variable or argument with a word that has a settled one", True),
    "bool-name": (
        "is_ or has_ function annotated with something other than bool",
        True,
    ),
    "verb-return": (
        "public check_ not returning a list, or resolve_ returning None or bool",
        True,
    ),
    "unit-suffix": ("argument with a shortened unit (_s, _sec, _hr, _pct)", True),
    "exception-name": ("caught exception not called exc", True),
    "index-name": ("variable or argument called index or *_index (use _idx)", True),
    "type-suffix": ("variable or argument ending in _list, _dict or _arr", False),
    "option-by-position": (
        "public function with an option that is not keyword-only",
        False,
    ),
}

KIND_OF_CODE = {"tools", "tool", "utils", "util", "utilities", "helpers", "misc"}
SHORT_UNITS = ("_s", "_sec", "_secs", "_hr", "_hrs", "_pct")
TYPE_SUFFIXES = ("_list", "_lst", "_dict", "_arr")
#: Name -> the word to use for it.
RETIRED = {
    "temp": "insitu_temperature",
    "temperature": "insitu_temperature",
    "sal": "practical_salinity",
    "psal": "practical_salinity",
    "salinity": "practical_salinity",
    "ct": "CT",
    "conservative_temperature": "CT",
    "sa": "SA",
    "absolute_salinity": "SA",
    "cond": "conductivity",
    "pres": "pressure",
    "press": "pressure",
    "o2": "oxygen",
    "dissolved_oxygen": "oxygen",
    "waterdepth": "water_depth",
    "bathy": "bathymetry",
    "bathy_source": "bathymetry_source",
    "bathy_dir": "bathymetry_dir",
    "lat": "latitude",
    "lon": "longitude",
    "lat_min": "latitude_min",
    "min_lat": "latitude_min",
    "lat_lo": "latitude_min",
    "lat_max": "latitude_max",
    "max_lat": "latitude_max",
    "lat_hi": "latitude_max",
    "lon_min": "longitude_min",
    "min_lon": "longitude_min",
    "lon_lo": "longitude_min",
    "lon_max": "longitude_max",
    "max_lon": "longitude_max",
    "lon_hi": "longitude_max",
    "output_file": "out_path",
    "output_path": "out_path",
    "output_dir": "out_dir",
    "path": "<what>_path",
    "file": "<what>_path",
    "filepath": "<what>_path",
    "dataset": "ds",
    "variable_name": "var_name",
    "varname": "var_name",
    "cfg": "config",
}
DEFAULT_EXCLUDE = ("_vendored", "legacy", "archive", "tests")


class Finding(NamedTuple):
    """One place where a rule does not hold."""

    rule: str
    path: str
    line: int
    name: str


def _is_public(name: str) -> bool:
    """Return whether a name has no leading underscore."""
    return not name.startswith("_")


def _all_names(tree: ast.Module) -> tuple[int, list[str]] | None:
    """Return the line and entries of a module's ``__all__``, or None."""
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else []
        if isinstance(node, ast.AnnAssign):
            targets = [node.target]
        if any(isinstance(t, ast.Name) and t.id == "__all__" for t in targets):
            strings = [
                n.value
                for n in ast.walk(node)
                if isinstance(n, ast.Constant) and isinstance(n.value, str)
            ]
            return node.lineno, strings
    return None


def _defined_names(tree: ast.Module) -> set[str] | None:
    """Return the names a module binds, or None when it cannot be known.

    A star import, ``globals()`` or a module ``__getattr__`` can add names.
    """
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                if alias.name == "*":
                    return None
                names.add((alias.asname or alias.name).split(".")[0])
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name == "__getattr__":
                return None
            names.add(node.name)
        elif isinstance(node, ast.Name):
            if node.id in {"globals", "__getattr__"}:
                return None
            if isinstance(node.ctx, ast.Store):
                names.add(node.id)
    return names


def _file_hits(
    tree: ast.Module, path: Path, siblings: frozenset[str]
) -> list[tuple[str, int, str]]:
    """Return ``(rule, line, name)`` for the rules on a file's name and ``__all__``."""
    hits: list[tuple[str, int, str]] = []
    is_init = path.name == "__init__.py"
    listed = _all_names(tree)
    if listed and not is_init:
        hits.append(("all-in-module", listed[0], path.as_posix()))
    defined = _defined_names(tree) if listed and is_init else None
    if listed and defined is not None:
        hits += [
            ("all-unknown", listed[0], f"{path.parent.name}.{name}")
            for name in listed[1]
            if name not in defined | siblings
        ]
    subject = path.parent.name if is_init else path.stem
    if subject.split("_")[-1] in KIND_OF_CODE:
        hits.append(("module-name", 1, path.as_posix()))
    in_io_folder = path.parent.name in {"readers", "writers"}
    if in_io_folder and path.stem.startswith(("read_", "write_")):
        hits.append(("reader-file", 1, path.as_posix()))
    return hits


def _one_letter(target: ast.expr) -> list[str]:
    """Return the one-letter names a loop target binds, ``_`` left out."""
    return [
        name.id
        for name in ast.walk(target)
        if isinstance(name, ast.Name) and len(name.id) == 1 and name.id != "_"
    ]


def _name_hits(line: int, name: str) -> list[tuple[str, int, str]]:
    """Return ``(rule, line, name)`` for the rules on one variable or argument."""
    hits: list[tuple[str, int, str]] = []
    if name in RETIRED:
        hits.append(("retired-name", line, f"{name} -> {RETIRED[name]}"))
    if name == "index" or name.endswith("_index"):
        hits.append(("index-name", line, name))
    if name.endswith(TYPE_SUFFIXES):
        hits.append(("type-suffix", line, name))
    return hits


def _breaks_verb_rule(name: str, returns: str | None) -> bool:
    """Return whether a public function's verb disagrees with what it returns.

    ``check_`` returns a list of problems. ``resolve_`` returns the one value to
    use. A function without a return annotation is not judged.
    """
    if returns is None:
        return False
    if name == "check" or name.startswith("check_"):
        return not returns.startswith(("list", "List"))
    return name.startswith("resolve_") and returns in {"None", "bool"}


def _function_hits(
    node: ast.FunctionDef | ast.AsyncFunctionDef, *, public: bool
) -> list[tuple[str, int, str]]:
    """Return ``(rule, line, name)`` for the rules on one function."""
    hits: list[tuple[str, int, str]] = []
    returns = ast.unparse(node.returns) if node.returns else None
    if node.name.lstrip("_").startswith(("is_", "has_")) and returns not in {
        None,
        "bool",
    }:
        hits.append(("bool-name", node.lineno, node.name))
    if public and _breaks_verb_rule(node.name, returns):
        hits.append(("verb-return", node.lineno, f"{node.name} -> {returns}"))
    spec = node.args
    hits += [
        ("unit-suffix", arg.lineno, f"{node.name}({arg.arg})")
        for arg in [*spec.posonlyargs, *spec.args, *spec.kwonlyargs]
        if arg.arg.endswith(SHORT_UNITS)
    ]
    if spec.defaults and public:
        hits.append(("option-by-position", node.lineno, node.name))
    return hits


def check_module(
    tree: ast.Module, path: Path, siblings: frozenset[str] = frozenset()
) -> list[Finding]:
    """Return what the rules find in one module.

    Parameters
    ----------
    tree : ast.Module
        The parsed module.
    path : pathlib.Path
        Its path, relative to the folder that holds the package.
    siblings : frozenset of str
        The modules and folders beside it, which ``__all__`` may also name.

    Returns
    -------
    list of Finding
        The findings, empty when there are none.
    """
    where = path.as_posix()
    found = [
        Finding(rule, where, line, name)
        for rule, line, name in _file_hits(tree, path, siblings)
    ]
    nested = {
        id(child)
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        for child in ast.walk(node)
        if child is not node
    }
    for node in ast.walk(tree):
        hits: list[tuple[str, int, str]] = []
        if isinstance(node, (ast.For, ast.AsyncFor)):
            hits = [
                ("loop-letter", node.lineno, name) for name in _one_letter(node.target)
            ]
        elif isinstance(node, ast.comprehension):
            line = node.target.lineno
            hits = [
                ("comprehension-letter", line, name)
                for name in _one_letter(node.target)
            ]
        elif isinstance(node, ast.arg):
            hits = _name_hits(node.lineno, node.arg)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            hits = _name_hits(node.lineno, node.id)
        elif isinstance(node, ast.ExceptHandler) and node.name not in {None, "exc"}:
            hits = [("exception-name", node.lineno, node.name)]
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            hits = _function_hits(
                node, public=_is_public(node.name) and id(node) not in nested
            )
        found += [Finding(rule, where, line, name) for rule, line, name in hits]
    return found


def packaged_folders(settings: dict, folders: list[str]) -> set[str] | None:
    """Return the package folders that setuptools puts in the wheel.

    Parameters
    ----------
    settings : dict
        The parsed ``pyproject.toml``.
    folders : list of str
        The package's folders as dotted names.

    Returns
    -------
    set of str or None
        The included folders; None when the build does not use setuptools or the
        file has no setting to read.
    """
    build = settings.get("build-system", {}).get("build-backend", "setuptools")
    packages = settings.get("tool", {}).get("setuptools", {}).get("packages")
    if "setuptools" not in build or packages is None:
        return None
    if isinstance(packages, list):
        return set(packages) & set(folders)
    find = packages.get("find", {})
    include, exclude = find.get("include", ["*"]), find.get("exclude", [])
    return {
        folder
        for folder in folders
        if any(fnmatch.fnmatchcase(folder, p) for p in include)
        and not any(fnmatch.fnmatchcase(folder, p) for p in exclude)
    }


def check_package(root: Path, settings: dict) -> list[Finding]:
    """Return the findings for a repository, ignored ones left out.

    Parameters
    ----------
    root : pathlib.Path
        The repository root.
    settings : dict
        The parsed ``pyproject.toml``.

    Returns
    -------
    list of Finding
        The findings, by file.

    Raises
    ------
    ValueError
        If ``[tool.check-names]`` is missing its package, or names a folder or
        rule that does not exist.
    """
    own = settings.get("tool", {}).get("check-names", {})
    package = root / own.get("package", "")
    if "package" not in own or not (package / "__init__.py").is_file():
        raise ValueError("[tool.check-names] package must be a folder with __init__.py")
    unknown = {
        *own.get("limits", {}),
        *(i.split(":")[0] for i in own.get("ignore", [])),
    }
    if unknown - set(RULES):
        raise ValueError(f"unknown rule: {', '.join(sorted(unknown - set(RULES)))}")
    exclude = set(own.get("exclude", DEFAULT_EXCLUDE))

    found: list[Finding] = []
    folders: dict[str, str] = {}
    for path in sorted(package.rglob("*.py")):
        relative = path.relative_to(package.parent)
        if set(relative.parts) & {"tests", "archive"}:
            continue
        folders[".".join(relative.parent.parts)] = relative.parent.as_posix()
        if not set(relative.parts) & exclude:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            siblings = frozenset(p.stem for p in path.parent.iterdir())
            found += check_module(tree, relative, siblings)
    included = packaged_folders(settings, list(folders))
    if included is not None:
        found += [
            Finding("not-packaged", folders[f], 0, f)
            for f in folders
            if f not in included
        ]
    ignored = set(own.get("ignore", []))
    return [f for f in found if f"{f.rule}:{f.name}" not in ignored]


def main(argv: list[str] | None = None) -> int:
    """Run the checks and print the result.

    Parameters
    ----------
    argv : list of str, optional
        Command-line arguments; ``sys.argv`` when omitted.

    Returns
    -------
    int
        0, or 1 when ``--check`` finds a rule over its limit.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="repository root")
    parser.add_argument("--list", action="store_true", help="print each finding")
    parser.add_argument("--check", action="store_true", help="exit 1 if over a limit")
    args = parser.parse_args(argv)
    try:
        settings = tomllib.loads(
            (args.root / "pyproject.toml").read_text(encoding="utf-8")
        )
        found = check_package(args.root, settings)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    limits = settings["tool"]["check-names"].get("limits", {})
    over = False
    for rule, (meaning, enforced) in RULES.items():
        hits = [f for f in found if f.rule == rule]
        limit = limits.get(rule, 0)
        status = "proposed" if not enforced else "over" if len(hits) > limit else "ok"
        over |= status == "over"
        print(
            f"{rule:21}{len(hits):5}  limit {limit if enforced else '-':>4}  {status:9} {meaning}"
        )
        if args.list:
            for hit in hits:
                print(f"    {hit.path}:{hit.line}  {hit.name}")
    return int(args.check and over)


if __name__ == "__main__":
    sys.exit(main())
