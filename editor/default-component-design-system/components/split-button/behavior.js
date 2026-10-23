DS.behavior("split-button", {
  on: { "click .btn-split__caret": function (e, root) { DS.emit(root, "ds:menu", {}); } }
});
