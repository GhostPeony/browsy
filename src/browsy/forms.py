"""Turn a page's forms into a short numbered list, and fill them by number."""

import hashlib
import json
import os
import re
from importlib.resources import files
from pathlib import Path

from .browser import PageGone, open_tab

PAGE = files(__package__).joinpath("page.js").read_text(encoding="utf-8")
MAX_OPTIONS = 40
ROUNDS = 12
# Words that say nothing about which box is meant: "Enter your name (optional)" is the box called "Name".
FILLER = {"a", "an", "the", "your", "enter", "type", "please", "provide", "here", "optional", "required"}
ELSEWHERE = {"file": "file upload, use the browser's own tools"}


def _options(options: list[str]) -> str:
    """List choices, shortening runs of numbers such as years."""
    out: list[str] = []
    i = 0
    while i < len(options):
        j = i
        if options[i].isdigit():
            step = int(options[i + 1]) - int(options[i]) if i + 1 < len(options) and options[i + 1].isdigit() else 0
            while step in (1, -1) and j + 1 < len(options) and options[j + 1].isdigit() and int(options[j + 1]) - int(options[j]) == step:
                j += 1
        if j - i >= 4:
            out.append(f"{options[i]}..{options[j]}")
        else:
            j = i
            out.append(options[i])
        i = j + 1
    extra = len(out) - MAX_OPTIONS
    return " | ".join(out[:MAX_OPTIONS]) + (f" | and {extra} more, write the text you need" if extra > 0 else "")


def _line(entry: dict) -> str:
    kind, value = entry["kind"], entry["value"]
    label = entry["label"] or (f"(no label, named {entry['name']})" if entry.get("name") else "")
    if kind == "check":
        bits = [": ".join(dict.fromkeys(filter(None, [label, entry["options"][0]]))) or "(no label)"]
        if entry.get("row"):
            bits.append(f"row {entry['row']}")
        bits.append("(yes/no)")
        shown = "yes" if value else "no"
    else:
        bits = [label or "(no label)"]
        if entry.get("hint"):
            bits.append(f"({entry['hint']})")
        if entry.get("part"):
            bits.append("part {} of {}".format(*entry["part"]))
        if entry.get("row"):
            bits.append(f"row {entry['row']}")
        if kind in ("text", "password"):
            if entry.get("max") and (entry.get("part") or entry["max"] <= 40):
                bits.append(f"max {entry['max']}")
            if entry.get("long"):
                bits.append("(long text)")
        elif kind in ELSEWHERE:
            bits.append(f"[{ELSEWHERE[kind]}]")
        else:
            how = {"one": "pick one", "choose": "pick one", "any": "pick any", "many": "pick any"}[kind]
            bits.append(f"[{how}: {_options(entry['options'])}]")
        shown = ", ".join(value) if isinstance(value, list) else value
    if entry.get("required"):
        bits.append("*")
    if entry.get("disabled"):
        bits.append("[disabled]")
    if entry.get("readonly"):
        bits.append("[read-only]")
    if shown and kind != "password":
        bits.append(f'= "{shown}"')
    return f"{entry['n']} " + " ".join(bits)


def _words(text: str) -> list[str]:
    return [word for word in re.findall(r"[^\W_]+", text.casefold()) if word not in FILLER]


def _name(entry: dict) -> str:
    """What to call a field: its label, or the text of a lone checkbox."""
    return entry["label"] or (entry["options"][0] if entry["kind"] == "check" else "") or entry.get("name") or ""


def _short(entry: dict) -> str:
    """A filled field on one line, as the page shows it now."""
    name, value = _name(entry).rstrip(" *:"), entry["value"]
    if len(name) > 70:
        name = name[:70].rstrip() + "\u2026"
    if entry.get("part"):
        name += " part {} of {}".format(*entry["part"])
    if entry.get("row"):
        name += f" row {entry['row']}"
    if entry["kind"] == "password":
        return f"{entry['n']} {name}: set, not shown"
    shown = ("yes" if value else "no") if entry["kind"] == "check" else ", ".join(value) if isinstance(value, list) else value
    return f"{entry['n']} {name} = " + json.dumps(shown if len(shown) <= 80 else shown[:80].rstrip() + "\u2026", ensure_ascii=False)


class Forms:
    """The forms in one open tab. Field numbers stay the same between calls.

    An agent may start a new copy of browsy for every call, so the numbers are kept in a small file.
    It holds which field has which number and which ones were filled, never what is in the fields.
    """

    def __init__(self, endpoint: str = "http://127.0.0.1:9222"):
        self.endpoint = endpoint
        self._entries: dict[int, dict] = {}
        folder = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "browsy"
        self._file = folder / f"{hashlib.sha256(endpoint.encode()).hexdigest()[:16]}.json"
        self._load()

    def _load(self) -> None:
        try:
            saved = json.loads(self._file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        self._tab, self._address, self._numbers = saved.get("tab"), saved.get("address", ""), saved.get("numbers", {})
        self._filled = set(saved.get("filled", []))

    def _save(self) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        part = self._file.with_suffix(f".{os.getpid()}")
        part.write_text(json.dumps({"tab": self._tab, "address": self._address, "numbers": self._numbers, "filled": sorted(self._filled)}), encoding="utf-8")
        part.replace(self._file)

    def _scan(self, tab, fresh: bool = False) -> dict:
        tab.wait_loaded()
        page = tab.run(f"{PAGE}.read()")
        # Numbers survive a reload, but a different page starts again at 1.
        address = re.split(r"[?#]", page["url"])[0]
        if (tab.target["id"], address) != (self._tab, self._address):
            if not fresh:
                raise LookupError("The browser is on a different page now. Read the form again.")
            self._numbers, self._tab, self._address, self._filled = {}, tab.target["id"], address, set()
        self._entries = {}
        for entry in page["entries"]:
            entry["n"] = self._numbers.setdefault(entry["sigs"][0], len(self._numbers) + 1)
            self._entries[entry["n"]] = entry
        # A label repeated in one section means a grid. Number its rows.
        repeats: dict[tuple, list[dict]] = {}
        for entry in page["entries"]:
            if entry["label"]:
                repeats.setdefault((entry["section"], entry["label"], entry.get("hint"), tuple(entry.get("part") or ()), entry["options"][0] if entry["kind"] == "check" else None), []).append(entry)
        for group in repeats.values():
            if len(group) > 1:
                for row, entry in enumerate(group, 1):
                    entry["row"] = row
        self._save()
        return page

    def _wiped(self, but=()) -> list[str]:
        """A warning when boxes filled earlier are empty again, which is what a reload does to a form."""
        empty = [n for n in sorted(self._filled) if n in self._entries and n not in but and self._entries[n]["value"] in ("", [])]
        if not empty:
            return []
        return [f"WARNING: {len(empty)} of the {len(self._filled)} fields filled earlier are empty again, so the page was probably reloaded. "
                "Fill these again: " + ", ".join(map(str, empty))]

    def _find(self, name: str) -> tuple[int, str]:
        """The one field with this name, or why there isn't one. Never a guess between two."""
        want = _words(name)
        named = {}
        for n, entry in self._entries.items():
            label, hint = _name(entry), entry.get("hint") or ""
            # Agents also copy a name with the notes we print after it.
            texts = [label, hint, f"{label} {hint}", f"{label} long text", f"{label} {hint} long text"] if entry.get("long") else [label, hint, f"{label} {hint}"]
            named[n] = [_words(text) for text in texts if text.strip()]
        hits = [n for n, texts in named.items() if want and want in texts]
        if len(hits) == 1:
            return hits[0], ""
        near = hits or [n for n, texts in named.items() if any(set(want) & set(words) for words in texts)]
        if not near:
            return 0, "no field has this name, use a number from read_form"
        listed = "; ".join(f"{n} {_name(self._entries[n])[:60]}" + (f" ({self._entries[n]['section'][:40]})" if self._entries[n]["section"] else "") for n in near[:8])
        return 0, ("more than one field has this name" if hits else "no field has exactly this name") + f". Use a number: {listed}"

    @staticmethod
    def _list(entries, line=_line) -> list[str]:
        lines, section = [], ""
        for entry in entries:
            if entry["section"] != section:
                section = entry["section"]
                lines.append(f"# {section}" if section else "#")
            lines.append(line(entry))
        return lines

    def read(self) -> str:
        self._load()
        with open_tab(self.endpoint) as tab:
            page = self._scan(tab, fresh=True)
        if not page["entries"]:
            return f"{page['title']} ({page['url']})\nNo form fields found."
        lines = [f"{page['title']} ({page['url']})", *self._wiped(), *self._list(page["entries"])]
        if page["buttons"]:
            lines.append("Buttons: " + " | ".join(dict.fromkeys(page["buttons"])))
        if page["blocked"]:
            lines.append(f"{page['blocked']} frame(s) from another site could not be read.")
        return "\n".join(lines)

    def fill(self, values: dict) -> str:
        self._load()
        if not self._tab:
            return "Read the form first."
        with open_tab(self.endpoint, self._tab) as tab:
            self._scan(tab)
        notes: dict[int, str] = {}
        wanted: dict[int, dict] = {}
        for key, want in values.items():
            why = "no field with this number"
            number = int(key) if re.fullmatch(r"\d+", str(key)) else 0
            if not number:
                number, why = self._find(str(key))
            entry = self._entries.get(number)
            if not entry:
                notes[number or key] = why
            elif number in wanted:
                notes[key] = f"field {number} was already given a value in this call"
            elif entry["kind"] in ELSEWHERE:
                notes[number] = ELSEWHERE[entry["kind"]]
            else:
                wanted[number] = {"n": number, "kind": entry["kind"], "sigs": entry["sigs"], "options": entry["options"], "want": want}
        before = {number for number, entry in self._entries.items() if not entry["disabled"]}
        old = {number: entry["value"] for number, entry in self._entries.items()}
        with open_tab(self.endpoint, self._tab) as tab:
            status, page = self._settle(tab, list(wanted.values()))
            said = tab.messages
        for number in wanted:
            state = status.get(number, status.get(str(number), "not reached"))
            if state != "ok":
                notes[number] = state
        lines = [f"{len(values) - len(notes)} of {len(values)} set and checked on the page."]
        for number, note in notes.items():
            label = self._entries.get(number, {}).get("label", "") if isinstance(number, int) else ""
            lines.append(f"NOT SET {number} {label}: {note}")
        done = [self._entries[n] for n in wanted if n not in notes and n in self._entries]
        # Which box got what, in the page's words, so that a value in the wrong box can be seen.
        lines += self._list(sorted(done, key=lambda entry: entry["n"]), _short)
        self._filled = {n for n in self._filled | {entry["n"] for entry in done} if n not in wanted or (n in self._entries and self._entries[n]["value"] not in ("", [], False))}
        self._save()
        lines += self._wiped(wanted)
        # Said as good news: an agent reading "now shows" takes the page's own formatting for a mistake and redoes the form.
        restyled = []
        for number, item in wanted.items():
            entry = self._entries.get(number)
            if number not in notes and entry and entry["kind"] == "text" and entry["value"].casefold() != str(item["want"]).casefold() and not entry.get("date"):
                restyled.append(f'{number} "{entry["value"]}"')
        if restyled:
            lines.append("Correct, in the page's own format: " + ", ".join(restyled))
        # An agent's own review asks whether anything else was touched, and cannot see that for itself.
        moved = [entry for number, entry in self._entries.items() if number in old and number not in wanted and entry["value"] != old[number]]
        gone = [number for number in old if number not in self._entries and number not in wanted]
        if moved:
            lines += ["The page also changed these other fields:", *self._list(moved)]
        if gone:
            lines.append("No longer on the page: " + ", ".join(map(str, gone)))
        if not moved and not gone:
            lines.append("No other field that was on the page changed.")
        lines += [f'The page said: "{text}"' for text in dict.fromkeys(said)]
        new = [entry for number, entry in self._entries.items() if number not in before and number not in wanted and not entry["disabled"]]
        if new:
            lines += ["Now available:", *self._list(new)]
        return "\n".join(lines)

    def _settle(self, tab, items: list[dict]) -> tuple[dict, dict]:
        """Fill, and fill again if the page reloads or wipes something, until it holds."""
        status: dict = {}
        last = None
        for _ in range(ROUNDS):
            tab.wait_loaded()
            try:
                result = tab.run(f"{PAGE}.fill({json.dumps(items)})")
            except PageGone:
                continue
            status.update(result["status"])
            # Done when two passes in a row agree and nothing reloaded.
            if not result["reload"] and result["status"] == last:
                break
            last = None if result["reload"] else result["status"]
        return status, self._scan(tab)
