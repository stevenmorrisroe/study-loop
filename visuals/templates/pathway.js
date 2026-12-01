/* pathway.js: a route with stations. Shape "nephron" draws a schematic nephron (capsule and tuft,
   convoluted proximal tubule, hairpin loop, distal tubule joining a collecting duct, cortex above
   and medulla below); shape "curve" lays any ordered route along a gentle 3D S-curve.
   Every station also lives in the numbered list under the model, so nothing depends on WebGL. */

var SEG_ORDER = ['proximal-tubule', 'descending-limb', 'thin-ascending-limb', 'thick-ascending-limb', 'distal-tubule'];
var SEG_R = {
  'proximal-tubule': 0.13, 'descending-limb': 0.075, 'thin-ascending-limb': 0.075,
  'thick-ascending-limb': 0.11, 'distal-tubule': 0.11, 'collecting-duct': 0.15
};
/* Control points (x right, y up, z towards the viewer). Cortex is above y = 0.4. */
var NEPHRON = {
  glom: [-0.35, 2.25, 0],
  capsule: 0.46,
  route: [
    [-0.53, 2.07, 0.0], [-0.85, 1.8, 0.1], [-1.35, 1.95, 0.4], [-1.25, 2.5, 0.05], [-1.75, 2.6, -0.3],
    [-2.05, 2.15, 0.1], [-1.55, 1.55, 0.3], [-1.9, 1.05, 0.05], [-1.6, 0.55, 0.0], [-1.5, 0.15, 0.0],
    [-1.4, -1.1, 0.02], [-1.25, -2.4, 0.04], [-1.05, -3.05, 0.06],
    [-0.75, -3.22, 0.08], [-0.5, -2.95, 0.07], [-0.42, -1.75, 0.05],
    [-0.36, -0.4, 0.03], [-0.3, 0.95, 0.0], [-0.2, 1.62, 0.05],
    [0.3, 1.75, 0.3], [0.55, 2.35, 0.0], [1.05, 2.55, -0.3], [1.25, 2.0, 0.1], [0.85, 1.55, 0.35],
    [1.3, 1.25, 0.15], [1.86, 1.52, 0.0]
  ],
  bounds: {
    'proximal-tubule': [0, 9], 'descending-limb': [9, 12], 'thin-ascending-limb': [12, 15],
    'thick-ascending-limb': [15, 18], 'distal-tubule': [18, 25]
  },
  duct: [[1.98, 3.05, 0], [2.03, 1.5, 0], [2.1, -0.6, 0], [2.18, -2.4, 0], [2.22, -3.45, 0]],
  afferent: [[-0.23, 2.23, 0.1], [-0.04, 2.09, 0.42], [0.3, 2.06, 0.85], [0.85, 2.15, 1.2]],
  efferent: [[-0.25, 2.31, 0.1], [-0.07, 2.24, 0.43], [0.06, 2.62, 0.8], [0.35, 2.95, 1.05]],
  boundaryY: 0.4
};

function smooth01(x) { x = Math.max(0, Math.min(1, x)); return x * x * (3 - 2 * x); }

function pathwayPage() {
  var stations = DATA.stations;
  var n = stations.length;
  var quiz = DATA.quiz || [];
  var nephron = DATA.shape === 'nephron';
  var byId = {};
  stations.forEach(function (s, i) { s._i = i; byId[s.id] = s; });
  var st = { mode: 'explore', sel: 0, marks: {} };
  var q = null;
  function nameOf(id) { return byId[id] ? byId[id].label : id; }
  function citeOf(id) { return byId[id] ? byId[id].cite : null; }
  function hasDrugs(s) { return !!(s.drugs && s.drugs.length); }

  APP.appendChild(pageHead(nephron ? 'Pathway · nephron' : 'Pathway'));
  var work = h('div', 'work'), viz = h('div', 'viz'), side = h('div', 'side');
  var bar = h('div', 'bar');
  var modeSeg = quiz.length ? segmented('Mode', [['explore', 'Explore'], ['test', 'Test me']], 'explore', setMode) : null;
  var hint = h('p', 'q-hint', stageHint());
  put(bar, modeSeg && modeSeg.el, hint);
  var quizTop = h('div', 'quiz-top');
  quizTop.hidden = true;
  var host = h('div');
  var chips = h('ol', 'chips');
  chips.setAttribute('aria-label', 'Stations in route order');
  var chipBtns = stations.map(function (s) {
    var li = h('li');
    var b = h('button', 'chip');
    b.type = 'button';
    b.addEventListener('click', function () { tap(s.id); });
    li.appendChild(b);
    chips.appendChild(li);
    return b;
  });
  var legend = null;
  if (stations.some(hasDrugs)) {
    legend = h('ul', 'legend');
    var li = h('li');
    put(li, shapeGlyph('drug'), h('span', null, 'A drug acts here'));
    legend.appendChild(li);
  }
  var panel = h('section', 'panel');
  var live = h('p', 'sr');
  live.setAttribute('aria-live', 'polite');
  put(viz, bar, quizTop, host, chips, legend);
  put(side, panel, live);
  put(work, viz, side);
  put(APP, work, pageFoot());

  var stage = new Stage(host, {
    ariaLabel: '3D model: ' + DATA.title + '. The numbered list below has every station.',
    fallbackHint: 'Every station and its details are in the numbered list below.',
    theta: nephron ? 0.32 : 0.5,
    phi: 1.42,
    build: nephron ? buildNephron : buildCurve,
    labelFor: labelFor,
    onPick: function (id) { tap(id); },
    onReady: function (s) { s.update(st); }
  });

  function tap(id) {
    if (st.mode === 'test') { if (q) q.answer(id); return; }
    select(byId[id]._i, true);
  }
  function select(i, fly) {
    st.sel = i;
    renderStation();
    refresh();
    if (fly && stage.ready) stage.focus(stations[i].id, 0.74);
    live.textContent = 'Showing ' + stations[i].label;
    revealChip(chips, chipBtns[i]);
  }
  function setMode(m) {
    st.mode = m;
    st.marks = {};
    viz.classList.toggle('is-test', m === 'test');
    quizTop.hidden = m !== 'test';
    if (m === 'test') {
      hint.textContent = stage.failed ? 'Choose the station from the list below.' : 'Tap the place on the model, or its number below.';
      q = new Quiz(quiz, {
        panel: panel, top: quizTop, hint: hint.textContent, nameOf: nameOf, citeOf: citeOf,
        onMark: function (marks) { st.marks = marks; refresh(); }
      });
      q.restart();
      if (stage.ready) stage.home();
    } else {
      q = null;
      hint.textContent = stageHint();
      renderStation();
      refresh();
    }
  }

  function labelFor(id) {
    var s = byId[id], mark = st.marks[id];
    if (st.mode === 'test') return { text: String(s._i + 1), cls: 'is-num' + (mark ? ' is-' + mark : ''), priority: mark ? 2 : 1 };
    var sel = s._i === st.sel;
    return { text: s.label, cls: sel ? 'is-sel' : '', priority: sel ? 2 : 0 };
  }

  function refresh() {
    var test = st.mode === 'test';
    chipBtns.forEach(function (b, i) {
      var s = stations[i], mark = st.marks[s.id];
      clear(b);
      put(b, h('span', 'num', String(i + 1)));
      if (!test || stage.failed) put(b, h('span', null, s.label));
      if (!test && hasDrugs(s)) put(b, icon('drug', 'rx'));
      if (mark) put(b, icon(mark === 'right' ? 'check' : 'cross'));
      b.className = 'chip' + (mark ? ' is-' + mark : '');
      if (!test && i === st.sel) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current');
      if (test && !stage.failed) {
        b.setAttribute('aria-label', 'Station ' + (i + 1) + (mark === 'right' ? ', the answer' : mark === 'wrong' ? ', your choice, not the answer' : ''));
      } else {
        b.removeAttribute('aria-label');
      }
    });
    if (stage.ready) stage.update(st);
  }

  function renderStation() {
    var s = stations[st.sel];
    clear(panel);
    put(panel, h('p', 'kicker', 'Station ' + (st.sel + 1) + ' of ' + n), h('h2', null, s.label));
    if (s.role) put(panel, h('p', 'role', s.role));
    // Each fact shows its source: its own cite, else the station's (the one the builder accepted it under).
    var shown = !!s.detail;
    if (s.detail) put(panel, para('lead', s.detail), citeEl(s.cite));
    function cite(c) { if (!c) shown = true; return citeEl(c || s.cite); }
    if (s.facts && s.facts.length) {
      var dl = h('dl', 'facts');
      s.facts.forEach(function (f) {
        var row = h('div', 'fact'), dd = h('dd');
        put(dd, para('', f.text), cite(f.cite));
        put(row, h('dt', null, f.label), dd);
        dl.appendChild(row);
      });
      put(panel, dl);
    }
    if (hasDrugs(s)) {
      var ul = h('ul', 'drugs');
      s.drugs.forEach(function (d) {
        var li = h('li', 'drug'), body = h('div');
        put(body, h('strong', null, d.name), para('', d.action), cite(d.cite));
        put(li, icon('drug'), body);
        ul.appendChild(li);
      });
      put(panel, h('p', 'sub', 'Drugs that act here'), ul);
    }
    if (!shown) put(panel, citeEl(s.cite));
    var nav = h('div', 'nav');
    var prev = button('btn ghost', 'Previous', function () { select(st.sel - 1, true); }, 'prev');
    var next = button('btn', 'Next', function () { select(st.sel + 1, true); }, 'next', true);
    prev.disabled = st.sel === 0;
    next.disabled = st.sel === n - 1;
    put(nav, prev, next);
    put(panel, nav);
  }

  /* ---- 3D: shared pieces ---- */
  function markColor(cols, id) {
    var mark = st.marks[id];
    if (mark === 'right') return cols.right;
    if (mark === 'wrong') return cols.wrong;
    if (st.mode === 'explore' && byId[id]._i === st.sel) return cols.accent;
    return null;
  }
  function drugMarker(T, scene, at) {
    var m = material(T, { roughness: 0.4 });
    var mesh = new T.Mesh(new T.OctahedronGeometry(0.1, 0), m);
    mesh.position.copy(at);
    mesh.rotation.y = 0.5;
    scene.add(mesh);
    return m;
  }

  function buildNephron(T, ctx) {
    var scene = ctx.scene, P = NEPHRON;
    var V = function (a) { return new T.Vector3(a[0], a[1], a[2]); };
    var G = V(P.glom);
    var route = new T.CatmullRomCurve3(P.route.map(V), false, 'centripetal');
    var last = P.route.length - 1;
    var segs = {};
    SEG_ORDER.forEach(function (name, k) {
      var b = P.bounds[name];
      var own = SEG_R[name];
      var r0 = k > 0 ? (own + SEG_R[SEG_ORDER[k - 1]]) / 2 : own;
      var r1 = k < SEG_ORDER.length - 1 ? (own + SEG_R[SEG_ORDER[k + 1]]) / 2 : own;
      var curve = subCurve(T, route, b[0] / last, b[1] / last, 20 * (b[1] - b[0]));
      var tubular = Math.max(32, Math.round(curve.getLength() * 44));
      var geo = taperTube(T, curve, tubular, 18, function (u) {
        return own + (r0 - own) * smooth01(1 - u / 0.14) + (r1 - own) * smooth01((u - 0.86) / 0.14);
      });
      var mat = material(T);
      scene.add(new T.Mesh(geo, mat));
      segs[name] = { curve: curve, mat: mat, r: own };
    });
    var duct = new T.CatmullRomCurve3(P.duct.map(V), false, 'centripetal');
    var ductMat = material(T);
    scene.add(new T.Mesh(taperTube(T, duct, 120, 18, function () { return SEG_R['collecting-duct']; }), ductMat));
    segs['collecting-duct'] = { curve: duct, mat: ductMat, r: SEG_R['collecting-duct'], lo: 0.34, hi: 0.9 };

    function cap(at, r, mat) {
      var m = new T.Mesh(new T.SphereGeometry(r, 20, 14), mat);
      m.position.copy(at);
      scene.add(m);
    }
    cap(route.getPoint(0), SEG_R['proximal-tubule'], segs['proximal-tubule'].mat);
    cap(route.getPoint(1), SEG_R['distal-tubule'], segs['distal-tubule'].mat);
    cap(duct.getPoint(0), SEG_R['collecting-duct'], ductMat);
    cap(duct.getPoint(1), SEG_R['collecting-duct'], ductMat);

    /* Glomerulus: a translucent capsule around a tuft of capillary loops, with its two arterioles. */
    var capsuleMat = material(T, { transparent: true, opacity: 0.24, depthWrite: false, side: T.DoubleSide, roughness: 0.3 });
    var capsule = new T.Mesh(new T.SphereGeometry(P.capsule, 48, 32), capsuleMat);
    capsule.position.copy(G);
    capsule.renderOrder = 2;
    scene.add(capsule);
    var tuftMat = material(T, { roughness: 0.5 });
    var golden = Math.PI * (3 - Math.sqrt(5));
    for (var i = 0; i < 22; i++) {
      var yy = 1 - (i / 21) * 2, rr = Math.sqrt(1 - yy * yy), th = golden * i;
      var ball = new T.Mesh(new T.SphereGeometry(0.085, 16, 12), tuftMat);
      ball.position.set(G.x + Math.cos(th) * rr * 0.22, G.y + yy * 0.22, G.z + Math.sin(th) * rr * 0.22);
      scene.add(ball);
    }
    var vesselMat = material(T, { roughness: 0.5 });
    [[P.afferent, 0.075], [P.efferent, 0.06]].forEach(function (v) {
      var c = new T.CatmullRomCurve3(v[0].map(V), false, 'centripetal');
      scene.add(new T.Mesh(taperTube(T, c, 64, 14, function () { return v[1]; }), vesselMat));
      cap(c.getPoint(1), v[1], vesselMat);
    });

    /* Cortex and medulla as two flat panels behind the nephron, with the boundary line. */
    /* Two full-bleed bands, wider than any view, so no panel edge shows when the model turns. */
    var by = P.boundaryY, zb = -0.62, xl = -7, xr = 7;
    var cortexShape = new T.Shape();
    cortexShape.moveTo(xl, by); cortexShape.lineTo(xr, by); cortexShape.lineTo(xr, 7); cortexShape.lineTo(xl, 7);
    var medShape = new T.Shape();
    medShape.moveTo(xl, by); medShape.lineTo(xr, by); medShape.lineTo(xr, -7); medShape.lineTo(xl, -7);
    var cortexMat = new T.MeshBasicMaterial({ side: T.DoubleSide });
    var medMat = new T.MeshBasicMaterial({ side: T.DoubleSide });
    var cortex = new T.Mesh(new T.ShapeGeometry(cortexShape), cortexMat);
    var medulla = new T.Mesh(new T.ShapeGeometry(medShape), medMat);
    cortex.position.z = zb;
    medulla.position.z = zb;
    scene.add(cortex, medulla);
    var lineMat = new T.LineBasicMaterial();
    var lineGeo = new T.BufferGeometry().setFromPoints([new T.Vector3(xl, by, zb + 0.01), new T.Vector3(xr, by, zb + 0.01)]);
    scene.add(new T.Line(lineGeo, lineMat));

    /* Stations: spread along their segment, with a collar and, where a drug acts, a marker. */
    var perSeg = {};
    stations.forEach(function (s) { (perSeg[s.segment] = perSeg[s.segment] || []).push(s); });
    var centre = new T.Vector3(0.1, 0, 0);
    var items = [], collars = {}, markers = [];
    stations.forEach(function (s) {
      var pos, r;
      if (s.segment === 'glomerulus') {
        pos = G.clone();
        r = P.capsule;
        if (hasDrugs(s)) markers.push(drugMarker(T, scene, G.clone().add(new T.Vector3(0.08, P.capsule + 0.2, 0.1))));
      } else {
        var seg = segs[s.segment], list = perSeg[s.segment], k = list.indexOf(s);
        var lo = seg.lo || 0, hi = seg.hi || 1;
        var u = lo + (hi - lo) * (k + 1) / (list.length + 1);
        var tangent = seg.curve.getTangentAt(u);
        pos = seg.curve.getPointAt(u);
        r = seg.r * 1.7;
        var cm = material(T, { roughness: 0.35 });
        var collar = new T.Mesh(new T.TorusGeometry(seg.r * 1.45, Math.max(0.022, seg.r * 0.26), 12, 40), cm);
        collar.position.copy(pos);
        collar.quaternion.setFromUnitVectors(new T.Vector3(0, 0, 1), tangent);
        scene.add(collar);
        collars[s.id] = cm;
        if (hasDrugs(s)) {
          var sideways = new T.Vector3().crossVectors(tangent, new T.Vector3(0, 0, 1)).normalize();
          if (sideways.dot(pos.clone().sub(centre)) < 0) sideways.negate();
          markers.push(drugMarker(T, scene, pos.clone().addScaledVector(sideways, seg.r * 1.6 + 0.17)));
        }
      }
      items.push({ id: s.id, pos: pos, r: r });
    });

    var cols = null;
    function paint() {
      if (!cols) return;
      Object.keys(segs).forEach(function (name) { segs[name].mat.color.copy(cols.tissue); });
      capsuleMat.color.copy(cols.tissue);
      capsuleMat.opacity = 0.24;
      stations.forEach(function (s) {
        var c = markColor(cols, s.id);
        if (s.segment === 'glomerulus') {
          if (c) { capsuleMat.color.copy(c); capsuleMat.opacity = 0.42; }
          return;
        }
        collars[s.id].color.copy(c || cols.ink);
        if (c) segs[s.segment].mat.color.copy(cols.tissue).lerp(c, 0.7);
      });
    }
    return {
      items: items,
      /* Named at the stage's left margin, either side of the boundary line, clear of the tubule. */
      regions: [
        { text: 'Cortex', pos: new T.Vector3(-3, by, zb), along: new T.Vector3(3, by, zb), place: 'above' },
        { text: 'Medulla', pos: new T.Vector3(-3, by, zb), along: new T.Vector3(3, by, zb), place: 'below' }
      ],
      center: new T.Vector3(0.1, -0.15, 0),
      half: new T.Vector3(2.85, 3.55, 1.2),
      radius: 4.6,
      theme: function (col) {
        cols = { tissue: col('--tissue'), accent: col('--accent'), right: col('--right'), wrong: col('--wrong'), ink: col('--ink-2') };
        tuftMat.color.copy(col('--vessel'));
        vesselMat.color.copy(col('--vessel'));
        cortexMat.color.copy(col('--region-a'));
        medMat.color.copy(col('--region-b'));
        lineMat.color.copy(col('--line-2'));
        markers.forEach(function (m) { m.color.copy(col('--inhibit')); });
        paint();
      },
      highlight: paint
    };
  }

  function buildCurve(T, ctx) {
    var scene = ctx.scene;
    function at(t) {
      return new T.Vector3(1.6 * Math.sin(t * Math.PI * 1.5), 2.6 - 5.2 * t, 0.9 * Math.cos(t * Math.PI * 1.5));
    }
    var pts = stations.map(function (s, i) { return at(i / (n - 1)); });
    var curve = new T.CatmullRomCurve3([at(-0.1)].concat(pts, [at(1.1)]), false, 'centripetal');
    var tubeMat = material(T);
    scene.add(new T.Mesh(taperTube(T, curve, 260, 14, function (u) {
      return 0.065 * (0.25 + 0.75 * smooth01(Math.min(u, 1 - u) / 0.06));
    }), tubeMat));
    /* Direction of travel: a small cone halfway between each pair of stations. */
    var coneMat = material(T);
    var spans = n + 1;
    for (var i = 1; i < n; i++) {
      var t = (i + 0.5) / spans;
      var cone = new T.Mesh(new T.ConeGeometry(0.11, 0.26, 20), coneMat);
      cone.position.copy(curve.getPoint(t));
      cone.quaternion.setFromUnitVectors(new T.Vector3(0, 1, 0), curve.getTangent(t));
      scene.add(cone);
    }
    var items = [], mats = {}, meshes = {}, markers = [];
    stations.forEach(function (s, i) {
      var m = material(T, { roughness: 0.38 });
      var ball = new T.Mesh(new T.SphereGeometry(0.19, 32, 20), m);
      ball.position.copy(pts[i]);
      scene.add(ball);
      mats[s.id] = m;
      meshes[s.id] = ball;
      if (hasDrugs(s)) {
        var out = new T.Vector3(pts[i].x >= 0 ? 1 : -1, 0.35, 0.25).normalize();
        markers.push(drugMarker(T, scene, pts[i].clone().addScaledVector(out, 0.36)));
      }
      items.push({ id: s.id, pos: pts[i], r: 0.19 });
    });
    var cols = null;
    function paint() {
      if (!cols) return;
      stations.forEach(function (s) {
        var c = markColor(cols, s.id);
        mats[s.id].color.copy(c || cols.node);
        meshes[s.id].scale.setScalar(c ? 1.22 : 1);
      });
    }
    return {
      items: items,
      center: new T.Vector3(0, 0, 0),
      half: new T.Vector3(1.9, 2.95, 1.0),
      radius: 3.6,
      theme: function (col) {
        cols = { node: col('--node'), accent: col('--accent'), right: col('--right'), wrong: col('--wrong') };
        tubeMat.color.copy(col('--tissue'));
        coneMat.color.copy(col('--edge'));
        markers.forEach(function (m) { m.color.copy(col('--inhibit')); });
        paint();
      },
      highlight: paint
    };
  }

  renderStation();
  refresh();
}

pathwayPage();
