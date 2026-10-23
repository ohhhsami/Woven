DS.behavior("bulk-actions", {
  on: { "click .dg-bulk__act": function (e, root) { DS.emit(root, "ds:action", { value: e.target.closest(".dg-bulk__act").getAttribute("data-value") }); } }
});
