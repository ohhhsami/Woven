/* sparkline: draws the line (and the area or end dot) from the values,
   scaled to the box. Runs again whenever DS.update changes the props. */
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
DS.behavior("sparkline", {
  init: function (root, props) {
    var svg = root.localName === "svg" ? root : root.querySelector("svg");
    if (!svg) return;
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    var v = nums(props.values);
    if (v.length < 2) return;
    var cell = props.look === "cell", W = cell ? 72 : 80, H = cell ? 22 : 24, pad = 2, i;
    var lo = Math.min.apply(null, v), span = (Math.max.apply(null, v) - lo) || 1, pts = [];
    for (i = 0; i < v.length; i++) pts.push([r1(i * W / (v.length - 1)), r1(pad + (1 - (v[i] - lo) / span) * (H - 2 * pad))]);
    var line = pts.map(function (p) { return p.join(","); }).join(" "), last = pts[pts.length - 1];
    if (cell) {
      mark(svg, "polyline", { points: line, stroke: "currentColor", "stroke-width": 1.5, "stroke-linecap": "round", "stroke-linejoin": "round", "vector-effect": "non-scaling-stroke" });
      return;
    }
    if (props.fill) mark(svg, "path", { "class": "sparkline__fill", d: "M" + line.split(" ").join(" L") + " L" + W + "," + H + " L0," + H + " Z" });
    mark(svg, "polyline", { "class": "sparkline__line", points: line });
    // the end dot is a round cap on a zero-length stroke, so it stays round
    // when the box stretches the line (preserveAspectRatio none)
    if (!props.fill) mark(svg, "path", { "class": "sparkline__dot", d: "M" + last[0] + "," + last[1] + "h0" });
  }
});
