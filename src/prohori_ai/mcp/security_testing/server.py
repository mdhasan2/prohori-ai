"""In-process MCP interface to the fixed, approved lab executor"""

from collections.abc import Callable

from mcp.server import MCPServer

from prohori_ai.domain.lab_differential import LabDifferentialResult


def create_security_testing_server(
    execute_approved_lab: Callable[[], LabDifferentialResult],
) -> MCPServer:
    server = MCPServer("prohori-security-testing")

    @server.tool()
    def validate_registered_cozybear_lab() -> LabDifferentialResult:
        """Run the one registered local lab; accepts no target or command."""
        return execute_approved_lab()

    return server
