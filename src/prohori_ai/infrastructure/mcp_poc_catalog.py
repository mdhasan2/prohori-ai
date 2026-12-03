from mcp import Client
from mcp.server import MCPServer

from prohori_ai.domain.poc_discovery import PoCSearchResult


class McpPoCCatalog:
    def __init__(self, server: MCPServer) -> None:
        self._server = server

    async def search(self, cve_id: str) -> PoCSearchResult:
        async with Client(self._server) as client:
            result = await client.call_tool("search_poc_candidates", {"cve_id": cve_id})
        if result.is_error or result.structured_content is None:
            raise ValueError("PoC catalog lookup failed")
        return PoCSearchResult.model_validate(result.structured_content)
