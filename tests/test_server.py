import asyncio

from browsy import server


def test_two_tools_with_short_descriptions_reach_the_page(page, monkeypatch):
    forms, run = page("permit.html")
    monkeypatch.setattr(server, "forms", forms)
    tools = asyncio.run(server.server.list_tools())
    assert [t.name for t in tools] == ["read_form", "fill_form"]
    assert all(len(t.description) <= 600 for t in tools)  # NOCA cuts longer ones

    def call(name, args):
        return asyncio.run(server.server.call_tool(name, args)).content[0].text
    line = next(x for x in call("read_form", {}).splitlines() if "License No." in x)
    assert call("fill_form", {"values": {line.split()[0]: "C-10442"}}) .startswith("1 of 1 set and checked on the page.")
    assert run("document.f1.t13.value") == "C-10442"


def test_values_in_the_wrong_shape_never_raise(page, monkeypatch):
    forms, run = page("permit.html")
    monkeypatch.setattr(server, "forms", forms)

    def call(values):
        return asyncio.run(server.server.call_tool("fill_form", {"values": values})).content[0].text
    number = next(x for x in forms.read().splitlines() if "License No." in x).split()[0]
    for text, value in ((f'{{{number}: "C-1"}}', "C-1"), (f'{{"{number}": "C-2"}}', "C-2")):
        assert call(text).startswith("1 of 1 set and checked on the page.")
        assert run("document.f1.t13.value") == value
    for values in ([{"field": 2, "value": "x"}], {number: {"value": "x"}}, {number: None}, "the name is Ada", "", 7, {}):
        assert call(values).startswith("Nothing was filled")
    assert run("document.f1.t13.value") == "C-2"
    schema = asyncio.run(server.server.list_tools())[1].model_dump_json()
    assert "additionalProperties" in schema and "object" in schema


def test_an_unexpected_error_is_told_in_words(monkeypatch):
    class Broken:
        def read(self, *_): raise RuntimeError("page script failed\nat line 3")
        fill = read
    monkeypatch.setattr(server, "forms", Broken())
    for name, args in (("read_form", {}), ("fill_form", {"values": {"1": "x"}})):
        said = asyncio.run(server.server.call_tool(name, args)).content[0].text
        assert "page script failed" in said and "line 3" not in said and "browser's own tools" in said
