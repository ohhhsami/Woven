/* table: select-all and row selection (runtime is-selected), sortable headers.
   A press on a sortable header emits ds:sort {column, dir} (cancelable); unless
   prevented, the rows are reordered in place by that column's text. */
function rowsOf(root) { return Array.prototype.slice.call(root.querySelectorAll("tbody > tr")); }
function syncAll(root) {
  var head = root.querySelector("thead .col-select input"), boxes = root.querySelectorAll("tbody .col-select input:not(:disabled)"), on = 0;
  for (var i = 0; i < boxes.length; i++) if (boxes[i].checked) on++;
  if (head) { head.checked = on > 0 && on === boxes.length; head.indeterminate = on > 0 && on < boxes.length; }
  DS.emit(root, "ds:select", { count: on });
}
DS.behavior("table", {
  on: {
    "change thead .col-select input": function (e, root) {
      var boxes = root.querySelectorAll("tbody .col-select input:not(:disabled)");
      for (var i = 0; i < boxes.length; i++) { boxes[i].checked = e.target.checked; boxes[i].closest("tr").classList.toggle("is-selected", e.target.checked); }
      syncAll(root);
    },
    "change tbody .col-select input": function (e, root) {
      e.target.closest("tr").classList.toggle("is-selected", e.target.checked);
      syncAll(root);
    },
    "click th.is-sortable": function (e, root) {
      var th = e.target.closest("th"), ths = Array.prototype.slice.call(th.parentNode.children), col = ths.indexOf(th);
      var dir = th.classList.contains("is-asc") ? "desc" : "asc";
      var ev = DS.emit(root, "ds:sort", { column: th.textContent.trim(), dir: dir });
      if (ev.defaultPrevented) return;
      for (var i = 0; i < ths.length; i++) { ths[i].classList.remove("is-asc", "is-desc"); if (ths[i].classList.contains("is-sortable")) ths[i].setAttribute("aria-sort", "none"); }
      th.classList.add(dir === "asc" ? "is-asc" : "is-desc");
      th.setAttribute("aria-sort", dir === "asc" ? "ascending" : "descending");
      var rows = rowsOf(root), body = rows.length ? rows[0].parentNode : null;
      if (!body) return;
      rows.sort(function (a, b) {
        var x = (a.children[col] || {}).textContent || "", y = (b.children[col] || {}).textContent || "";
        var nx = parseFloat(x), ny = parseFloat(y), c = !isNaN(nx) && !isNaN(ny) ? nx - ny : x.localeCompare(y);
        return dir === "asc" ? c : -c;
      });
      for (var r = 0; r < rows.length; r++) body.appendChild(rows[r]);
    },
    "keydown th.is-sortable": function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.target.closest("th").click(); } }
  },
  init: function (root) {
    var rows = root.querySelectorAll("tbody .col-select input:checked");
    for (var i = 0; i < rows.length; i++) rows[i].closest("tr").classList.add("is-selected");
  }
});
