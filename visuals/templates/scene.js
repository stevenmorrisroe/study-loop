/* scene.js: the 3D stage shared by pathway and network.
   - Waits for the three.js script (loaded async from cdnjs, r128, global THREE). If it does not
     arrive, or WebGL will not start, the stage says so and the HTML list keeps working.
   - Orbit is a small pointer-events controller: drag to turn, pinch or the buttons to zoom.
     touch-action: pan-y lets a vertical swipe scroll the page on a phone; a sideways drag turns
     the model. A plain mouse wheel scrolls the page; ctrl+wheel (trackpad pinch) zooms.
   - Labels are HTML projected from 3D positions every frame, so they stay crisp and themed.
   - Rendering happens on demand: only while something moves. */

var THREE_TIMEOUT_MS = 12000;

function waitForThree(ok, bad) {
  if (window.THREE) { ok(); return; }
  var done = false;
  var tag = document.getElementById('three-js');
  function finish() {
    if (done) return;
    done = true;
    clearTimeout(timer);
    clearInterval(poll);
    if (window.THREE) ok(); else bad('library');
  }
  if (tag) {
    tag.addEventListener('load', finish);
    tag.addEventListener('error', finish);
  }
  var poll = setInterval(function () { if (window.THREE) finish(); }, 250);
  var timer = setTimeout(finish, THREE_TIMEOUT_MS);
}

function linearColor(T, name) {
  var c = new T.Color();
  try { c.setStyle(cssVar(name) || '#888888'); } catch (e) { c.set(0x888888); }
  return c.convertSRGBToLinear();
}
function isDarkTheme() {
  var c = cssVar('--bg').replace('#', '');
  if (c.length !== 6) return false;
  var r = parseInt(c.slice(0, 2), 16), g = parseInt(c.slice(2, 4), 16), b = parseInt(c.slice(4, 6), 16);
  return (0.2126 * r + 0.7152 * g + 0.0722 * b) < 110;
}

/* A tube whose radius follows rFn(u), u from 0 to 1 along the curve. */
function taperTube(T, curve, tubular, radial, rFn) {
  var geo = new T.TubeGeometry(curve, tubular, 1, radial, false);
  var pos = geo.attributes.position;
  var c = new T.Vector3(), p = new T.Vector3();
  for (var j = 0; j <= tubular; j++) {
    var u = j / tubular;
    curve.getPointAt(u, c);
    var r = rFn(u);
    for (var k = 0; k <= radial; k++) {
      var idx = j * (radial + 1) + k;
      p.fromBufferAttribute(pos, idx).sub(c).multiplyScalar(r).add(c);
      pos.setXYZ(idx, p.x, p.y, p.z);
    }
  }
  pos.needsUpdate = true;
  geo.computeBoundingSphere();
  return geo;
}
/* The part of a curve between t0 and t1 (curve parameter), as its own smooth curve. */
function subCurve(T, curve, t0, t1, n) {
  var pts = [];
  n = n || 48;
  for (var i = 0; i <= n; i++) pts.push(curve.getPoint(t0 + (t1 - t0) * (i / n)));
  return new T.CatmullRomCurve3(pts, false, 'centripetal');
}
function material(T, extra) {
  var m = new T.MeshStandardMaterial({ roughness: 0.55, metalness: 0.0 });
  if (extra) for (var k in extra) if (Object.prototype.hasOwnProperty.call(extra, k)) m[k] = extra[k];
  return m;
}

/* host: an empty div. opts:
     ariaLabel, fallbackHint, theta, phi (starting view angles), labelMode ('side' or 'below'),
     build(T, ctx) -> model, labelFor(id) -> {text, cls, priority, dim}, onPick(id), onReady(stage).
   model: {items: [{id, pos, r}], regions: [{text, pos, along?, place?}], center, half?, radius,
     theme(col, dark), highlight(state)} */
function Stage(host, opts) {
  var S = this;
  S.ready = false;
  S.failed = false;
  host.className = 'stage';
  host.setAttribute('tabindex', '0');
  host.setAttribute('aria-label', opts.ariaLabel);
  var labelsEl = h('div', 'labels');
  labelsEl.setAttribute('aria-hidden', 'true');
  var note = h('p', 'stage-note', 'Schematic, not anatomical scale');
  var msg = h('div', 'stage-msg');
  put(msg, h('span', null, 'Loading the 3D view'));
  var tools = h('div', 'stage-tools');
  tools.hidden = true;
  put(host, labelsEl, note, msg, tools);

  S.fail = function (why) {
    if (S.failed) return;
    S.failed = true;
    host.className = 'stage is-failed';
    host.removeAttribute('tabindex');
    clear(host);
    var m = h('div', 'stage-msg');
    var reason = why === 'library' ? 'The 3D library did not load (no connection, or it was blocked).'
      : 'This browser has WebGL turned off or unavailable.';
    put(m, h('strong', null, 'The 3D view could not start here.'), h('span', null, reason + ' ' + opts.fallbackHint));
    host.appendChild(m);
  };

  /* Deferred one tick so the page has finished building (and holds this stage) before onReady. */
  waitForThree(function () {
    setTimeout(function () {
      try { start(window.THREE); } catch (e) { S.fail('webgl'); if (window.console) console.warn(e); }
    }, 0);
  }, S.fail);

  function start(T) {
    var canvas = document.createElement('canvas');
    var renderer;
    try {
      renderer = new T.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true, powerPreference: 'low-power' });
    } catch (e) { S.fail('webgl'); return; }
    if (!renderer.getContext()) { S.fail('webgl'); return; }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.outputEncoding = T.sRGBEncoding;
    renderer.setClearColor(0x000000, 0);
    canvas.addEventListener('webglcontextlost', function (e) { e.preventDefault(); S.fail('webgl'); });
    host.insertBefore(canvas, labelsEl);
    msg.remove();

    var scene = new T.Scene();
    var camera = new T.PerspectiveCamera(30, 1, 0.1, 400);
    scene.fog = new T.Fog(0xffffff, 10, 40);
    var hemi = new T.HemisphereLight(0xffffff, 0x777777, 0.8);
    var key = new T.DirectionalLight(0xffffff, 0.85);
    key.position.set(4, 8, 7);
    var rim = new T.DirectionalLight(0xffffff, 0.35);
    rim.position.set(-6, -3, -5);
    scene.add(hemi, key, rim);

    var model = opts.build(T, { scene: scene });
    var items = model.items;
    var byId = {};
    items.forEach(function (it) { byId[it.id] = it; });
    var regions = (model.regions || []).map(function (r) {
      var el = h('div', 'lbl is-region', r.text);
      labelsEl.appendChild(el);
      return { pos: r.pos, along: r.along, el: el, place: r.place };
    });
    var leaders = svg('svg', { 'class': 'leaders', 'aria-hidden': 'true', focusable: 'false' });
    labelsEl.insertBefore(leaders, labelsEl.firstChild);
    items.forEach(function (it) {
      it.el = h('div', 'lbl');
      it.leader = svg('line', { x1: '0', y1: '0', x2: '0', y2: '0' });
      it.leader.style.opacity = '0';
      leaders.appendChild(it.leader);
      labelsEl.appendChild(it.el);
    });

    var theta0 = opts.theta || 0.4, phi0 = opts.phi || 1.38;
    var view = { target: model.center.clone(), theta: theta0, phi: phi0, zoom: 1 };
    var fit = 10;
    var tween = null, idle = !REDUCED.matches, touched = false, visible = true, raf = 0;
    var t0 = performance.now(), last = t0;
    var v = new T.Vector3(), right = new T.Vector3();

    function applyTheme() {
      var dark = isDarkTheme();
      scene.fog.color.copy(linearColor(T, '--stage'));
      hemi.color.set(0xffffff);
      hemi.groundColor.copy(linearColor(T, '--stage'));
      hemi.intensity = dark ? 0.62 : 0.78;
      key.intensity = dark ? 0.95 : 0.85;
      rim.intensity = dark ? 0.45 : 0.3;
      model.theme(function (n) { return linearColor(T, n); }, dark);
      request();
    }
    function fitDistance() {
      var vf = camera.fov * Math.PI / 180;
      var hf = 2 * Math.atan(Math.tan(vf / 2) * camera.aspect);
      if (model.half) {
        var hx = Math.max(model.half.x, model.half.z);
        return Math.max(model.half.y / Math.tan(vf / 2), hx / Math.tan(hf / 2)) * 1.04 + hx * 0.55;
      }
      return model.radius / Math.sin(Math.min(vf, hf) / 2) * 1.04;
    }
    function resize() {
      var w = host.clientWidth, hh = host.clientHeight;
      if (!w || !hh) return;
      renderer.setSize(w, hh, false);
      camera.aspect = w / hh;
      camera.updateProjectionMatrix();
      fit = fitDistance();
      request();
    }
    function applyCamera() {
      var r = fit * view.zoom;
      var sp = Math.sin(view.phi);
      camera.position.set(view.target.x + r * sp * Math.sin(view.theta), view.target.y + r * Math.cos(view.phi),
        view.target.z + r * sp * Math.cos(view.theta));
      camera.lookAt(view.target);
      scene.fog.near = Math.max(0.1, r - model.radius * 0.4);
      scene.fog.far = r + model.radius * 2.6;
      camera.updateMatrixWorld();
    }
    function request() { if (!raf) raf = requestAnimationFrame(frame); }
    function frame(now) {
      raf = 0;
      var dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      var moving = false;
      if (tween) {
        var k = Math.min(1, (now - tween.start) / tween.dur);
        var e = k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
        view.target.lerpVectors(tween.from.target, tween.to.target, e);
        view.zoom = tween.from.zoom + (tween.to.zoom - tween.from.zoom) * e;
        view.theta = tween.from.theta + (tween.to.theta - tween.from.theta) * e;
        view.phi = tween.from.phi + (tween.to.phi - tween.from.phi) * e;
        if (k >= 1) tween = null; else moving = true;
      } else if (idle && !touched && visible && !document.hidden) {
        var t = (now - t0) / 1000;
        view.theta = theta0 + 0.32 * Math.sin(t * 0.22);
        moving = true;
      }
      applyCamera();
      renderer.render(scene, camera);
      placeLabels();
      if (moving) request();
      void dt;
    }
    function stopIdle() { touched = true; }

    function screenOf(pos) {
      v.copy(pos).project(camera);
      return { x: (v.x * 0.5 + 0.5) * host.clientWidth, y: (-v.y * 0.5 + 0.5) * host.clientHeight, behind: v.z > 1 };
    }
    function pixelRadius(it) {
      right.setFromMatrixColumn(camera.matrixWorld, 0).multiplyScalar(it.r).add(it.pos);
      var a = screenOf(it.pos), b = screenOf(right);
      return Math.hypot(a.x - b.x, a.y - b.y);
    }
    function overlaps(a, list) {
      for (var i = 0; i < list.length; i++) {
        var b = list[i];
        if (a.x < b.x + b.w + 3 && a.x + a.w + 3 > b.x && a.y < b.y + b.h + 2 && a.y + a.h + 2 > b.y) return true;
      }
      return false;
    }
    function clampRect(p, it, w, hh) {
      return { x: Math.max(6, Math.min(w - it.lw - 6, p.x)), y: Math.max(6, Math.min(hh - it.lh - 6, p.y)), w: it.lw, h: it.lh, key: p.key };
    }
    /* Places to try for a label, best first, each with a key so a label keeps its place from frame
       to frame while it stays free. "side" (routes): beside the point, on the side with more room,
       stepped up and down, then the other side. "below" (networks): under the node, above it, then
       beside it, then shifted along under or over it. */
    function candidates(s, it, w, hh) {
      var pr = Math.max(4, it.pr), gap = pr + 6, lw = it.lw, lh = it.lh, step = lh + 3, list = [];
      var R = { x: s.x + gap, y: s.y - lh / 2 }, L = { x: s.x - gap - lw, y: s.y - lh / 2 };
      var below = s.y + pr + 4, above = s.y - pr - 4 - lh;
      if (opts.labelMode === 'below') {
        list.push({ x: s.x - lw / 2, y: below, key: 'b' }, { x: s.x - lw / 2, y: above, key: 'a' },
          { x: R.x, y: R.y, key: 'r' }, { x: L.x, y: L.y, key: 'l' },
          { x: s.x - 12, y: below, key: 'br' }, { x: s.x - lw + 12, y: below, key: 'bl' },
          { x: s.x - 12, y: above, key: 'ar' }, { x: s.x - lw + 12, y: above, key: 'al' },
          { x: s.x - lw / 2, y: below + step, key: 'bb' }, { x: s.x - lw / 2, y: above - step, key: 'aa' });
      } else {
        var firstR = s.x < w * 0.6, A = firstR ? R : L, B = firstR ? L : R, ka = firstR ? 'r' : 'l', kb = firstR ? 'l' : 'r';
        [0, 1, -1, 2, -2, 3, -3].forEach(function (k) { list.push({ x: A.x, y: A.y + k * step, key: ka + k }); });
        [0, 1, -1, 2, -2].forEach(function (k) { list.push({ x: B.x, y: B.y + k * step, key: kb + k }); });
      }
      return list.map(function (p) { return clampRect(p, it, w, hh); });
    }
    function firstFree(list, obstacles, prefer) {
      for (var i = 0; i < list.length; i++) {
        if (list[i].key === prefer && !overlaps(list[i], obstacles)) return i;
      }
      for (var j = 0; j < list.length; j++) {
        if (!overlaps(list[j], obstacles)) return j;
      }
      return -1;
    }
    function placeLabels() {
      var w = host.clientWidth, hh = host.clientHeight;
      var taken = [
        { x: 0, y: 0, w: note.offsetWidth + 14, h: note.offsetHeight + 14 },
        { x: w - tools.offsetWidth - 12, y: hh - tools.offsetHeight - 12, w: tools.offsetWidth + 12, h: tools.offsetHeight + 12 }
      ];
      /* Region names (such as cortex and medulla) first, kept inside the stage; the parts' labels avoid
         them. A region given as a line (pos and along) is named where that line meets the left margin. */
      regions.forEach(function (r) {
        var s = screenOf(r.pos), rw = r.el.offsetWidth, rh = r.el.offsetHeight;
        if (r.along && !s.behind) {
          var b = screenOf(r.along);
          if (b.behind || Math.abs(b.x - s.x) < 1) s.behind = true;
          else s = { x: 8, y: s.y + (8 - s.x) / (b.x - s.x) * (b.y - s.y), behind: false };
        }
        var y0 = r.place === 'above' ? s.y - rh - 2 : r.place === 'below' ? s.y + 2 : s.y - rh / 2;
        var x = Math.round(Math.max(6, Math.min(w - rw - 6, s.x))), y = Math.round(Math.max(6, Math.min(hh - rh - 6, y0)));
        r.el.style.opacity = s.behind ? '0' : '1';
        r.el.style.transform = 'translate(' + x + 'px,' + y + 'px)';
        if (!s.behind) taken.push({ x: x, y: y, w: rw, h: rh });
      });
      var near = fit * view.zoom - model.radius, far = fit * view.zoom + model.radius;
      /* Every point is an obstacle, so a label never sits on top of another part. */
      items.forEach(function (it) {
        it.screen = screenOf(it.pos);
        it.pr = pixelRadius(it);
        it.rect = null;
        if (!it.screen.behind) {
          var pr = Math.max(4, it.pr);
          it.disc = { x: it.screen.x - pr, y: it.screen.y - pr, w: 2 * pr, h: 2 * pr, owner: it };
        } else it.disc = null;
      });
      var order = items.slice().sort(function (a, b) {
        if (a.priority !== b.priority) return b.priority - a.priority;
        return camera.position.distanceToSquared(a.pos) - camera.position.distanceToSquared(b.pos);
      });
      order.forEach(function (it, rank) {
        var el = it.el, s = it.screen, line = it.leader;
        if (s.behind || !it.lw) { el.style.opacity = '0'; line.style.opacity = '0'; return; }
        /* First try: clear of every label and every point (its own too, in case clamping pushed it
           back over the point). Second try: clear of labels only. */
        var others = taken.concat(items.filter(function (o) { return o.disc; }).map(function (o) { return o.disc; }));
        var list = candidates(s, it, w, hh);
        var k = firstFree(list, others, it.spot);
        if (k < 0) k = firstFree(list, taken.concat(it.disc ? [it.disc] : []), it.spot);
        var ok = k >= 0, rect = list[ok ? k : 0];
        it.spot = ok ? rect.key : null;
        var d = camera.position.distanceTo(it.pos);
        var fade = 1 - Math.max(0, Math.min(1, (d - near) / Math.max(0.001, far - near))) * 0.4;
        var opacity = ok ? fade : (it.priority > 0 ? 1 : 0);
        if (it.dim) opacity = Math.min(opacity, 0.35);
        el.style.opacity = opacity.toFixed(2);
        el.style.zIndex = String(1000 - rank);
        el.style.transform = 'translate(' + Math.round(rect.x) + 'px,' + Math.round(rect.y) + 'px)';
        if (opacity > 0.05) { taken.push(rect); it.rect = rect; }
        /* Leader line from the point to the nearest edge of its label, when they are apart. */
        var px = Math.max(rect.x, Math.min(rect.x + rect.w, s.x)), py = Math.max(rect.y, Math.min(rect.y + rect.h, s.y));
        var dist = Math.hypot(px - s.x, py - s.y);
        if (opacity > 0.05 && dist > it.pr + 6) {
          var ux = (px - s.x) / dist, uy = (py - s.y) / dist, r0 = it.pr + 1;
          line.setAttribute('x1', (s.x + ux * r0).toFixed(1));
          line.setAttribute('y1', (s.y + uy * r0).toFixed(1));
          line.setAttribute('x2', px.toFixed(1));
          line.setAttribute('y2', py.toFixed(1));
          line.setAttribute('class', el.classList.contains('is-sel') ? 'is-sel' : '');
          line.style.opacity = opacity.toFixed(2);
        } else line.style.opacity = '0';
      });
    }

    function refreshLabels() {
      items.forEach(function (it) {
        var spec = opts.labelFor(it.id);
        it.el.textContent = spec.text;
        it.el.className = 'lbl' + (spec.cls ? ' ' + spec.cls : '');
        it.priority = spec.priority || 0;
        it.dim = !!spec.dim;
        it.lw = it.el.offsetWidth;
        it.lh = it.el.offsetHeight;
      });
    }

    function pick(clientX, clientY) {
      var box = host.getBoundingClientRect();
      var x = clientX - box.left, y = clientY - box.top;
      var best = null, bestD = Infinity;
      items.forEach(function (it) {
        if (!it.screen || it.screen.behind) return;
        var r = it.rect;
        if (r && x >= r.x - 4 && x <= r.x + r.w + 4 && y >= r.y - 4 && y <= r.y + r.h + 4) {
          if (bestD > 0) { best = it; bestD = 0; }
          return;
        }
        var d = Math.hypot(it.screen.x - x, it.screen.y - y);
        if (d < Math.max(24, (it.pr || 0) + 14) && d < bestD) { best = it; bestD = d; }
      });
      if (best) opts.onPick(best.id);
    }

    /* Pointer orbit */
    var pointers = {}, drag = null, pinch = null;
    function count() { return Object.keys(pointers).length; }
    host.addEventListener('pointerdown', function (e) {
      if (e.button !== undefined && e.button > 0) return;
      if (tools.contains(e.target)) return;
      pointers[e.pointerId] = { x: e.clientX, y: e.clientY };
      tween = null;
      stopIdle();
      if (count() === 1) drag = { x: e.clientX, y: e.clientY, moved: 0, at: performance.now() };
      if (count() === 2) {
        var p = Object.keys(pointers).map(function (k) { return pointers[k]; });
        pinch = { d: Math.hypot(p[0].x - p[1].x, p[0].y - p[1].y) || 1, zoom: view.zoom };
        if (drag) drag.moved = 999;
      }
      try { host.setPointerCapture(e.pointerId); } catch (err) { /* not capturable */ }
    });
    host.addEventListener('pointermove', function (e) {
      var p = pointers[e.pointerId];
      if (!p) return;
      var dx = e.clientX - p.x, dy = e.clientY - p.y;
      p.x = e.clientX; p.y = e.clientY;
      if (count() >= 2 && pinch) {
        var q = Object.keys(pointers).map(function (k) { return pointers[k]; });
        var d = Math.hypot(q[0].x - q[1].x, q[0].y - q[1].y) || 1;
        view.zoom = Math.max(0.35, Math.min(2.2, pinch.zoom * pinch.d / d));
      } else if (drag) {
        drag.moved += Math.abs(dx) + Math.abs(dy);
        view.theta -= dx * 0.009;
        view.phi = Math.max(0.3, Math.min(2.85, view.phi - dy * 0.009));
        if (drag.moved > 6) host.classList.add('is-dragging');
      }
      request();
    });
    function up(e) {
      if (!pointers[e.pointerId]) return;
      delete pointers[e.pointerId];
      if (count() < 2) pinch = null;
      if (count() === 0) {
        host.classList.remove('is-dragging');
        if (drag && e.type === 'pointerup' && drag.moved < 8 && performance.now() - drag.at < 800) pick(e.clientX, e.clientY);
        drag = null;
      }
    }
    host.addEventListener('pointerup', up);
    host.addEventListener('pointercancel', up);
    host.addEventListener('wheel', function (e) {
      if (!(e.ctrlKey || e.metaKey)) return;
      e.preventDefault();
      stopIdle();
      tween = null;
      view.zoom = Math.max(0.35, Math.min(2.2, view.zoom * Math.exp(e.deltaY * 0.01)));
      request();
    }, { passive: false });
    host.addEventListener('keydown', function (e) {
      var used = true;
      if (e.key === 'ArrowLeft') view.theta += 0.18;
      else if (e.key === 'ArrowRight') view.theta -= 0.18;
      else if (e.key === 'ArrowUp') view.phi = Math.max(0.3, view.phi - 0.15);
      else if (e.key === 'ArrowDown') view.phi = Math.min(2.85, view.phi + 0.15);
      else if (e.key === '+' || e.key === '=') zoomBy(0.8);
      else if (e.key === '-' || e.key === '_') zoomBy(1.25);
      else if (e.key === '0') S.home();
      else used = false;
      if (used) { e.preventDefault(); stopIdle(); tween = null; request(); }
    });

    function zoomBy(f) {
      stopIdle();
      flyTo({ target: view.target.clone(), zoom: Math.max(0.35, Math.min(2.2, view.zoom * f)), theta: view.theta, phi: view.phi }, 260);
    }
    function flyTo(to, dur) {
      if (REDUCED.matches) {
        view.target.copy(to.target); view.zoom = to.zoom; view.theta = to.theta; view.phi = to.phi;
        tween = null;
      } else {
        tween = { start: performance.now(), dur: dur, to: to,
          from: { target: view.target.clone(), zoom: view.zoom, theta: view.theta, phi: view.phi } };
      }
      request();
    }
    put(tools,
      button('icon-btn', null, function () { zoomBy(0.78); }, 'plus'),
      button('icon-btn', null, function () { zoomBy(1.28); }, 'minus'),
      button('icon-btn', null, function () { stopIdle(); S.home(); }, 'reset'));
    tools.children[0].setAttribute('aria-label', 'Zoom in');
    tools.children[1].setAttribute('aria-label', 'Zoom out');
    tools.children[2].setAttribute('aria-label', 'Reset the view');
    tools.hidden = false;

    S.focus = function (id, zoom) {
      var it = byId[id];
      if (!it) return;
      var target = it.pos.clone().lerp(model.center, 0.35);
      flyTo({ target: target, zoom: zoom || 0.8, theta: view.theta, phi: view.phi }, 700);
    };
    S.home = function () {
      flyTo({ target: model.center.clone(), zoom: 1, theta: theta0, phi: phi0 }, 600);
    };
    S.update = function (state) {
      model.highlight(state);
      refreshLabels();
      request();
    };

    if (window.ResizeObserver) new ResizeObserver(resize).observe(host);
    else window.addEventListener('resize', resize);
    if (window.IntersectionObserver) {
      new IntersectionObserver(function (entries) {
        visible = entries[0].isIntersecting;
        if (visible) request();
      }).observe(host);
    }
    document.addEventListener('visibilitychange', function () { if (!document.hidden) request(); });
    if (REDUCED.addEventListener) REDUCED.addEventListener('change', function () { if (REDUCED.matches) touched = true; });
    onThemeChange(applyTheme);

    resize();
    applyTheme();
    refreshLabels();
    S.ready = true;
    if (opts.onReady) opts.onReady(S);
    request();
  }
}

/* Stage header controls shared by the 3D kinds. */
function stageHint() {
  return 'Drag sideways to turn the model. Tap a label or a point to read about it.';
}
