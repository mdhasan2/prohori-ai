import json
import os
import re
from collections.abc import Callable
from typing import Any
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from mcp.server import MCPServer

from prohori_ai.domain.poc_discovery import PoCCandidate, PoCSearchResult

CVE_PATTERN = re.compile(r"^CVE-\d{4}-\d{4,}$")
REPO_PATTERN = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
MAX_PAGES = 3
PER_PAGE = 100
MAX_RESPONSE_BYTES = 2_000_000


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(
        self,
        request: Request,
        fp: object,
        code: int,
        msg: str,
        headers: object,
        newurl: str,
    ) -> None:
        return None


def _github_search(cve_id: str, page: int) -> dict[str, Any]:
    query = urlencode(
        {
            "q": f'"{cve_id}" in:name,description,readme',
            "per_page": PER_PAGE,
            "page": page,
        }
    )
    request = Request(
        f"https://api.github.com/search/repositories?{query}",
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "prohori-poc-catalog",
            **(
                {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}"}
                if os.environ.get("GITHUB_TOKEN")
                else {}
            ),
        },
    )
    with build_opener(NoRedirects()).open(request, timeout=8) as response:
        raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError("GitHub search response exeeded the size limit")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("Invalid GitHub search response")
    return data


def create_poc_catalog_server(
    search: Callable[[str, int], dict[str, Any]] = _github_search,
) -> MCPServer:
    server = MCPServer("prohori-poc-catalog")

    @server.tool()
    def search_poc_candidates(cve_id: str) -> PoCSearchResult:
        """Find respository metadata for a CVE; do not fetch or run PoC code."""
        if not CVE_PATTERN.fullmatch(cve_id):
            raise ValueError("Invalid CVE ID")

        found: dict[str, PoCCandidate] = {}
        total_count = 0
        incomplete = False

        for page in range(1, MAX_PAGES + 1):
            data = search(cve_id, page)
            total_count = int(data.get("total_count", 0))
            incomplete |= bool(data.get("incomplete_results", False))
            items = data.get("items")
            if not isinstance(items, list):
                raise ValueError("Invalid GitHub search items")

            for item in items:
                if not isinstance(item, dict):
                    continue
                name = item.get("full_name")
                if not isinstance(name, str) or not REPO_PATTERN.fullmatch(name):
                    continue
                found[name] = PoCCandidate(
                    cve_id=cve_id,
                    repository=name,
                    source_url=f"https://github.com/{name}",
                )

            if len(items) < PER_PAGE:
                break

        return PoCSearchResult(
            cve_id=cve_id,
            candidates=tuple(found[name] for name in sorted(found)),
            complete=not incomplete and len(found) >= total_count,
        )

    return server
