DS.behavior("appbar", {
  on: { "click .appbar__icon-btn": function (e, root) { DS.emit(root, "ds:action", { value: e.target.closest(".appbar__icon-btn").getAttribute("data-value") }); } }
});
