"""MCP server with browsy's two tools."""

import ast
import functools
import json
import os
from typing import Annotated

from mcp.server.mcpserver import MCPServer
from pydantic import ValidationError, WithJsonSchema, WrapValidator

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


# What models call the answer when they wrap it in an object. Some of these are words from read_form's own list.
ANSWERS = ("value", "text", "pick_one", "pick_any", "option", "choice", "answer")


def _plain(value):
    """One value as text, yes/no or a list of texts. Raises if it is not clear what was meant."""
    if isinstance(value, dict):
        said = [value[k] for k in ANSWERS if k in value]
        if len(said) != 1:
            raise ValueError(value)
        return _plain(said[0])
    if isinstance(value, list):
        return [str(_plain(v)) for v in value]
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if value is None or not isinstance(value, (str, int, float, bool)):
        raise ValueError(value)
    return value if isinstance(value, bool) else str(value)


def _readable(values, check):
    """Models sometimes send the values as text, as a list, or each inside an object. Read what is clear. If any part is not, return
    nothing, which fill_form answers in words: an error here can end the agent's whole task."""
    for read in (lambda v: v, json.loads, ast.literal_eval):
        try:
            found = read(values)
            if isinstance(found, list):
                pairs = [(next(f[k] for k in ("field", "number", "name", "key", "id") if k in f), f) for f in found]
                if len({str(k) for k, _ in pairs}) < len(pairs):
                    return {}
                found = dict(pairs)
            return check({str(k): _plain(v) for k, v in found.items()})
        except (ValidationError, ValueError, TypeError, SyntaxError, KeyError, StopIteration, AttributeError, MemoryError, RecursionError):
            pass
    return {}


# What agents are told to send comes first. The rest is here because some agents check a call against this and stop if it does not fit.
SHAPE = {"anyOf": [
    {"type": "object", "additionalProperties": {"anyOf": [{"type": "string"}, {"type": "number"}, {"type": "boolean"}, {"type": "array", "items": {"type": "string"}}]}},
    {"type": "object"}, {"type": "array"}, {"type": "string"}]}


@server.tool()
@in_words
def fill_form(values: Annotated[dict[str, str | bool | list[str]], WrapValidator(_readable), WithJsonSchema(SHAPE)]) -> str:
    """Fill all fields in one call. Keys are field numbers from read_form, or a field's exact name. Use the choice's text for pick one, a list for pick any, true/false for yes/no. Include [disabled] fields if another answer turns them on. The answer lists what each field now holds, read back from the page, and anything not set or newly available: check it, and do not read the form again. Does not submit."""
    if not values:
        return 'Nothing was filled: the values could not be read. Send one object of field number and value, like {"2": "Ada", "5": true}.'
    return forms.fill(values)


def main():
    server.run()


if __name__ == "__main__":
    main()
