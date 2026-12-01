/* core.js: shared helpers. Every string from the data is placed with textContent; nothing
   from the data is ever parsed as markup or used as a URL. */
var DATA = JSON.parse(document.getElementById('visual-data').textContent);
var APP = document.getElementById('app');
var SVGNS = 'http://www.w3.org/2000/svg';
var REDUCED = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : { matches: false };

function h(tag, cls, text) {
  var e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined && text !== null) e.textContent = String(text);
  return e;
}
function put(parent) {
  for (var i = 1; i < arguments.length; i++) {
    var c = arguments[i];
    if (c) parent.appendChild(c);
  }
  return parent;
}
function clear(e) { while (e.firstChild) e.removeChild(e.firstChild); return e; }
function svg(tag, attrs) {
  var e = document.createElementNS(SVGNS, tag);
  for (var k in attrs) if (Object.prototype.hasOwnProperty.call(attrs, k)) e.setAttribute(k, attrs[k]);
  return e;
}

var ICONS = {
  check: ['M4.5 10.5l3.5 3.5 7.5-8'],
  cross: ['M5.5 5.5l9 9', 'M14.5 5.5l-9 9'],
  prev: ['M12 4.5L6.5 10l5.5 5.5'],
  next: ['M8 4.5l5.5 5.5L8 15.5'],
  plus: ['M10 4.5v11', 'M4.5 10h11'],
  minus: ['M4.5 10h11'],
  reset: ['M4.5 10a5.5 5.5 0 1 0 1.6-3.9', 'M4.5 4v3.5H8'],
  source: ['M6 3.5h6l3 3v10H6z', 'M12 3.5v3h3', 'M8.5 10.5h4', 'M8.5 13.5h4'],
  drug: ['M7.2 3.8a3.2 3.2 0 0 1 4.5 0l4.5 4.5a3.2 3.2 0 0 1-4.5 4.5l-4.5-4.5a3.2 3.2 0 0 1 0-4.5z', 'M9.5 10.1l2.3-2.3'],
  up: ['M10 15.5v-11', 'M5.5 9l4.5-4.5L14.5 9'],
  down: ['M10 4.5v11', 'M5.5 11l4.5 4.5 4.5-4.5'],
  flat: ['M4.5 10h11', 'M11 5.5l4.5 4.5-4.5 4.5'],
  flip: ['M4 8a6 6 0 0 1 10.5-3', 'M14.5 2.5V5H12', 'M16 12a6 6 0 0 1-10.5 3', 'M5.5 17.5V15H8'],
  eye: ['M2.5 10s2.8-5 7.5-5 7.5 5 7.5 5-2.8 5-7.5 5-7.5-5-7.5-5z', 'M10 12.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4z']
};
function icon(name, cls) {
  var s = svg('svg', { viewBox: '0 0 20 20', 'aria-hidden': 'true', focusable: 'false', 'class': 'ico' + (cls ? ' ' + cls : '') });
  (ICONS[name] || []).forEach(function (d) { s.appendChild(svg('path', { d: d })); });
  return s;
}

/* A small drawing of a link type, used in legends and lists: never colour alone. */
function linkGlyph(type) {
  var s = svg('svg', { viewBox: '0 0 34 12', 'aria-hidden': 'true', focusable: 'false' });
  var inhibit = type === 'inhibits';
  var color = inhibit ? 'var(--inhibit)' : 'var(--edge)';
  var line = svg('line', { x1: '1', y1: '6', x2: inhibit ? '30' : '26', y2: '6', stroke: color, 'stroke-linecap': 'round',
    'stroke-width': type === 'converts' ? '3' : (type === 'branches' ? '1.6' : '2') });
  if (inhibit) line.setAttribute('stroke-dasharray', '4 3');
  if (type === 'branches') line.setAttribute('stroke-dasharray', '1 3.2');
  s.appendChild(line);
  if (inhibit) s.appendChild(svg('line', { x1: '31', y1: '1', x2: '31', y2: '11', stroke: color, 'stroke-width': '2.4', 'stroke-linecap': 'round' }));
  else if (type !== 'branches') s.appendChild(svg('path', { d: type === 'converts' ? 'M24 1l9 5-9 5z' : 'M25 2l7 4-7 4z', fill: color }));
  return s;
}
/* Node forms for legends, matching the 3D shapes: circle (a part), diamond (a drug), puck (an outcome). */
function shapeGlyph(kind) {
  var s = svg('svg', { viewBox: '0 0 16 16', 'aria-hidden': 'true', focusable: 'false', 'class': 'glyph' });
  if (kind === 'drug') s.appendChild(svg('path', { d: 'M8 1.5L14.5 8 8 14.5 1.5 8z', fill: 'var(--inhibit)' }));
  else if (kind === 'outcome') s.appendChild(svg('rect', { x: '1.5', y: '4.5', width: '13', height: '7', rx: '3.5', fill: 'var(--edge)' }));
  else s.appendChild(svg('circle', { cx: '8', cy: '8', r: '6', fill: 'var(--node)', stroke: 'var(--edge)', 'stroke-width': '1.2' }));
  return s;
}
var LINK_WORDS = {
  activates: ['activates', 'activated by'],
  inhibits: ['inhibits', 'inhibited by'],
  converts: ['converts to', 'converted from'],
  branches: ['branches to', 'branches from']
};

function citeEl(text) {
  if (!text) return null;
  var p = h('p', 'cite');
  put(p, icon('source'), h('span', null, text));
  p.setAttribute('aria-label', 'Source: ' + text);
  return p;
}
function para(cls, text) { return text ? h('p', cls + ' pre', text) : null; }

function pageHead(kindLabel) {
  var head = h('header', 'head');
  var eb = h('p', 'eyebrow');
  put(eb, h('span', 'swatch'), h('span', null, kindLabel));
  put(head, eb, h('h1', 'title', DATA.title), h('p', 'summary', DATA.summary));
  return head;
}
function pageFoot(extra) {
  var f = h('footer', 'foot');
  if (extra) put(f, h('p', null, extra));
  if (DATA.sources && DATA.sources.length) {
    put(f, h('p', 'kicker', 'Sources'));
    var ul = h('ul');
    DATA.sources.forEach(function (s) { put(ul, h('li', null, s)); });
    put(f, ul);
  }
  return f.childNodes.length ? f : null;
}

function button(cls, text, onClick, iconName, iconAfter) {
  var b = h('button', cls);
  b.type = 'button';
  if (iconName && !iconAfter) b.appendChild(icon(iconName));
  if (text) b.appendChild(h('span', null, text));
  if (iconName && iconAfter) b.appendChild(icon(iconName));
  if (onClick) b.addEventListener('click', onClick);
  return b;
}

/* Segmented control: options [[value, label]], returns {el, set}. */
function segmented(label, options, value, onChange) {
  var wrap = h('div', 'seg');
  wrap.setAttribute('role', 'group');
  wrap.setAttribute('aria-label', label);
  var btns = {};
  options.forEach(function (o) {
    var b = button(null, o[1], function () { if (current !== o[0]) { set(o[0]); onChange(o[0]); } });
    btns[o[0]] = b;
    wrap.appendChild(b);
  });
  var current = null;
  function set(v) {
    current = v;
    for (var k in btns) btns[k].setAttribute('aria-pressed', k === v ? 'true' : 'false');
  }
  set(value);
  return { el: wrap, set: set };
}

function smoothScroll() { return REDUCED.matches ? 'auto' : 'smooth'; }
function plural(n, one, many) { return n + ' ' + (n === 1 ? one : (many || one + 's')); }

/* Test me: questions whose answer is an id the student taps (a station or a node).
   opts: nameOf(id), citeOf(id) (the answer's cite, shown when a question has none of its own),
   onMark(marks) where marks = {id: 'right'|'wrong'}, onDone(). */
function Quiz(items, opts) {
  var self = this;
  this.items = items;
  this.opts = opts;
  this.restart = function () {
    self.i = 0; self.score = 0; self.picked = null; self.missed = [];
    opts.onMark({});
    self.render();
  };
  this.answer = function (id) {
    if (self.picked !== null || self.i >= items.length) return;
    var q = items[self.i];
    self.picked = id;
    var marks = {};
    if (id === q.answer) { self.score += 1; marks[id] = 'right'; }
    else { marks[id] = 'wrong'; marks[q.answer] = 'right'; self.missed.push({ q: q, picked: id }); }
    opts.onMark(marks);
    self.render();
  };
  this.next = function () {
    self.i += 1; self.picked = null;
    opts.onMark({});
    self.render();
  };
  this.render = function () {
    renderPanel();
    renderTop();
  };
  /* A compact copy above the model (phones only, by CSS): the question, the instant verdict, Next. */
  function renderTop() {
    var t = opts.top, n = items.length;
    if (!t) return;
    clear(t);
    if (self.i >= n) {
      put(t, h('p', 'q-mini-prompt', 'Score: ' + self.score + ' of ' + n),
        button('btn', 'Start again', function () { self.restart(); }, 'reset'));
      return;
    }
    var q = items[self.i];
    put(t, h('p', 'q-mini', 'Question ' + (self.i + 1) + ' of ' + n), h('p', 'q-mini-prompt', q.prompt));
    if (self.picked === null) { put(t, h('p', 'q-mini', opts.hint)); return; }
    var ok = self.picked === q.answer, last = self.i + 1 >= n;
    var line = h('p', 'q-mini-verdict ' + (ok ? 'is-right' : 'is-wrong'));
    put(line, icon(ok ? 'check' : 'cross'), h('span', null, ok ? 'Right: ' + opts.nameOf(q.answer) : 'Not this one. It is ' + opts.nameOf(q.answer)));
    var row = h('div', 'q-mini-row');
    put(row, line, button('btn primary', last ? 'See your score' : 'Next', function () { self.next(); }, 'next', true));
    put(t, row, h('p', 'q-mini', 'The reason is further down, under the list.'));
  }
  function renderPanel() {
    var p = clear(opts.panel);
    var n = items.length;
    if (self.i >= n) {
      put(p, h('p', 'kicker', 'Your score'), h('p', 'score', self.score + ' of ' + n));
      if (self.missed.length) {
        put(p, h('p', 'sub', 'To look at again'));
        var ul = h('ul', 'missed');
        self.missed.forEach(function (m) {
          var li = h('li');
          put(li, h('p', null, m.q.prompt), h('p', 'cite', 'Answer: ' + opts.nameOf(m.q.answer) + '. You chose ' + opts.nameOf(m.picked) + '.'));
          ul.appendChild(li);
        });
        put(p, ul);
      } else {
        put(p, h('p', 'lead', 'Every answer right.'));
      }
      put(p, h('div', 'nav'));
      var again = button('btn primary', 'Start again', function () { self.restart(); }, 'reset');
      p.lastChild.appendChild(again);
      if (opts.onDone) opts.onDone();
      return;
    }
    var q = items[self.i];
    var top = h('div', 'q-top');
    put(top, h('span', null, 'Question ' + (self.i + 1) + ' of ' + n), h('span', null, plural(self.score, 'right', 'right')));
    put(p, top, h('p', 'q-prompt', q.prompt));
    if (self.picked === null) {
      put(p, h('p', 'q-hint', opts.hint));
      return;
    }
    var ok = self.picked === q.answer;
    var v = h('div', 'verdict ' + (ok ? 'is-right' : 'is-wrong'));
    var body = h('div');
    var line = h('p');
    put(line, h('strong', null, ok ? 'Right. ' : 'Not this one. '),
      document.createTextNode(ok ? opts.nameOf(q.answer) + '.' : 'You chose ' + opts.nameOf(self.picked) + '; the answer is ' + opts.nameOf(q.answer) + '.'));
    put(body, line, para('', q.explanation), citeEl(q.cite || opts.citeOf(q.answer)));
    put(v, icon(ok ? 'check' : 'cross'), body);
    put(p, v);
    var nav = h('div', 'nav');
    var last = self.i + 1 >= n;
    var go = button('btn primary', last ? 'See your score' : 'Next question', function () { self.next(); }, 'next', true);
    nav.appendChild(go);
    put(p, nav);
    try { go.focus({ preventScroll: true }); } catch (e) { /* older browsers */ }
  }
}

/* Bring a chip into view inside its list, which scrolls sideways on phones and down on desktops. */
function revealChip(list, chip) {
  var li = chip.parentNode, to = {};
  if (list.scrollWidth > list.clientWidth + 1) to.left = li.offsetLeft - (list.clientWidth - li.offsetWidth) / 2;
  if (list.scrollHeight > list.clientHeight + 1) to.top = li.offsetTop - (list.clientHeight - li.offsetHeight) / 2;
  if ('left' in to || 'top' in to) {
    to.behavior = smoothScroll();
    list.scrollTo(to);
  }
}

function onThemeChange(fn) {
  if (window.matchMedia) {
    var mq = window.matchMedia('(prefers-color-scheme: dark)');
    if (mq.addEventListener) mq.addEventListener('change', fn);
    else if (mq.addListener) mq.addListener(fn);
  }
  if (window.MutationObserver) {
    new MutationObserver(fn).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'class', 'style'] });
  }
}
function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}
