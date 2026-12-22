"""MCP server with browsy's two tools."""

import os

from mcp.server.mcpserver import MCPServer

from .forms import Forms

server = MCPServer("browsy", instructions="Reads and fills web forms in the browser that is already open. Never submits.")
forms = Forms(os.environ.get("BROWSY_CDP_URL", "http://127.0.0.1:9222"))


@server.tool()
def read_form() -> str:
    """List every form field on the open page: number, label, choices and current value. Much shorter than the full page."""
    return forms.read()


@server.tool()
def fill_form(values: dict[str, str | int | bool | list[str]]) -> str:
    """Fill all fields in one call. Keys are field numbers from read_form, or a field's exact name. Use the choice's text for pick one, a list for pick any, true/false for yes/no. Include [disabled] fields if another answer turns them on. The answer lists what each field now holds, read back from the page, and anything not set or newly available: check it, and do not read the form again. Does not submit."""
    return forms.fill(values)


def main():
    server.run()


if __name__ == "__main__":
    main()
