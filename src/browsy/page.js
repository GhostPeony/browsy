// Runs inside the open page. Reads its forms as plain entries, and fills them.
// Evaluated as an expression that returns {read, fill}.
(() => {
  const CONTROL = "input:not([type=hidden]),select,textarea,button";
  const BUTTON = /^(submit|button|reset|image)$/;
  const BLOCK = "td,th,p,div,li,dt,dd,legend,caption,h1,h2,h3,h4,h5,h6,fieldset,form,table,center,body";
  const clean = s => (s || "").replace(/[\s\u00a0]+/g, " ").trim();
  const plain = s => clean(s).toLowerCase().replace(/[^a-z0-9]+/g, "");
  const wordy = s => /[\p{L}\d]/u.test(s) && !/^\d{1,2}[.)]?$/.test(s);
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const isCheck = e => e.type === "radio" || e.type === "checkbox";

  // Every document we can reach: the page, plus frames from the same site.
  function docs(win = window, path = "") {
    const out = [{ win, doc: win.document, path }];
    let blocked = 0;
    for (let i = 0; i < win.frames.length; i++) {
      try {
        win.frames[i].document.body;
        const inner = docs(win.frames[i], `${path}${i}/`);
        out.push(...inner.list);
        blocked += inner.blocked;
      } catch { blocked++; }
    }
    return { list: out, blocked };
  }

  function shown(e) {
    const r = e.getBoundingClientRect(), w = e.ownerDocument.defaultView;
    return r.width > 1 && r.height > 1 && r.right + w.scrollX > 0 && r.bottom + w.scrollY > 0 &&
      e.checkVisibility({ visibilityProperty: true, opacityProperty: true });
  }
  const usable = e => shown(e) || (isCheck(e) && [...(e.labels || [])].some(shown));

  // Name each control so it can be found again after the page reloads.
  function controls({ doc, path }) {
    const seen = {}, out = [];
    for (const e of doc.querySelectorAll(CONTROL)) {
      const base = `${path}|${e.name || e.id || e.tagName}|${e.type}${isCheck(e) ? "|" + e.value : ""}`;
      seen[base] = (seen[base] || 0) + 1;
      out.push({ e, sig: `${base}|${seen[base]}` });
    }
    return out;
  }

  // Walk the page in order. Returns text runs that sit together on one line, and the order of
  // runs, controls and line breaks. Wide gaps ("No &nbsp; Report #") separate two pieces of text.
  function layout(doc) {
    const runs = [], order = [], range = doc.createRange();
    let run = null;
    const add = (el, block, text, r) => {
      if (run && run.block === block && r.top < run.bottom - 3 && r.bottom > run.top + 3) {
        run.pieces.push(text); run.els.push(el);
        run.left = Math.min(run.left, r.left); run.right = Math.max(run.right, r.right);
        run.top = Math.min(run.top, r.top); run.bottom = Math.max(run.bottom, r.bottom);
      } else {
        run = { pieces: [text], block, els: [el], left: r.left, right: r.right, top: r.top, bottom: r.bottom };
        runs.push(run); order.push(run);
      }
    };
    const walk = node => {
      for (const n of node.childNodes) {
        if (n.nodeType === 3) {
          const el = n.parentElement;
          if (!n.data.trim()) { if (/\u00a0\s|\s\u00a0/.test(n.data)) run = null; else if (run) run.pieces.push(" "); continue; }
          if (!shown(el)) continue;
          const block = el.closest(BLOCK) || doc.body;
          let at = 0;
          for (const piece of n.data.split(/(\s*\u00a0\s+|\s+\u00a0\s*)/)) {
            if (piece.trim()) {
              range.setStart(n, at); range.setEnd(n, at + piece.length);
              // A long text wraps over several lines; its last line is what sits beside a control.
              const rects = [...range.getClientRects()].filter(r => r.width > 1);
              if (rects.length) add(el, block, piece, { left: Math.min(...rects.map(r => r.left)), right: rects.at(-1).right, top: rects[0].top, bottom: rects.at(-1).bottom });
            } else if (piece) run = null;
            at += piece.length;
          }
        } else if (n.nodeType === 1) {
          if (n.matches("script,style,noscript,option,template")) continue;
          if (n.matches(CONTROL)) { run = null; order.push(n); continue; }
          if (n.tagName === "BR") { run = null; order.push("break"); continue; }
          walk(n);
        }
      }
    };
    walk(doc.body);
    for (const r of runs) {
      // A row of links is navigation, not a label. Keep only what isn't a link.
      const text = r.pieces.filter(p => p !== " ");
      const linked = r.els.map(e => e.closest("a[href]"));
      r.text = clean(new Set(linked.filter(Boolean)).size > 2 ? text.filter((_, i) => !linked[i]).join(" ").replace(/^[\s|:>•·-]+/, "") : r.pieces.join(""));
    }
    return { runs: runs.filter(r => r.text), order };
  }

  function readDoc(d) {
    const { doc } = d;
    if (!doc.body) return [];
    const { runs, order } = layout(doc), words = runs.filter(r => wordy(r.text));
    const all = controls(d).filter(c => usable(c.e));
    for (const c of all) {
      const r = c.e.getBoundingClientRect();
      Object.assign(c, { left: r.left, right: r.right, top: r.top, bottom: r.bottom, at: order.indexOf(c.e),
        block: c.e.closest(BLOCK) || doc.body, button: BUTTON.test(c.e.type) || c.e.tagName === "BUTTON" });
    }
    const fields = all.filter(c => !c.button), used = new Set();
    const sameLine = (a, b) => a.top < b.bottom - 2 && a.bottom > b.top + 2;
    const nearest = (list, dist) => list.reduce((m, r) => !m || dist(r) < dist(m) ? r : m, null);
    const between = (a, b, skip) => fields.some(o => !skip.includes(o) && sameLine(o, b) && o.left >= a.right - 4 && o.right <= b.left + 4);

    // Boxes with only punctuation between them are parts of one value, even if one wraps to the next line.
    const groups = [];
    for (const c of fields) {
      const g = groups.at(-1), p = g?.at(-1);
      const joined = p && p.e.tagName === c.e.tagName && [p, c].every(x => /^(text|tel|number|select-one)$/.test(x.e.type) && !x.e.labels?.length) &&
        p.block === c.block && !order.slice(p.at + 1, c.at).some(x => x === "break" || (x.text && wordy(x.text)));
      if (joined) g.push(c); else groups.push([c]);
    }
    const partsOf = new Map(groups.flatMap(g => g.map(c => [c, g])));

    // A label can run over several lines. Take all of it, and remember that it has been used.
    const whole = (r, bar = []) => {
      if (!r) return "";
      let set = [r];
      if (!r.block.querySelector(CONTROL)) set = runs.filter(x => x.block === r.block);
      else for (let i = order.indexOf(r) - 1; i >= 0; i--) {
        const x = order[i];
        if (x === "break") continue;
        if (!x.text || x.block !== r.block || x.bottom > set[0].top + 3 || bar.includes(x)) break;
        set.unshift(x);
      }
      const text = set.map(x => x.text).join(" ");
      if (text.length > 140) set = [r];
      set.forEach(x => used.add(x));
      return text.length > 140 ? r.text : text;
    };
    const own = c => {
      const by = c.e.getAttribute("aria-labelledby"), labels = [...(c.e.labels || [])];
      const text = clean(by ? by.split(/\s+/).map(id => doc.getElementById(id)?.textContent).join(" ")
        : labels.map(l => { const k = l.cloneNode(true); k.querySelectorAll(CONTROL).forEach(x => x.remove()); return k.textContent; }).join(" "));
      if (text) for (const r of runs) if (labels.some(l => r.els.some(x => l.contains(x)))) used.add(r);
      return text || clean(c.e.getAttribute("aria-label"));
    };
    // Text in a neighbouring cell only labels this control if that cell isn't a whole form of its own (a sidebar isn't a label).
    const neighbour = (r, c) => {
      let cell = c.e;
      while (cell.parentElement && !cell.parentElement.contains(r.block)) cell = cell.parentElement;
      if (cell === c.e || r.block.contains(c.e)) return true;
      const inside = fields.filter(o => cell.contains(o.e));
      return inside.every(o => sameLine(o, c) || isCheck(o.e)) || !words.some(w => cell.contains(w.block));
    };
    const leftOf = (c, g, bar = []) => {
      const box = { left: g[0].left, top: Math.min(...g.map(o => o.top)), bottom: Math.max(...g.map(o => o.bottom)) };
      return nearest(words.filter(r => !bar.includes(r) && sameLine(r, box) && r.right <= box.left + 6 && neighbour(r, c) && !between(r, box, g)), r => box.left - r.right);
    };
    const above = (c, bar = []) => {
      const table = c.e.closest("table");
      const column = r => table && r.block.closest("table") === table && !r.block.contains(c.e) &&
        fields.some(o => o !== c && o.bottom <= c.top + 4 && o.top >= r.bottom - 4 && o.left < c.right && o.right > c.left);
      return nearest(words.filter(r => !bar.includes(r) && !leads(r) && r.bottom <= c.top + 4 && r.left < c.right && r.right > c.left - 4 &&
        (c.top - r.bottom < 45 || column(r))), r => c.top - r.bottom);
    };
    const rightOf = (c, gap) => nearest(words.filter(r => sameLine(r, c) && r.left >= c.right - 4 && r.left - c.right < gap &&
      !fields.some(o => o !== c && sameLine(o, c) && o.left >= c.right - 4 && o.right <= r.left + 4)), r => r.left);
    // Does this text sit just before another control on its line? Then it belongs to that one.
    const leads = r => fields.some(o => sameLine(o, r) && o.left >= r.right - 4 && !words.some(w => w !== r && sameLine(w, r) && w.left >= r.right - 4 && w.right <= o.left + 4));

    // Text beside a radio or checkbox. Decide per line whether it sits on the left or right.
    const optionText = new Map(), taken = new Set();
    const checks = fields.filter(c => isCheck(c.e));
    for (const c of checks) {
      if (optionText.has(c)) continue;
      const row = checks.filter(o => o === c || o.block === c.block && sameLine(o, c)).sort((a, b) => a.left - b.left);
      const last = row.at(-1), first = row[0], after = order[last.at + 1];
      const wrapped = after?.text && after.block === last.block ? after : null;
      const onLeft = !rightOf(last, 40) && !wrapped && words.some(r => sameLine(r, first) && r.right <= first.left + 4 && first.left - r.right < 60);
      for (const o of row) {
        const run = onLeft ? nearest(words.filter(r => sameLine(r, o) && r.right <= o.left + 4), r => o.left - r.right) : rightOf(o, 40) || (o === last ? wrapped : null);
        const text = own(o);
        if (run) { taken.add(run); used.add(run); }
        optionText.set(o, { text: text || run?.text || clean(o.e.title) || (/[a-z]{2}/i.test(o.e.value) && o.e.value !== "on" ? o.e.value : ""), run });
      }
    }

    const entries = [], done = new Set();
    for (const c of fields) {
      if (done.has(c)) continue;
      const e = c.e;
      if (isCheck(e)) {
        const set = checks.filter(o => !done.has(o) && o.e.type === e.type && o.e.form === e.form &&
          (e.type === "radio" ? o.e.name === e.name : o === c || (o.e.name && o.e.name === e.name) || o.block === c.block));
        set.forEach(o => done.add(o));
        const bar = [...taken], named = e.type === "checkbox" && set.length === 1 && optionText.get(c).text;
        const legend = e.closest("fieldset")?.querySelector("legend");
        const group = clean(e.closest("[role=radiogroup],[role=group]")?.getAttribute("aria-label"));
        const beside = leftOf(c, [c], bar), q = beside || (named ? null : above(c, bar));
        const label = group || (legend && !beside ? clean(legend.textContent) : whole(q, bar));
        entries.push({ c, kind: e.type === "radio" ? "one" : set.length > 1 ? "any" : "check", label,
          options: set.map(o => optionText.get(o).text), sigs: set.map(o => all.find(a => a === o).sig),
          value: e.type === "radio" ? set.filter(o => o.e.checked).map(o => optionText.get(o).text)[0] || "" :
            set.length > 1 ? set.filter(o => o.e.checked).map(o => optionText.get(o).text) : e.checked,
          disabled: set.every(o => o.e.matches(":disabled")) });
        continue;
      }
      const g = partsOf.get(c), mine = own(c), bar = [...taken];
      const tip = clean(e.placeholder) || clean(e.title);
      let run = null, hint = null;
      if (!mine) {
        // On a line like "[___] First [___] Last" the labels come after the boxes.
        const line = fields.filter(o => !isCheck(o.e) && o.block === c.block && sameLine(o, c)).sort((a, b) => a.left - b.left);
        const after = g.length === 1 && !leftOf(line[0], [line[0]], bar) && line.every(o => rightOf(o, 30));
        const r = rightOf(g.at(-1), 30);
        if (after) run = r;
        else {
          run = leftOf(g[0], g, bar) || (tip && g.length === 1 ? null : above(g[0], bar));
          if (r && !leads(r) && !bar.includes(r)) hint = r;
        }
        if (hint) used.add(hint);
      }
      let label = mine || whole(run, bar);
      // A paragraph is a poor name for a box that also has a short one inside it.
      const wordless = label.length > 90 && tip.length < 60 && wordy(tip) ? label : "";
      if (wordless) label = tip;
      entries.push({ c, kind: e.tagName === "SELECT" ? (e.multiple ? "many" : "choose") : e.type === "password" || e.type === "file" ? e.type : "text",
        label: label || tip || hint?.text || "", hint: [wordless ? wordless.slice(0, 80).trim() + "\u2026" : label && tip !== label ? tip : "", (label || tip) && hint ? hint.text : "", e.type === "date" ? "YYYY-MM-DD" : ""].filter(Boolean).join(", "), name: e.name || e.id, sigs: [c.sig],
        part: g.length > 1 && !g.every(o => o.e.placeholder || o.e.title) ? [g.indexOf(c) + 1, g.length] : null, max: e.maxLength > 0 ? e.maxLength : null, long: e.tagName === "TEXTAREA",
        options: e.tagName === "SELECT" ? [...e.options].map(o => clean(o.text)) : null,
        value: e.tagName === "SELECT" ? (e.multiple ? [...e.selectedOptions].map(o => clean(o.text)) : clean(e.selectedOptions[0]?.text)) : e.value,
        date: e.type === "date", disabled: e.matches(":disabled"), readonly: !!e.readOnly, required: e.required });
    }

    // Headings are text that isn't a label, in a block with no fields of its own.
    const heads = words.filter(r => {
      if (used.has(r) || r.text.length > 90 || r.block.querySelector(CONTROL)) return false;
      if (r.block.matches("h1,h2,h3,h4,h5,h6,legend,caption")) return true;
      const s = getComputedStyle(r.els[0]), bold = +s.fontWeight >= 600 || parseFloat(s.fontSize) >= 18;
      const row = r.block.closest("tr");
      return (r.block.matches("td,th") && r.block.colSpan > 1 && (bold || !row?.querySelector(CONTROL))) || (bold && !row?.querySelector(CONTROL));
    });
    // A heading covers the part of the page it opens: the smallest container that also holds fields.
    // Inside a table it only covers its own columns.
    for (const h of heads) {
      h.scope = h.block;
      while (h.scope.parentElement && !h.scope.querySelector("input:not([type=hidden]),select,textarea")) h.scope = h.scope.parentElement;
    }
    const inTable = r => r.block.closest("table") && r.scope.closest("table") === r.block.closest("table");
    for (const en of entries) {
      const x = (en.c.left + en.c.right) / 2;
      const above = heads.filter(r => { const b = r.block.getBoundingClientRect(); return r.scope.contains(en.c.e) && r.bottom <= en.c.top + 6 && (!inTable(r) || (b.left <= x && b.right >= x)); });
      // The innermost container wins. Text from outside it that sits lower down is beside the form, not above it.
      const h = nearest(above.filter(r => !above.some(o => o.scope !== r.scope && r.scope.contains(o.scope))), r => en.c.top - r.bottom);
      en.section = h ? h.text : "";
      delete en.c;
    }
    const buttons = all.filter(c => c.button).map(c => clean(c.e.innerText || c.e.value || c.e.alt || c.e.title)).filter(Boolean);
    return { entries, buttons };
  }

  function read() {
    const { list, blocked } = docs();
    const parts = list.map(readDoc).filter(p => p.entries);
    return { url: location.href, title: document.title, blocked, entries: parts.flatMap(p => p.entries), buttons: parts.flatMap(p => p.buttons) };
  }

  // A calendar box only takes 1991-08-14, whatever it shows. Accept a date as people write it.
  // 03/04/2027 is read in the browser's own order, the same way the box shows it.
  function isoDate(text) {
    const s = clean(text), two = n => String(n).padStart(2, "0");
    let y, m, d, p = s.match(/^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})$/);
    if (p) [, y, m, d] = p.map(Number);
    else if ((p = s.match(/^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$/))) {
      const dayFirst = new Intl.DateTimeFormat(navigator.language).formatToParts(new Date(2027, 0, 31)).find(x => /day|month/.test(x.type)).type === "day";
      [m, d, y] = p.slice(1).map(Number);
      if (m > 12 || (dayFirst && d <= 12)) [m, d] = [d, m];
    } else if (/[a-z]{3}/i.test(s) && /\b\d{4}\b/.test(s) && /\b\d{1,2}(st|nd|rd|th)?\b/i.test(s)) {
      const t = new Date(s.replace(/(\d)(st|nd|rd|th)\b/i, "$1"));
      if (!isNaN(t)) [y, m, d] = [t.getFullYear(), t.getMonth() + 1, t.getDate()];
    }
    const t = new Date(y, m - 1, d);
    return y && t.getMonth() === m - 1 && t.getDate() === d ? `${y}-${two(m)}-${two(d)}` : null;
  }

  // One option from what the model wrote: exact first, then looser, never a guess between two.
  function pick(texts, values, want) {
    const w = clean(String(want));
    const tests = [
      i => texts[i] === w, i => values[i] === w, i => texts[i].toLowerCase() === w.toLowerCase(),
      i => plain(w) && plain(texts[i]) === plain(w), i => /^\d+$/.test(w) && /^\d+$/.test(texts[i]) && +texts[i] === +w,
      i => plain(w).length > 1 && plain(texts[i]).startsWith(plain(w)), i => plain(w).length > 2 && plain(texts[i]).includes(plain(w)),
    ];
    for (const t of tests) {
      const hit = texts.map((_, i) => i).filter(t);
      if (hit.length === 1) return hit[0];
      if (hit.length > 1 && new Set(hit.map(i => texts[i])).size === 1) return hit[0];
      if (hit.length > 1) return -1;
    }
    return -1;
  }

  const setValue = (e, v) => {
    const proto = { SELECT: "HTMLSelectElement", TEXTAREA: "HTMLTextAreaElement" }[e.tagName] || "HTMLInputElement";
    Object.getOwnPropertyDescriptor(e.ownerDocument.defaultView[proto].prototype, "value").set.call(e, v);
  };
  const fire = (e, ...types) => types.forEach(t => e.dispatchEvent(new (e.ownerDocument.defaultView.Event)(t, { bubbles: true })));

  // Fill every item that isn't right yet. Stops early if a choice makes the page reload.
  async function fill(items) {
    const status = {};
    let leaving = null;
    const watch = docs().list.map(d => d.win);
    const gone = ev => { leaving = ev.currentTarget; };
    watch.forEach(w => w.addEventListener("beforeunload", gone));
    const find = sig => { for (const d of docs().list) { const c = controls(d).find(c => c.sig === sig); if (c) return c.e; } return null; };
    // Wait out a reload. If this page itself is going, the script ends here with it.
    const settle = async () => {
      await sleep(25);
      if (!leaving) return false;
      const old = leaving.document;
      for (let i = 0; i < 150; i++) { await sleep(20); try { if (leaving.document !== old) break; } catch { break; } }
      return true;
    };
    try {
      for (const it of items) {
        const els = it.sigs.map(find);
        if (els.some(e => !e)) { status[it.n] = "missing"; continue; }
        if (els.every(e => e.matches(":disabled"))) { status[it.n] = "disabled"; continue; }
        if (!els.some(usable)) { status[it.n] = "hidden"; continue; }
        const e = els[0];
        if (["one", "any", "check"].includes(it.kind)) {
          let want;
          if (it.kind === "check") want = [[true, "true", "yes", "on", "checked"].includes(typeof it.want === "string" ? it.want.toLowerCase() : it.want)];
          else {
            const asked = (Array.isArray(it.want) ? it.want : it.want === "" || it.want === false ? [] : [it.want]);
            const hits = asked.map(w => pick(it.options, els.map(x => x.value), w));
            if (hits.includes(-1) || (it.kind === "one" && hits.length !== 1)) { status[it.n] = "no such option"; continue; }
            want = els.map((_, i) => hits.includes(i));
          }
          for (let i = 0; i < els.length; i++) {
            if (it.kind === "one" && !want[i]) continue;
            if (els[i].checked !== want[i]) { els[i].click(); if (await settle()) return { status, reload: true }; }
          }
          status[it.n] = els.every((x, i) => (it.kind === "one" && !want[i]) || x.checked === want[i]) ? "ok" : "didn't stick";
        } else if (e.tagName === "SELECT") {
          const asked = Array.isArray(it.want) ? it.want : [it.want], texts = [...e.options].map(o => clean(o.text));
          const hits = asked.map(w => pick(texts, [...e.options].map(o => o.value), w));
          if (hits.includes(-1)) { status[it.n] = "no such option"; continue; }
          const right = () => e.multiple ? [...e.options].every((o, i) => o.selected === hits.includes(i)) : texts[e.selectedIndex] === texts[hits[0]];
          if (!right()) {
            e.focus();
            if (e.multiple) [...e.options].forEach((o, i) => { o.selected = hits.includes(i); }); else e.selectedIndex = hits[0];
            fire(e, "input", "change", "blur");
            if (await settle()) return { status, reload: true };
          }
          status[it.n] = right() ? "ok" : "didn't stick";
        } else {
          let want = String(it.want);
          if (e.type === "date" && want) {
            want = isoDate(want);
            if (!want) { status[it.n] = "not a date, write it as YYYY-MM-DD"; continue; }
          }
          const limit = e.maxLength > 0 ? e.maxLength : Infinity;
          // "T." in a one-letter box, or a dashed phone number in a box sized for its digits.
          if (want.length > limit) want = /^[\d\s()./-]{8,}$/.test(want) ? want.replace(/\D/g, "") : want.replace(/[.\s]+$/, "");
          if (e.readOnly) { status[it.n] = "read-only"; continue; }
          if (want.length > limit) { status[it.n] = `too long, max ${limit}`; continue; }
          const amount = s => /^\$?\s*[\d,]*\.?\d+$/.test(s.trim()) ? +s.replace(/[$,\s]/g, "") : NaN;
          const right = () => e.value === want || (plain(want) && plain(e.value) === plain(want)) ||
            (!/^0\d/.test(want) && amount(e.value) === amount(want));
          if (!right()) {
            const Key = e.ownerDocument.defaultView.KeyboardEvent;
            e.focus(); setValue(e, want); fire(e, "input");
            e.dispatchEvent(new Key("keyup", { bubbles: true })); fire(e, "change"); e.blur();
            if (e.onchange && await settle()) return { status, reload: true };
          }
          status[it.n] = right() ? "ok" : "didn't stick";
        }
      }
      return { status, reload: await settle() };
    } finally { watch.forEach(w => { try { w.removeEventListener("beforeunload", gone); } catch {} }); }
  }

  return { read, fill };
})()
