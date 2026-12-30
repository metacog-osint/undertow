/* Undertow page: renders data/snapshot.json. All text from data goes through esc(). */
(function () {
  "use strict";

  var PUB = { meta: "Meta", google: "Google", openai: "OpenAI", anthropic: "Anthropic", tiktok: "TikTok", eeas: "EEAS", dfrlab: "DFRLab",
    checkfirst: "CheckFirst", correctiv: "CORRECTIV", ofac: "OFAC", eusanctions: "EU sanctions", watch: "Watch register" };
  var ORDER = ["meta", "google", "openai", "anthropic", "tiktok", "eeas", "dfrlab", "checkfirst", "correctiv", "ofac", "eusanctions", "watch"];
  var T = window.TicTime;

  function esc(v) {
    return String(v === null || v === undefined ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function when(iso) {
    // House rule: the viewer's own zone by default, the zone always named, changed from the Time menu.
    if (!iso) { return ""; }
    if (T) { try { return T.format(iso, { year: true }); } catch (e) { /* fall through */ } }
    try { return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short", timeZoneName: "short" }); } catch (e) { return iso; }
  }
  function day(iso) { return iso ? String(iso).slice(0, 10) : ""; }
  // A date as far as it is known: the month alone where the publisher gives no day.
  function known(iso, precision) { return day(iso).slice(0, precision === "month" ? 7 : 10); }
  function stamp(iso, precision) {
    // A publisher date with no time of day is shown as the month or the date, read in UTC, never shifted into the
    // viewer's zone (tic-feed/2 data_as_of_precision).
    if (precision === "month") {
      try { return new Date(iso).toLocaleDateString(undefined, { month: "long", year: "numeric", timeZone: "UTC" }) + " (month only)"; }
      catch (e) { return String(iso).slice(0, 7) + " (month only)"; }
    }
    return precision === "day" || /T00:00:00(\.0+)?Z$/.test(iso || "") ? day(iso) + " (date only)" : when(iso);
  }
  function num(n) { return Number(n).toLocaleString("en-US"); }
  function link(url, label) { return '<a href="' + esc(url) + '" rel="noopener">' + esc(label) + "</a>"; }

  var S, NAMES, BY = {}, filtered = [];
  function cname(c) { return NAMES[c] || c; }
  function places(list) { return (list || []).map(cname).join(", "); }

  function itemDate(it) {
    if (it.publisher === "google" && it.period && /^\d{4}-\d{2}$/.test(it.period)) { return it.period + "-15"; }
    return day(it.disclosed_at) || (it.period && /^\d{4}/.test(it.period) ? String(it.period).slice(0, 4) + "-06-30" : "");
  }

  function tiles(items) {
    // Three boxes that add up to the number of entries in the list, then the share with a technique.
    var disclosed = items.filter(function (it) { return !it.activity && !it.designation; });
    var pubs = ORDER.filter(function (p) { return disclosed.some(function (i) { return i.publisher === p; }); }).length;
    var withTech = disclosed.filter(function (it) { return (it.disarm || []).length; }).length;
    var act = items.filter(function (it) { return it.activity; });
    var des = items.filter(function (it) { return it.designation; }).length;
    document.getElementById("tiles").innerHTML = [
      ["Networks and operations disclosed by " + pubs + " publishers", num(disclosed.length)],
      ["Of those, with a DISARM technique", num(withTech)],
      ["Reported activities, " + num(act.filter(function (it) { return it.activity.state === "active"; }).length) + " of them active", num(act.length)],
      ["Organisations under sanctions", num(des)]
    ].map(function (t) { return '<div class="tile"><span class="k">' + esc(t[0]) + '</span><span class="v">' + esc(t[1]) + "</span></div>"; }).join("");
  }

  // Today's reading (tic-shell), from the data, no fixed counts: the finding the build computed (undertow/overview.py)
  // with its limit beside it, then the state of the register. That part counts reported-activity records, as the tile
  // does; "active" means a report within the quiet window, never that an operation is running.
  function dmy(iso, precision) {
    var how = precision === "month" ? { month: "long", year: "numeric", timeZone: "UTC" } : { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" };
    try { return new Date(String(iso).slice(0, 10) + "T12:00:00Z").toLocaleDateString("en-GB", how); }
    catch (e) { return known(iso, precision); }
  }
  function reading(items, finding) {
    var all = items.filter(function (it) { return it.activity; });
    var act = all.filter(function (it) { return it.activity.state === "active"; });
    var take = items.filter(function (it) { return !it.activity && !it.designation && it.disclosed_at && it.publisher !== "watch"; })
      .sort(function (a, b) { return String(b.disclosed_at).localeCompare(String(a.disclosed_at)); })[0];
    var parts = [], n = finding && finding.takedowns && num(finding.takedowns.now);
    if (all.length) {
      parts.push((act.length ? num(act.length) : "None") + " of the " + num(all.length) + " reported activities tracked here had a report in the last " +
        num(all[0].activity.quiet_after_days) + " days.");
    }
    if (take) {
      parts.push("The newest takedown disclosure is " + esc(PUB[take.publisher] || take.publisher) + "'s, " + esc(dmy(take.disclosed_at, take.disclosed_precision)) + ".");
    }
    var html = (finding ? esc(finding.text).replace(n, "<b>" + n + "</b>") + " " + esc(finding.limit) : "") +
      (parts.length ? '<span class="register-state">' + parts.join(" ") + "</span>" : "");
    document.getElementById("reading").innerHTML = html ? '<span class="tic-reading-k">Today’s reading</span>' + html : "";
  }

  var drawnWidth = 0, matrixSmall = null, chartWatch = null;
  function timeline(items) {
    var groups = {};
    items.forEach(function (it) {
      var d = itemDate(it);
      if (!d) { return; }
      var k = it.publisher + "|" + (it.publisher === "google" ? it.period : it.disclosure.id);
      var g = groups[k] = groups[k] || { pub: it.publisher, date: d, n: 0, title: it.disclosure.title };
      g.n += 1;
    });
    var list = Object.keys(groups).map(function (k) { return groups[k]; });
    if (!list.length) { return; }
    // The axis starts in 2024, when the platforms' disclosures here begin. Earlier marks (sanctions designations) are
    // counted at the left edge of their row, so one old date does not squeeze the rest into a corner.
    var t0 = Date.parse("2024-01-01"), t1 = Date.now() + 30 * 864e5, early = {}, oldest = "";
    list = list.filter(function (g) {
      if (Date.parse(g.date) >= t0) { return true; }
      early[g.pub] = (early[g.pub] || 0) + 1;
      if (!oldest || g.date < oldest) { oldest = g.date; }
      return false;
    });
    var nEarly = Object.keys(early).reduce(function (a, p) { return a + early[p]; }, 0);
    document.getElementById("tl-note").textContent = nEarly ? "The chart starts in 2024: " + nEarly +
      (nEarly === 1 ? " earlier disclosure is" : " earlier disclosures, back to " + oldest.slice(0, 4) + ", are") + " counted at the left of the row." : "";
    // On a phone the chart is drawn at the box's own width, so its labels keep their CSS size (11-12 px) instead of
    // shrinking with a 1000-unit viewBox.
    var box = document.getElementById("timeline").clientWidth;
    var W = box > 0 ? Math.max(300, Math.min(1000, Math.round(box))) : 1000, small = W < 640;
    var L = small ? 104 : 112, R = 20, rowH = small ? 36 : 44, top = 18, H = top + rowH * ORDER.length + 26;
    function x(t) { return L + (W - L - R) * (t - t0) / (t1 - t0); }
    var svg = ['<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Disclosures by publisher over time">'];
    ORDER.forEach(function (p, i) {
      var y = top + rowH * i + rowH / 2;
      svg.push('<line class="axis" x1="' + L + '" x2="' + (W - R) + '" y1="' + y + '" y2="' + y + '"/>');
      svg.push('<text class="lane-label" x="0" y="' + (y + 4) + '">' + esc(PUB[p]) + "</text>");
      if (early[p]) { svg.push('<text class="early" x="' + (L + 4) + '" y="' + (y - 11) + '">‹ ' + early[p] + " earlier</text>"); }
    });
    var lastLabel = -Infinity;
    for (var yr = new Date(t0).getUTCFullYear(); yr <= new Date(t1).getUTCFullYear(); yr++) {
      [0, 6].forEach(function (m) {
        var t = Date.UTC(yr, m, 1);
        if (t < t0 || t > t1) { return; }
        var xx = x(t);
        svg.push('<line class="axis" x1="' + xx + '" x2="' + xx + '" y1="' + top + '" y2="' + (H - 22) + '" stroke-dasharray="2 4"/>');
        // A label is drawn only where it has room after the last one and before the edge.
        if (xx - lastLabel < 40 || xx + 30 > W) { return; }
        lastLabel = xx;
        svg.push('<text x="' + (xx + 3) + '" y="' + (H - 8) + '">' + (m === 0 ? yr : "Jul") + "</text>");
      });
    }
    list.sort(function (a, b) { return b.n - a.n; }).forEach(function (g) {
      var i = ORDER.indexOf(g.pub), y = top + rowH * i + rowH / 2;
      var r = Math.max(3, Math.min(18, 2.2 * Math.sqrt(g.n)));
      svg.push('<circle class="dot dot-' + g.pub + '" cx="' + x(Date.parse(g.date)).toFixed(1) + '" cy="' + y + '" r="' + r.toFixed(1) +
        '"><title>' +
        esc(g.title + ", " + g.date.slice(0, 7) + ": " + g.n + (g.n === 1 ? " network" : " networks")) + "</title></circle>");
    });
    svg.push("</svg>");
    document.getElementById("timeline").innerHTML = svg.join("");
    drawnWidth = W;
  }

  function matrix(items) {
    var rows = {}, cols = {}, cell = {};
    items.filter(function (it) { return !it.activity && !it.designation; }).forEach(function (it) {
      var o = (it.origin || []).length ? it.origin : ["?"];
      var t = (it.targets || []).length ? it.targets : ["-"];
      o.forEach(function (a) {
        rows[a] = (rows[a] || 0) + 1;
        t.forEach(function (b) { cols[b] = (cols[b] || 0) + 1; cell[a + "|" + b] = (cell[a + "|" + b] || 0) + 1; });
      });
    });
    function top(obj, n) { return Object.keys(obj).filter(function (k) { return k !== "?" && k !== "-"; }).sort(function (a, b) { return obj[b] - obj[a]; }).slice(0, n); }
    var R = top(rows, 14).concat(rows["?"] ? ["?"] : []), C = top(cols, 12).concat(cols["-"] ? ["-"] : []);
    var max = 1;
    R.forEach(function (a) { C.forEach(function (b) { max = Math.max(max, cell[a + "|" + b] || 0); }); });
    function lab(c) { return c === "?" ? "no origin stated" : c === "-" ? "none named" : cname(c); }
    var el = document.getElementById("matrix"), small = window.innerWidth <= 640;
    matrixSmall = small;
    el.className = small ? "matrix-list" : "matrix";
    // Both layouts are cut to what fits, so the note says what is left out.
    var nR = Object.keys(rows).filter(function (k) { return k !== "?"; }).length, nC = Object.keys(cols).filter(function (k) { return k !== "-"; }).length;
    var shownR = top(rows, 14).length, shownC = top(cols, 12).length;
    document.getElementById("mx-note").textContent =
      (nR > shownR ? "The rows are the " + shownR + " most frequent of " + nR + " origins. " : "") +
      (small ? "Each row names up to four target countries, most frequent first." :
        nC > shownC ? "The columns are the " + shownC + " target countries named most often, out of " + nC + "." : "") +
      (nR > shownR || nC > shownC ? " The list of entries has them all." : "");
    if (small) {
      el.innerHTML = '<thead><tr><th scope="col">Origin</th><th scope="col">Networks</th><th scope="col">Targets stated</th></tr></thead><tbody>' +
        R.map(function (a) {
          var ts = Object.keys(cols).filter(function (b) { return b !== "-" && cell[a + "|" + b]; })
            .sort(function (x, y) { return cell[a + "|" + y] - cell[a + "|" + x] || (cname(x) < cname(y) ? -1 : 1); });
          var words = ts.slice(0, 4).map(function (b) { return cname(b) + " " + cell[a + "|" + b]; }).join(", ") +
            (ts.length > 4 ? " and " + (ts.length - 4) + " more" : "");
          return '<tr><th scope="row">' + esc(lab(a)) + '</th><td class="n">' + num(rows[a]) + "</td><td>" + esc(words || "none") + "</td></tr>";
        }).join("") + "</tbody>";
      return;
    }
    var h = "<thead><tr><th scope=\"col\" class=\"rowh\">Origin \\ target</th>" + C.map(function (c) { return '<th scope="col" class="colh">' + esc(c === "-" ? "none named" : lab(c)) + "</th>"; }).join("") + "</tr></thead><tbody>";
    R.forEach(function (a) {
      h += '<tr><th scope="row" class="rowh">' + esc(lab(a)) + "</th>";
      C.forEach(function (b) {
        var n = cell[a + "|" + b] || 0;
        var lvl = n ? Math.min(5, 1 + Math.floor(4.999 * Math.sqrt(n / max))) : 0;   // classes, not inline style (CSP)
        h += '<td class="c c' + lvl + '"' + (n ? ' title="' + esc(lab(a) + " to " + lab(b) + ": " + n) + '"' : "") + ">" + (n || "") + "</td>";
      });
      h += "</tr>";
    });
    el.innerHTML = h + "</tbody>";
  }

  function namedOps(items) {
    var ops = {};
    var names = {};
    (S.operations || []).forEach(function (o) { names[o.id] = o; });
    items.forEach(function (it) {
      (it.named_operations || []).forEach(function (o) {
        var g = ops[o] = ops[o] || { pubs: {}, origins: {}, align: {}, conf: null, n: 0, last: null };
        g.pubs[it.publisher] = 1; g.n += 1;
        if (it.activity && (!g.last || it.activity.last_report > g.last.date)) { g.last = { date: it.activity.last_report, who: PUB[it.publisher] === PUB.watch ? it.reporter : PUB[it.publisher], state: it.activity.state }; }
        (it.origin || []).forEach(function (c) { (g.origins[c] = g.origins[c] || {})[PUB[it.publisher]] = 1; });
        (it.alignment || []).forEach(function (c) { g.align[c] = 1; });
      });
    });
    Object.keys(ops).forEach(function (k) {
      // Per operation: independent publishers stating the same origin. One is Low, two or more Moderate (capped).
      var best = 0;
      Object.keys(ops[k].origins).forEach(function (c) { best = Math.max(best, Object.keys(ops[k].origins[c]).length); });
      var split = Object.keys(ops[k].origins).length > 1;
      ops[k].conf = best === 0 ? null : (best >= 2 ? "moderate" : "low") + (split ? ", origins differ" : "");
    });
    var keys = Object.keys(ops).sort(function (a, b) { return Object.keys(ops[b].pubs).length - Object.keys(ops[a].pubs).length || ops[b].n - ops[a].n; });
    document.getElementById("ops").innerHTML = keys.map(function (k) {
      var g = ops[k], o = names[k] || { name: k, aliases: [] };
      var origin = Object.keys(g.origins).map(function (c) { return cname(c) + " (" + Object.keys(g.origins[c]).join(", ") + ")"; }).join("; ");
      var align = Object.keys(g.align).map(cname).join(", ");
      return '<div class="oprow"><span class="n">' + esc(o.name) + "</span>" +
        (o.aliases && o.aliases.length ? '<span class="small muted">also ' + esc(o.aliases.join(", ")) + "</span>" : "") +
        '<div class="small">' + ORDER.filter(function (p) { return g.pubs[p]; }).map(function (p) { return '<span class="pub pub-' + p + '">' + esc(PUB[p]) + "</span>"; }).join(" · ") +
        " · " + g.n + (g.n === 1 ? " item" : " items") +
        (origin ? " · origin stated: " + esc(origin) : " · no origin stated") + (align ? " · aligned with " + esc(align) + " (EEAS)" : "") +
        (g.conf ? ' · <span class="badge">our confidence in origin: ' + esc(g.conf) + "</span>" : "") +
        (g.last ? " · last reported " + esc(day(g.last.date)) + " by " + esc(g.last.who) + " (" + esc(g.last.state) + ")" : "") + "</div></div>";
    }).join("") || '<p class="small muted">No named operations.</p>';
  }

  // Long lists and tables fold with the hub's tic-fold.js (data-tic-fold in index.html): the first 10 entries on a
  // phone and 15 wider, in the order drawn here (most-reported operations, rule order, newest network first), then
  // "Show all". A link to a network (#UT-...) opens its fold, its section and its row.

  function counts(c) {
    var w = { claude_accounts: "Claude accounts banned", outlet_accounts: "outlet accounts", commenting_accounts: "commenting accounts",
      false_narratives: "false narratives", facebook_accounts: "Facebook accounts", instagram_accounts: "Instagram accounts", facebook_pages: "Pages",
      pages: "Pages", groups: "Groups",
      accounts: "accounts", followers: "followers", youtube_channels: "YouTube channels", blogger_blogs: "Blogger blogs",
      ads_accounts: "Ads accounts", play_accounts: "Play accounts", news_discover_domains: "domains blocked from News and Discover",
      indicators: "indicators (count only)", websites: "websites", operations: "operations" };
    var noun = /\b(account|Page|Group|follower|channel|blog|domain|indicator|website|operation|article|language|headline|narrative)s\b/i;
    // Followers per audience: what was followed, by the count that says how many of them there were.
    var heard = { page_followers: ["pages", "Pages"], group_followers: ["groups", "Groups"],
      instagram_account_followers: ["instagram_accounts", "Instagram accounts"], facebook_account_followers: ["facebook_accounts", "Facebook accounts"] };
    return Object.keys(c || {}).filter(function (k) { return typeof c[k] === "number"; }).map(function (k) {
      var t = w[k] || k.replace(/_/g, " "), a = heard[k];
      if (a) { return "about " + num(c[k]) + " followers of the " + (c[a[0]] === 1 ? a[1].replace(noun, "$1") : a[1]); }
      return num(c[k]) + " " + (c[k] === 1 ? t.replace(noun, "$1") : t);
    }).join(", ");
  }

  // Figures that a publisher gives for each campaign in one report: listed apart, never added up.
  function campaigns(it) {
    var c = it.campaign_counts || [];
    return c.length ? '<br><span class="small muted">' + esc(PUB[it.publisher]) + " gives figures for " + c.length +
      " separate campaigns in this report. They are not added up.</span>" + c.map(function (x, i) { return "<br>Campaign " + (i + 1) + ": " + esc(counts(x)); }).join("") : "";
  }

  function evidenceFacts(ev) {
    if (!ev) { return ""; }
    var t = ev.technical_evidence, i = ev.independent_check, g = ev.government;
    var gov = g.value === "attributed" ? "states an origin (" + esc(g.by.join(", ")) + ")" + (g.also_named_by.length ? "; named without one by " + esc(g.also_named_by.join(", ")) : "")
      : g.value === "named" ? "names the operation, no origin (" + esc(g.by.join(", ")) + ")" : "none names it";
    return "<ul class=\"small\">" +
      "<li>Technical evidence published: " + esc(t.value) + " <span class=\"muted\">(" + esc(t.note) + ")</span></li>" +
      "<li>Independent check: " + (i.value === "yes" ? "yes, also named by " + esc(i.by.join(", ")) : "no" + (i.note ? " <span class=\"muted\">(" + esc(i.note) + ")</span>" : "")) + "</li>" +
      "<li>Government: " + gov + "</li></ul>" +
      "<span class=\"small muted\">Recorded facts, not a score; no change to confidence.</span>";
  }

  function activityFacts(it) {
    var a = it.activity, who = it.publisher === "watch" ? it.reporter : PUB[it.publisher];
    var links = (a.report_links || []).slice(0, 12).map(function (x) { return link(x.url, day(x.date)); }).join(", ") +
      ((a.report_links || []).length > 12 ? " and " + ((a.report_links || []).length - 12) + " earlier" : "");
    var where = it.publisher === "watch" ? ((it.targets || []).length ? "targets as entered from the report: " + places(it.targets) : "none named") :
      (it.countries_named || []).length ? "named in the reports: " + places(it.countries_named) + "; marked on the map: " +
        ((it.targets || []).length ? places(it.targets) + " (" + (a.reports_read ? a.mapped_at : "targets that a disclosure of this operation records") + ")" : "none (no target that a disclosure of this operation records)") :
      "none named";
    return [
      ["Reporter", '<span class="pub pub-' + it.publisher + '">' + esc(who) + "</span>" + (it.reporter && it.reporter !== who ? ", " + esc(it.reporter) : "") + " (grade " + esc(a.grade) + "; a reporter, not the platform that acted)"],
      ["Reported activity", '<span class="badge' + (a.state === "active" ? "" : " badge-warn") + '">' + esc(a.state) + "</span> " +
        esc(a.reports + (a.reports === 1 ? " report" : " reports") + ", first " + day(a.first_report) + ", last " + day(a.last_report) +
        "; quiet after " + a.quiet_after_days + " days without a report (never \u201cended\u201d), as of " + a.state_as_of)],
      ["Reports", links],
      ["Countries", esc(where + ((it.target_regions || []).length ? "; " + it.target_regions.join(", ") : ""))],
      ["Audience", it.audience ? esc(it.audience) : ""],
      ["Platforms", esc((it.platforms || []).join(", "))],
      ["Origin", it.origin.length ? esc(places(it.origin)) + " (" + esc(it.origin_level) + ")" : "not read: Undertow records that " + esc(who) + " reported the operation, not its attribution"],
      ["Our confidence in origin", it.confidence ? esc(it.confidence) : "none (a reporter corroborates that the operation was reported, not its origin)"],
      ["DISARM", (it.disarm || []).map(function (d) { return esc(d.id + " " + d.name) + " (rule " + esc(d.rule) + ")"; }).join("; ") || "no rule matched"]
    ].filter(function (f) { return f[1]; });
  }

  // A sanctions designation: the list's own facts. Organisations only; the count of individuals designated the same
  // day under the same programme is all the page says about people.
  function designationFacts(it) {
    var d = it.designation, ops = (S.operations || []).filter(function (o) { return (it.operations_via_org || []).indexOf(o.id) >= 0; });
    return [
      ["List", '<span class="pub pub-' + it.publisher + '">' + esc(PUB[it.publisher]) + "</span>, " + link(it.url, it.disclosure.title) + " · entry " + esc(d.entry_id)],
      [d.designated ? "Designated" : "First listed", d.designated ? esc(stamp(d.designated, "day")) : d.first_listed ? esc(stamp(d.first_listed, "day")) + ' <span class="small muted">the list does not say when each programme was added</span>' : "the list gives no date"],
      ["Organisation", esc(it.orgs.length ? it.orgs.join(", ") : d.printed_name) + (it.orgs.length && d.printed_name !== it.orgs[0] ? ' <span class="small muted">(printed as ' + esc(d.printed_name) + ")</span>" : "")],
      ["Programmes", esc(d.programmes.join(", "))],
      ["Kept because", d.basis === "programme" ? (d.designated ? "designated under " : "listed under ") + esc(d.programme_label) : "publishers name it as running a tracked operation"],
      ["Operations it is named as running", ops.length ? esc(ops.map(function (o) { return o.name; }).join(", ")) + ' <span class="small muted">named by publishers, not by the designation</span>' : ""],
      ["Individuals the same day", d.individuals_same_day ? (d.individuals_at_least ? "at least " : "") + esc(d.individuals_same_day) + " under the same programme (no names kept)" : ""],
      ["Address countries on the list", esc(places(d.countries || []))],
      ["Origin, confidence", "none: a designation is a legal act, not an origin, and changes no confidence"]
    ].filter(function (f) { return f[1]; });
  }

  function rowBody(it) {
    var target = places(it.targets) + ((it.target_regions || []).length ? (it.targets.length ? "; " : "") + it.target_regions.join(", ") : "");
    var facts = [
      ["Publisher", '<span class="pub pub-' + it.publisher + '">' + esc(PUB[it.publisher]) + "</span>, " + link(it.url, it.disclosure.title) + (it.page ? " (p. " + esc(it.page) + ")" : "")],
      [it.publisher === "meta" ? "Added to Meta's repository" : "Disclosed", esc(it.disclosed_at ? stamp(it.disclosed_at, it.disclosed_precision) : "not dated") + (it.period ? " · period " + esc(it.period) : "") + (it.publisher === "google" && it.disclosure.updated ? ' <span class="small muted">the bulletin gives ' + esc(day(it.disclosure.updated)) + " as its last update</span>" : "")],
      ["Origin (publisher's judgment)", it.publisher === "dfrlab" ? "not read: Undertow records only that DFRLab reported on the operation" : it.origin.length ? esc(places(it.origin)) + (it.origin_wording ? ' · "' + esc(it.origin_wording) + '"' : "") + ' · stated level: ' + esc(it.origin_level) : "none stated" + (it.alignment.length ? "; aligned with " + esc(places(it.alignment)) : "") + (it.origin_wording ? ' · "' + esc(it.origin_wording) + '"' : "")],
      ["Operator named", it.orgs.length ? it.orgs.map(function (o) { return esc(o) + ((it.org_wording || {})[o] ? ' · "' + esc(it.org_wording[o]) + '"' : ""); }).join("; ") : "none recorded"],
      ["Linked, in the publisher's words", (it.linked_orgs || []).map(function (o) { return esc(o.name) + ' · "' + esc(o.wording) + '"' + (o.page ? " (p. " + esc(o.page) + ")" : ""); }).join("; ") + ((it.linked_orgs || []).length ? ' <span class="small muted">not named as the operator</span>' : "")],
      ["Listed by", (it.listed_by || []).length ? it.orgs.filter(function (o) { return it.listed_by.some(function (l) { return l.organisation === o; }); }).map(function (o) { return esc(o) + ": " + it.listed_by.filter(function (l) { return l.organisation === o; }).map(function (l) { return link(l.notice, l.list_short) + " (" + esc(l.programme) + ", " + esc(l.listed) + ")"; }).join(", "); }).join("; ") + ' <span class="small muted">A listing corroborates the operator the publisher names; not an origin, and no change to confidence.</span>' : ""],
      ["Targets", target ? esc(target) : (it.countries_named.length ? "none stated; countries named in the description: " + esc(places(it.countries_named)) : "none stated")],
      ["Audience", it.audience ? esc(it.audience) + " (an audience, not a target country)" : ""],
      ["Counts", (esc(counts(it.counts)) || "none stated") + campaigns(it) + (it.counts_wording ? ' <span class="small muted">in the report\u2019s words: ' + esc(it.counts_wording) + "</span>" : "")],
      ["Reach", it.breakout_category ? "Category " + esc(it.breakout_category) + " of 6 on the Breakout Scale, as " + esc(PUB[it.publisher]) + " rates it" : ""],
      ["Languages", esc((it.languages || []).join(", "))],
      ["Our confidence in origin", it.confidence ? esc(it.confidence) + (it.corroborated_by.length ? " (also named by " + esc(it.corroborated_by.map(function (p) { return p === "eu-eeas" ? "EEAS" : PUB[p] || p; }).join(", ")) + ")" : " (one publisher)") : it.publisher === "dfrlab" ? "none (corroborates that the operation was reported, not its origin)" : "none (no origin stated)"],
      ["Evidence checklist", evidenceFacts(it.evidence)],
      ["DISARM", (it.disarm || []).map(function (d) { return esc(d.id + " " + d.name) + (d.phrase ? ' (rule ' + esc(d.rule) + ': "' + esc(d.phrase) + '")' : " (rule " + esc(d.rule) + ")"); }).join("; ") || "no rule matched"]
    ].filter(function (f) { return f[1]; });
    if (it.activity) { facts = activityFacts(it); }
    if (it.designation) { facts = designationFacts(it); }
    var body = "<p>" + esc(it.summary) + "</p>" +
      (it.publisher_text ? "<blockquote>" + esc(it.publisher_text) + "<br><span class=\"small\">" + esc(it.publisher_text_note) + "</span></blockquote>" : "") +
      ((it.behaviours || []).length ? "<blockquote>" + it.behaviours.map(function (b) { return '"' + esc(b.text) + '"' + (b.page ? " (p. " + esc(b.page) + ")" : ""); }).join("<br>") + '<br><span class="small">Source: ' + esc(it.publisher === "eeas" ? "European External Action Service, 4th report on FIMI threats" : PUB[it.publisher] + ", " + it.disclosure.title) + ".</span></blockquote>" : "") +
      '<dl class="facts">' + facts.map(function (f) { return "<dt>" + esc(f[0]) + "</dt><dd>" + f[1] + "</dd>"; }).join("") + "</dl>" +
      (it.withheld ? '<p class="small muted">' + it.withheld + " name or link span" + (it.withheld === 1 ? "" : "s") + " withheld from the publisher's text.</p>" : "") +
      '<p class="small muted">Item ' + esc(it.id) + "</p>";
    return body;
  }

  // Every network is drawn (tic-fold.js shows the first ones); each row's details are built on first opening, so a
  // filter redraws only summaries.
  function row(it) {
    var tech = (it.disarm || []).map(function (d) { return '<span class="badge" title="' + esc(d.name + (d.phrase ? ': "' + d.phrase + '"' : "")) + '">' + esc(d.id) + "</span>"; }).join("");
    return '<details class="op" id="' + esc(it.id) + '"><summary><span class="small muted">' + esc(itemDate(it).slice(0, 7)) + '</span><span class="pub pub-' + it.publisher + '">' + esc(PUB[it.publisher]) +
      '</span><span class="t">' + esc(it.title) + ' <span class="small muted">' + esc(it.activity ? it.activity.reports + (it.activity.reports === 1 ? " report" : " reports") : it.designation ? "designation" : it.origin.length ? "origin " + places(it.origin) : "no origin stated") + "</span> " + tech + "</span></summary><div class=\"body\"></div></details>";
  }

  function applyFilter() {
    var pub = document.getElementById("f-pub").value, q = document.getElementById("f-q").value.trim().toLowerCase();
    filtered = S.items.filter(function (it) {
      if (pub && it.publisher !== pub) { return false; }
      if (!q) { return true; }
      var hay = [it.title, it.summary, it.operation_name, places(it.origin), places(it.targets), places(it.countries_named),
        (it.target_regions || []).join(" "), (it.disarm || []).map(function (d) { return d.id + " " + d.name; }).join(" "),
        (it.named_operations || []).join(" ")].join(" ").toLowerCase();
      return hay.indexOf(q) >= 0;
    }).sort(function (a, b) { return itemDate(b) < itemDate(a) ? -1 : itemDate(b) > itemDate(a) ? 1 : 0; });
    drawRows();
  }
  function drawRows() {
    document.getElementById("rows").innerHTML = filtered.map(row).join("") || '<p class="small muted">Nothing matches.</p>';
    var nAct = S.items.filter(function (it) { return it.activity; }).length;
    var nDes = S.items.filter(function (it) { return it.designation; }).length;
    document.getElementById("f-count").textContent = filtered.length === S.items.length ?
      S.items.length + " entries (" + (S.items.length - nAct - nDes) + " disclosed networks and operations, " + nAct + " reported activities, " + nDes + " sanctions designations)" :
      filtered.length + " of " + S.items.length + " match";
  }
  function fillRow(e) {
    var d = e.target;
    if (d.tagName !== "DETAILS" || !d.open || d.getAttribute("data-filled")) { return; }
    var it = BY[d.id], b = d.querySelector(":scope > .body");
    if (!it || !b) { return; }
    b.innerHTML = rowBody(it);
    d.setAttribute("data-filled", "1");
  }

  function method() {
    var w = S.items.reduce(function (a, it) { return a + (it.withheld || 0); }, 0);
    document.getElementById("withheld-n").textContent = "In this collection " + w + " span" + (w === 1 ? " was" : "s were") + " withheld.";
    // How many of the feed's items an analyst has read, and which rows a machine entered and read again (overview.py).
    var rv = S.review;
    document.getElementById("review-n").textContent = !rv ? "" : "An analyst has read " + num(rv.read) + " of the " + num(rv.total) +
      " items in the feed against their source" + (rv.read ? ", in full or in part." : ".") + (rv.machine_read_twice.length ? " The " +
      rv.machine_read_twice.map(function (p) { return PUB[p] || p; }).join(" and ") + " rows were entered and read a second time by machine." : "");
    document.getElementById("disarm-v").textContent = S.disarm_version;
    document.getElementById("rules-status").textContent = S.disarm_rules_status === "reviewed" ?
      "The rule table is reviewed." :
      "The rule table is proposed and not yet reviewed by an analyst: read every technique here as provisional.";
    var used = {};
    S.items.forEach(function (it) { (it.disarm || []).forEach(function (d) { used[d.rule] = (used[d.rule] || 0) + 1; }); });
    document.getElementById("rules").innerHTML = "<thead><tr><th scope=\"col\">Rule</th><th scope=\"col\">Technique</th><th scope=\"col\">Reads</th><th scope=\"col\">Items</th></tr></thead><tbody>" +
      S.rules.map(function (r) { return "<tr><td>" + esc(r.id) + "</td><td>" + esc(r.technique) + "</td><td>" + esc(r.about) + "</td><td>" + (used[r.id] || 0) + "</td></tr>"; }).join("") + "</tbody>";
    var labels = { meta: "Meta threat-research repository", google: "Google Influence Operations Bulletin", openai: "OpenAI news RSS", anthropic: "Anthropic threat reports (register)",
      tiktok: "TikTok via the EU Code of Conduct Transparency Centre", eeas: "EEAS FIMI report (register) and FIMI page", dfrlab: "DFRLab RSS feed (reported activity)",
      checkfirst: "CheckFirst RSS feed (reported activity)", correctiv: "CORRECTIV English RSS feed (reported activity)",
      ofac: "OFAC SDN list (sanctions designations)", eusanctions: "EU consolidated financial sanctions list (designations)", watch: "Watch register (hand-kept)" };
    document.getElementById("lanes").innerHTML = ORDER.map(function (k) {
      var l = (S.lanes || {})[k] || {}, ok = l.status === "ok";
      var note = ok ? "collected " + when(l.fetched_at) + ", " + (l.items || 0) + " items" : (l.from_previous && l.fetched_at ? "failed; showing the copy from " + when(l.fetched_at) : "failed; no data");
      var ex = (S.extra || {})[k] || {};
      if (k === "google" && ex.pages) {
        note += ". Bulletins read: " + ex.pages.map(function (p) { return "Q" + p.quarter + " " + p.year + " (" + p.entries + " entries, " + p.unparsed.length + " unparsed)"; }).join(", ") +
          (ex.not_published && ex.not_published.length ? "; not yet published: " + ex.not_published.join(", ") : "");
      }
      if (k === "tiktok" && ex.reports) { note += ". Reports read: " + ex.reports.map(function (r) { return r.name + " (" + r.networks + " networks)"; }).join(", "); }
      if (k === "eeas" && ex.page) { note += ". 4th report still listed: " + (ex.page.listed ? "yes" : "no") + (ex.page.newer_report ? "; a newer report (" + ex.page.newer_report + "th) is listed: its register needs extracting" : "; no newer report listed"); }
      if (k === "anthropic" && ex.reports) { note = ok ? (l.items || 0) + " operations from " + ex.reports.length + " reports and posts, last read against Anthropic's own list on " + ex.read_on + "; a new report is entered by hand" : note; }
      if (k === "watch") {
        var checked = S.items.filter(function (it) { return it.publisher === "watch" && it.activity && it.activity.checked_by; }).length;
        note = ok ? (ex.rows || 0) + " rows, entered by hand after an analyst's review; a check of the row against its report is recorded for " + num(checked) + " of them" : note;
      }
      if ((k === "dfrlab" || k === "checkfirst" || k === "correctiv") && ex.items_read) { note += ". " + ex.items_read + " feed items read this run (" + ex.pages_read + (ex.pages_read === 1 ? " page" : " pages") + "); only articles naming a tracked operation are kept"; }
      if (k === "eusanctions" && ex.entries) { note += ". " + ex.entries + " list entries read (file of " + esc(String(ex.generated || "").slice(0, 10)) + "); " + ex.kept + " organisations kept"; }
      if (k === "ofac" && ex.entries) { note += ". " + ex.entries + " list entries read; " + ex.kept + " organisations kept" + ((ex.counts || {}).withheld_personal_business ? "; " + ex.counts.withheld_personal_business + " withheld as a person's business" : "") + ((ex.not_read || []).length ? "; not read this run: " + ex.not_read.map(function (x) { return x.split(":")[0]; }).join(", ") : ""); }
      if (k === "openai" && ex.roundups) { note += ". " + ex.roundups.length + " report round-ups kept as disclosures, not operations"; }
      return '<p class="small"><strong>' + esc(labels[k]) + '</strong> <span class="badge' + (ok ? "" : " badge-warn") + '">' + (ok ? "current" : "not current") + "</span><br>" + esc(note) + "</p>";
    }).join("");
    document.getElementById("events").innerHTML = (S.events || []).map(function (e) { return "<li>" + esc(e.date) + ": " + esc(e.title) + "</li>"; }).join("");
  }

  // Baseline per layer (baseline.json, 19 Nov 2026): described, never rated. Dismantled, Ongoing, technique mix,
  // and the name-match pairs ("reported before this takedown"), which are listed, never scored.
  function plural(n, w) { return n + " " + w + (n === 1 ? "" : "s"); }
  // The four countries counted most often. "none" is no country: the entries without an origin are counted apart.
  function topOrigins(o, countNone) {
    var top = Object.keys(o || {}).filter(function (c) { return c !== "none"; })
      .sort(function (a, b) { return o[b] - o[a] || (a < b ? -1 : 1); }).slice(0, 4);
    return esc(top.map(function (c) { return cname(c) + " " + o[c]; }).join(", ")) +
      (countNone && o && o.none ? '<span class="small muted">' + (top.length ? "; " : "") + "no origin stated " + o.none + "</span>" : "");
  }
  // Where a count stands against its trailing range `t`. A period still being filled is never called "below".
  function against(n, t, outside, r) {
    return !r.ready ? "not rated" : outside || (r.closed === false && n < t.min ? "not rated yet" : "inside");
  }
  function nameMatchPairs() {
    var rep = {}, out = [];
    S.items.forEach(function (it) {
      if (!it.activity) { return; }
      (it.named_operations || []).forEach(function (o) {
        (rep[o] = rep[o] || []).push({ who: PUB[it.publisher] || it.publisher, first: day(it.activity.first_report), op: it.activity.operation_name || o });
      });
    });
    S.items.forEach(function (it) {
      if (it.activity || ["meta", "google", "openai", "anthropic", "tiktok"].indexOf(it.publisher) < 0 || !it.disclosed_at) { return; }
      (it.named_operations || []).forEach(function (o) {
        (rep[o] || []).forEach(function (r) {
          if (r.first && r.first < day(it.disclosed_at)) { out.push({ op: r.op, who: r.who, first: r.first, pub: PUB[it.publisher], at: known(it.disclosed_at, it.disclosed_precision), id: it.id }); }
        });
      });
    });
    return out.sort(function (a, b) { return a.at < b.at ? 1 : a.at > b.at ? -1 : 0; });
  }
  function baseline(B) {
    var box = document.getElementById("baseline");
    if (!box) { return; }
    var html = "";
    html += "<h4>Dismantled: takedowns per period</h4>";
    html += '<p class="small muted">Items each publisher disclosed in a period, against its own trailing 8 periods. “8 earlier periods” says whether a full trailing record exists yet; where it does not, the range is shown for context only.</p>';
    ["meta", "google", "openai", "anthropic", "tiktok"].forEach(function (p) {
      var d = (B.dismantled || {})[p];
      if (!d) { return; }
      html += '<h5><span class="pub pub-' + p + '">' + esc(PUB[p]) + '</span> <span class="small muted">per ' + esc(d.grain) + "</span></h5>";
      // Google's record joins two bulletins that name the linked country unequally often, so its table counts that too.
      var byCountry = d.periods.some(function (r) { return r.named !== undefined; });
      html += d.series ? '<p class="small">' + esc(d.series.note) + "</p>" : "";
      html += '<div class="scroll" tabindex="0" role="region" aria-label="' + esc(PUB[p]) + ' takedowns per period"><table class="plain"><thead><tr><th scope="col">Period</th><th scope="col">Items</th>' + (byCountry ? '<th scope="col">Entries that name a linked country</th>' : "") + '<th scope="col">Top origins</th><th scope="col">Trailing 8: min / max / mean</th><th scope="col">8 earlier periods</th><th scope="col">Against that range</th></tr></thead><tbody>' +
        d.periods.slice().reverse().map(function (r) {
          var t = r.trailing || {}, nt = r.named_trailing || {};
          var vs = against(r.items, t, r.outside, r);
          if (r.ready && r.closed === false) { vs += ' <span class="small muted">(still being filled)</span>'; }
          return "<tr><td class=\"period\">" + esc(r.period) + '</td><td class="n">' + r.items + "</td><td>" +
            (byCountry ? r.named + (r.ready ? ' <span class="small muted">(' + against(r.named, nt, r.named_outside, r) + ", " + nt.min + " to " + nt.max + ")</span>" : "") + "</td><td>" : "") +
            (r.source === "no posts" ? '<span class="small muted">no influence-operation posts</span>' : topOrigins(r.origin, !byCountry)) + "</td><td>" +
            (t.periods ? esc(t.min + " / " + t.max + " / " + t.mean) + ' <span class="small muted">(' + plural(t.periods, "period") + ")</span>" : "none yet") + '</td><td class="n">' + (r.ready ? "yes" : "no") + "</td><td>" + vs + "</td></tr>";
        }).join("") + "</tbody></table></div>";
      if (d.rated) {
        html += '<p class="small muted">The rule marks ' + d.outside + " of " + plural(d.rated, "rated period") + " (" + Math.round(d.flag_rate * 100) + "%). " +
          (d.rated_unusual ? "That is within 5%, so a marked period is rated unusual enforcement against " + esc(PUB[p]) + "’s own record." :
            "A marked period is rated unusual only while that share is 5% or less, so none is rated unusual.") + "</p>";
      }
    });
    html += '<p class="small muted">Google’s 2024 and 2025 bulletins come from a counts-only register (the bulletin’s month, linked-to country and asset counts; no bulletin text). Counts of what the publisher chose to disclose, not of activity.</p>';
    var ops = (B.ongoing || {}).operations || [];
    html += "<h4>Ongoing: named operations</h4>";
    html += '<p class="small muted">Active means a disclosure or report in the last ' + esc((B.ongoing || {}).quiet_after_days || 180) + ' days; quiet means none since. Never “ended”: a quiet operation may simply not have been reported on.</p>';
    html += '<div class="scroll" tabindex="0" role="region" aria-label="Named operations, persistence"><table class="plain"><thead><tr><th scope="col">Operation</th><th scope="col">Publishers acting</th><th scope="col">Disclosures</th><th scope="col">Reports</th><th scope="col">Last sighting</th><th scope="col">State</th></tr></thead><tbody>' +
      ops.map(function (o) {
        return "<tr><td>" + esc(o.operation) + "</td><td>" + esc((o.publishers_acting || []).map(function (x) { return PUB[x] || x; }).join(", ") || "none") + "</td><td>" + o.disclosures + "</td><td>" + o.reports + "</td><td>" + esc(known(o.last_sighting, o.last_sighting_precision)) + " (" + plural(o.months_since, "month") + " ago)</td><td><span class=\"badge" + (o.state === "active" ? "" : " badge-warn") + '">' + esc(o.state) + "</span></td></tr>";
      }).join("") + "</tbody></table></div>";
    var mix = B.technique_mix || [], TECH = {};   // technique id -> DISARM name, from the items' own tags
    S.items.forEach(function (it) { (it.disarm || []).forEach(function (d) { if (d.name) { TECH[d.id] = d.name; } }); });
    html += "<h4>Technique mix, per half-year</h4>";
    html += '<p class="small muted">Share of a publisher’s items in the half-year on which each DISARM technique was mapped (Undertow’s reading of the publisher’s words). The top three are shown.</p>';
    html += '<div class="scroll" tabindex="0" role="region" aria-label="Technique mix per half-year"><table class="plain"><thead><tr><th scope="col">Half-year</th><th scope="col">Publisher</th><th scope="col">Items</th><th scope="col">Most-mapped techniques (share of items)</th></tr></thead><tbody>' +
      mix.slice().sort(function (a, b) { return a.half < b.half ? 1 : a.half > b.half ? -1 : (a.publisher < b.publisher ? -1 : 1); }).map(function (m) {
        var tops = Object.keys(m.techniques).sort(function (a, b) { return m.techniques[b].items - m.techniques[a].items || (a < b ? -1 : 1); }).slice(0, 3)
          .map(function (t) { return t + (TECH[t] ? " " + TECH[t] : "") + " " + Math.round(m.techniques[t].share * 100) + "%"; }).join("; ");
        return "<tr><td>" + esc(m.half) + "</td><td>" + esc(PUB[m.publisher] || m.publisher) + "</td><td>" + m.items + "</td><td>" + esc(tops || "none mapped") + "</td></tr>";
      }).join("") + "</tbody></table></div>";
    var pairs = nameMatchPairs();
    html += "<h4>Reported before this takedown</h4>";
    html += '<p class="small muted">Where a reporter (DFRLab, CheckFirst, CORRECTIV) wrote about an operation by name before a platform disclosed a takedown of the same operation. A name match is a report about the operation, not a finding that it was running, and it is not scored: no lead time, no rate.</p>';
    html += pairs.length ? '<div class="scroll" tabindex="0" role="region" aria-label="Reported before this takedown"><table class="plain"><thead><tr><th scope="col">Operation</th><th scope="col">Reporter, first report</th><th scope="col">Platform, disclosure</th></tr></thead><tbody>' +
      pairs.map(function (r) { return "<tr><td>" + esc(r.op) + "</td><td>" + esc(r.who) + ", " + esc(r.first) + "</td><td>" + esc(r.pub) + ", " + esc(r.at) + "</td></tr>"; }).join("") + "</tbody></table></div>" :
      '<p class="small">No operation has both a reporter’s report and a later platform disclosure on file.</p>';
    box.innerHTML = html;
  }

  // Elsewhere today (tic-related.js from the hub): the target countries the publishers state, strongest first: those
  // targeted by reported activity that is active, then by how many disclosed networks name them, then the newest.
  // Stated targets only, as on the map; origins and countries a report merely mentions are left out.
  function related() {
    var box = document.getElementById("tic-related");
    if (!box || !window.TicRelated) { return; }
    var score = {};
    S.items.forEach(function (it) {
      (it.targets || []).forEach(function (c) {
        var s = score[c] = score[c] || { cc: c, active: 0, n: 0, last: "" };
        if (it.activity) { s.active += it.activity.state === "active" ? 1 : 0; } else { s.n += 1; }
        var d = itemDate(it);
        if (d > s.last) { s.last = d; }
      });
    });
    var ranked = Object.keys(score).map(function (c) { return score[c]; }).sort(function (a, b) {
      return (b.active - a.active) || (b.n - a.n) || (a.last < b.last ? 1 : a.last > b.last ? -1 : 0);
    }).map(function (s) { return s.cc; });
    if (!ranked.length) { return; }
    var names = {};
    ranked.forEach(function (c) { names[c] = cname(c); });
    window.TicRelated.render(box, { countries: ranked, here: "undertow", names: names, level: 2 });
  }

  function render() {
    NAMES = S.country_names || {};
    document.getElementById("asof").textContent = "Collected " + when(S.generated_at) + ". Method " + S.method_version + ", DISARM v" + S.disarm_version + ".";
    reading(S.items, S.finding);
    tiles(S.items);
    timeline(S.items);
    window.addEventListener("resize", function () {
      var w = document.getElementById("timeline").clientWidth;
      if (w > 0 && Math.min(1000, w) !== drawnWidth) { timeline(S.items); }
      if (matrixSmall !== null && matrixSmall !== (window.innerWidth <= 640)) { matrix(S.items); }
    });
    // The chart can also change width when its section is shown again, with no resize of the window.
    if (window.ResizeObserver && !chartWatch) {
      chartWatch = new ResizeObserver(function () {
        var w = document.getElementById("timeline").clientWidth;
        if (w > 0 && Math.max(300, Math.min(1000, w)) !== drawnWidth) { timeline(S.items); }
      });
      chartWatch.observe(document.getElementById("timeline"));
    }
    matrix(S.items);
    namedOps(S.items);
    method();
    drawRows();
    related();
    if (BL) { baseline(BL); } else { document.getElementById("baseline").innerHTML = '<p class="small muted">The baseline is not available right now.</p>'; }
  }

  var BL = null;
  fetch("data/snapshot.json")
    .then(function (r) { return r.json(); })
    .then(function (s) {
      return fetch("data/baseline.json").then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; })
        .then(function (b) { BL = b; return s; });
    })
    .then(function (s) {
      S = s;
      NAMES = S.country_names || {};
      var sel = document.getElementById("f-pub");
      ORDER.forEach(function (p) { var o = document.createElement("option"); o.value = p; o.textContent = PUB[p]; sel.append(o); });
      sel.addEventListener("change", applyFilter);
      document.getElementById("f-q").addEventListener("input", applyFilter);
      S.items.forEach(function (it) { BY[it.id] = it; });
      // "toggle" does not bubble; a capturing listener on the list still hears every row open.
      document.getElementById("rows").addEventListener("toggle", fillRow, true);
      filtered = S.items.slice();
      applyFilter();
      render();
      // A link to a network (#UT-...): tic-fold.js opens its fold, its section and the row, then scrolls to it.
      if (T) {
        var slot = document.getElementById("time-settings");
        if (slot) { T.mountSettings(slot); }
        T.onChange(function () { render(); });
      }
    })
    .catch(function (e) { document.getElementById("asof").textContent = "The data could not be loaded."; if (window.console) { console.error(e); } });
})();
