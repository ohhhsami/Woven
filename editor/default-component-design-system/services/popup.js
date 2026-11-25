/* @desc DS.popup.open(panel, anchor, {placement}) floats a ds-menu next to its anchor, keeps it on screen, and closes it on Escape, Tab or a press outside; DS.popup.close(). No code needed from a button with aria-haspopup="menu" aria-controls="<id>" (data-placement: bottom-start, bottom-end, top-start, top-end). */
/* @interaction */
DS.service("popup", function (DS) {
  var cur = null, raf = 0;         // the one open popup: {panel, anchor, placement, up}
  var TRIGGER = "[aria-haspopup=\"menu\"][aria-controls],[aria-haspopup=\"true\"][aria-controls],[aria-haspopup=\"listbox\"][aria-controls]";
  function byId(t) { return typeof t === "string" ? document.getElementById(t) : t; }
  function gap(el) {
    var v = parseFloat(window.getComputedStyle(el).getPropertyValue("--space-2xs"));
    return isNaN(v) ? 4 : v;
  }
  function place() {
    if (!cur) return;
    var a = cur.anchor.getBoundingClientRect(), p = cur.panel, g = gap(p), edge = 8;
    var w = p.offsetWidth, h = p.offsetHeight, vw = document.documentElement.clientWidth, vh = window.innerHeight;
    var below = vh - a.bottom - g - edge, above = a.top - g - edge;
    // the asked side when the panel fits there, else the side with more room
    var up = /^top/.test(cur.placement) ? (above >= h || above >= below) : (below < h && above > below);
    var top = up ? a.top - g - h : a.bottom + g;
    var left = /end$/.test(cur.placement) ? a.right - w : a.left;
    p.style.top = Math.round(Math.max(edge, Math.min(top, vh - h - edge))) + "px";
    p.style.left = Math.round(Math.max(edge, Math.min(left, vw - w - edge))) + "px";
    cur.up = up;
  }
  function again() {
    if (raf) return;
    raf = window.requestAnimationFrame(function () { raf = 0; place(); });
  }
  function onDown(e) {
    if (cur && !cur.panel.contains(e.target) && !cur.anchor.contains(e.target)) close(false);
  }
  function onKey(e) {
    if (!cur) return;
    if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(true); }
    else if (e.key === "Tab") close(true);         // focus returns to the anchor, then Tab moves on from there
  }
  function listen(on) {
    var fn = on ? "addEventListener" : "removeEventListener";
    document[fn]("pointerdown", onDown, true);
    document[fn]("keydown", onKey, true);
    window[fn]("scroll", again, true);
    window[fn]("resize", again);
  }
  function open(panel, anchor, opts) {
    panel = byId(panel); anchor = byId(anchor); opts = opts || {};
    if (!panel || !anchor) return null;
    if (cur) close(false);
    cur = { panel: panel, anchor: anchor, placement: opts.placement || "bottom-start", up: false };
    if (panel.hidden) { panel.setAttribute("data-ds-was-hidden", ""); panel.hidden = false; }
    panel.setAttribute("data-ds-float", "");
    place();
    anchor.setAttribute("aria-expanded", "true");
    DS.motion.enter(panel, cur.up ? "rise" : "drop");
    listen(true);
    if (opts.focus !== false) {
      var item = panel.querySelector("[role=\"menuitem\"]:not([aria-disabled=\"true\"]),[role=\"option\"]:not([aria-disabled=\"true\"])")
                 || DS.focus.list(panel)[0];
      if (item) item.focus();
    }
    DS.emit(panel, "ds:open", {});
    return panel;
  }
  function close(restoreFocus) {
    if (!cur) return;
    var c = cur;
    cur = null;
    listen(false);
    c.anchor.setAttribute("aria-expanded", "false");
    if (restoreFocus && c.anchor.isConnected) c.anchor.focus();
    DS.motion.exit(c.panel, c.up ? "rise" : "drop", function () {
      c.panel.hidden = true;
      c.panel.removeAttribute("data-ds-was-hidden");
      c.panel.removeAttribute("data-ds-float");
      c.panel.style.top = "";
      c.panel.style.left = "";
      if (!c.panel.getAttribute("style")) c.panel.removeAttribute("style");
    });
    DS.emit(c.panel, "ds:close", {});
  }
  function trigger(e) {
    var t = e.target && e.target.closest ? e.target.closest(TRIGGER) : null;
    return t && !t.disabled && t.getAttribute("aria-disabled") !== "true" ? t : null;
  }
  function toggle(panel, anchor, opts) {
    panel = byId(panel);
    if (cur && cur.panel === panel) { close(true); return null; }
    return open(panel, anchor, opts);
  }
  document.addEventListener("click", function (e) {
    var t = trigger(e), panel = t && document.getElementById(t.getAttribute("aria-controls"));
    if (panel) toggle(panel, t, { placement: t.getAttribute("data-placement") || "" });
  });
  document.addEventListener("keydown", function (e) {
    if (e.key !== "ArrowDown" || cur) return;
    var t = trigger(e), panel = t && document.getElementById(t.getAttribute("aria-controls"));
    if (panel) { e.preventDefault(); open(panel, t, { placement: t.getAttribute("data-placement") || "" }); }
  });
  return {
    open: open,
    close: function (restoreFocus) { close(restoreFocus !== false); },
    toggle: toggle,
    current: function () { return cur ? cur.panel : null; },
    isOpen: function (panel) { return !!cur && cur.panel === byId(panel); }
  };
});
