/* @desc DS.toast.show(text, {tone, title, timeout}) adds a toast to the bottom-right stack and returns it (timeout ms, default 5000, 0 keeps it). */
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
  return {
    show: function (text, opts) {
      opts = opts || {};
      var wrap = document.createElement("div");
      wrap.innerHTML = DS.html("toast", { tone: opts.tone || "info", title: opts.title || "", text: String(text == null ? "" : text) });
      var t = wrap.firstElementChild;
      stack().appendChild(t);
      var ms = opts.timeout == null ? 5000 : opts.timeout;
      if (ms > 0) setTimeout(function () { if (t.parentNode) t.parentNode.removeChild(t); }, ms);
      return t;
    }
  };
});
