from __future__ import annotations

import ast
import glob
import hashlib
import importlib.util
import inspect
import keyword
import re
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path, PurePath
from types import ModuleType
from typing import Annotated, Any, NamedTuple, get_args, get_origin

HTTP_METHODS = ("get", "post", "put", "patch", "delete", "head", "options")

_PARAM = re.compile(r"\[(\.\.\.)?([^\[\]]*)\]")
_GROUP = re.compile(r"\([^()]+\)")


@dataclass(frozen=True)
class Param:
    """A dynamic piece of a URL: ``[name]``, or ``[...name]`` for a catch-all."""

    name: str
    catchall: bool = False


Segment = tuple[str | Param, ...]
"""The pieces between two slashes: ``("report-", Param("year"))``."""


class ParsedPath(NamedTuple):
    segments: tuple[Segment, ...]
    method: str | None
    """Set by a method suffix: ``users.delete.py``."""


@dataclass
class Route:
    """One URL and its handlers, possibly spread over several files."""

    segments: tuple[Segment, ...]
    handlers: dict[str, Any] = field(default_factory=dict)
    """Handlers by lowercase HTTP method, as found in the route files."""
    files: dict[str, Path] = field(default_factory=dict)
    """The file each handler comes from, by lowercase HTTP method."""

    @property
    def params(self) -> tuple[Param, ...]:
        return _params(self.segments)

    @property
    def name(self) -> str:
        """``users-id`` for ``/users/[id]``, ``index`` for ``/``."""
        parts = (
            "".join(p.name if isinstance(p, Param) else p for p in segment)
            for segment in self.segments
        )
        return "-".join(parts) or "index"

    def path(self, render: Callable[[Param], str]) -> str:
        """Build the URL path, *render* giving the framework's parameter syntax."""
        return "/" + "/".join(
            "".join(render(p) if isinstance(p, Param) else p for p in segment)
            for segment in self.segments
        )

    def param_types(
        self, unwrap: Callable[[Any], Any] = lambda handler: handler
    ) -> dict[str, Any]:
        """Read the type of each URL parameter from the handler annotations.

        Parameters without annotation are ``str``. *unwrap* returns the
        original function when handlers are framework objects.
        """
        types: dict[str, Any] = {}
        sources: dict[str, Path] = {}
        for method, handler in self.handlers.items():
            file = self.files[method]
            for param in self.params:
                found = _annotation(unwrap(handler), param.name, method, file)
                if found is None:
                    continue
                known = types.setdefault(param.name, found)
                if known != found:
                    raise ValueError(
                        f"{file}: {param.name!r} is annotated {type_name(known)} "
                        f"in {sources[param.name]} and {type_name(found)} here, "
                        f"but both handlers share the same URL"
                    )
                sources.setdefault(param.name, file)
        return {param.name: types.get(param.name, str) for param in self.params}


def parse_path(path: str | PurePath) -> ParsedPath:
    """Parse a file path relative to the routes directory, without opening it."""
    return _parse(PurePath(path), path)


def load_routes(directory: str | Path) -> list[Route]:
    """Load the files of *directory* and return one route per URL.

    Routes are sorted for routers that match in registration order: static
    segments come before dynamic ones, and catch-alls come last.
    """
    root = Path(directory).resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"routes directory not found: {root}")

    routes: dict[object, Route] = {}
    # glob ignores dot files and, unlike Path.rglob, follows symlinked folders.
    for rel in sorted(map(Path, glob.iglob("**/*.py", root_dir=root, recursive=True))):
        if any(part.startswith("_") for part in rel.parts):
            continue
        file = root / rel
        segments, suffix = _parse(rel, file)
        handlers = _find_handlers(_load_module(file, rel), suffix, file)

        # [id].py and [slug].py side by side answer the same URLs.
        shape = tuple(
            tuple(p.catchall if isinstance(p, Param) else p for p in segment)
            for segment in segments
        )
        route = routes.setdefault(shape, Route(segments))
        if route.segments != segments:
            other = next(iter(route.files.values()))
            raise ValueError(
                f"{file}: same URL as {other}, but the parameters have other names"
            )
        for method, handler in handlers.items():
            if method in route.handlers:
                raise ValueError(
                    f"{file}: {method.upper()} is already defined for this URL "
                    f"in {route.files[method]}"
                )
            route.handlers[method] = handler
            route.files[method] = file

    return sorted(routes.values(), key=lambda r: [_rank(s) for s in r.segments])


# --- Helpers shared by the framework modules ---------------------------------


def converters(
    route: Route,
    table: Mapping[Any, str],
    catchall: tuple[Any, ...] = (str,),
    unwrap: Callable[[Any], Any] = lambda handler: handler,
) -> dict[str, str]:
    """Map each URL parameter to the name of a framework path converter."""
    types = route.param_types(unwrap)
    file = next(iter(route.files.values()))
    result = {}
    for param in route.params:
        allowed = catchall if param.catchall else tuple(table)
        if types[param.name] not in allowed:
            raise ValueError(
                f"{file}: URL parameter {param.name!r} cannot be "
                f"{type_name(types[param.name])}, expected one of: "
                f"{', '.join(map(type_name, allowed))}"
            )
        result[param.name] = "path" if param.catchall else table[types[param.name]]
    return result


def check_call(route: Route, *args: object) -> None:
    """Fail now if a handler would fail when called with its URL parameters."""
    kwargs = dict.fromkeys(param.name for param in route.params)
    for method, handler in route.handlers.items():
        # The outermost callable is what the framework calls: a decorator may
        # add or consume arguments of the function it wraps.
        signature = _signature(handler, follow_wrapped=False)
        try:
            signature.bind(*args, **kwargs)
        except TypeError as error:
            raise ValueError(
                f"{route.files[method]}: {method}{signature} does not match "
                f"its URL: {error}"
            ) from None


def type_name(tp: Any) -> str:
    return tp.__name__ if isinstance(tp, type) else str(tp)


# --- Internals ---------------------------------------------------------------


def _parse(rel: PurePath, label: object) -> ParsedPath:
    *folders, stem = rel.with_suffix("").parts
    base, _, suffix = stem.rpartition(".")
    method = None
    if suffix.lower() in HTTP_METHODS and base:
        if suffix != suffix.lower():
            raise ValueError(f"{label}: write the .{suffix} suffix in lowercase")
        stem, method = base, suffix

    names = [folder for folder in folders if not _GROUP.fullmatch(folder)]
    if stem != "index":
        names.append(stem)
    segments = tuple(_parse_segment(name, label) for name in names)

    params = _params(segments)
    for i, param in enumerate(params):
        if param in params[:i] or Param(param.name, not param.catchall) in params[:i]:
            raise ValueError(f"{label}: parameter {param.name!r} is used twice")
    if any(param.catchall for s in segments[:-1] for param in _params((s,))):
        raise ValueError(f"{label}: a [...catch-all] must be the last segment")
    return ParsedPath(segments, method)


def _parse_segment(text: str, label: object) -> Segment:
    pieces: list[str | Param] = []
    position = 0
    for match in _PARAM.finditer(text):
        pieces.append(text[position : match.start()])
        dots, name = match.groups()
        if not (name.isidentifier() and name.isascii()) or keyword.iskeyword(name):
            raise ValueError(f"{label}: {name!r} is not a valid ASCII identifier")
        pieces.append(Param(name, catchall=bool(dots)))
        position = match.end()
    pieces.append(text[position:])

    if "[[" in text or "]+" in text:
        raise ValueError(
            f"{label}: optional [[name]] and repeatable [name]+ segments are not "
            f"supported, use two files or [...name]"
        )
    for piece in pieces:
        if isinstance(piece, Param):
            continue
        if "[" in piece or "]" in piece:
            raise ValueError(f"{label}: unbalanced bracket in {text!r}")
        if bad := set("{}<>()").intersection(piece):
            hint = f", use [{text[1:-1]}]" if re.fullmatch(r"\{\w+\}", text) else ""
            raise ValueError(
                f"{label}: {' '.join(sorted(bad))} not allowed in a file name{hint}"
            )
    segment = tuple(piece for piece in pieces if piece)
    if len(segment) > 1 and any(p.catchall for p in _params((segment,))):
        raise ValueError(f"{label}: a [...catch-all] must be alone in its segment")
    return segment


def _params(segments: tuple[Segment, ...]) -> tuple[Param, ...]:
    return tuple(p for segment in segments for p in segment if isinstance(p, Param))


def _rank(segment: Segment) -> tuple[int, int, str]:
    params = _params((segment,))
    text = "".join(piece for piece in segment if isinstance(piece, str))
    if not params:
        return 0, 0, text
    if params[0].catchall:
        return 3, 0, ""
    # More text is more specific: report-summary-[year] before report-[year].
    return (1 if text else 2), -len(text), text


def _load_module(file: Path, rel: Path) -> ModuleType:
    # The hash keeps v1/users.py and v2/users.py apart, or a.get.py and a/get.py.
    digest = hashlib.sha256(str(file).encode()).hexdigest()[:8]
    name = ".".join(("unrouting._routes", digest, *rel.with_suffix("").parts))
    spec = importlib.util.spec_from_file_location(name, file)
    if spec is None or spec.loader is None:  # pragma: no cover
        raise ImportError(f"cannot load route module: {file}")
    module = importlib.util.module_from_spec(spec)
    # Forward references and the Flask and Django reloaders look modules up here.
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        del sys.modules[name]
        raise
    return module


def _find_handlers(
    module: ModuleType, suffix: str | None, file: Path
) -> dict[str, Any]:
    imported, assigned = _module_names(ast.parse(file.read_bytes(), str(file)))
    handlers = {}
    for method in HTTP_METHODS:
        handler = getattr(module, method, None)
        if not callable(handler):
            continue
        # `from sqlalchemy import delete` must not become a DELETE route, nor be
        # shadowed by the delete() that wants to call it.
        if method in imported or method not in assigned:
            raise ValueError(
                f"{file}: {method!r} is an import, which clashes with the name of a "
                f"handler. Rename it: import ... as {method}_"
            )
        handlers[method] = handler
    if suffix and set(handlers) != {suffix}:
        raise ValueError(
            f"{file}: a .{suffix}.py file must only define {suffix}(), "
            f"found: {', '.join(handlers) or 'no handler'}"
        )
    if not handlers:
        raise ValueError(
            f"{file}: no HTTP handler found, expected a function named one of: "
            f"{', '.join(HTTP_METHODS)}"
        )
    return handlers


def _module_names(tree: ast.Module) -> tuple[set[str], set[str]]:
    """Return the names a module imports, and the ones it defines itself."""
    imported, assigned = set(), set()
    nodes: list[ast.AST] = [tree]
    while nodes:
        node = nodes.pop()
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                imported.add(alias.asname or alias.name.partition(".")[0])
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            assigned.add(node.name)
            continue  # names inside are local
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            assigned.add(node.id)
        nodes.extend(ast.iter_child_nodes(node))
    return imported, assigned


def _signature(handler: Any, *, follow_wrapped: bool = True) -> inspect.Signature:
    if sys.version_info >= (3, 14):
        from annotationlib import Format

        # Names imported under TYPE_CHECKING do not exist at runtime.
        return inspect.signature(
            handler,
            follow_wrapped=follow_wrapped,
            annotation_format=Format.FORWARDREF,
        )
    return inspect.signature(handler, follow_wrapped=follow_wrapped)


def _annotation(function: Any, name: str, method: str, file: Path) -> Any:
    # Class-based views of Django and Flask: View.as_view() hides the method.
    function = getattr(getattr(function, "view_class", None), method, function)
    param = _signature(function).parameters.get(name)
    if param is None or param.annotation is param.empty:
        return None
    annotation = param.annotation
    if isinstance(annotation, str):
        scope = getattr(inspect.unwrap(function), "__globals__", {})
        try:
            annotation = eval(annotation, scope)
        except Exception as error:
            raise ValueError(
                f"{file}: cannot read the type of {name!r}: {error}"
            ) from error
    if get_origin(annotation) is Annotated:
        annotation = get_args(annotation)[0]
    return annotation
