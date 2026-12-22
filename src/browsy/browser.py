"""The few Chrome DevTools calls browsy needs, for a browser that is already open."""

import json
import time
import urllib.request

from websockets.sync.client import connect


class PageGone(Exception):
    """The page reloaded or closed while a script was running in it."""


class Tab:
    def __init__(self, target: dict, timeout: float = 20):
        self.target = target
        self.timeout = timeout
        self.messages: list[str] = []
        self._id = 0
        self._connection = connect(target["webSocketDebuggerUrl"], max_size=None, compression=None)
        self._ws = self._connection.__enter__()
        self._call("Page.enable")

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self._connection.__exit__(*error)

    def _call(self, method: str, **params) -> dict:
        self._id += 1
        mine = self._id
        self._ws.send(json.dumps({"id": mine, "method": method, "params": params}))
        deadline = time.monotonic() + self.timeout
        while True:
            message = json.loads(self._ws.recv(timeout=max(0.01, deadline - time.monotonic())))
            if message.get("method") == "Page.javascriptDialogOpening":
                # An open dialog freezes the page. Close it and pass on what it said.
                self.messages.append(message["params"].get("message", ""))
                self._id += 1
                self._ws.send(json.dumps({"id": self._id, "method": "Page.handleJavaScriptDialog", "params": {"accept": True}}))
            if message.get("id") == mine:
                if "error" in message:
                    raise PageGone(message["error"].get("message", ""))
                return message["result"]

    def run(self, script: str):
        result = self._call("Runtime.evaluate", expression=script, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in result:
            detail = result["exceptionDetails"]
            raise RuntimeError(detail.get("exception", {}).get("description") or detail.get("text"))
        return result["result"].get("value")

    def wait_loaded(self, seconds: float = 8):
        """Wait until the page and its same-site frames have finished loading."""
        ready = """(function f(w){try{return w.document.readyState==='complete'&&[...Array(w.frames.length).keys()].every(i=>f(w.frames[i]))}catch{return true}})(window)"""
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            try:
                if self.run(ready):
                    return
            except PageGone:
                pass
            time.sleep(0.03)


def open_tab(endpoint: str, target_id: str | None = None) -> Tab:
    """Connect to a tab: the one asked for, or the most recently used web page."""
    deadline = time.monotonic() + 3
    while True:
        with urllib.request.urlopen(f"{endpoint}/json/list", timeout=5) as reply:
            pages = [t for t in json.load(reply) if t["type"] == "page"]
        for target in pages:
            if target["id"] == target_id or (target_id is None and target["url"].startswith(("http", "file"))):
                return Tab(target)
        # A page that is reloading has no address for a moment, so look again before giving up.
        if time.monotonic() > deadline or not any(t["url"] == "" for t in pages):
            break
        time.sleep(0.05)
    raise LookupError("That tab is no longer open. Read the form again." if target_id else "No web page is open in the browser.")
