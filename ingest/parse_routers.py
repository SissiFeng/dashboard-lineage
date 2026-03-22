"""Parse FastAPI router files → discover endpoints (for registry validation)."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

_RE_ROUTE = re.compile(
    r"@router\.(get|post|patch|put|delete)\s*\(\s*[\"'](.*?)[\"']"
    r"(?:.*?response_model\s*=\s*(\w+))?",
    re.IGNORECASE | re.DOTALL,
)
_RE_FUNC = re.compile(r"(?:async\s+)?def\s+(\w+)\s*\(")


@dataclass
class RouteInfo:
    method: str
    path: str
    response_model: str | None
    handler_name: str | None
    source_file: str = ""


@dataclass
class RouterParseResult:
    routes: list[RouteInfo] = field(default_factory=list)

    def endpoint_set(self) -> set[str]:
        return {f"{r.method.upper()} {r.path}" for r in self.routes}


def parse_router_source(source: str, filename: str = "") -> list[RouteInfo]:
    """
    Parse a single FastAPI router Python file.
    Returns a list of RouteInfo extracted from @router.* decorators.
    """
    routes: list[RouteInfo] = []
    lines = source.splitlines()

    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.search(r"@(?:router|app)\.(get|post|patch|put|delete)\s*\(", line, re.IGNORECASE)
        if m:
            method = m.group(1).upper()
            # Collect decorator args (may span multiple lines)
            decorator_lines = [line]
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith("def ") and not lines[j].strip().startswith("async def "):
                decorator_lines.append(lines[j])
                j += 1

            decorator_text = " ".join(decorator_lines)

            # Extract path
            path_match = re.search(r"[\"'](\/[^\"']*)[\"']", decorator_text)
            path = path_match.group(1) if path_match else "/"

            # Extract response_model
            rm_match = re.search(r"response_model\s*=\s*([\w\[\], ]+?)(?:[,\)])", decorator_text)
            response_model = rm_match.group(1).strip() if rm_match else None

            # Find the handler function name
            handler_name: str | None = None
            if j < len(lines):
                fn_match = _RE_FUNC.search(lines[j])
                if fn_match:
                    handler_name = fn_match.group(1)

            routes.append(RouteInfo(
                method=method,
                path=path,
                response_model=response_model,
                handler_name=handler_name,
                source_file=filename,
            ))
            logger.debug("Found route %s %s in %s", method, path, filename)

        i += 1

    return routes


def parse_all_routers(
    router_sources: dict[str, str],
) -> RouterParseResult:
    """
    Parse multiple router files at once.
    router_sources: {filename: source_code}
    """
    result = RouterParseResult()
    for filename, source in router_sources.items():
        routes = parse_router_source(source, filename)
        result.routes.extend(routes)
    logger.info("Parsed %d routes from %d files", len(result.routes), len(router_sources))
    return result
