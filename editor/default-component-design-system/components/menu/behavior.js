DS.behavior("menu", {
  on: {
    "click .menu__item": function (e, root) { DS.emit(root, "ds:select", { value: e.target.closest(".menu__item").getAttribute("data-value") }); },
    "keydown .menu__item": function (e, root) {
      var items = Array.prototype.slice.call(root.querySelectorAll(".menu__item")), i = items.indexOf(e.target.closest(".menu__item"));
      if (e.key === "ArrowDown") { e.preventDefault(); items[(i + 1) % items.length].focus(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); items[(i + items.length - 1) % items.length].focus(); }
      else if (e.key === "Enter" || e.key === " ") { e.preventDefault(); items[i].click(); }
    }
  }
});
