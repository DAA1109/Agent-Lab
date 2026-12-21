// The render-check fixture (xagent 0.11.4, R-TST-01). Draws the swatches that ../expected.json
// defines (tests/unit/test_render_check.py checks that this table equals it). Their colours appear only
// with ?set=reference, so a pass also shows that the query arrived; otherwise every swatch is grey.
/* SWATCHES-BEGIN */
const SWATCHES = [
  {"label": "swatch-a", "width": 16, "height": 8, "fill": [255, 0, 0, 255], "rects": [[2, 2, 4, 3, [0, 0, 255, 255]], [10, 4, 3, 2, [255, 255, 255, 255]]]},
  {"label": "swatch-b", "width": 12, "height": 12, "fill": [0, 255, 0, 255], "rects": [[6, 0, 6, 6, [255, 0, 255, 255]], [0, 9, 12, 1, [0, 0, 0, 255]]]},
  {"label": "swatch-c", "width": 9, "height": 5, "fill": [0, 0, 255, 255], "rects": [[0, 0, 1, 5, [255, 255, 0, 255]], [4, 2, 1, 1, [0, 255, 255, 255]]]}
];
/* SWATCHES-END */
const reference = new URLSearchParams(location.search).get('set') === 'reference';
const css = c => `rgba(${c[0]}, ${c[1]}, ${c[2]}, ${c[3] / 255})`;
for (const s of SWATCHES) {
  const g = document.getElementById(s.label).getContext('2d');
  g.fillStyle = css(reference ? s.fill : [128, 128, 128, 255]);
  g.fillRect(0, 0, s.width, s.height);
  if (reference) {
    for (const [x, y, w, h, colour] of s.rects) {
      g.fillStyle = css(colour);
      g.fillRect(x, y, w, h);
    }
  }
}
const decoy = document.getElementById('decoy').getContext('2d');
decoy.fillStyle = css([255, 255, 255, 255]);
decoy.fillRect(0, 0, 6, 6);
