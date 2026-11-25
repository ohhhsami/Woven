/* menu: one tab stop; arrows, Home, End and letters move inside it (DS.roving).
   Opened as a popup (DS.popup), choosing an item closes it. */
DS.behavior("menu", {
  on: {
    "click .menu__item": function (e, root) {
      DS.emit(root, "ds:select", { value: e.target.closest(".menu__item").getAttribute("data-value") });
      if (DS.popup.isOpen(root)) DS.popup.close();
    },
    "keydown .menu__item": function (e, root) {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.target.closest(".menu__item").click(); return; }
      var items = root.querySelectorAll(".menu__item");
      var next = DS.roving.move(e, items) || DS.roving.type(e, items);
      if (next) DS.roving.focus(items, next);
    }
  },
  init: function (root) {
    var first = root.querySelector(".menu__item");
    if (first) first.tabIndex = 0;
  }
});
