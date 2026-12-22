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

  // Visible text, joined into runs that sit together on one line.
  function textRuns(doc) {
    const runs = [], range = doc.createRange();
    let run = null;
    const walk = node => {
      for (const n of node.childNodes) {
        if (n.nodeType === 3) {
          if (!n.data.trim()) continue;
          range.selectNodeContents(n);
          const r = range.getBoundingClientRect(), el = n.parentElement;
          if (r.width < 1 || !shown(el)) continue;
          const block = el.closest(BLOCK) || doc.body;
          if (run && run.block === block && r.top < run.bottom - 3 && r.bottom > run.top + 3) {
            run.text += " " + n.data; run.els.push(el);
            run.left = Math.min(run.left, r.left); run.right = Math.max(run.right, r.right);
            run.top = Math.min(run.top, r.top); run.bottom = Math.max(run.bottom, r.bottom);
          } else {
            run = { text: n.data, block, els: [el], left: r.left, right: r.right, top: r.top, bottom: r.bottom };
            runs.push(run);
          }
        } else if (n.nodeType === 1) {
          if (n.matches("script,style,noscript,option,template")) continue;
          if (n.matches(CONTROL)) { run = null; continue; }
          if (n.tagName === "BR") { run = null; continue; }
          walk(n);
        }
      }
    };
    walk(doc.body);
    for (const r of runs) r.text = clean(r.text);
    return runs.filter(r => r.text);
  }

  function readDoc(d) {
    const { doc } = d;
    if (!doc.body) return [];
    const runs = textRuns(doc), words = runs.filter(r => wordy(r.text));
    const all = controls(d).filter(c => usable(c.e));
    for (const c of all) {
      const r = c.e.getBoundingClientRect();
      Object.assign(c, { left: r.left, right: r.right, top: r.top, bottom: r.bottom, mid: (r.top + r.bottom) / 2,
        block: c.e.closest(BLOCK) || doc.body, button: BUTTON.test(c.e.type) || c.e.tagName === "BUTTON" });
    }
    const fields = all.filter(c => !c.button), used = new Set();
    const sameLine = (a, b) => a.top < b.bottom - 2 && a.bottom > b.top + 2;
    const between = (a, b, skip) => fields.some(o => !skip.includes(o) && sameLine(o, b) && o.left >= a.right - 4 && o.right <= b.left + 4);

    // Boxes in one cell with only punctuation between them are parts of one value.
    const groups = [];
    for (const c of fields) {
      const g = groups.at(-1), p = g?.at(-1);
      const joined = p && [p, c].every(x => /^(text|tel|number|select-one)$/.test(x.e.type)) && p.block === c.block && sameLine(p, c) &&
        c.left - p.right < 60 && !words.some(w => w.left >= p.right - 4 && w.right <= c.left + 4 && sameLine(w, c)) &&
        !(c.e.labels?.length);
      if (joined) g.push(c); else groups.push([c]);
    }
    const partsOf = new Map(groups.flatMap(g => g.map(c => [c, g])));

    const own = c => {
      const by = c.e.getAttribute("aria-labelledby");
      const text = by ? by.split(/\s+/).map(id => doc.getElementById(id)?.textContent).join(" ")
        : [...(c.e.labels || [])].map(l => { const k = l.cloneNode(true); k.querySelectorAll(CONTROL).forEach(x => x.remove()); return k.textContent; }).join(" ");
      if (clean(text)) for (const r of runs) if ([...(c.e.labels || [])].some(l => r.els.some(x => l.contains(x)))) used.add(r);
      return clean(text) || clean(c.e.getAttribute("aria-label"));
    };
    const nearest = (list, dist) => list.reduce((m, r) => !m || dist(r) < dist(m) ? r : m, null);
    const leftOf = (c, g, bar = []) => nearest(words.filter(r => !bar.includes(r) && sameLine(r, c) && r.right <= g[0].left + 6 && !between(r, g[0], g)), r => g[0].left - r.right);
    const above = (c, bar = []) => {
      const table = c.e.closest("table");
      return nearest(words.filter(r => !bar.includes(r) && r.bottom <= c.top + 4 && r.left < c.right && r.right > c.left - 4 &&
        (c.top - r.bottom < 45 || (table && table.contains(r.block) && !r.block.contains(c.e) && r.block.closest("table") === table &&
          fields.some(o => o !== c && o.bottom <= c.top && o.top >= r.bottom - 4 && o.left < c.right && o.right > c.left)))), r => c.top - r.bottom);
    };
    const rightOf = (c, gap) => nearest(words.filter(r => sameLine(r, c) && r.left >= c.right - 4 && r.left - c.right < gap &&
      !fields.some(o => o !== c && sameLine(o, c) && o.left >= c.right - 4 && o.right <= r.left + 4)), r => r.left);
    const leads = r => fields.some(o => sameLine(o, r) && o.left >= r.right - 4 && o.left - r.right < 60);

    // Text beside a radio or checkbox. Decide per line whether it sits on the left or right.
    const optionText = new Map(), taken = new Set();
    const checks = fields.filter(c => isCheck(c.e));
    for (const c of checks) {
      if (optionText.has(c)) continue;
      const row = checks.filter(o => o.block === c.block && sameLine(o, c)).sort((a, b) => a.left - b.left);
      const last = row.at(-1), first = row[0];
      const onLeft = !rightOf(last, 40) && words.some(r => sameLine(r, first) && r.right <= first.left + 4 && first.left - r.right < 60);
      for (const o of row) {
        const run = onLeft ? nearest(words.filter(r => sameLine(r, o) && r.right <= o.left + 4), r => o.left - r.right) : rightOf(o, 40);
        const text = own(o);
        if (run && !text) used.add(run);
        optionText.set(o, { text: text || run?.text || clean(o.e.title) || (o.e.value === "on" ? "" : o.e.value), run });
        if (run) taken.add(run);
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
        const bar = set.map(o => optionText.get(o).run).filter(Boolean);
        const legend = e.closest("fieldset")?.querySelector("legend");
        const group = e.closest("[role=radiogroup],[role=group]")?.getAttribute("aria-label");
        const q = leftOf(c, [c], bar) || above(c, bar);
        const label = clean(group) || (q && (sameLine(q, c) || !legend) ? q.text : clean(legend?.textContent)) || "";
        if (q && label === q.text) used.add(q);
        entries.push({ c, kind: e.type === "radio" ? "one" : set.length > 1 ? "any" : "check", label,
          options: set.map(o => optionText.get(o).text), sigs: set.map(o => all.find(a => a === o).sig),
          value: e.type === "radio" ? set.filter(o => o.e.checked).map(o => optionText.get(o).text)[0] || "" :
            set.length > 1 ? set.filter(o => o.e.checked).map(o => optionText.get(o).text) : e.checked,
          disabled: set.every(o => o.e.matches(":disabled")) });
        continue;
      }
      const g = partsOf.get(c), mine = own(c);
      let run = null, hint = null;
      if (!mine) {
        const bar = [...taken], title = clean(e.title);
        // On a line like "[___] First [___] Last" the labels come after the boxes.
        const line = fields.filter(o => !isCheck(o.e) && o.block === c.block && sameLine(o, c)).sort((a, b) => a.left - b.left);
        const after = g.length === 1 && !leftOf(line[0], [line[0]], bar) && line.every(o => rightOf(o, 30));
        const r = rightOf(g.at(-1), 30);
        if (after) run = r;
        else {
          run = leftOf(c, g, bar) || (title ? null : above(c, bar) || (g.length > 1 && above(g[0], bar)));
          if (r && !leads(r) && !bar.includes(r)) hint = r;
        }
        if (run) used.add(run);
        if (hint) used.add(hint);
      }
      entries.push({ c, kind: e.tagName === "SELECT" ? (e.multiple ? "many" : "choose") : e.type === "password" || e.type === "file" ? e.type : "text",
        label: mine || run?.text || clean(e.title) || clean(e.placeholder) || hint?.text || "",
        hint: run && hint ? hint.text : mine || run ? clean(e.placeholder) : "", name: e.name || e.id, sigs: [c.sig],
        part: g.length > 1 ? [g.indexOf(c) + 1, g.length] : null, max: e.maxLength > 0 ? e.maxLength : null, long: e.tagName === "TEXTAREA",
        options: e.tagName === "SELECT" ? [...e.options].map(o => clean(o.text)) : null,
        value: e.tagName === "SELECT" ? (e.multiple ? [...e.selectedOptions].map(o => clean(o.text)) : clean(e.selectedOptions[0]?.text)) : e.value,
        disabled: e.matches(":disabled"), readonly: !!e.readOnly, required: e.required });
    }

    // Headings are text that isn't a label, in a block with no fields of its own.
    const heads = words.filter(r => {
      if (used.has(r) || r.text.length > 90 || r.block.querySelector(CONTROL)) return false;
      if (r.block.matches("h1,h2,h3,h4,h5,h6,legend,caption")) return true;
      const s = getComputedStyle(r.els[0]), bold = +s.fontWeight >= 600 || parseFloat(s.fontSize) >= 18;
      const row = r.block.closest("tr");
      return (r.block.matches("td,th") && r.block.colSpan > 1 && (bold || !row?.querySelector(CONTROL))) || (bold && !row?.querySelector(CONTROL));
    });
    for (const en of entries) {
      const x = (en.c.left + en.c.right) / 2;
      const h = nearest(heads.filter(r => { const b = r.block.getBoundingClientRect(); return r.bottom <= en.c.top + 6 && b.left <= x && b.right >= x; }), r => en.c.top - r.bottom);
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
          const want = String(it.want);
          if (e.readOnly) { status[it.n] = "read-only"; continue; }
          if (e.maxLength > 0 && want.length > e.maxLength) { status[it.n] = `too long, max ${e.maxLength}`; continue; }
          const right = () => e.value === want || (plain(want) && plain(e.value) === plain(want));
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
