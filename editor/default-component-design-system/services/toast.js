/* @desc DS.toast.show(text, {tone, title, timeout}) adds a toast to the bottom-right stack and returns it (timeout ms, default 5000, 0 keeps it); DS.toast.dismiss(toast) plays its exit and removes it. */
DS.service("toast", function (DS) {
  function stack() {
    var el = document.querySelector(".toast-stack");
    if (!el) {
      el = document.createElement("div");
      el.className = "toast-stack";
      el.setAttribute("aria-live", "polite");
      document.body.appendChild(el);
    }
    return el;
  }
  function dismiss(t) {
    if (!t || !t.parentNode) return;
    DS.motion.exit(t, "fade", function () { if (t.parentNode) t.parentNode.removeChild(t); });
  }
  return {
    show: function (text, opts) {
      opts = opts || {};
      var wrap = document.createElement("div");
      wrap.innerHTML = DS.html("toast", { tone: opts.tone || "info", title: opts.title || "", text: String(text == null ? "" : text) });
      var t = wrap.firstElementChild;
      stack().appendChild(t);
      DS.motion.enter(t, DS.motion.of(t));
      var ms = opts.timeout == null ? 5000 : opts.timeout;
      if (ms > 0) setTimeout(function () { dismiss(t); }, ms);
      return t;
    },
    dismiss: dismiss
  };
});
