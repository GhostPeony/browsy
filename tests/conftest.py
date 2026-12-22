import functools
import glob
import http.server
import json
import os
import shutil
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import pytest

from browsy.browser import open_tab
from browsy.forms import Forms

PAGES = Path(__file__).parent / "pages"


def find_browser() -> str | None:
    names = ["google-chrome", "chromium", "chromium-browser", "msedge", "chrome"]
    paths = [r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
             "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]
    paths += glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium_headless_shell-*/*/*headless-shell"))
    return os.environ.get("BROWSY_TEST_BROWSER") or next((p for p in [*map(shutil.which, names), *paths] if p and os.path.exists(p)), None)


@pytest.fixture(scope="session")
def endpoint(tmp_path_factory):
    browser = find_browser()
    if not browser:
        pytest.skip("no Chrome-based browser found; set BROWSY_TEST_BROWSER")
    profile = tmp_path_factory.mktemp("profile")
    process = subprocess.Popen([browser, "--headless=new", "--remote-debugging-port=0", "--no-first-run", f"--user-data-dir={profile}",
                                "--window-size=1280,900", *os.environ.get("BROWSY_TEST_BROWSER_ARGS", "").split(), "about:blank"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    port_file = profile / "DevToolsActivePort"
    for _ in range(100):
        if port_file.exists() and port_file.read_text().strip():
            break
        time.sleep(0.1)
    url = f"http://127.0.0.1:{port_file.read_text().split()[0]}"
    yield url
    process.terminate()
    process.wait(10)


@pytest.fixture(scope="session")
def site():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(PAGES)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


@pytest.fixture
def page(endpoint, site, tmp_path, monkeypatch):
    """Open a test page in a fresh tab. Returns (forms, run), where run evaluates script in the tab."""
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    opened = []

    def go(name):
        request = urllib.request.Request(f"{endpoint}/json/new?{site}/{name}", method="PUT")
        target = json.load(urllib.request.urlopen(request))
        opened.append(target["id"])
        for _ in range(100):
            with open_tab(endpoint, target["id"]) as tab:
                if tab.run("location.href") != "about:blank":
                    tab.wait_loaded()
                    break
            time.sleep(0.05)

        def run(script):
            with open_tab(endpoint, target["id"]) as tab:
                tab.wait_loaded()
                return tab.run(script)
        return Forms(endpoint), run

    yield go
    for target_id in opened:
        urllib.request.urlopen(f"{endpoint}/json/close/{target_id}")
