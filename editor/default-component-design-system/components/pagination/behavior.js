/* pagination: fills the page window when `items` is left out; a press emits
   ds:page {page} (cancelable) and, unless prevented, moves to that page. */
function windowOf(page, pages) {
  var out = [], i;
  if (pages <= 7) { for (i = 1; i <= pages; i++) out.push(String(i)); return out; }
  out.push("1");
  if (page > 3) out.push("\u2026");
  for (i = Math.max(2, page - 1); i <= Math.min(pages - 1, page + 1); i++) out.push(String(i));
  if (page < pages - 2) out.push("\u2026");
  out.push(String(pages));
  return out;
}
DS.behavior("pagination", {
  on: {
    "click [data-page]": function (e, root) {
      var btn = e.target.closest("[data-page]");
      if (btn.disabled) return;
      var p = DS.props(root) || {}, page = Number(p.page) || 1, pages = Number(p.pages) || page, to = btn.getAttribute("data-page");
      to = to === "prev" ? page - 1 : to === "next" ? page + 1 : Number(to);
      if (!to || to < 1 || to > pages || to === page) return;
      var ev = DS.emit(root, "ds:page", { page: to });
      if (ev.defaultPrevented) return;
      var next = { page: to };
      if (p.__autoItems || !p.items) next.items = windowOf(to, pages);
      DS.update(root, next);
    }
  },
  init: function (root, props) {
    if (!props.items && props.pages) DS.update(root, { items: windowOf(Number(props.page) || 1, Number(props.pages)) });
  }
});
