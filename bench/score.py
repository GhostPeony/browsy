"""Compare a form's final state with the known answers."""

import json

# Every named control on the page and its same-site frames. Checkboxes sharing a name are keyed name=value.
SNAPSHOT = """(() => { const out = {};
  (function walk(w) { try {
    const all = [...w.document.querySelectorAll('input,select,textarea')].filter(e => e.name && !/^(submit|button|reset|image|hidden)$/.test(e.type));
    for (const e of all) {
      if (e.type === 'radio') { if (e.checked) out[e.name] = e.value; else out[e.name] ??= ''; }
      else if (e.type === 'checkbox') out[all.filter(o => o.name === e.name && o.type === 'checkbox').length > 1 ? `${e.name}=${e.value}` : e.name] = e.checked;
      else if (e.multiple && e.selectedOptions) out[e.name] = [...e.selectedOptions].map(o => o.value);
      else out[e.name] = e.value;
    }
    for (let i = 0; i < w.frames.length; i++) walk(w.frames[i]);
  } catch {} })(window);
  return out; })()"""


def _same(a, b) -> bool:
    def norm(v):
        return " ".join(v.split()).rstrip(".") if isinstance(v, str) else v
    return norm(a) == norm(b)


def score(expect: dict, before: dict, after: dict) -> dict:
    """missed: left as it was or blank. wrong: a different value. touched: changed a field that should stay as it was."""
    result = {"fields": len(expect), "correct": 0, "missed": {}, "wrong": {}, "touched": {}}
    for name, want in expect.items():
        got = after.get(name)
        if _same(got, want):
            result["correct"] += 1
        elif got in ("", None, []) or _same(got, before.get(name)):
            result["missed"][name] = want
        else:
            result["wrong"][name] = got
    for name, got in after.items():
        # A field that only appeared later counts as blank to begin with.
        if name not in expect and not _same(got, before.get(name, got if got in (False, None, []) else "")):
            result["touched"][name] = got
    result["perfect"] = result["correct"] == len(expect) and not result["touched"]
    return result


# Puts the known answers in by field name, using ordinary page events. Checks that a form can be solved.
SOLVE = """(async want => { let left = 0; const same = (a, b) => String(a) === String(b);
  const wins = []; (function walk(w) { try { w.document.body; wins.push(w); for (let i = 0; i < w.frames.length; i++) walk(w.frames[i]); } catch {} })(window);
  for (const [key, value] of Object.entries(want)) for (const w of wins) {
    const fire = (e, ...t) => t.forEach(x => e.dispatchEvent(new w.Event(x, { bubbles: true })));
    let es = [...w.document.getElementsByName(key)].filter(e => 'value' in e && e.type !== 'hidden');
    if (!es.length) { const i = key.lastIndexOf('='); es = [...w.document.getElementsByName(key.slice(0, i))].filter(e => e.type === 'checkbox' && e.value === key.slice(i + 1)); }
    if (!es.length) continue;
    const e = es[0].type === 'radio' ? es.find(x => x.value === value) : es[0];
    if (!e) { left++; continue; }
    if (e.type === 'radio' || e.type === 'checkbox') { if (e.checked !== (value === true || e.type === 'radio')) { left++; e.click(); } }
    else if (!same(e.value, value)) { left++; e.focus(); e.value = value; fire(e, 'input', 'keyup', 'change'); e.blur(); }
    await new Promise(r => setTimeout(r, 15));
  }
  return left; })(%s)"""


def solve_script(expect: dict) -> str:
    return SOLVE % json.dumps(expect)
