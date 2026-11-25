/* @desc For blocks: DS.roving.move(e, items, {orientation, loop}) the item an arrow, Home or End key moves to; DS.roving.type(e, items) type-ahead; DS.roving.focus(items, item) makes it the one tab stop. */
/* @interaction */
DS.service("roving", function (DS) {
  var typed = "", typedAt = 0;
  function usable(items) {
    var out = [];
    for (var i = 0; i < items.length; i++) {
      var el = items[i];
      if (el.disabled || el.hidden || el.getAttribute("aria-disabled") === "true") continue;
      out.push(el);
    }
    return out;
  }
  function at(list, e) {
    for (var i = 0; i < list.length; i++) if (list[i] === e.target || list[i].contains(e.target)) return i;
    return -1;
  }
  function move(e, items, opts) {
    opts = opts || {};
    var list = usable(items), n = list.length, i = at(list, e);
    if (!n || e.altKey || e.ctrlKey || e.metaKey) return null;
    var across = opts.orientation === "horizontal", rtl = false, loop = opts.loop !== false, to = -1;
    if (across) { try { rtl = window.getComputedStyle(e.target).direction === "rtl"; } catch (_) {} }
    var next = across ? (rtl ? "ArrowLeft" : "ArrowRight") : "ArrowDown";
    var prev = across ? (rtl ? "ArrowRight" : "ArrowLeft") : "ArrowUp";
    if (e.key === next) to = i + 1 < n ? i + 1 : (loop ? 0 : i);
    else if (e.key === prev) to = i > 0 ? i - 1 : (loop ? n - 1 : i);
    else if (e.key === "Home") to = 0;
    else if (e.key === "End") to = n - 1;
    if (to < 0) return null;
    e.preventDefault();
    return list[to];
  }
  function type(e, items) {
    var key = e.key || "";
    if (key.length !== 1 || key === " " || e.altKey || e.ctrlKey || e.metaKey) return null;
    var now = Date.now();
    typed = now - typedAt > 600 ? key.toLowerCase() : typed + key.toLowerCase();
    typedAt = now;
    var list = usable(items), n = list.length, i = at(list, e), same = true;
    for (var c = 1; c < typed.length; c++) if (typed.charAt(c) !== typed.charAt(0)) { same = false; break; }
    // one letter, also when repeated, steps through the items that start with it
    var q = same ? typed.charAt(0) : typed, from = same ? i + 1 : Math.max(i, 0);
    for (var k = 0; k < n; k++) {
      var el = list[(from + k) % n];
      if ((el.textContent || "").trim().toLowerCase().indexOf(q) === 0) return el;
    }
    return null;
  }
  return {
    move: move,
    type: type,
    focus: function (items, item) {
      for (var i = 0; i < items.length; i++) items[i].tabIndex = items[i] === item ? 0 : -1;
      if (item) item.focus();
    }
  };
});
