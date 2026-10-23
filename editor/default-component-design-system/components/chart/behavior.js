/* chart: draws the marks (bars, lines, areas, donut slices) into the frame
   the template renders. Data: values (one series) or series (several); the y
   scale runs from 0 to max (default: the largest value). Runs again whenever
   DS.update changes the props. */
var NS = "http://www.w3.org/2000/svg";
function mark(parent, tag, attrs) {
  var n = parent.ownerDocument.createElementNS(NS, tag);
  for (var k in attrs) n.setAttribute(k, attrs[k]);
  parent.appendChild(n);
  return n;
}
function nums(list) {
  var out = [];
  for (var i = 0; i < (list || []).length; i++) { var v = Number(list[i]); if (!isNaN(v)) out.push(v); }
  return out;
}
function r1(v) { return Math.round(v * 10) / 10; }
function seriesOf(props) {
  var s = props.series, out = [];
  if (Array.isArray(s)) for (var i = 0; i < s.length; i++) out.push(nums(Array.isArray(s[i]) ? s[i] : (s[i] && s[i].values)));
  return out.length ? out : [nums(props.values)];
}
function points(vals, n, y) {
  var out = [];
  for (var i = 0; i < vals.length; i++) out.push(r1(n > 1 ? i * 200 / (n - 1) : 100) + "," + y(vals[i]));
  return out;
}
DS.behavior("chart", {
  init: function (root, props) {
    var g = root.querySelector(".chart__marks");
    if (!g) return;
    while (g.firstChild) g.removeChild(g.firstChild);
    var data = seriesOf(props), type = props.type || "bar", i, j;
    if (type === "donut") {
      var slices = data[0], total = 0, C = 2 * Math.PI * 42, at = 0;
      for (i = 0; i < slices.length; i++) total += Math.max(0, slices[i]);
      for (i = 0; total && i < slices.length; i++) {
        var len = Math.max(0, slices[i]) / total * C;
        mark(g, "circle", { "class": "chart__arc chart__arc--" + (i % 5 + 1), cx: 60, cy: 60, r: 42, transform: "rotate(-90 60 60)",
                            "stroke-dasharray": r1(len) + " " + r1(C - len), "stroke-dashoffset": r1(-at) });
        at += len;
      }
      return;
    }
    var max = Number(props.max) > 0 ? Number(props.max) : 0, n = 0;
    for (i = 0; i < data.length; i++) {
      n = Math.max(n, data[i].length);
      if (!(Number(props.max) > 0)) for (j = 0; j < data[i].length; j++) max = Math.max(max, data[i][j]);
    }
    if (!max || !n) return;
    function y(v) { return r1(110 - Math.min(max, Math.max(0, v)) / max * 100); }
    if (type === "bar") {
      var slot = 200 / n, group = slot * 0.56, bw = group / data.length;
      for (j = 0; j < data.length; j++) for (i = 0; i < data[j].length; i++) {
        var tone = data.length > 1 ? j : (props.colors === "category" ? i : 0), top = y(data[j][i]);
        mark(g, "rect", { "class": "chart__bar" + (tone ? " chart__bar--" + (tone % 5 + 1) : ""), x: r1(i * slot + (slot - group) / 2 + j * bw), y: top,
                          width: r1(bw), height: r1(110 - top), rx: bw > 8 ? 3 : 1 });
      }
      return;
    }
    for (j = 0; j < data.length; j++) {
      var pts = points(data[j], n, y), k = j % 5 + 1;
      if (type === "area") {
        mark(g, "path", { "class": "chart__fill chart__fill--" + k, d: "M" + pts.join(" L") + " L" + pts[pts.length - 1].split(",")[0] + ",110 L0,110 Z" });
        mark(g, "path", { "class": "chart__stroke chart__stroke--" + k, d: "M" + pts.join(" L") });
      } else {
        mark(g, "polyline", { "class": "chart__series chart__series--" + k, points: pts.join(" ") });
      }
    }
    if (type === "line" && data[0].length) {
      var end = points(data[0], n, y).pop().split(",");
      mark(g, "path", { "class": "chart__dot", d: "M" + end[0] + "," + end[1] + "h0" });
      mark(g, "path", { "class": "chart__dot-hole", d: "M" + end[0] + "," + end[1] + "h0" });
    }
  }
});
