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
    assert call("fill_form", {"values": {line.split()[0]: "C-10442"}}) == "1 of 1 set and checked on the page.\nNo other field that was on the page changed."
    assert run("document.f1.t13.value") == "C-10442"
