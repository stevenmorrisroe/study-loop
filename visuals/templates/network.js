/* network.js: parts joined by typed, directed links, laid out in layers top to bottom.
   Layout (computed here, deterministic): cycles are broken at DFS back edges, each part goes on
   the layer after its deepest feeder (longest path), parts with no feeders sit just above their
   first target, two barycentre sweeps order each layer, and the layers bend round a shallow arc
   so turning the model shows depth. Drugs that only act on others float in front of their target.
   Links are drawn so they differ by more than colour: activates (arrow), converts to (thick
   arrow), inhibits (dashed with a bar end), branches to (dotted). */

function citeInline(text) {
  if (!text) return null;
  var s = h('span', 'cite');
  put(s, icon('source'), h('span', null, text));
  return s;
}

function networkPage() {
  var nodes = DATA.nodes, links = DATA.links, quiz = DATA.quiz || [];
  var byId = {};
  nodes.forEach(function (nd, i) { nd._i = i; nd.out = []; nd.inn = []; nd.role = nd.role || 'agent'; byId[nd.id] = nd; });
  links.forEach(function (l, k) { l._k = k; byId[l.from].out.push(l); byId[l.to].inn.push(l); });

  /* ---- Layout ---- */
  var order = layout();
  function layout() {
    nodes.forEach(function (nd) { nd.sat = nd.role === 'drug' && nd.inn.length === 0 && nd.out.length > 0; });
    var main = nodes.filter(function (nd) { return !nd.sat; });
    var back = {}, seen = {};
    function dfs(nd) {
      seen[nd.id] = 1;
      nd.out.forEach(function (l) {
        var t = byId[l.to];
        if (t.sat) return;
        if (seen[t.id] === 1) back[l._k] = true;
        else if (!seen[t.id]) dfs(t);
      });
      seen[nd.id] = 2;
    }
    main.forEach(function (nd) { if (!seen[nd.id]) dfs(nd); });
    function fwdOut(nd) { return nd.out.filter(function (l) { return !back[l._k] && !byId[l.to].sat; }); }
    function fwdIn(nd) { return nd.inn.filter(function (l) { return !back[l._k] && !byId[l.from].sat; }); }
    links.forEach(function (l) { l.back = !!back[l._k]; });

    var indeg = {};
    main.forEach(function (nd) { indeg[nd.id] = fwdIn(nd).length; nd.layer = 0; });
    var queue = main.filter(function (nd) { return indeg[nd.id] === 0; }), topo = [];
    while (queue.length) {
      var cur = queue.shift();
      topo.push(cur);
      fwdOut(cur).forEach(function (l) {
        var t = byId[l.to];
        t.layer = Math.max(t.layer, cur.layer + 1);
        if (--indeg[t.id] === 0) queue.push(t);
      });
    }
    topo.slice().reverse().forEach(function (nd) {
      var outs = fwdOut(nd);
      if (!fwdIn(nd).length && outs.length) {
        nd.layer = Math.max(0, Math.min.apply(null, outs.map(function (l) { return byId[l.to].layer; })) - 1);
      }
    });
    var maxL = 0;
    main.forEach(function (nd) { maxL = Math.max(maxL, nd.layer); });
    var rows = [];
    for (var i = 0; i <= maxL; i++) rows.push([]);
    main.forEach(function (nd) { rows[nd.layer].push(nd); });
    rows = rows.filter(function (r) { return r.length; });
    rows.forEach(function (r, li) { r.forEach(function (nd, k) { nd.layer = li; nd.k = k; }); });
    function cx(nd) { return nd.k - (rows[nd.layer].length - 1) / 2; }
    function sweep(li, neigh) {
      var r = rows[li];
      var key = r.map(function (nd) {
        var ns = neigh(nd);
        if (!ns.length) return cx(nd);
        return ns.reduce(function (a, m) { return a + cx(m); }, 0) / ns.length;
      });
      var idx = r.map(function (nd, j) { return j; }).sort(function (a, b) { return (key[a] - key[b]) || (a - b); });
      rows[li] = idx.map(function (j) { return r[j]; });
      rows[li].forEach(function (nd, k) { nd.k = k; });
    }
    for (var pass = 0; pass < 2; pass++) {
      for (var d = 1; d < rows.length; d++) {
        sweep(d, function (nd) { return fwdIn(nd).map(function (l) { return byId[l.from]; }).filter(function (m) { return m.layer < nd.layer; }); });
      }
      for (var u = rows.length - 2; u >= 0; u--) {
        sweep(u, function (nd) { return fwdOut(nd).map(function (l) { return byId[l.to]; }).filter(function (m) { return m.layer > nd.layer; }); });
      }
    }
    /* Straighten: each part moves towards the mean x of its linked parts, keeping its layer's
       order and at least DX apart, so chains run down rather than across. */
    var DX = 1.9, DY = 1.25, R = 6.5, nL = rows.length;
    function linked(nd) {
      return fwdIn(nd).map(function (l) { return byId[l.from]; }).concat(fwdOut(nd).map(function (l) { return byId[l.to]; }));
    }
    main.forEach(function (nd) { nd.x = cx(nd) * DX; });
    for (var it = 0; it < 8; it++) {
      rows.forEach(function (r) {
        var want = r.map(function (nd) {
          var ns = linked(nd);
          return ns.length ? ns.reduce(function (a, m) { return a + m.x; }, 0) / ns.length : nd.x;
        });
        var xs = [], shift = 0;
        want.forEach(function (wx, k) { xs[k] = k ? Math.max(wx, xs[k - 1] + DX) : wx; shift += wx - xs[k]; });
        shift /= r.length;
        r.forEach(function (nd, k) { nd.x = xs[k] + shift; });
      });
    }
    var x0 = Infinity, x1 = -Infinity;
    main.forEach(function (nd) { x0 = Math.min(x0, nd.x); x1 = Math.max(x1, nd.x); });
    rows.forEach(function (r, li) {
      r.forEach(function (nd) {
        var th = (nd.x - (x0 + x1) / 2) / R;
        nd.p = [R * Math.sin(th), ((nL - 1) / 2 - li) * DY, R * Math.cos(th) - R];
      });
    });
    var perTarget = {};
    var sats = nodes.filter(function (nd) { return nd.sat; });
    sats.forEach(function (nd) {
      var ts = nd.out.map(function (l) { return byId[l.to]; });
      var b = [0, 0, 0];
      ts.forEach(function (t) { b[0] += t.p[0]; b[1] += t.p[1]; b[2] += t.p[2]; });
      b = b.map(function (v) { return v / ts.length; });
      var c = perTarget[ts[0].id] = (perTarget[ts[0].id] || 0) + 1;
      var outward = b[0] >= 0 ? 1 : -1;
      var sgn = c % 2 ? outward : -outward;
      nd.p = [b[0] + sgn * 0.95, b[1] + 0.42 + Math.floor((c - 1) / 2) * 0.42, b[2] + 0.8];
    });
    var reading = [];
    rows.forEach(function (r) { reading = reading.concat(r); });
    reading = reading.concat(sats);
    reading.forEach(function (nd, j) { nd.num = j + 1; });
    return reading;
  }

  var st = { mode: 'explore', sel: null, marks: {}, revealed: {}, last: null };
  var first = nodes.filter(function (nd) { return !nd.sat && nd.inn.length === 0; })[0] || order[0];
  st.sel = first.id;
  var q = null;
  function nameOf(id) { return byId[id] ? byId[id].label : id; }
  function citeOf(id) { return byId[id] ? byId[id].cite : null; }

  /* ---- Page ---- */
  APP.appendChild(pageHead('Network'));
  var work = h('div', 'work'), viz = h('div', 'viz'), side = h('div', 'side');
  var bar = h('div', 'bar');
  var modes = [['explore', 'Explore'], ['recall', 'Recall']];
  if (quiz.length) modes.push(['test', 'Test me']);
  var modeSeg = segmented('Mode', modes, 'explore', setMode);
  var hint = h('p', 'q-hint', stageHint());
  put(bar, modeSeg.el, hint);
  var quizTop = h('div', 'quiz-top');
  quizTop.hidden = true;
  var host = h('div');
  var chips = h('ol', 'chips');
  chips.setAttribute('aria-label', 'Parts, top to bottom');
  var chipBtns = {};
  order.forEach(function (nd) {
    var li = h('li'), b = h('button', 'chip');
    b.type = 'button';
    b.addEventListener('click', function () { tap(nd.id); });
    li.appendChild(b);
    chips.appendChild(li);
    chipBtns[nd.id] = b;
  });
  var legend = h('ul', 'legend');
  ['activates', 'converts', 'inhibits', 'branches'].forEach(function (t) {
    if (!links.some(function (l) { return l.type === t; })) return;
    var li = h('li'), w = LINK_WORDS[t][0];
    put(li, linkGlyph(t), h('span', null, w.charAt(0).toUpperCase() + w.slice(1)));
    legend.appendChild(li);
  });
  [['drug', 'Drug'], ['outcome', 'Outcome']].forEach(function (r) {
    if (!nodes.some(function (nd) { return nd.role === r[0]; })) return;
    var li = h('li');
    put(li, shapeGlyph(r[0]), h('span', null, r[1]));
    legend.appendChild(li);
  });
  var panel = h('section', 'panel');
  var live = h('p', 'sr');
  live.setAttribute('aria-live', 'polite');
  put(viz, bar, quizTop, host, chips, legend);
  put(side, panel, live);
  put(work, viz, side);
  put(APP, work, pageFoot());

  var stage = new Stage(host, {
    ariaLabel: '3D network: ' + DATA.title + '. The list below has every part.',
    fallbackHint: 'Every part and its links are in the list below.',
    theta: 0.16,
    phi: 1.38,
    labelMode: 'below',
    build: build,
    labelFor: labelFor,
    onPick: function (id) { tap(id); },
    onReady: function (s) { s.update(st); }
  });

  function tap(id) {
    if (st.mode === 'test') { if (q) q.answer(id); return; }
    if (st.mode === 'recall') {
      st.revealed[id] = true;
      st.last = id;
      renderRecall();
      refresh();
      live.textContent = byId[id].num + ' is ' + byId[id].label;
      return;
    }
    select(id, true);
  }
  function select(id, fly) {
    st.sel = id;
    renderNode();
    refresh();
    if (fly && stage.ready) stage.focus(id, 0.8);
    live.textContent = 'Showing ' + byId[id].label;
    revealChip(chips, chipBtns[id]);
  }
  function setMode(m) {
    st.mode = m;
    st.marks = {};
    q = null;
    viz.classList.toggle('is-test', m === 'test');
    quizTop.hidden = m !== 'test';
    if (m === 'test') {
      hint.textContent = stage.failed ? 'Choose the part from the list below.' : 'Tap the part on the model, or its number below.';
      q = new Quiz(quiz, { panel: panel, top: quizTop, hint: hint.textContent, nameOf: nameOf, citeOf: citeOf,
        onMark: function (marks) { st.marks = marks; refresh(); } });
      q.restart();
    } else if (m === 'recall') {
      st.revealed = {};
      st.last = null;
      hint.textContent = 'Each name is hidden behind a number. Tap one to check yourself.';
      renderRecall();
      refresh();
    } else {
      hint.textContent = stageHint();
      renderNode();
      refresh();
    }
    if (stage.ready) stage.home();
  }

  function lit(id) {
    var down = {}, up = {}, downEdge = {}, upEdge = {}, stack = [id], x;
    while (stack.length) {
      x = stack.pop();
      byId[x].out.forEach(function (l) {
        downEdge[l._k] = true;
        if (!down[l.to] && l.to !== id) { down[l.to] = true; stack.push(l.to); }
      });
    }
    stack = [id];
    while (stack.length) {
      x = stack.pop();
      byId[x].inn.forEach(function (l) {
        upEdge[l._k] = true;
        if (!up[l.from] && l.from !== id) { up[l.from] = true; stack.push(l.from); }
      });
    }
    return { down: down, up: up, downEdge: downEdge, upEdge: upEdge };
  }

  function hidden(nd) {
    if (st.mode === 'test') return !stage.failed;
    if (st.mode === 'recall') return !st.revealed[nd.id];
    return false;
  }
  function labelFor(id) {
    var nd = byId[id], mark = st.marks[id];
    if (st.mode !== 'explore') {
      var hide = st.mode === 'test' || !st.revealed[id];
      return { text: hide ? String(nd.num) : nd.label, cls: (hide ? 'is-num' : '') + (mark ? ' is-' + mark : ''), priority: mark ? 2 : 1 };
    }
    var hl = lit(st.sel);
    var on = id === st.sel || hl.down[id] || hl.up[id];
    return {
      text: nd.label,
      cls: id === st.sel ? 'is-sel' : (nd.role === 'drug' ? 'is-drug' : ''),
      priority: id === st.sel ? 3 : (on ? 1 : 0),
      dim: !on
    };
  }

  function refresh() {
    order.forEach(function (nd) {
      var b = chipBtns[nd.id], mark = st.marks[nd.id], hide = hidden(nd);
      clear(b);
      if (st.mode === 'explore') put(b, nd.role === 'agent' ? null : shapeGlyph(nd.role));
      else put(b, h('span', 'num', String(nd.num)));
      if (!hide) put(b, h('span', null, nd.label));
      if (mark) put(b, icon(mark === 'right' ? 'check' : 'cross'));
      b.className = 'chip' + (nd.role === 'drug' ? ' is-drug' : '') + (mark ? ' is-' + mark : '') + (st.mode === 'explore' && nd.role === 'agent' ? ' plain' : '');
      if (st.mode === 'explore' && nd.id === st.sel) b.setAttribute('aria-current', 'true'); else b.removeAttribute('aria-current');
      if (hide) b.setAttribute('aria-label', 'Part ' + nd.num + (mark === 'right' ? ', the answer' : mark === 'wrong' ? ', your choice, not the answer' : ''));
      else b.removeAttribute('aria-label');
    });
    if (stage.ready) stage.update(st);
  }

  // Each fact shows its source: its own cite, else the node's (the one the builder accepted it under).
  function factsList(nd) {
    if (!nd.facts || !nd.facts.length) return null;
    var dl = h('dl', 'facts');
    nd.facts.forEach(function (f) {
      var row = h('div', 'fact'), dd = h('dd');
      put(dd, para('', f.text), citeEl(f.cite || nd.cite));
      put(row, h('dt', null, f.label), dd);
      dl.appendChild(row);
    });
    return dl;
  }
  function linkList(title, list, dirIdx, end) {
    if (!list.length) return [];
    var ul = h('ul', 'links');
    list.forEach(function (l) {
      var other = byId[l[end]];
      var li = h('li'), b = h('button', 'link-btn'), what = h('span', 'what');
      b.type = 'button';
      put(what, h('span', 'verb', LINK_WORDS[l.type][dirIdx]), h('span', 'name', other.label),
        l.note ? h('span', 'note', l.note) : null, citeInline(l.cite));
      put(b, linkGlyph(l.type), what);
      b.addEventListener('click', function () { select(other.id, true); });
      li.appendChild(b);
      ul.appendChild(li);
    });
    return [h('p', 'sub', title), ul];
  }
  function tagsFor(nd) {
    var tags = h('div', 'tags');
    if (nd.role === 'drug') {
      var t = h('span', 'tag drug');
      put(t, icon('drug'), h('span', null, 'Drug'));
      tags.appendChild(t);
    }
    if (nd.role === 'outcome') put(tags, h('span', 'tag', 'Outcome'));
    if (nd.group) put(tags, h('span', 'tag', nd.group));
    return tags.childNodes.length ? tags : null;
  }
  function renderNode() {
    var nd = byId[st.sel];
    clear(panel);
    var inherited = (nd.facts || []).some(function (f) { return !f.cite; });
    put(panel, tagsFor(nd), h('h2', null, nd.label), para('lead', nd.detail), nd.detail ? citeEl(nd.cite) : null, factsList(nd));
    linkList('Leads to', nd.out, 0, 'to').forEach(function (e) { panel.appendChild(e); });
    linkList('Fed by', nd.inn, 1, 'from').forEach(function (e) { panel.appendChild(e); });
    if (!nd.detail && !inherited) put(panel, citeEl(nd.cite));
  }
  function renderRecall() {
    clear(panel);
    var count = Object.keys(st.revealed).length;
    var row = h('div', 'bar');
    put(row, h('p', 'tally', count + ' of ' + nodes.length + ' named'),
      button('btn ghost', 'Hide all again', function () { setMode('recall'); }, 'reset'));
    put(panel, h('p', 'kicker', 'Recall'), h('h2', null, 'Name each part'),
      h('p', 'lead', 'Say what each number is, then tap it on the model or in the list to check.'), row);
    if (st.last) {
      var nd = byId[st.last];
      var box = h('div', 'reveal');
      put(box, h('p', 'kicker', 'Number ' + nd.num), h('h3', null, nd.label), para('lead', nd.detail), citeEl(nd.cite));
      put(panel, box);
    }
  }

  /* ---- 3D ---- */
  function build(T, ctx) {
    var scene = ctx.scene;
    var P = function (nd) { return new T.Vector3(nd.p[0], nd.p[1], nd.p[2]); };
    var RAD = { agent: 0.2, drug: 0.22, outcome: 0.24 };
    var parts = {};
    /* Shapes match the legend: agent a ball, drug a diamond, outcome a pill lying across. */
    function pill(m) {
      var g = new T.Group(), r = 0.14, len = 0.34;
      var body = new T.Mesh(new T.CylinderGeometry(r, r, len, 32), m);
      body.rotation.z = Math.PI / 2;
      g.add(body);
      [-1, 1].forEach(function (sx) {
        var end = new T.Mesh(new T.SphereGeometry(r, 24, 16), m);
        end.position.x = sx * len / 2;
        g.add(end);
      });
      return g;
    }
    nodes.forEach(function (nd) {
      var m = material(T, { roughness: nd.role === 'drug' ? 0.35 : 0.5 });
      var mesh = nd.role === 'outcome' ? pill(m)
        : new T.Mesh(nd.role === 'drug' ? new T.OctahedronGeometry(0.23, 0) : new T.SphereGeometry(0.2, 32, 20), m);
      mesh.position.copy(P(nd));
      if (nd.role === 'drug') mesh.rotation.y = 0.6;
      scene.add(mesh);
      parts[nd.id] = { mesh: mesh, mat: m };
    });
    var Y = new T.Vector3(0, 1, 0);
    var edges = links.map(function (l) {
      var a = byId[l.from], b = byId[l.to], A = P(a), B = P(b);
      var dir = B.clone().sub(A).normalize();
      var head = l.type === 'converts' ? 0.26 : l.type === 'activates' ? 0.22 : 0;
      var start = A.clone().addScaledVector(dir, RAD[a.role] + 0.05);
      var end = B.clone().addScaledVector(dir, -(RAD[b.role] + 0.05 + head));
      var mid = start.clone().lerp(end, 0.5).add(new T.Vector3(0, 0, 0.3));
      if (Math.abs(B.y - A.y) < 0.3) mid.y += 0.45;
      if (l.back) mid.x += (mid.x >= 0 ? 1 : -1) * 1.1;
      var curve = new T.QuadraticBezierCurve3(start, mid, end);
      var mat = material(T, { roughness: 0.6 });
      var tan = curve.getTangent(1);
      if (l.type === 'activates' || l.type === 'converts') {
        var thick = l.type === 'converts';
        scene.add(new T.Mesh(new T.TubeGeometry(curve, 40, thick ? 0.045 : 0.026, 10, false), mat));
        var cone = new T.Mesh(new T.ConeGeometry(thick ? 0.115 : 0.085, head, 24), mat);
        cone.position.copy(end).addScaledVector(tan, head / 2);
        cone.quaternion.setFromUnitVectors(Y, tan);
        scene.add(cone);
      } else if (l.type === 'inhibits') {
        var nseg = Math.max(3, Math.round(curve.getLength() / 0.15));
        if (nseg % 2 === 0) nseg += 1;
        for (var i = 0; i < nseg; i += 2) {
          scene.add(new T.Mesh(new T.TubeGeometry(subCurve(T, curve, i / nseg, (i + 1) / nseg, 6), 6, 0.028, 8, false), mat));
        }
        var barEnd = new T.Mesh(new T.CylinderGeometry(0.14, 0.14, 0.045, 28), mat);
        barEnd.position.copy(end).addScaledVector(tan, 0.02);
        barEnd.quaternion.setFromUnitVectors(Y, tan);
        scene.add(barEnd);
      } else {
        var dots = Math.max(3, Math.round(curve.getLength() / 0.13));
        var dot = new T.SphereGeometry(0.033, 10, 8);
        for (var j = 0; j <= dots; j++) {
          var dm = new T.Mesh(dot, mat);
          dm.position.copy(curve.getPointAt(j / dots));
          scene.add(dm);
        }
      }
      return { l: l, mat: mat };
    });

    var lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
    nodes.forEach(function (nd) {
      for (var k = 0; k < 3; k++) { lo[k] = Math.min(lo[k], nd.p[k]); hi[k] = Math.max(hi[k], nd.p[k]); }
    });
    var center = new T.Vector3((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2);
    var half = new T.Vector3((hi[0] - lo[0]) / 2 + 0.5, (hi[1] - lo[1]) / 2 + 0.45, (hi[2] - lo[2]) / 2 + 0.4);

    var cols = null;
    function paint() {
      if (!cols) return;
      var hl = st.mode === 'explore' ? lit(st.sel) : null;
      nodes.forEach(function (nd) {
        var o = parts[nd.id], mark = st.marks[nd.id];
        var c = (nd.role === 'drug' ? cols.inhibit : nd.role === 'outcome' ? cols.edge : cols.node).clone();
        var big = false;
        if (mark) { c.copy(mark === 'right' ? cols.right : cols.wrong); big = true; }
        else if (hl) {
          if (nd.id === st.sel) { c.copy(cols.accent); big = true; }
          else if (hl.down[nd.id]) { if (nd.role !== 'drug') c.lerp(cols.accent, 0.5); }
          else if (hl.up[nd.id]) c.lerp(cols.ink, 0.2);
          else c.lerp(cols.stage, 0.72);
        }
        o.mat.color.copy(c);
        o.mesh.scale.setScalar(big ? 1.25 : 1);
      });
      edges.forEach(function (e) {
        var c = (e.l.type === 'inhibits' ? cols.inhibit : cols.edge).clone();
        if (hl) {
          if (hl.downEdge[e.l._k]) { if (e.l.type !== 'inhibits') c.copy(cols.accent); }
          else if (!hl.upEdge[e.l._k]) c.lerp(cols.stage, 0.75);
        }
        e.mat.color.copy(c);
      });
    }
    return {
      items: nodes.map(function (nd) { return { id: nd.id, pos: P(nd), r: RAD[nd.role] }; }),
      center: center,
      half: half,
      radius: Math.max(half.x, half.y, half.z) * 1.2,
      theme: function (col) {
        cols = { node: col('--node'), edge: col('--edge'), inhibit: col('--inhibit'), accent: col('--accent'),
          right: col('--right'), wrong: col('--wrong'), ink: col('--ink'), stage: col('--stage') };
        paint();
      },
      highlight: paint
    };
  }

  renderNode();
  refresh();
}

networkPage();
