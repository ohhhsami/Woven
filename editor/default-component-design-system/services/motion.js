/* @desc DS.motion.enter(el, preset) / DS.motion.exit(el, preset, done) play a named enter or exit (fade, rise, drop, scale, slide-right, slide-left) on the motion tokens; reduced motion skips to the end. */
/* @interaction */
DS.service("motion", function (DS) {
  function reduced() {
    try { return window.matchMedia("(prefers-reduced-motion: reduce)").matches; } catch (_) { return false; }
  }
  // "0.28s, 120ms" -> the longest, in ms
  function ms(v) {
    var max = 0, parts = String(v || "").split(",");
    for (var i = 0; i < parts.length; i++) {
      var s = parts[i].trim(), n = parseFloat(s);
      if (isNaN(n)) continue;
      if (!/ms$/.test(s)) n *= 1000;
      if (n > max) max = n;
    }
    return max;
  }
  function clear(el) {
    if (!el) return;
    if (el.__dsMotionEnd) el.__dsMotionEnd(true);
    el.classList.remove("is-entering", "is-leaving");
    el.removeAttribute("data-ds-motion");
  }
  // hold: keep the last frame after the end (an exit whose caller hides the
  // element later, with others); the caller then calls clear().
  function play(el, preset, cls, done, hold) {
    if (!el) { if (done) done(); return; }
    clear(el);
    if (reduced()) { if (done) done(); return; }
    var finished = false, timer = null;
    function end(e) {
      if (finished || (e && e !== true && e.target !== el)) return;
      finished = true;
      clearTimeout(timer);
      el.removeEventListener("animationend", end);
      el.removeEventListener("animationcancel", end);
      el.__dsMotionEnd = null;
      if (e === true) return;                     // interrupted by the next play: its caller owns the element now
      if (!hold) { el.classList.remove(cls); el.removeAttribute("data-ds-motion"); }
      if (done) done();
    }
    el.setAttribute("data-ds-motion", preset || "fade");
    el.classList.add(cls);
    el.__dsMotionEnd = end;
    el.addEventListener("animationend", end);
    el.addEventListener("animationcancel", end);
    var cs = window.getComputedStyle(el);
    // a hidden tab, or a preset the DS does not define, fires no animation event: the timer ends it
    timer = setTimeout(end, ms(cs.animationDuration) + ms(cs.animationDelay) + 60);
  }
  return {
    enter: function (el, preset) { play(el, preset, "is-entering", null, false); },
    exit: function (el, preset, done, hold) { play(el, preset, "is-leaving", done, !!hold); },
    clear: clear,
    of: function (el) {
      var b = el && el.getAttribute ? DS.blocks[el.getAttribute("data-ds")] : null;
      return (b && b.motion) || "fade";
    },
    reduced: reduced
  };
});
