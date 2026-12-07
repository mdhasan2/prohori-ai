import asyncio

from mcp import Client
from mcp.server import MCPServer

from prohori_ai.domain.lab_differential import LabDifferentialResult


class McpLabExecutor:
    def __init__(self, server: MCPServer) -> None:
        self._server = server

    def run(self) -> LabDifferentialResult:
        # Called by the existing synchronous workflow after authorization.
        return asyncio.run(self._run())

    async def _run(self) -> LabDifferentialResult:
        async with Client(self._server) as client:
            response = await client.call_tool(
                "validate_registered_cozybear_lab",
                {},
            )
        if response.is_error or response.structured_content is None:
            raise ValueError("Security Testing MCP lab execution failed")

        return LabDifferentialResult.model_validate(response.structured_content)
