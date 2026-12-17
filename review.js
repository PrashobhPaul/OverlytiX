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
  var Q2 = { 'Matched our plan': ['ok', 'Matched our plan'], 'Partly our plan': ['mid', 'Partly our plan'], 'Own route': ['neu', 'Own route'], 'Took worse options': ['bad', 'Took worse options'] };
  var Q3 = { Yes: ['bad', 'Yes'], Maybe: ['mid', 'Maybe'], No: ['ok', 'No'] };
  var STATUS = { proof: ['✓', 'Fixed'], form: ['✓', 'Fixed on form'], potential: ['◐', 'On potential'], leaky: ['!', 'Leaks runs'], open: ['✕', 'Still open'] };
  var LOST = { miss: 'Should have pushed', could: 'Could have pushed', chose: 'Spent elsewhere', priced: 'Out of reach' };
  var PH = [['bat_pp', 'Powerplay batting'], ['bat_mid', 'Middle-overs batting'], ['bat_death', 'Death batting'],
    ['bowl_pp', 'Powerplay bowling'], ['bowl_mid', 'Middle-overs bowling'], ['bowl_death', 'Death bowling']];
  var PARTS = [['needs', 'Needs', 40], ['targets', 'Targets', 20], ['money', 'Money', 20], ['bidding', 'Bidding', 20]];

  function sign(x) { return (x > 0 ? '+' : x < 0 ? '−' : '') + Math.abs(x).toFixed(1); }
  function xr(t) { return t.views && t.views.avg != null ? '<span class="rv-xr" title="Average expert rating">Experts ' + t.views.avg + '/10</span>' : ''; }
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
          '<div class="rv-head">' + esc(t.headline) + '</div>' + xr(t) +
          '<div class="rv-pills">' + pill('Weak spots', Q1, t.answers[0].v) + pill('Targets', Q2, t.answers[1].v) + pill('Could push harder', Q3, t.answers[2].v) + '</div>' +
          '</div><div class="rv-slot" id="rv-slot-' + c + '"></div>';
      }).join('') + '</div></div>';

    h += overview(D);
    h += '<div class="rv-sec"><h3>The auction in numbers</h3><div class="rv-two">' +
      '<div class="hb-card"><div class="rv-sub" style="margin-bottom:6px">Costliest buys</div>' + S.top.map(function (p, i) {
        return '<div class="rv-li"><span class="hb-rk' + (i ? '' : ' r1') + '">' + (i + 1) + '</span>' + logo(p.team) + '<b>' + esc(p.name) + '</b><span class="n">' + cr(p.price) + '</span></div>';
      }).join('') + '</div>' +
      '<div class="hb-card"><div class="rv-sub" style="margin-bottom:6px">Fiercest bidding wars (bids by all teams)</div>' + S.wars.map(function (p, i) {
        return '<div class="rv-li"><span class="hb-rk' + (i ? '' : ' r1') + '">' + (i + 1) + '</span>' + logo(p.team) + '<b>' + esc(p.name) + '</b><span class="n">' + p.bids + '</span>' +
          '<div class="rv-wbar"><i style="width:' + (100 * p.bids / S.wars[0].bids).toFixed(0) + '%"></i></div></div>';
      }).join('') + '</div></div></div>';

    h += '<div class="rv-sec"><h3>How we graded</h3><div class="hb-card rv-how">' +
      (D.viewsNote ? '<p><b>Experts and fans.</b> ' + esc(D.viewsNote) + '</p>' : '') +
      '<p><b>Weak spots.</b> ' + esc(D.method.needs) + '</p>' +
      '<p><b>The grade.</b> ' + esc(D.method.grade) + '</p>' +
      '<p><b>Limits.</b> ' + esc(D.method.limits) + '</p></div>' +
      '<div class="rv-src">Prices, squads and purses: ' + esc(D.sources.sales) + '. Bids: ' + esc(D.sources.bids) + '. Plans: ' + esc(D.sources.plans) + '.' +
      ((D.viewsSources || []).length ? ' Views: ' + esc(D.viewsSources.join('; ')) + '.' : '') + '</div></div>';
    return h + '</div>';
  }

  // ─────────────────────────────────────────── the whole auction
  function overview(D) {
    var O = D.overview;
    if (!O) return '';
    var h = '<div class="rv-sec"><h3>The whole auction</h3><div class="rv-sub">Where the money went, and how the bowlers bought had really bowled.</div>';
    // money by role
    h += '<div class="hb-card rv-ov"><div class="rv-sub" style="margin-bottom:8px">Money by role · ' + cr(O.spent) + '</div><div class="rv-stack" role="img" aria-label="Spend by role">' +
      O.roles.map(function (r, i) { return '<i class="c' + i + '" style="width:' + (100 * r.cr / O.spent).toFixed(1) + '%"></i>'; }).join('') + '</div>' +
      '<div class="rv-legend">' + O.roles.map(function (r, i) {
        return '<span><i class="c' + i + '"></i>' + esc(r.role) + 's <b>' + cr(r.cr) + '</b> · ' + r.n + ' players · ' + Math.round(100 * r.cr / O.spent) + '%</span>';
      }).join('') + '</div>' +
      '<div class="rv-facts"><div><b>' + Math.round(100 * O.overseas.cr / O.spent) + '%</b><span>of the money went on ' + O.overseas.n + ' overseas players</span></div>' +
      '<div><b>' + cr(O.uncapped.cr) + '</b><span>on ' + O.uncapped.n + ' uncapped players, led by ' + esc(O.uncapped.top[0].name) + ' (' + esc(O.uncapped.top[0].team) + ', ' + cr(O.uncapped.top[0].price) + ' from a ' + cr(O.uncapped.top[0].base) + ' base)</span></div>' +
      '<div><b>' + O.multiples[0].x + '×</b><span>the biggest jump over base price: ' + esc(O.multiples[0].name) + '</span></div></div></div>';
    // bowlers against par
    var max = Math.max.apply(null, O.bowlers.map(function (b) { return Math.abs(b.plus); })) || 1;
    h += '<div class="hb-card rv-ov"><div class="rv-sub" style="margin-bottom:4px">Every bowler bought with 10 or more IPL overs in 2025–26</div>' +
      '<div class="rv-sub" style="margin-bottom:8px;font-size:12px">Runs per 4 overs against the league average for the overs he bowled. Left of the line is tighter than average; right of it gives more.</div>' +
      O.bowlers.map(function (b) {
        var w = (50 * Math.abs(b.plus) / max).toFixed(1), cls = b.plus >= 2 ? 'bad' : b.plus <= -1 ? 'ok' : 'mid';
        return '<div class="rv-bw">' + logo(b.team) + '<div class="nm"><b>' + esc(b.name) + '</b><span>' + cr(b.price) + ' · economy ' + b.econ.toFixed(2) + ' (average ' + b.par.toFixed(2) + ') · ' + b.wkts + ' wkts in ' + b.overs + ' ov</span></div>' +
          '<div class="rv-pm"><i class="' + cls + '" style="' + (b.plus < 0 ? 'right:50%' : 'left:50%') + ';width:' + w + '%"></i></div><span class="v ' + cls + '">' + sign(b.plus) + '</span></div>';
      }).join('') + '</div>';
    if (O.ignored.length) {
      h += '<div class="hb-card rv-ov"><div class="rv-sub" style="margin-bottom:8px">Proven bowlers some teams never bid on, though their bowling need stayed open and they had the money</div>' +
        O.ignored.map(function (g) {
          return '<div class="rv-bw">' + logo(g.team) + '<div class="nm"><b>' + esc(g.name) + '</b><span>went to ' + esc(g.team) + ' for ' + cr(g.price) + ' · ' + sign(g.plus) + ' runs per 4 overs in his phase</span></div>' +
            '<div class="rv-by">' + g.by.map(function (c) { return logo(c); }).join('') + '</div></div>';
        }).join('') + '</div>';
    }
    h += '<div class="hb-card rv-ov"><div class="rv-sub" style="margin-bottom:8px">Money left at the end</div>' + O.left.map(function (e) {
      return '<div class="rv-bw">' + logo(e.team) + '<div class="nm"><b>' + cr(e.left) + '</b><span>of ' + cr(e.start) + '</span></div><div class="rv-pm one"><i class="mid" style="left:0;width:' + (100 * e.left / e.start).toFixed(1) + '%"></i></div><span class="v">' + Math.round(100 * e.left / e.start) + '%</span></div>';
    }).join('') + '</div>';
    return h + '</div>';
  }

  // ─────────────────────────────────────────── one team
  function detail(c, t) {
    var B = t.before, M = t.money;
    var h = '<div class="rv-detail" aria-live="polite">';
    h += '<div class="rv-dtop">' + logo(c) + '<div><h4>' + esc(t.name) + '</h4><div class="rv-sub">' + esc(t.headline) + '</div></div>' +
      '<div class="rv-g ' + gcls(t.grade) + '">' + esc(t.grade) + '</div></div>';
    h += views(t) + captain(t);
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
        x.status === 'leaky' ? x.by[0] + ' was bought for it, but ' + x.detail + '.' :
        x.by[0] + (x.status === 'proof' ? ' covers it: ' : ' can do it, but ') + x.detail + '.';
      h += '<div class="rv-need"><span class="rv-dot ' + x.status + '" aria-hidden="true">' + st[0] + '</span><div><b>' + esc(x.label) + '</b><span class="st ' + x.status + '">' + st[1] + '</span>' +
        (before ? '<p>Before: ' + esc(before) + '.</p>' : '') + '<p>' + esc(line) + '</p></div></div>';
    });
    t.alsoAfter.forEach(function (x) {
      var st = STATUS[x.status];
      h += '<div class="rv-need"><span class="rv-dot ' + x.status + '" aria-hidden="true">' + st[0] + '</span><div><b>' + esc(x.label) + '</b><span class="st ' + x.status + '">' + st[1] + '</span>' +
        '<p>Also weak before the auction (bottom half in 2026). ' + esc(x.status === 'open' ? 'Nothing bought for it.' : (x.by[0] + ': ' + x.detail + '.')) + '</p></div></div>';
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
    var extra = a[1].lines.filter(function (l) { return /^(Released|Biggest buy)/.test(l) || /runs per 4 overs more than average/.test(l); });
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
      if (b.out && b.out.econ != null) tags.push('<span class="rv-tag ' + (b.out.plus >= 2 ? 'leak' : b.out.plus <= 1 ? 'tight' : '') + '">Outside IPL · ' + b.out.wkts + ' wkts · economy ' + b.out.econ.toFixed(2) + ' vs ' + b.out.par.toFixed(2) + '</span>');
      else if (b.out && b.out.sr != null) tags.push('<span class="rv-tag ' + (b.out.sr >= 1.1 * b.out.parSr ? 'tight' : '') + '">Outside IPL · ' + b.out.runs + ' runs · strike rate ' + Math.round(b.out.sr) + ' vs ' + Math.round(b.out.parSr) + '</span>');
      if (b.runs && b.runs.plus >= 2) tags.push('<span class="rv-tag leak">Leaks runs · economy ' + b.runs.econ.toFixed(2) + ' vs ' + b.runs.par.toFixed(2) + '</span>');
      else if (b.runs && b.runs.plus <= -1) tags.push('<span class="rv-tag tight">Tight · economy ' + b.runs.econ.toFixed(2) + ' vs ' + b.runs.par.toFixed(2) + '</span>');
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
    (t.ignored || []).forEach(function (g) {
      var line = lines.filter(function (l) { return l.indexOf('Never bid on ' + g.name + ':') === 0; })[0] || '';
      h += '<div class="rv-lost"><div class="rv-lrow"><b>' + esc(g.name) + '</b><span class="rv-lv miss">Never bid on</span></div>' +
        '<div class="rv-race">' + logo(c) + '<span class="us">no bid</span><span class="gap"></span>' + logo(g.team) + '<span class="us">' + cr(g.price) + '</span><span>· had ' + cr(g.purseThen) + '</span></div>' +
        (line ? '<p>' + esc(line.replace(/^Never bid on [^:]+: /, '')) + '</p>' : '') + '</div>';
    });
    var tail = lines.filter(function (l) { return /^They finished with/.test(l); });
    if (tail.length) h += '<ul class="rv-lines">' + tail.map(function (l) { return '<li>' + esc(l) + '</li>'; }).join('') + '</ul>';
    h += '</div>';
    return h + '</div>';
  }

  function captain(t) {
    var C = t.captain;
    if (!C) return '';
    var rows = C.seasons.filter(function (s) { return s.inns; }).map(function (s) {
      var good = s.sr != null && s.sr >= s.leagueSr;
      return '<div class="rv-say"><div><b>' + s.season + '</b><small>' + s.inns + ' innings</small><em class="' + (good ? 'ok' : 'bad') + '">' + (s.sr != null ? Math.round(s.sr) : '–') + '</em></div><p>' +
        s.runs + ' runs at a strike rate of ' + (s.sr != null ? s.sr.toFixed(1) : '–') + ' against a league rate of ' + s.leagueSr.toFixed(1) +
        (s.econ != null ? '; ' + s.wkts + ' wickets in ' + s.overs + ' overs at economy ' + s.econ.toFixed(2) + ' (league ' + s.leagueEcon.toFixed(2) + ')' : '') + '.</p></div>';
    }).join('');
    return '<div class="rv-block rv-views rv-capt"><div class="rv-bh"><h5>The captain plays every game</h5><span class="rv-v neu">' + esc(C.name) + '</span></div>' + rows + '</div>';
  }

  function views(t) {
    var V = t.views;
    if (!V) return '';
    var ours = t.score / 10, diff = V.avg != null ? ours - V.avg : null;
    var h = '<div class="rv-block rv-views"><div class="rv-bh"><h5>What experts and fans said</h5>' + (V.avg != null ? '<span class="rv-v neu">Experts ' + V.avg + '/10 · us ' + ours.toFixed(1) + '/10</span>' : '') + '</div>';
    h += V.experts.map(function (e) {
      return '<div class="rv-say"><div><b>' + esc(e.who) + '</b><small>' + (e.when === 'before' ? 'before the auction' : 'after the auction') + (e.note ? ' · ' + esc(e.note) : '') + '</small>' +
        (e.rating != null ? '<em>' + e.rating + '/10</em>' : '') + '</div><p>' + esc(e.said) + '</p></div>';
    }).join('');
    if (V.fans) h += '<div class="rv-say fan"><div><b>Fans</b></div><p>' + esc(V.fans) + '</p></div>';
    if (diff != null && Math.abs(diff) >= 1.5)
      h += '<div class="rv-note">' + (diff < 0 ? 'We rate them lower than the experts. Our grade counts runs given away by the bowlers bought and proven bowlers they never bid on; the ratings above do not show those numbers.'
        : 'We rate them higher than the experts, on the numbers below.') + '</div>';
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
