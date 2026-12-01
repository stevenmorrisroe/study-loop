/* matrix.js: a comparison table (columns are the things, rows are the features) with an optional
   "one thing that tells them apart" line. Cover and recall: every cell is covered; tap to reveal,
   then mark it got or missed; the tally counts as you go. On a phone each row stacks its cells
   under the feature name (two per line when there are four or five columns). */

function cellText(c) { return typeof c === 'string' ? c : c.text; }
function cellCite(c) { return typeof c === 'string' ? null : c.cite; }

function Matrix(spec, opts) {
  opts = opts || {};
  var cols = spec.columns, rows = spec.rows, n = cols.length;
  var root = h('div', 'matrix-block');
  var tools = h('div', 'matrix-tools' + (opts.sticky ? ' sticky' : ''));
  var tally = h('p', 'tally');
  tally.setAttribute('aria-live', 'polite');
  var again = button('btn ghost', 'Cover all again', function () { cover(); }, 'reset');
  again.hidden = true;
  var seg = segmented('Table mode', [['read', 'Read'], ['cover', 'Cover and recall']], 'read', function (v) {
    if (v === 'cover') cover(); else uncover();
  });
  var right = h('div', 'marks');
  put(right, tally, again);
  put(tools, seg.el, right);

  var units = [];
  var key = null;
  if (spec.key) {
    key = h('div', 'keyline');
    var kd = h('div');
    put(kd, h('p', 'kicker', 'The one thing that tells them apart'), para('key-text', spec.key.text), citeEl(spec.key.cite));
    key.appendChild(kd);
    units.push({ el: key, host: kd, name: 'the one thing that tells them apart' });
  }

  var grid = h('div', 'matrix' + (n >= 4 ? ' many' : ''));
  grid.style.setProperty('--n', String(n));
  grid.appendChild(h('div', 'm-head'));
  cols.forEach(function (c) {
    var hd = h('div', 'm-head col');
    put(hd, h('strong', null, c.label), c.note ? h('span', null, c.note) : null);
    grid.appendChild(hd);
  });
  if (cols.some(function (c) { return c.note; })) {
    var ck = h('ul', 'm-colkey');
    cols.forEach(function (c) {
      var li = h('li');
      put(li, h('strong', null, c.label), c.note ? h('span', null, c.note) : null);
      ck.appendChild(li);
    });
    grid.appendChild(ck);
  }
  rows.forEach(function (r) {
    var row = h('div', 'm-row');
    var lab = h('div', 'm-label');
    put(lab, h('span', 'name', r.label), citeEl(r.cite));
    row.appendChild(lab);
    r.cells.forEach(function (c, i) {
      var cell = h('div', 'cell' + (i > 0 ? ' next' : '') + (i % 2 === 1 ? ' odd' : ''));
      put(cell, h('span', 'colname', cols[i].label), para('txt', cellText(c)), citeEl(cellCite(c)));
      row.appendChild(cell);
      units.push({ el: cell, host: cell, name: cols[i].label + ', ' + r.label });
    });
    grid.appendChild(row);
  });
  put(root, tools, key, grid);
  var mode = 'read';

  function update() {
    if (mode === 'read') { tally.textContent = plural(units.length, 'cell') + ' to recall'; return; }
    var got = 0, missed = 0, hiddenLeft = 0;
    units.forEach(function (u) {
      if (u.state === 'covered') hiddenLeft += 1;
      else if (u.state === 'got') got += 1;
      else if (u.state === 'missed') missed += 1;
    });
    var unmarked = units.length - got - missed - hiddenLeft;
    if (!hiddenLeft && !unmarked) tally.textContent = 'Done: ' + got + ' of ' + units.length + ' recalled';
    else tally.textContent = got + ' got · ' + missed + ' missed · ' + hiddenLeft + ' covered';
  }
  function setMark(u, v) {
    u.state = u.state === v ? 'open' : v;
    u.el.classList.toggle('is-got', u.state === 'got');
    u.el.classList.toggle('is-missed', u.state === 'missed');
    u.gotBtn.setAttribute('aria-pressed', u.state === 'got' ? 'true' : 'false');
    u.missBtn.setAttribute('aria-pressed', u.state === 'missed' ? 'true' : 'false');
    update();
  }
  function reveal(u) {
    u.state = 'open';
    u.el.classList.remove('is-covered');
    if (u.coverBtn) { u.coverBtn.remove(); u.coverBtn = null; }
    var marks = h('div', 'marks');
    u.gotBtn = button('mark-btn got', null, function () { setMark(u, 'got'); }, 'check');
    u.missBtn = button('mark-btn miss', null, function () { setMark(u, 'missed'); }, 'cross');
    u.gotBtn.appendChild(h('span', 'lbl-txt', 'Got it'));
    u.missBtn.appendChild(h('span', 'lbl-txt', 'Missed'));
    u.gotBtn.setAttribute('aria-label', 'Got it: ' + u.name);
    u.missBtn.setAttribute('aria-label', 'Missed: ' + u.name);
    u.gotBtn.setAttribute('aria-pressed', 'false');
    u.missBtn.setAttribute('aria-pressed', 'false');
    put(marks, u.gotBtn, u.missBtn);
    u.host.appendChild(marks);
    u.marks = marks;
    try { u.gotBtn.focus({ preventScroll: true }); } catch (e) { /* older browsers */ }
    update();
  }
  function strip(u) {
    u.el.classList.remove('is-covered', 'is-got', 'is-missed');
    if (u.coverBtn) { u.coverBtn.remove(); u.coverBtn = null; }
    if (u.marks) { u.marks.remove(); u.marks = null; }
    u.state = null;
  }
  function cover() {
    mode = 'cover';
    seg.set('cover');
    again.hidden = false;
    units.forEach(function (u) {
      strip(u);
      u.state = 'covered';
      u.el.classList.add('is-covered');
      var b = h('button', 'cover', 'Tap to show');
      b.type = 'button';
      b.setAttribute('aria-label', 'Show ' + u.name);
      b.addEventListener('click', function () { reveal(u); });
      u.coverBtn = b;
      u.host.appendChild(b);
    });
    update();
  }
  function uncover() {
    mode = 'read';
    seg.set('read');
    again.hidden = true;
    units.forEach(strip);
    update();
  }
  update();
  return root;
}
