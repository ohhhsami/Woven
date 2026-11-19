/* Recorded steps for a pinned prototype frame.

   A frame on the canvas is pinned to one screen of a prototype. An address
   (path + hash) is enough for a screen that has its own page. It is not enough
   for a state the user reached by using the page: a dialog that is open, the
   third tab, a form with values typed in. Those are stored as the steps that
   lead there from a fresh load, and replayed on the live page before the frame
   is frozen for editing. The page's own code builds the state, so its data and
   logic are the real ones.

   record(win, seed) -> { steps(), scroll(), lastAt(), add(step), reset(), setSeed(list), stop() }
   replay(win, steps, opts) -> Promise<{ ok, done, total, failed }>
   settle(win) -> Promise, resolved when the page stops changing */
(function (root) {
  "use strict";
  const MAX_STEPS = 200;

  function cssEsc(win, s) {
    try { return win.CSS.escape(s); } catch { return String(s).replace(/[^a-zA-Z0-9_-]/g, "\\$&"); }
  }
  // Shortest address that survives a reload: an id, a stable test hook, or a
  // tag path with a position where siblings share a tag.
  function selectorFor(win, el) {
    const doc = win.document;
    const parts = [];
    let cur = el;
    while (cur && cur.nodeType === 1 && cur !== doc.body && cur !== doc.documentElement) {
      if (cur.id && doc.querySelectorAll("#" + cssEsc(win, cur.id)).length === 1) { parts.unshift("#" + cssEsc(win, cur.id)); break; }
      const hook = ["data-testid", "data-test", "data-id", "name"].find(a => cur.getAttribute(a));
      const tag = cur.tagName.toLowerCase();
      let part = tag;
      if (hook) part += "[" + hook + '="' + String(cur.getAttribute(hook)).replace(/["\\]/g, "\\$&") + '"]';
      const parent = cur.parentElement;
      if (parent) {
        const same = Array.from(parent.children).filter(c => c.tagName === cur.tagName);
        if (same.length > 1) part += ":nth-of-type(" + (same.indexOf(cur) + 1) + ")";
      }
      parts.unshift(part);
      cur = parent;
    }
    return parts.join(" > ") || "body";
  }
  const textOf = el => (el.textContent || "").replace(/\s+/g, " ").trim().slice(0, 40);
  const isToggle = el => el.tagName === "INPUT" && /^(checkbox|radio)$/i.test(el.type || "");

  function record(win, seed) {
    const doc = win.document;
    const steps = Array.isArray(seed) ? seed.slice() : [];
    let seeded = steps.length;
    let lastAt = 0;
    const push = step => {
      lastAt = Date.now();
      const last = steps[steps.length - 1];
      // Typing is one step per field: keep only the final value.
      if (step.t === "input" && last && last.t === "input" && last.sel === step.sel) { last.value = step.value; return; }
      if (steps.length < MAX_STEPS) steps.push(step);
    };
    const target = e => {
      const path = e.composedPath ? e.composedPath() : [];
      const t = path.find(n => n && n.nodeType === 1) || e.target;
      // A press inside a shadow tree is recorded on its host: the selector
      // must resolve from the document.
      let el = t;
      while (el && el.getRootNode && el.getRootNode() !== doc && el.getRootNode().host) el = el.getRootNode().host;
      return el && el.nodeType === 1 ? el : null;
    };
    let lastClick = null;
    const onClick = e => {
      if (!e.isTrusted) return;
      const el = target(e);
      if (!el || el === doc.body || el === doc.documentElement) return;
      // A press on a label also clicks its control. One press is one step:
      // replaying both would toggle a checkbox on and off again.
      const prev = lastClick;
      lastClick = { el, at: Date.now() };
      if (prev && prev.el !== el && lastClick.at - prev.at < 100 && el.labels
        && Array.from(el.labels).some(l => l === prev.el || l.contains(prev.el))) return;
      push({ t: "click", sel: selectorFor(win, el), text: textOf(el) });
    };
    const onInput = e => {
      if (!e.isTrusted) return;
      const el = target(e);
      if (!el || isToggle(el)) return;       // the click already toggles it
      if (el.tagName === "SELECT") return;   // recorded on change
      if (el.isContentEditable) { push({ t: "input", sel: selectorFor(win, el), value: el.innerHTML, rich: true }); return; }
      if (!("value" in el) || (el.type || "") === "password" || (el.type || "") === "file") return;
      push({ t: "input", sel: selectorFor(win, el), value: String(el.value) });
    };
    const onChange = e => {
      if (!e.isTrusted) return;
      const el = target(e);
      if (el && el.tagName === "SELECT") {
        push({ t: "select", sel: selectorFor(win, el), value: Array.from(el.selectedOptions).map(o => o.value) });
      }
    };
    const onKey = e => {
      if (!e.isTrusted || (e.key !== "Enter" && e.key !== "Escape")) return;
      const el = target(e);
      if (!el) return;
      // Enter on a button or link is already a click.
      if (e.key === "Enter" && /^(BUTTON|A|SUMMARY)$/.test(el.tagName)) return;
      if (e.key === "Enter" && el.tagName === "TEXTAREA") return;
      push({ t: "key", sel: selectorFor(win, el), key: e.key });
    };
    doc.addEventListener("click", onClick, true);
    doc.addEventListener("input", onInput, true);
    doc.addEventListener("change", onChange, true);
    doc.addEventListener("keydown", onKey, true);
    return {
      steps: () => steps.map(s => Object.assign({}, s)),
      lastAt: () => lastAt,
      // A press the editor made for the user (it is not a trusted event, so
      // the listeners above do not see it).
      add(step) { push(Object.assign({}, step)); },
      reset() { steps.length = 0; seeded = 0; },
      // Swap the steps the recording started from (a replay that stopped
      // early), keeping what the user did since.
      setSeed(list) { const next = Array.isArray(list) ? list : []; steps.splice(0, seeded, ...next); seeded = next.length; },
      scroll: () => ({ x: Math.round(win.scrollX || 0), y: Math.round(win.scrollY || 0) }),
      stop() {
        doc.removeEventListener("click", onClick, true);
        doc.removeEventListener("input", onInput, true);
        doc.removeEventListener("change", onChange, true);
        doc.removeEventListener("keydown", onKey, true);
      },
    };
  }

  const sleep = (win, ms) => new Promise(r => win.setTimeout(r, ms));
  async function waitFor(win, sel, timeout) {
    const until = Date.now() + timeout;
    for (;;) {
      let el = null;
      try { el = win.document.querySelector(sel); } catch { return null; }
      if (el) return el;
      if (Date.now() > until) return null;
      await sleep(win, 40);
    }
  }
  function setValue(win, el, value) {
    const proto = el.tagName === "TEXTAREA" ? win.HTMLTextAreaElement.prototype
      : el.tagName === "SELECT" ? win.HTMLSelectElement.prototype : win.HTMLInputElement.prototype;
    const desc = Object.getOwnPropertyDescriptor(proto, "value");
    // Frameworks that track the value (React) only see a write made through
    // the native setter.
    if (desc && desc.set) desc.set.call(el, value); else el.value = value;
  }
  function fire(win, el, type, Ctor, init) {
    try { el.dispatchEvent(new (win[Ctor] || win.Event)(type, Object.assign({ bubbles: true, cancelable: true, composed: true, view: win }, init || {}))); } catch {}
  }
  function runStep(win, el, step) {
    if (step.t === "click") {
      const r = el.getBoundingClientRect();
      const at = { clientX: r.left + r.width / 2, clientY: r.top + r.height / 2, button: 0 };
      fire(win, el, "pointerdown", "PointerEvent", at); fire(win, el, "mousedown", "MouseEvent", at);
      try { el.focus && el.focus({ preventScroll: true }); } catch {}
      fire(win, el, "pointerup", "PointerEvent", at); fire(win, el, "mouseup", "MouseEvent", at);
      el.click();
    } else if (step.t === "input") {
      try { el.focus && el.focus({ preventScroll: true }); } catch {}
      if (step.rich) el.innerHTML = step.value; else setValue(win, el, step.value);
      fire(win, el, "input", "InputEvent", { cancelable: false });
      fire(win, el, "change", "Event", { cancelable: false });
    } else if (step.t === "select") {
      const want = new Set(step.value || []);
      for (const o of el.options) o.selected = want.has(o.value);
      fire(win, el, "input", "Event", { cancelable: false });
      fire(win, el, "change", "Event", { cancelable: false });
    } else if (step.t === "key") {
      const init = { key: step.key, code: step.key, keyCode: step.key === "Enter" ? 13 : 27, which: step.key === "Enter" ? 13 : 27 };
      const ev = new win.KeyboardEvent("keydown", Object.assign({ bubbles: true, cancelable: true, composed: true, view: win }, init));
      const went = el.dispatchEvent(ev);
      fire(win, el, "keyup", "KeyboardEvent", init);
      // A made-up key press does not submit a form. The page did, so do it.
      if (went && step.key === "Enter" && el.form && el.tagName === "INPUT") { try { el.form.requestSubmit(); } catch {} }
    }
  }
  /* Resolves once the page has stopped changing for `quiet` ms and its
     finite animations have ended (or after `cap`). A page that renders after load (fetched data, a framework mounting
     late) is not ready at the load event, and freezing it then would freeze a
     half-drawn screen. Timers are the editor's, so a page that navigates away
     cannot leave this pending. */
  function settle(win, opts) {
    const o = opts || {};
    const quiet = o.quiet || 220, cap = o.cap || 2500;
    return new Promise(resolve => {
      let timer = 0, finished = false, mo = null;
      const finish = () => {
        if (finished) return;
        finished = true;
        try { mo && mo.disconnect(); } catch {}
        root.clearTimeout(timer); root.clearTimeout(capTimer);
        resolve();
      };
      // An entrance animation changes no markup, so quiet markup is not
      // enough: a copy taken while one still runs would hold it part-way (or
      // on its invisible first frame). Endless animations are not waited for.
      const moving = () => {
        try {
          return win.document.getAnimations().some(a => {
            const t = a.effect && a.effect.getComputedTiming ? a.effect.getComputedTiming() : null;
            return t && isFinite(t.endTime) && (a.playState === "running" || a.pending);
          });
        } catch { return false; }
      };
      const calm = () => { if (moving()) { timer = root.setTimeout(calm, 50); } else finish(); };
      const arm = () => { root.clearTimeout(timer); timer = root.setTimeout(calm, quiet); };
      const capTimer = root.setTimeout(finish, cap);
      try {
        mo = new win.MutationObserver(arm);
        mo.observe(win.document.documentElement, { childList: true, subtree: true, attributes: true, characterData: true });
      } catch {}
      arm();
    });
  }
  /* Runs the steps in order. A step waits for its element (the previous step
     may open it after a fetch or a transition). The run stops at the first
     step whose element never shows up: the page changed since the pin was
     made, and the frame then shows how far it got. */
  async function replay(win, steps, opts) {
    const o = opts || {};
    const list = Array.isArray(steps) ? steps : [];
    const doc = win.document;
    let done = 0;
    for (const step of list) {
      const el = await waitFor(win, step.sel, o.timeout || 2500);
      if (win.document !== doc) return { ok: false, done, total: list.length, failed: null, left: true };
      if (!el) return { ok: false, done, total: list.length, failed: step };
      try { runStep(win, el, step); } catch {}
      done++;
      await sleep(win, o.gap || 60);
      if (win.document !== doc) return { ok: done === list.length, done, total: list.length, failed: null, left: true };
    }
    await settle(win, o);
    if (win.document !== doc) return { ok: false, done, total: list.length, failed: null, left: true };
    if (o.scroll && (o.scroll.x || o.scroll.y)) { try { win.scrollTo(o.scroll.x || 0, o.scroll.y || 0); } catch {} }
    return { ok: true, done, total: list.length, failed: null };
  }

  root.WovenSteps = { record, replay, settle, selectorFor, textOf };
  if (typeof module !== "undefined") module.exports = root.WovenSteps;
})(typeof window !== "undefined" ? window : globalThis);
