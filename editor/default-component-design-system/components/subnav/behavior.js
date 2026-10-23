DS.behavior("subnav", {
  on: {
    "click .subnav__item": function (e, root) {
      var item = e.target.closest(".subnav__item");
      if (item.getAttribute("href") === "#") e.preventDefault();
      var all = root.querySelectorAll(".subnav__item");
      for (var i = 0; i < all.length; i++) all[i].classList.toggle("is-active", all[i] === item);
      DS.emit(root, "ds:change", { value: item.firstChild ? item.firstChild.textContent.trim() : "" });
    }
  }
});
