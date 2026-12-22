"""MCP server with browsy's two tools."""

import ast
import functools
import json
import os
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from pydantic import ValidationError, WrapValidator

from .forms import Forms

def in_words(tool):
    """An error here can end the agent's whole task, so say what happened instead."""
    @functools.wraps(tool)
    def answer(*args, **more):
        try:
            return tool(*args, **more)
        except Exception as error:
            why = (str(error) or type(error).__name__).splitlines()[0][:200]
            return f"browsy could not finish {tool.__name__}: {why}. If this was a fill, some fields may be set, so check the page. Use the browser's own tools for this form."
    return answer


server = MCPServer("browsy", instructions="Reads and fills web forms in the browser that is already open. Never submits.")
forms = Forms(os.environ.get("BROWSY_CDP_URL", "http://127.0.0.1:9222"))


@server.tool()
@in_words
def read_form() -> str:
    """List every form field on the open page: number, label, choices and current value. Much shorter than the full page."""
    return forms.read()


def _readable(values, check):
    """Models sometimes send the values as text, or in a shape of their own. An error here can end the agent's whole task, so read
    what is clear and turn the rest into nothing, which fill_form answers in words."""
    for read in (lambda v: v, json.loads, ast.literal_eval):
        try:
            found = read(values)
            return check({str(k): v for k, v in found.items()} if isinstance(found, dict) else found)
        except (ValidationError, ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
            pass
    return {}


@server.tool()
@in_words
def fill_form(values: Annotated[dict[str, str | int | bool | list[str]], WrapValidator(_readable)]) -> str:
    """Fill all fields in one call. Keys are field numbers from read_form, or a field's exact name. Use the choice's text for pick one, a list for pick any, true/false for yes/no. Include [disabled] fields if another answer turns them on. The answer lists what each field now holds, read back from the page, and anything not set or newly available: check it, and do not read the form again. Does not submit."""
    if not values:
        return 'Nothing was filled: the values could not be read. Send one object of field number and value, like {"2": "Ada", "5": true}.'
    return forms.fill(values)


def main():
    server.run()


if __name__ == "__main__":
    main()
