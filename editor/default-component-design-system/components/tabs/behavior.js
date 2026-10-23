/* tabs: a press makes that tab active and emits ds:change {value, index}.
   Panels: elements marked data-tab-panel="<label>" next to the strip (inside
   its parent) show only for the active tab. */
function showPanels(root, value) {
  var scope = root.parentElement;
  if (!scope) return;
  var panels = scope.querySelectorAll("[data-tab-panel]");
  for (var i = 0; i < panels.length; i++) panels[i].hidden = panels[i].getAttribute("data-tab-panel") !== value;
}
function activate(root, tab) {
  var all = root.querySelectorAll(".tab");
  for (var i = 0; i < all.length; i++) {
    var on = all[i] === tab;
    all[i].classList.toggle("is-active", on);
    all[i].setAttribute("aria-selected", on ? "true" : "false");
    all[i].tabIndex = on ? 0 : -1;
  }
}
DS.behavior("tabs", {
  on: {
    "click .tab": function (e, root) {
      var tab = e.target.closest(".tab"), all = Array.prototype.slice.call(root.querySelectorAll(".tab"));
      activate(root, tab);
      showPanels(root, tab.getAttribute("data-value"));
      DS.emit(root, "ds:change", { value: tab.getAttribute("data-value"), index: all.indexOf(tab) });
    },
    "keydown .tab": function (e, root) {
      if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
      var all = Array.prototype.slice.call(root.querySelectorAll(".tab")), i = all.indexOf(e.target.closest(".tab"));
      var next = all[(i + (e.key === "ArrowRight" ? 1 : all.length - 1)) % all.length];
      next.focus();
      next.click();
    }
  },
  init: function (root) {
    var active = root.querySelector(".tab.is-active") || root.querySelector(".tab");
    if (!active) return;
    activate(root, active);
    showPanels(root, active.getAttribute("data-value"));
  }
});
