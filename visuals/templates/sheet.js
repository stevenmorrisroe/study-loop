/* sheet.js: the weekly page. Each section type has one renderer; sections appear in data order.
   Exam countdowns are counted on the viewer's device, so they stay right after the day it was built. */

var SECTION_TITLES = {
  numbers: 'Headline numbers', fixes: 'What to fix', compare: 'Side by side', steps: 'Decision rule',
  example: 'Worked example', bars: 'By topic', exams: 'Exams ahead', cards: 'Flip cards'
};

function fmtNum(v) { return Number.isInteger(v) ? String(v) : String(Math.round(v * 10) / 10); }

function stepList(steps, cls) {
  var ol = h('ol', 'steps' + (cls ? ' ' + cls : ''));
  steps.forEach(function (s) {
    var li = h('li', 'step'), body = h('div');
    put(body, para('', s.text), citeEl(s.cite));
    li.appendChild(body);
    ol.appendChild(li);
  });
  return ol;
}

var SECTIONS = {
  numbers: function (s) {
    var wrap = h('div', 'nums');
    s.items.forEach(function (it) {
      var tile = h('div', 'num-tile');
      put(tile, h('p', 'kicker', it.label), h('p', 'value', it.value));
      if (it.detail || it.trend) {
        var d = h('p', 'detail' + (it.trend ? ' ' + it.trend : ''));
        if (it.trend) {
          d.appendChild(icon(it.trend));
          d.appendChild(h('span', 'sr', { up: 'Up: ', down: 'Down: ', flat: 'No change: ' }[it.trend]));
        }
        if (it.detail) d.appendChild(h('span', null, it.detail));
        tile.appendChild(d);
      }
      wrap.appendChild(tile);
    });
    return [wrap];
  },
  fixes: function (s) {
    var ol = h('ol', 'fixes');
    s.items.forEach(function (it, i) {
      var li = h('li', 'fix'), body = h('div');
      put(body, h('h3', null, it.title), para('evidence', it.evidence));
      if (it.answers && it.answers.length) {
        var ul = h('ul', 'answers');
        it.answers.forEach(function (a) {
          var al = h('li', 'answer');
          var gave = h('div', 'row gave'), right = h('div', 'row correct');
          put(gave, icon('cross'), h('span', 'k', 'You put'), h('span', 'v', a.gave));
          put(right, icon('check'), h('span', 'k', 'Answer'), h('span', 'v', a.correct));
          put(al, para('q', a.question), gave, right, citeEl(a.cite));
          ul.appendChild(al);
        });
        put(body, ul);
      }
      put(body, citeEl(it.cite));
      put(li, h('span', 'n', String(i + 1)), body);
      ol.appendChild(li);
    });
    return [ol];
  },
  compare: function (s) {
    return [Matrix(s, { sticky: false })];
  },
  steps: function (s) {
    return [para('intro', s.intro), stepList(s.steps)];
  },
  example: function (s) {
    var c = h('div', 'case');
    put(c, h('p', 'kicker', 'Case'), para('case-text', s.case));
    var concl = h('div', 'conclusion');
    put(concl, h('p', 'kicker', 'Answer'), para('v', s.answer));
    return [c, stepList(s.steps, 'small'), concl, citeEl(s.cite)];
  },
  bars: function (s) {
    var max = s.max || 100, suffix = s.suffix || '', prevLabel = s.previous_label || 'Last week';
    var wrap = h('div', 'bars');
    var anyPrev = false;
    s.items.forEach(function (it) {
      var row = h('div', 'bar-row'), lab = h('div', 'lab');
      var sub = [];
      if (it.previous !== undefined) { anyPrev = true; sub.push(prevLabel + ' ' + fmtNum(it.previous) + suffix); }
      if (it.note) sub.push(it.note);
      put(lab, h('strong', null, it.label), sub.length ? h('span', null, sub.join(' · ')) : null);
      var track = h('div', 'track');
      track.setAttribute('role', 'img');
      track.setAttribute('aria-label', it.label + ': ' + fmtNum(it.value) + suffix +
        (it.previous !== undefined ? '; ' + prevLabel + ' ' + fmtNum(it.previous) + suffix : ''));
      var fill = h('div', 'fill');
      fill.style.width = Math.min(100, it.value / max * 100).toFixed(2) + '%';
      track.appendChild(fill);
      if (it.previous !== undefined) {
        var tick = h('div', 'prev');
        tick.style.left = Math.min(100, it.previous / max * 100).toFixed(2) + '%';
        track.appendChild(tick);
      }
      put(row, lab, track, h('span', 'val', fmtNum(it.value) + suffix));
      wrap.appendChild(row);
    });
    var key = h('p', 'bar-key');
    var k1 = h('span'), k2 = h('span');
    put(k1, h('i'), document.createTextNode('This period'));
    put(k2, h('i', 'tick'), document.createTextNode(prevLabel));
    put(key, k1, anyPrev ? k2 : null);
    return [wrap, key];
  },
  exams: function (s) {
    var wrap = h('div', 'exams');
    var today = new Date();
    today.setHours(0, 0, 0, 0);
    s.items.forEach(function (it) {
      var p = it.date.split('-').map(Number);
      var day = new Date(p[0], p[1] - 1, p[2]);
      var days = Math.round((day - today) / 86400000);
      var card = h('div', 'exam'), top = h('div', 'top'), names = h('div'), count = h('p', 'days');
      var when = day.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' });
      put(names, h('h3', null, it.name), h('p', 'when', when));
      if (days === 0) put(count, h('strong', null, 'Today'));
      else put(count, h('strong', null, String(Math.abs(days))), h('span', null, days > 0 ? (days === 1 ? 'day left' : 'days left') : (days === -1 ? 'day ago' : 'days ago')));
      put(top, names, count);
      card.appendChild(top);
      [['Seen', it.seen], ['Right', it.right]].forEach(function (m) {
        if (m[1] === undefined) return;
        var row = h('div', 'meter'), t = h('div', 't'), bar = h('i');
        bar.style.width = Math.max(0, Math.min(100, m[1])).toFixed(1) + '%';
        t.appendChild(bar);
        t.setAttribute('aria-hidden', 'true');
        put(row, h('span', 'k', m[0]), t, h('span', 'v', fmtNum(m[1]) + '%'));
        card.appendChild(row);
      });
      put(card, para('note', it.note));
      wrap.appendChild(card);
    });
    return [wrap];
  },
  cards: function (s) {
    var wrap = h('div', 'cards'), total = s.items.length;
    s.items.forEach(function (it, i) {
      var card = h('div', 'card'), btn = h('button'), inner = h('div', 'card-inner');
      btn.type = 'button';
      btn.setAttribute('aria-pressed', 'false');
      var front = h('div', 'face front'), back = h('div', 'face back');
      var hintEl = h('p', 'hint');
      put(hintEl, icon('flip'), h('span', null, 'Tap to turn over'));
      put(front, h('p', 'kicker', 'Card ' + (i + 1) + ' of ' + total), para('front-text', it.front), hintEl);
      var gave = null;
      if (it.gave) {
        gave = h('p', 'gave');
        put(gave, document.createTextNode('You put '), h('span', 'v', it.gave));
      }
      put(back, h('p', 'kicker', 'Answer'), para('back-text', it.back), para('', it.explanation), gave, citeEl(it.cite));
      back.setAttribute('aria-hidden', 'true');
      put(inner, front, back);
      btn.appendChild(inner);
      btn.addEventListener('click', function () {
        var on = !card.classList.contains('is-flipped');
        card.classList.toggle('is-flipped', on);
        btn.setAttribute('aria-pressed', on ? 'true' : 'false');
        back.setAttribute('aria-hidden', on ? 'false' : 'true');
        front.setAttribute('aria-hidden', on ? 'true' : 'false');
      });
      card.appendChild(btn);
      wrap.appendChild(card);
    });
    return [wrap];
  },
  list: function (s) {
    var ol = h('ol', 'plain-list');
    s.items.forEach(function (it) {
      var li = h('li');
      put(li, para('', it.text), citeEl(it.cite));
      ol.appendChild(li);
    });
    return [ol];
  }
};

function sheetPage() {
  APP.classList.add('is-doc');
  put(APP, pageHead(DATA.period || 'Review sheet'));
  var wrap = h('div', 'sections');
  DATA.sections.forEach(function (s) {
    var sec = h('section', 'sec sec-' + s.type);
    sec.appendChild(h('h2', null, s.title || SECTION_TITLES[s.type]));
    SECTIONS[s.type](s).forEach(function (e) { put(sec, e); });
    wrap.appendChild(sec);
  });
  put(APP, wrap, pageFoot());
}

sheetPage();
