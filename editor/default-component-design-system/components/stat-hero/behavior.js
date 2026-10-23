DS.behavior("stat-hero", {
  // A figure too long for its card (a balance in a phone column) steps down from
  // the display size until it fits, instead of spilling out of the card.
  init: function (root) {
    var v = root.querySelector(".stat-hero__value");
    if (!v || typeof ResizeObserver === "undefined") return;
    var last = -1;
    function fit() {
      v.style.fontSize = "";
      var w = v.clientWidth, sw = v.scrollWidth;
      if (w && sw > w) v.style.fontSize = Math.max(20, Math.floor(parseFloat(getComputedStyle(v).fontSize) * w / sw * 0.96)) + "px";
    }
    new ResizeObserver(function (entries) {
      var w = Math.round(entries[0].contentRect.width);
      if (w !== last) { last = w; fit(); }
    }).observe(root);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(fit);
  }
});
