DS.behavior("doc-toolbar", {
  on: {
    "mousedown .btn": function (e) { e.preventDefault(); },
    "click .btn": function (e, root) { DS.emit(root, "ds:action", { value: e.target.closest(".btn").getAttribute("data-value") }); }
  }
});
