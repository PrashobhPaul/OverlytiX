/* Overlytix — IPL 2027 auction review: for every team, the weaknesses it walked in with, what it bought, whether
 * it fixed them, whether it went for the right players and where it stopped bidding.
 * Data: data/auction/review-2027.json, built by scripts/build_auction_review.py (rules, no language model).
 * Loaded on demand by hub.js the first time the Auction section's "2027 review" tab is opened. */
(function () {
  'use strict';

  var URL = 'data/auction/review-2027.json';
  var state = { team: null, data: null };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; });
  }
  function team(c) { return (typeof TEAMS !== 'undefined' && TEAMS[c]) || { name: c, color: '#4a5878' }; }
  function logo(c) {
    var t = team(c), src = window.Badges ? Badges.team(c, t.color) : '';
    return src ? '<img class="hb-logo" src="' + src + '" alt="' + esc(c) + '" decoding="async">'
      : '<span class="hb-logo hb-fb" style="background:' + t.color + '">' + esc(c) + '</span>';
  }
  function cr(n) {
    if (n == null) return '–';
    n = Number(n);
    if (n < 1) return '₹' + Math.round(n * 100) + ' L';
    return '₹' + String(Number(n.toFixed(2))) + ' Cr';
  }
  function cap(t) { return t ? t.charAt(0).toUpperCase() + t.slice(1) : t; }
  function gcls(g) { return 'g' + String(g || 'N').charAt(0); }
  function css() {
    if (document.getElementById('rv-css')) return;
    var l = document.createElement('link');
    l.id = 'rv-css'; l.rel = 'stylesheet'; l.href = 'review.css';
    document.head.appendChild(l);
  }

  var Q1 = { Yes: ['ok', 'Fixed'], Mostly: ['ok', 'Mostly fixed'], Partly: ['mid', 'Partly fixed'], No: ['bad', 'Not fixed'] };
  var Q2 = { 'Matched our plan': ['ok', 'Matched our plan'], 'Partly our plan': ['mid', 'Partly our plan'], 'Own route': ['neu', 'Own route'] };
  var Q3 = { Yes: ['bad', 'Yes'], Maybe: ['mid', 'Maybe'], No: ['ok', 'No'] };
  var STATUS = { proof: ['✓', 'Fixed'], potential: ['◐', 'On potential'], open: ['✕', 'Still open'] };
  var LOST = { miss: 'Should have pushed', could: 'Could have pushed', chose: 'Spent elsewhere', priced: 'Out of reach' };
  var PH = [['bat_pp', 'Powerplay batting'], ['bat_mid', 'Middle-overs batting'], ['bat_death', 'Death batting'],
    ['bowl_pp', 'Powerplay bowling'], ['bowl_mid', 'Middle-overs bowling'], ['bowl_death', 'Death bowling']];
  var PARTS = [['needs', 'Needs', 40], ['targets', 'Targets', 20], ['money', 'Money', 20], ['bidding', 'Bidding', 20]];

  function ord(n) { var s = ['th', 'st', 'nd', 'rd'], v = n % 100; return n + (s[(v - 20) % 10] || s[v] || s[0]); }
  function pill(label, map, v) {
    var m = map[v] || ['neu', v];
    return '<span class="rv-pill ' + m[0] + '">' + esc(label) + ' · <b>' + esc(m[1]) + '</b></span>';
  }

  // ─────────────────────────────────────────── the page
  function render(root) {
    css();
    root.innerHTML = window.Loader ? Loader.block('Loading the auction review…', 'hub') : '<div class="rv-empty">Loading the auction review…</div>';
    fetch(URL, { cache: 'no-cache' }).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (D) {
      state.data = D;
      root.innerHTML = page(D);
      wire(root, D);
      if (state.team) open(root, D, state.team, false);
    }).catch(function (e) {
      console.error(e);
      root.innerHTML = '<div class="rv"><div class="rv-empty">The auction review could not load. Check your connection and try again.</div></div>';
    });
  }

  function page(D) {
    var S = D.summary, top = S.top[0], war = S.wars[0];
    var day = new Date(D.event.date + 'T12:00:00+05:30').toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
    var h = '<div class="rv">' +
      '<div class="rv-hero"><div class="rv-kicker">IPL ' + D.season + ' auction · ' + esc(D.event.venue.replace(/^ITC Grand /, '')) + ' · ' + esc(day) + '</div>' +
      '<h2>Who <em>fixed</em> what?</h2>' +
      '<div class="rv-sub">Every team’s weak spots before the auction, what it bought, and where it stopped bidding.</div>' +
      '<div class="rv-kpis">' +
      '<div class="rv-kpi"><b class="g">' + S.sold + '</b><span>players sold, ' + S.overseas + ' from overseas</span></div>' +
      '<div class="rv-kpi"><b>' + cr(S.spent) + '</b><span>spent by the ten teams</span></div>' +
      '<div class="rv-kpi"><b>' + cr(top.price) + '</b><span>costliest: ' + esc(top.name) + ' (' + esc(top.team) + ')</span></div>' +
      '<div class="rv-kpi"><b>' + war.bids + ' bids</b><span>fiercest war: ' + esc(war.name) + '</span></div>' +
      '</div></div>';

    h += '<div class="rv-jump" role="tablist" aria-label="Jump to a team">' + D.table.map(function (c) {
      var t = D.teams[c];
      return '<button class="rv-j" data-team="' + c + '" aria-label="' + esc(t.name) + ', grade ' + esc(t.grade) + '">' + logo(c) +
        '<small>' + c + '</small><i class="' + gcls(t.grade) + '">' + esc(t.grade) + '</i></button>';
    }).join('') + '</div>';

    h += '<div class="rv-sec" style="margin-top:14px"><h3>The report card</h3><div class="rv-sub">Best to worst on our four checks. Tap a team for the full story.</div>' +
      '<div class="rv-grid">' + D.table.map(function (c, i) {
        var t = D.teams[c];
        return '<div class="rv-card" data-team="' + c + '" style="--c:' + team(c).color + '" role="button" tabindex="0">' +
          '<div class="rv-ctop"><span class="rv-rank">' + (i + 1) + '</span>' + logo(c) +
          '<div class="rv-cname"><b>' + esc(t.name) + '</b><span>' + cr(t.money.spent) + ' on ' + t.buys.length + ' players · ' + cr(t.money.left) + ' left</span></div>' +
          '<div class="rv-g ' + gcls(t.grade) + '">' + esc(t.grade) + '<small>' + t.score + '/100</small></div></div>' +
          '<div class="rv-head">' + esc(t.headline) + '</div>' +
          '<div class="rv-pills">' + pill('Weak spots', Q1, t.answers[0].v) + pill('Targets', Q2, t.answers[1].v) + pill('Could push harder', Q3, t.answers[2].v) + '</div>' +
          '</div><div class="rv-slot" id="rv-slot-' + c + '"></div>';
      }).join('') + '</div></div>';

    h += '<div class="rv-sec"><h3>The auction in numbers</h3><div class="rv-two">' +
      '<div class="hb-card"><div class="rv-sub" style="margin-bottom:6px">Costliest buys</div>' + S.top.map(function (p, i) {
        return '<div class="rv-li"><span class="hb-rk' + (i ? '' : ' r1') + '">' + (i + 1) + '</span>' + logo(p.team) + '<b>' + esc(p.name) + '</b><span class="n">' + cr(p.price) + '</span></div>';
      }).join('') + '</div>' +
      '<div class="hb-card"><div class="rv-sub" style="margin-bottom:6px">Fiercest bidding wars (bids by all teams)</div>' + S.wars.map(function (p, i) {
        return '<div class="rv-li"><span class="hb-rk' + (i ? '' : ' r1') + '">' + (i + 1) + '</span>' + logo(p.team) + '<b>' + esc(p.name) + '</b><span class="n">' + p.bids + '</span>' +
          '<div class="rv-wbar"><i style="width:' + (100 * p.bids / S.wars[0].bids).toFixed(0) + '%"></i></div></div>';
      }).join('') + '</div></div></div>';

    h += '<div class="rv-sec"><h3>How we graded</h3><div class="hb-card rv-how">' +
      '<p><b>Weak spots.</b> ' + esc(D.method.needs) + '</p>' +
      '<p><b>The grade.</b> ' + esc(D.method.grade) + '</p>' +
      '<p><b>Limits.</b> ' + esc(D.method.limits) + '</p></div>' +
      '<div class="rv-src">Prices, squads and purses: ' + esc(D.sources.sales) + '. Bids: ' + esc(D.sources.bids) + '. Plans: ' + esc(D.sources.plans) + '.</div></div>';
    return h + '</div>';
  }

  // ─────────────────────────────────────────── one team
  function detail(c, t) {
    var B = t.before, M = t.money;
    var h = '<div class="rv-detail" aria-live="polite">';
    h += '<div class="rv-dtop">' + logo(c) + '<div><h4>' + esc(t.name) + '</h4><div class="rv-sub">' + esc(t.headline) + '</div></div>' +
      '<div class="rv-g ' + gcls(t.grade) + '">' + esc(t.grade) + '</div></div>';
    h += '<div class="rv-parts">' + PARTS.map(function (p) {
      var v = t.parts[p[0]];
      return '<div class="rv-part"><span>' + p[1] + ' <b>' + Math.round(v) + '/' + p[2] + '</b></span><div class="rv-bar"><i style="width:' + (100 * v / p[2]).toFixed(0) + '%"></i></div></div>';
    }).join('') + '</div>';

    // money
    var spentPct = Math.max(2, Math.min(100, 100 * M.spent / (M.start || 1)));
    h += '<div class="rv-money"><div class="rv-mbar" role="img" aria-label="Spent ' + cr(M.spent) + ' of ' + cr(M.start) + '"><i class="sp" style="width:' + spentPct.toFixed(1) + '%"></i><i class="lf" style="width:' + (100 - spentPct).toFixed(1) + '%"></i></div>' +
      '<div class="rv-mlab"><span>Spent <b>' + cr(M.spent) + '</b> of ' + cr(M.start) + '</span><span>Left <b>' + cr(M.left) + '</b></span>' +
      '<span>Squad <b>' + M.squad + '/25</b> · overseas <b>' + M.overseas + '/8</b></span></div>' +
      (B.purseNote ? '<div class="rv-note">' + esc(B.purseNote.replace(/Rs /g, '₹').replace(/ cr\b/g, ' Cr')) + '</div>' : '') + '</div>';

    // before: 2026 by phase
    var needKeys = B.needs.map(function (n) { return n.key; }).concat(B.alsoWeak.map(function (n) { return n.key; }));
    h += '<div class="rv-block"><div class="rv-bh"><h5>Where they stood in 2026</h5></div>' +
      '<div class="rv-sub" style="margin-top:4px">Rank among the ten teams. Gold boxes are the weak spots they took to the auction.</div>' +
      '<div class="rv-phases"><span></span><small class="ch">Powerplay</small><small class="ch">Middle</small><small class="ch">Death</small>' +
      ['bat', 'bowl'].map(function (side) {
        return '<small class="rh">' + (side === 'bat' ? 'Batting' : 'Bowling') + '</small>' + ['pp', 'mid', 'death'].map(function (ph) {
          var k = side + '_' + ph, r = B.ranks[k], band = r <= 3 ? 'r1' : r >= 8 ? 'r3' : 'r2';
          var lab = PH.filter(function (p) { return p[0] === k; })[0][1];
          return '<div class="rv-ph ' + band + (needKeys.indexOf(k) >= 0 ? ' need' : '') + '" aria-label="' + lab + ': ' + ord(r) + '"><b>' + r + '<sup>' + ord(r).replace(/^\d+/, '') + '</sup></b></div>';
        }).join('');
      }).join('') + '</div>' +
      (B.exits.length ? '<div class="rv-exits">' + B.exits.map(function (e) { return '<span class="rv-exit"><b>' + esc(e.name) + '</b> · ' + esc(e.label) + '</span>'; }).join('') + '</div>' : '') +
      '</div>';

    // Q1
    var a = t.answers;
    h += '<div class="rv-block"><div class="rv-bh"><h5>' + esc(a[0].q) + '</h5><span class="rv-v ' + (Q1[a[0].v] || ['neu'])[0] + '">' + esc((Q1[a[0].v] || [0, a[0].v])[1]) + '</span></div>';
    t.after.forEach(function (x, i) {
      var nd = B.needs[i], st = STATUS[x.status];
      var before = nd.rank ? ord(nd.rank) + ' of 10 in 2026' + (nd.walked >= 0.15 ? ', then ' + Math.round(100 * nd.walked) + '% of it walked out' : '') : (x.key === 'lead' ? 'No captain named' : '');
      var line = x.status === 'open' ? 'Nothing bought for it: ' + x.detail + '.' :
        x.key === 'lead' ? x.detail.charAt(0).toUpperCase() + x.detail.slice(1) + '.' :
        x.by[0] + (x.status === 'proof' ? ' covers it: ' : ' can do it, but ') + x.detail + '.';
      h += '<div class="rv-need"><span class="rv-dot ' + x.status + '" aria-hidden="true">' + st[0] + '</span><div><b>' + esc(x.label) + '</b><span class="st ' + x.status + '">' + st[1] + '</span>' +
        (before ? '<p>Before: ' + esc(before) + '.</p>' : '') + '<p>' + esc(line) + '</p></div></div>';
    });
    t.alsoAfter.forEach(function (x) {
      var st = STATUS[x.status];
      h += '<div class="rv-need"><span class="rv-dot ' + x.status + '" aria-hidden="true">' + st[0] + '</span><div><b>' + esc(x.label) + '</b><span class="st ' + x.status + '">' + st[1] + '</span>' +
        '<p>Also weak before the auction. ' + esc(x.status === 'open' ? 'Nothing bought for it.' : (x.by[0] + ': ' + x.detail + '.')) + '</p></div></div>';
    });
    h += '</div>';

    // Q2: the plans
    h += '<div class="rv-block"><div class="rv-bh"><h5>' + esc(a[1].q) + '</h5><span class="rv-v ' + (Q2[a[1].v] || ['neu'])[0] + '">' + esc(a[1].v) + '</span></div>' +
      '<div class="rv-sub" style="margin-top:4px">Our Plan A, B and C for each weak spot, made before the auction, and where each player went.</div>';
    B.needs.forEach(function (nd) {
      h += '<div class="rv-plan"><b>' + esc(nd.label) + '</b><div class="rv-tiers">' + nd.plan.map(function (p) {
        var went = p.went, ours = went && went.team === c, tried = p.bid && !p.bid.won;
        var where = went && went.team ? logo(went.team) + cr(went.price) : went === 'unsold' ? 'Unsold' : 'Not sold';
        var note = ours ? 'Bought' : tried ? 'Bid to ' + cr(p.bid.last) : p.bid ? '' : 'No bid';
        return '<div class="rv-tier' + (ours ? ' ours' : tried ? ' tried' : '') + '"><em>PLAN ' + p.tier + '</em><strong>' + esc(p.name) + '</strong><span>' + where + '</span><i>' + esc(note) + '</i></div>';
      }).join('') + '</div></div>';
    });
    var extra = a[1].lines.filter(function (l) { return /^(Released|Biggest buy)/.test(l); });
    if (extra.length) h += '<ul class="rv-lines">' + extra.map(function (l) { return '<li>' + esc(l) + '</li>'; }).join('') + '</ul>';
    h += '</div>';

    // what they bought
    h += '<div class="rv-block"><div class="rv-bh"><h5>What they bought</h5><span class="rv-v neu">' + t.buys.length + ' players</span></div>' + t.buys.map(function (b) {
      var tags = [];
      var plan = B.needs.some(function (nd) { return nd.plan.some(function (p) { return p.name === b.name; }); });
      if (plan) tags.push('<span class="rv-tag plan">On our plan</span>');
      if (b.saved) tags.push('<span class="rv-tag back">Bought back · ' + cr(b.saved) + ' cheaper</span>');
      if (!b.iplGames && b.price >= 1) tags.push('<span class="rv-tag risk">No IPL games in 2025–26</span>');
      if (b.bids >= 5) tags.push('<span class="rv-tag war">Bidding war · ' + (b.war || b.bids) + ' bids</span>');
      var bits = [b.role + (b.kind && /Bowler|All-rounder/.test(b.role) ? ' (' + b.kind + ')' : ''), b.overseas ? (b.country || 'Overseas') : 'India'];
      if (b.iplGames) bits.push(b.iplGames + ' IPL games in 2025–26');
      return '<div class="rv-buy"><div><b>' + esc(b.name) + '</b><div class="meta">' + esc(bits.join(' · ')) + '</div></div>' +
        '<div class="pr">' + cr(b.price) + (b.x > 1 ? '<small>' + b.x + '× base</small>' : '<small>base price</small>') + '</div>' +
        (tags.length ? '<div class="rv-tags">' + tags.join('') + '</div>' : '') + '</div>';
    }).join('') + '</div>';

    // Q3: where they stopped
    h += '<div class="rv-block"><div class="rv-bh"><h5>' + esc(a[2].q) + '</h5><span class="rv-v ' + (Q3[a[2].v] || ['neu'])[0] + '">' + esc(a[2].v) + '</span></div>';
    if (!t.lost.length) h += '<div class="rv-sub" style="margin-top:8px">They lost no bidding war: every player they bid on, they bought.</div>';
    var lines = a[2].lines;
    t.lost.forEach(function (x, i) {
      h += '<div class="rv-lost"><div class="rv-lrow"><b>' + esc(x.name) + '</b><span class="rv-lv ' + x.verdict + '">' + LOST[x.verdict] + '</span></div>' +
        '<div class="rv-race">' + logo(c) + '<span class="us">' + cr(x.last) + '</span><span class="gap"></span>' + logo(x.winner) + '<span class="us">' + cr(x.price) + '</span><span>· ' + x.bids + ' bids</span></div>' +
        (i < 5 && lines[i] ? '<p>' + esc(cap(lines[i].replace(/^[^:]+: /, ''))) + '</p>' : '') + '</div>';
    });
    var tail = lines.filter(function (l) { return /^They finished with/.test(l); });
    if (tail.length) h += '<ul class="rv-lines">' + tail.map(function (l) { return '<li>' + esc(l) + '</li>'; }).join('') + '</ul>';
    h += '</div>';
    return h + '</div>';
  }

  function open(root, D, c, scroll) {
    root.querySelectorAll('.rv-slot').forEach(function (s) { s.innerHTML = ''; });
    root.querySelectorAll('.rv-card').forEach(function (k) { k.classList.toggle('on', k.getAttribute('data-team') === c); });
    root.querySelectorAll('.rv-j').forEach(function (k) { k.classList.toggle('on', k.getAttribute('data-team') === c); });
    state.team = c;
    if (!c) return;
    var slot = root.querySelector('#rv-slot-' + c);
    if (!slot) return;
    slot.innerHTML = detail(c, D.teams[c]);
    if (scroll) {
      var card = root.querySelector('.rv-card[data-team="' + c + '"]');
      (card || slot).scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }

  function wire(root, D) {
    root.querySelectorAll('.rv-card').forEach(function (card) {
      function go() { var c = card.getAttribute('data-team'); open(root, D, state.team === c ? null : c, state.team !== c); }
      card.addEventListener('click', go);
      card.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
    });
    root.querySelectorAll('.rv-j').forEach(function (b) {
      b.addEventListener('click', function () { open(root, D, b.getAttribute('data-team'), true); });
    });
  }

  window.Review = {
    render: render,
    team: function (c) { state.team = c || null; }
  };
})();
