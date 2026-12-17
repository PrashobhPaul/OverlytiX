#!/usr/bin/env python3
"""IPL 2027 auction review -> data/auction/review-2027.json (the Auction report card in the app).

For each team it answers three questions, from data and fixed rules only (no language model):

  1. Did they fix the weaknesses they walked in with?
     "Before" is the auction-table plan (scripts/video/scenario.py): the team's needs from its 2026 numbers by phase,
     what walked out since, captaincy and keepers, with Plan A, B and C from the official auction list. "After" checks
     each need against what the team bought: a buy who does that job and ranks in the top third of the pool on our
     2025-26 numbers for it covers it "with proof"; one who does the job but ranks lower, or has no recent IPL record,
     covers it "on potential"; no buy for the job leaves it "open".
  2. Did they go after the right players? Plan A, B or C bought; where the plans went, and whether the team bid.
     Bowlers are also judged on runs (17 Dec 2026): a bowler counts as proof only if, in 2025-26, he gave no more than
     one run per four overs above the league's average for the overs he bowled (par, phase by phase, from the season
     ball-by-ball files). One who gave two or more runs per four overs above par "leaks runs" and covers the job only
     at a fifth of its weight. A weak spot is every phase where the team was in the bottom half in 2026 (6th to 10th),
     plus what the auction-table plan named (captaincy, keepers, what walked out).
  3. Could they have gone harder? Every bidding war it lost (data/auction/bids-2027.json), the winning price, and
     whether the purse it finished with would have paid one more bid. A lost player who fits a need that is still
     not covered with proof, and was affordable, is a miss. A proven bowler at least a run per four overs better than par who went to another team
     for less than the team had at that moment, while the team never bid on him and its bowling weak spot stayed
     uncovered with proof, is "never bid on": the clearest sign of choosing the wrong players.

Prices, squads and purses come from the official iplt20.com feed (data/auction/live-2027.json); the bidding record is
accepted only if every winning row matches that feed. The grade (out of 100) is four parts a reader can check:
needs (40), targets (20), money (20) and bidding (20); the app shows the parts.
"""
import json, math, os, sys
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts", "video"))
import scenario as S  # noqa: E402

SEASON = "2027"
OUT = os.path.join(ROOT, "data", "auction", f"review-{SEASON}.json")
ORDER = ["CSK", "MI", "RCB", "KKR", "SRH", "DC", "PBKS", "RR", "GT", "LSG"]
NAMES = {"CSK": "Chennai Super Kings", "MI": "Mumbai Indians", "RCB": "Royal Challengers Bengaluru", "KKR": "Kolkata Knight Riders",
         "SRH": "Sunrisers Hyderabad", "DC": "Delhi Capitals", "PBKS": "Punjab Kings", "RR": "Rajasthan Royals",
         "GT": "Gujarat Titans", "LSG": "Lucknow Super Giants"}
PHASE6 = ["bat_pp", "bat_mid", "bat_death", "bowl_pp", "bowl_mid", "bowl_death"]
PH_LABEL = {"bat_pp": "Powerplay batting", "bat_mid": "Middle-overs batting", "bat_death": "Death batting",
            "bowl_pp": "Powerplay bowling", "bowl_mid": "Middle-overs bowling", "bowl_death": "Death bowling"}
JOB = {"bat_pp": "a powerplay batter", "bat_mid": "a middle-order batter", "bat_death": "a finisher", "bowl_pp": "a new-ball bowler",
       "bowl_mid": "a middle-overs spinner", "bowl_death": "a death bowler", "lead": "a captain", "wk": "an Indian keeper", "spin": "a spinner"}
ROLE = {"bat": "Batter", "bowl": "Bowler", "ar": "All-rounder", "wk": "Keeper-batter"}
KIND = {"Nahid Rana": "pace"}           # not on the 3 Dec final list (a late entry), so no set code: a fast bowler
CAPPED = {"Nahid Rana"}                 # the same late entry: a Bangladesh Test and ODI fast bowler
COVER = {"proof": 1.0, "form": 0.8, "potential": 0.5, "leaky": 0.2, "open": 0.0}
MIN_OUT = 90         # balls in a phase outside the IPL (15 overs) before that record can cover a job ("form")
SOUND = 1.0          # runs per 4 overs above par a bowler may give and still count as proof
LEAK = 2.0           # at or above this he "leaks runs"
MIN_PHASE = 60       # balls in a phase in 2025-26 before his record there is used
BOWL_NEEDS = ("bowl_pp", "bowl_mid", "bowl_death")
GRADES = [(85, "A+"), (78, "A"), (70, "B+"), (62, "B"), (55, "C+"), (48, "C"), (0, "D")]


def J(rel):
    return json.load(open(os.path.join(ROOT, rel), encoding="utf-8"))


def cr(x):
    """Crore as the app writes it: 0.3 -> '₹30 L', 15.25 -> '₹15.25 Cr'."""
    if x is None:
        return ""
    if x < 1:
        return f"₹{round(x * 100)} L"
    s = f"{x:.2f}".rstrip("0").rstrip(".")
    return f"₹{s} Cr"


def step(price):
    """The next bid after `price` (crore), as the auctioneer calls it."""
    return 0.05 if price < 1 else 0.1 if price < 2 else 0.2 if price < 10 else 0.25


def grade(score):
    return next(g for s, g in GRADES if score >= s)


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def check_bids(bids, sold):
    """Every winning row equals the official sale; every losing row's player went to another team for more."""
    by = {s["player"]: s for s in sold}
    problems = []
    for c, rows in bids["teams"].items():
        for r in rows:
            s = by.get(r["player"])
            if not s:
                problems.append(f"{c}: {r['player']} is not in the official sold list")
            elif r["won"] and (s["team"] != c or abs(s["price"] - r["last"]) > 1e-6):
                problems.append(f"{c}: {r['player']} won at {r['last']} but the official sale is {s['team']} {s['price']}")
            elif not r["won"] and (s["team"] == c or s["price"] <= r["last"]):
                problems.append(f"{c}: {r['player']} lost at {r['last']} but the official sale is {s['team']} {s['price']}")
        won = {r["player"] for r in rows if r["won"]}
        mine = {s["player"] for s in sold if s["team"] == c}
        if won != mine:
            problems.append(f"{c}: won rows {sorted(won ^ mine)} do not match the official buys")
    return problems


class Par:
    """League runs per ball by phase in 2025 and 2026 (data/seasons/<year>/Overs.csv), and each auction player's
    bowling against it (data/auction/scout-2027.json gives his balls, runs and wickets by phase and season)."""

    def __init__(self, W):
        import csv
        self.W = W
        p = os.path.join(ROOT, "data", "auction", f"scout-other-{SEASON}.json")
        self.out = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {"players": {}, "comps": {}}
        self.rpb = {}
        for y in ("2025", "2026"):
            t = {"pp": [0, 0], "mid": [0, 0], "death": [0, 0]}
            for r in csv.DictReader(open(os.path.join(ROOT, "data", "seasons", y, "Overs.csv"), encoding="utf-8")):
                o = int(r["over"])
                ph = "pp" if o <= 6 else "mid" if o <= 15 else "death"
                t[ph][0] += 6
                t[ph][1] += int(r["runs"])
            self.rpb[y] = {ph: v[1] / v[0] for ph, v in t.items() if v[0]}

    def other(self, name, phase=None, side="bowl"):
        """His 2025-26 T20 record outside the IPL (T20Is, SMAT, overseas leagues), each competition against its own
        average. Bowling: {balls, runs, wkts, econ, par, plus}; batting: {balls, runs, sr, parSr}. None if no record."""
        p = self.out["players"].get(name)
        if not p:
            return None
        b = r = w = exp = 0
        comps = []
        for code, v in p["comps"].items():
            par = self.out["comps"][code]["bowlPar" if side == "bowl" else "batPar"]
            used = False
            for ph, row in v.get(side, {}).items():
                if phase and ph != phase:
                    continue
                if side == "bowl":
                    b += row[0]; r += row[1]; w += row[2]; exp += row[0] * par[ph]; used = used or row[0] > 0
                else:
                    r += row[0]; b += row[1]; exp += row[1] * par[ph]; used = used or row[1] > 0
            if used:
                comps.append(self.out["comps"][code]["name"])
        if not b:
            return None
        if side == "bowl":
            return {"balls": b, "runs": r, "wkts": w, "econ": round(6 * r / b, 2), "par": round(6 * exp / b, 2),
                    "plus": round(24 * (r - exp) / b, 1), "comps": comps, "where": phase or "all"}
        return {"balls": b, "runs": r, "sr": round(100 * r / b, 1), "parSr": round(100 * exp / b, 1), "comps": comps, "where": phase or "all"}

    def stat(self, name, phase=None, team=None):
        """{balls, runs, wkts, econ, par, plus} for 2025-26; plus = runs per 4 overs above par. None if no record."""
        k = self.W.key(name, team)
        P = self.W.scout["players"].get(k) if k else None
        if not P:
            return None
        b = r = w = exp = 0
        for y in ("2025", "2026"):
            e = P.get(y)
            if not isinstance(e, dict):
                continue
            for ph, (bb, rr, ww) in e.get("bowl", {}).items():
                if phase and ph != phase:
                    continue
                b += bb; r += rr; w += ww; exp += bb * self.rpb[y][ph]
        if not b:
            return None
        return {"balls": b, "runs": r, "wkts": w, "econ": round(6 * r / b, 2), "par": round(6 * exp / b, 2),
                "plus": round(24 * (r - exp) / b, 1)}

    def for_job(self, name, need, team=None):
        """His record in that phase, if he bowled at least 10 overs there in 2025-26; else None (no proof for the job)."""
        ph = need.split("_")[1]
        s = self.stat(name, ph, team)
        return dict(s, where=ph) if s and s["balls"] >= MIN_PHASE else None


PH_WORD = {"pp": "the powerplay", "mid": "the middle overs", "death": "the death", "all": "all phases"}
BAT_NEEDS = ("bat_pp", "bat_mid", "bat_death")
BAT_PROOF = 1.10     # outside the IPL, a batter is proof for a job at 10% or more above the competitions' scoring rate


def comps_text(c):
    c = list(dict.fromkeys(c))
    return c[0] if len(c) == 1 else ", ".join(c[:-1]) + " and " + c[-1]


def other_note(st):
    if "econ" in st:
        more = "more" if st["plus"] > 0 else "fewer"
        return (f"outside the IPL in 2025-26 ({comps_text(st['comps'])}) economy {st['econ']:.2f} in {PH_WORD[st['where']]} against an average of "
                f"{st['par']:.2f}, {abs(st['plus']):.1f} runs per 4 overs {more} than average, {st['wkts']} wickets in {st['balls'] // 6} overs")
    return (f"outside the IPL in 2025-26 ({comps_text(st['comps'])}) strike rate {st['sr']:.0f} in {PH_WORD[st['where']]} against an average of "
            f"{st['parSr']:.0f}, {st['runs']} runs off {st['balls']} balls")


def runs_note(st):
    """'economy 12.06 in the death against a par of 10.52, 5.6 runs per 4 overs more than average'"""
    more = "more" if st["plus"] > 0 else "fewer"
    return (f"economy {st['econ']:.2f} in {PH_WORD[st['where']]} in 2025-26 against an average of {st['par']:.2f}, "
            f"{abs(st['plus']):.1f} runs per 4 overs {more} than average")


class Review:
    def __init__(self):
        self.W = S.World()
        self.live = J(f"data/auction/live-{SEASON}.json")
        self.bids = J(f"data/auction/bids-{SEASON}.json")
        self.sold = self.live["sold"]
        self.by_player = {s["player"]: s for s in self.sold}
        self.unsold = {u["player"] if isinstance(u, dict) else u for u in self.live.get("unsold", [])}
        for s in self.sold:                                    # buys the final list does not hold (a late entry) still need a role
            self.W.role.setdefault(s["player"], s.get("role") or "bat")
        self.par = Par(self.W)
        self.plans = {c: S.plan(c, self.W) for c in ORDER}
        self.cands = {}
        self.total_bids = {}
        for rows in self.bids["teams"].values():
            for r in rows:
                self.total_bids[r["player"]] = self.total_bids.get(r["player"], 0) + r["bids"]

    # ---------------------------------------------------------------- facts about one player
    def kind(self, name):
        return KIND.get(name) or self.W.kind(name)

    def fits(self, name, need):
        """The engine's rule, plus: an all-rounder covers powerplay batting only if he has a powerplay record
        (most all-rounders bat lower down; the list does not say which kind an uncapped one is)."""
        if name in KIND and need in ("bowl_pp", "bowl_death"):
            return self.W.role.get(name) in ("bowl", "ar") and KIND[name] == "pace"
        if need == "bat_pp" and self.W.role.get(name) == "ar":
            return S.fits(self.W, name, need) and bool(S.metric(self.W, name, need))
        return S.fits(self.W, name, need)

    def rank_for(self, code, need, name):
        """(rank, of, thin) of a player among the pool for one need, on the engine's numbers; None if no numbers."""
        key = (code, need)
        if key not in self.cands:
            self.cands[key] = S.candidates(self.W, code, need, own_too=True)
        rows = self.cands[key]
        me = next((r for r in rows if r["name"] == name), None)
        if not me or me["thin"]:
            return None
        proven = sorted((r for r in rows if not r["thin"]), key=lambda r: -r["z0"])
        return (proven.index(me) + 1, len(proven), me["d"])

    def record(self, name):
        ln = self.W.lines(name)
        return {"m": ln["m"], "last": ln["last"]}

    def released_by(self, name):
        for c, t in self.W.a["teams"].items():
            for r in t["released"]:
                if r["name"] == name:
                    return c
        return None

    def cover(self, code, need, buys, lead=None):
        """How the team's buys cover one need: {status, by, detail}. The best-placed buy for the job leads."""
        found = []
        for b in buys:
            n = b["player"]
            if need == "lead":
                c = self.W.caps.get(n)
                if c and c["m"] >= 5:
                    found.append(("proof", 0, n, f"has led in {c['m']} IPL games"))
                continue
            if need == "wk":
                if self.W.role.get(n) != "wk" or b.get("overseas"):
                    continue
                m = S.metric(self.W, n, "wk")
                found.append(("proof", 0, n, "an Indian keeper with recent IPL runs") if m else ("potential", 99, n, "he has no recent IPL record"))
                continue
            if not self.fits(n, need):
                continue
            r = self.rank_for(code, need, n)
            job = self.par.for_job(n, need) if need in BOWL_NEEDS else None
            if job and job["plus"] >= LEAK:
                found.append(("leaky", 50, n, "he leaks runs: " + runs_note(job)))
            elif r:
                rank, of, d = r
                st = "proof" if rank <= max(3, math.ceil(of / 3)) and (not job or job["plus"] <= SOUND) else "potential"
                where = f"{ordinal(rank)} of {of} in the auction pool for this job on 2025-26 IPL numbers"
                if job:
                    where += "; " + runs_note(job)
                found.append((st, rank, n, where if st == "proof" else "he ranks " + where))
            elif job:
                st = "proof" if job["plus"] <= SOUND else "potential"
                found.append((st, 60, n, runs_note(job)))
            else:
                rec = self.record(n)
                why = "he has no IPL games in 2025-26" if not rec["m"] or rec["last"] else "he did little of this job in 2025-26"
                ph = need.split("_")[1] if "_" in need else None
                o = None
                if need in BOWL_NEEDS:
                    o = self.par.other(n, ph, "bowl")
                    if o and o["balls"] >= MIN_OUT:
                        st = "form" if o["plus"] <= SOUND else "leaky" if o["plus"] >= LEAK else "potential"
                        found.append((st, 70, n, ("" if st == "form" else "he leaks runs: " if st == "leaky" else why + "; ") + other_note(o)))
                        continue
                elif need in BAT_NEEDS:
                    o = self.par.other(n, ph, "bat")
                    if o and o["balls"] >= MIN_OUT:
                        st = "form" if o["sr"] >= BAT_PROOF * o["parSr"] else "potential"
                        found.append((st, 70, n, ("" if st == "form" else why + "; ") + other_note(o)))
                        continue
                found.append(("potential", 99, n, why + ("; " + other_note(o) + " (too little to judge)" if o else "")))
        if need == "lead" and not found and lead and lead.get("inside"):
            names = [o["name"] for o in lead["inside"]][:2]
            note = (" (named by the team as its options)" if lead["inside"][0].get("named")
                    else " (vice-captain in 2026)" if lead["inside"][0].get("vice") else "")
            return {"status": "potential", "by": names, "detail": "no captain bought; the squad already has " + " and ".join(names) + note}
        if not found:
            return {"status": "open", "by": [], "detail": f"no buy for {JOB.get(need, 'this job')}"}
        found.sort(key=lambda f: (-COVER[f[0]], f[1]))
        return {"status": found[0][0], "by": [f[2] for f in found[:3]], "detail": found[0][3]}

    # ---------------------------------------------------------------- one team
    def team(self, code):
        W, P = self.W, self.plans[code]
        A, wish, money = P["A"], P["wish"], P["money"]
        t = W.a["teams"][code]
        pur = self.live["purses"][code]
        off = pur.get("official") or {}
        buys = sorted((s for s in self.sold if s["team"] == code), key=lambda s: -s["price"])
        start, spent = t["purseLeft"], round(sum(b["price"] for b in buys), 2)
        left = round(start - spent, 2)
        squad = off.get("squad", pur["squad"])
        overseas = off.get("overseas", pur["overseas"])
        bids = self.bids["teams"].get(code, [])

        # ---- before
        main_keys = [w["hole"]["key"] for w in wish]
        needs = []
        for w in wish:
            h = w["hole"]
            plan = []
            for i, r in enumerate(w["plan"]):
                s = self.by_player.get(r["name"])
                mine = next((b for b in bids if b["player"] == r["name"]), None)
                plan.append({"tier": "ABC"[i], "name": r["name"], "base": r["base"], "overseas": r["overseas"],
                             "went": ({"team": s["team"], "price": s["price"]} if s else ("unsold" if r["name"] in self.unsold else None)),
                             "bid": ({"bids": mine["bids"], "last": mine["last"], "won": mine["won"]} if mine else None)})
            needs.append({"key": h["key"], "label": S.NEED_TEXT[h["key"]], "real": bool(h.get("real", S.is_hole(h))),
                          "rank": h.get("rank"), "walked": round(h.get("net", 0), 3) if "net" in h else None,
                          "score": h["score"], "plan": plan})
        other = [h for h in A["holes"] if h["key"] not in main_keys
                 and (S.is_hole(h) or (h["key"] in PHASE6 and (h.get("rank") or 0) >= 6))]   # bottom half in 2026 counts too
        ranks = {k: A["ranks"][k]["rank"] for k in PHASE6}
        exits = []
        for d in A["deps"]:
            e = W.exits.get(d["name"])
            if e or (A["big"] and d["name"] == A["big"]["name"]):
                exits.append({"name": d["name"], "label": (e or {}).get("label") or {"traded": f"Traded to {d['to']}"}.get(d["status"], "Released")})
        for n, e in W.exits.items():                           # retired after retention without a 2026 game for this team (Livingstone)
            if n.startswith("_") or any(x["name"] == n for x in exits):
                continue
            if any(r["name"] == n for r in t["released"]) or (code == "CSK" and n == "Liam Livingstone"):
                exits.append({"name": n, "label": e["label"]})
        before = {"purse": start, "slots": t["slots"], "overseasSlots": t["overseasSlots"], "kept": len(t["retained"]),
                  "purseNote": t.get("purseNote"), "captain": (A["lead"]["captain"] or {}).get("name"),
                  "captainStatus": (A["lead"]["captain"] or {}).get("status"), "ranks": ranks, "needs": needs,
                  "alsoWeak": [{"key": h["key"], "label": S.NEED_TEXT[h["key"]], "rank": h.get("rank")} for h in other],
                  "exits": exits[:4], "cap": round(money["cap"], 2)}

        # ---- buys
        rows = []
        for b in buys:
            n = b["player"]
            rec = self.record(n)
            jobs = [k for k in main_keys + [h["key"] for h in other] if (self.fits(n, k) if k not in ("lead", "wk") else False)]
            mine = next((x for x in bids if x["player"] == n), None)
            fl = W.final.get(n, {})
            rows.append({"name": n, "price": b["price"], "base": b["base"], "role": ROLE.get(W.role.get(n) or b.get("role"), "Player"),
                         "kind": self.kind(n), "overseas": bool(b.get("overseas")), "capped": fl.get("status") == "Capped" or bool(rec["m"]) or n in CAPPED,
                         "iplGames": rec["m"], "last": rec["last"], "jobs": jobs, "x": round(b["price"] / b["base"], 1) if b["base"] else None,
                         "buyBack": self.released_by(n) == code, "bids": mine["bids"] if mine else None,
                         "war": self.total_bids.get(n), "age": fl.get("age"), "country": fl.get("country"),
                         "costliest": b["price"] == max(x["price"] for x in self.sold)})
            ob, ot = self.par.other(n, None, "bowl"), self.par.other(n, None, "bat")
            if ob and ob["balls"] >= MIN_PHASE and (W.role.get(n) or b.get("role")) in ("bowl", "ar"):
                rows[-1]["out"] = {"econ": ob["econ"], "par": ob["par"], "plus": ob["plus"], "wkts": ob["wkts"], "overs": ob["balls"] // 6, "comps": list(dict.fromkeys(ob["comps"]))}
            elif ot and ot["balls"] >= MIN_PHASE:
                rows[-1]["out"] = {"sr": ot["sr"], "parSr": ot["parSr"], "runs": ot["runs"], "balls": ot["balls"], "comps": list(dict.fromkeys(ot["comps"]))}
            if W.role.get(n) in ("bowl", "ar") or (b.get("role") in ("bowl", "ar")):
                st = self.par.stat(n, None, None)
                if st and st["balls"] >= 2 * MIN_PHASE:
                    rows[-1]["runs"] = {"econ": st["econ"], "par": st["par"], "plus": st["plus"], "balls": st["balls"], "wkts": st["wkts"]}

        # ---- after: each need. A proven bowler who came in a trade before the auction answers the need too.
        traded_in = [r["name"] for r in t["retained"] if r.get("traded")]

        def by_trade(key, c):
            if key not in BOWL_NEEDS or c["status"] == "proof":
                return c
            for n in traded_in:
                if not self.fits(n, key):
                    continue
                job = self.par.for_job(n, key)
                if job and job["plus"] <= SOUND:
                    return {"status": "proof", "by": [n] + c["by"][:2], "detail": "fixed before the auction by the trade for " + n + ": " + runs_note(job), "trade": True}
            return c
        after = []
        for nd in needs:
            c = by_trade(nd["key"], self.cover(code, nd["key"], buys, A["lead"]))
            hit = next((p for p in nd["plan"] if p["went"] and isinstance(p["went"], dict) and p["went"]["team"] == code), None)
            after.append({"key": nd["key"], "label": nd["label"], "status": c["status"], "by": c["by"], "detail": c["detail"],
                          "planHit": hit["tier"] if hit else None})
        also_after = [dict(by_trade(h["key"], self.cover(code, h["key"], buys, A["lead"])), key=h["key"], label=S.NEED_TEXT[h["key"]]) for h in other]

        # ---- bidding wars: what the team could pay when the player was sold, and what it had left at the end
        open_keys = {a["key"] for a in after if a["status"] not in ("proof", "form")}
        when = {x["player"]: x.get("seenAt") or "" for x in self.sold}
        lost = []
        for r in bids:
            if r["won"]:
                continue
            s = self.by_player[r["player"]]
            one_more = round(s["price"] + step(s["price"]), 2)
            then = round(start - sum(b["price"] for b in buys if when.get(b["player"], "") < when.get(r["player"], "")), 2)
            later = [b for b in buys if when.get(b["player"], "") > when.get(r["player"], "") and b["price"] >= 2]
            fit = [k for k in main_keys if (self.fits(r["player"], k) if k not in ("lead", "wk") else False)]
            fit_open = [k for k in fit if k in open_keys]
            if then < one_more:
                verdict = "priced"                             # beyond the purse even at that moment
            elif left >= one_more:
                verdict = "miss" if fit_open else "could"      # the money was there and stayed unspent
            else:
                verdict = "chose"                              # the money went on later buys instead
            lost.append({"name": r["player"], "bids": r["bids"], "last": r["last"], "winner": s["team"], "price": s["price"],
                         "oneMore": one_more, "purseThen": then, "fits": fit, "fitsOpen": fit_open, "verdict": verdict,
                         "spentOn": [{"name": b["player"], "price": b["price"]} for b in sorted(later, key=lambda b: -b["price"])[:2]],
                         "war": self.total_bids.get(r["player"])})
        lost.sort(key=lambda x: (["miss", "could", "chose", "priced"].index(x["verdict"]), -x["price"]))

        # ---- proven bowlers they never bid on, while their bowling weak spot stayed short of proof
        status = {a["key"]: a["status"] for a in after}
        status.update({a["key"]: a["status"] for a in also_after})
        bowl_open = [k for k in main_keys + [h["key"] for h in other] if k in BOWL_NEEDS and status.get(k) not in ("proof", "form")]
        bid_on = {r["player"] for r in bids}
        ignored = {}
        for k in bowl_open:
            for x in self.sold:
                n = x["player"]
                if x["team"] == code or n in bid_on or not self.fits(n, k):
                    continue
                job = self.par.for_job(n, k)
                if not job or job["plus"] > -1.0:              # clearly better than average: a run per 4 overs or more
                    continue
                then = round(start - sum(b["price"] for b in buys if when.get(b["player"], "") < when.get(n, "")), 2)
                if x["price"] > then:
                    continue
                if n not in ignored or job["plus"] < ignored[n]["runs"]["plus"]:
                    ignored[n] = {"name": n, "team": x["team"], "price": x["price"], "need": k, "label": S.NEED_TEXT[k],
                                  "purseThen": then, "runs": {"econ": job["econ"], "par": job["par"], "plus": job["plus"],
                                                              "where": job["where"], "balls": job["balls"]}}
        ignored = sorted(ignored.values(), key=lambda x: x["runs"]["plus"])[:3]
        won_wars = [x for x in rows if (x["bids"] or 0) >= 5]

        # ---- grade
        weights = [(COVER[a["status"]], nd["score"]) for a, nd in zip(after, needs)]
        weights += [(COVER[a["status"]], 0.5 * h.get("score", 0.5)) for a, h in zip(also_after, other)]   # other real holes count half
        wsum = sum(w for _, w in weights) or 1
        p_needs = 40 * sum(c * w for c, w in weights) / wsum
        tgt = []
        for a, nd in zip(after, needs):
            tgt.append(1.0 if a["planHit"] == "A" else 0.75 if a["planHit"] else 0.4 if a["status"] != "open" else 0.0)
        ours = sum(tgt) / len(tgt) if tgt else 0.5
        chases = [r for r in bids if r["bids"] >= 3]               # the players they really went after
        lost_v = {x["name"]: x["verdict"] for x in lost}
        theirs = (sum(1.0 if r["won"] else 0.6 if lost_v.get(r["player"]) == "priced" else 0.3 if lost_v.get(r["player"]) == "chose" else 0.0
                      for r in chases) / len(chases)) if chases else 0.5
        p_targets = 10 * ours + 10 * theirs                         # our plan for their weak spots, and the players they chased themselves
        def bet(b):
            o = b.get("out")
            good = o and ((o.get("plus") is not None and o["plus"] <= SOUND) or (o.get("sr") is not None and o["sr"] >= BAT_PROOF * o["parSr"]))
            return 0.2 if good else 0.6 if o else (1.0 if not b["capped"] else 0.5)
        unproven = sum(b["price"] * bet(b) for b in rows if not b["iplGames"] and b["price"] >= 1)
        leak_spend = sum(b["price"] for b in rows if (b.get("runs") or {}).get("plus", 0) >= LEAK)
        risk = (unproven + leak_spend) / spent if spent else 0
        idle = left / start if start else 0
        idle_pen = 0.3 if idle > 0.3 and open_keys else 0.15 if idle > 0.3 else 0
        p_money = 20 * max(0.0, 1 - 0.5 * risk - idle_pen)
        misses = sum(1 for x in lost if x["verdict"] == "miss")
        coulds = sum(1 for x in lost if x["verdict"] == "could" and x["fits"])
        p_bid = max(0.0, 20 - 5 * misses - 2 * coulds - 4 * len(ignored))
        score = round(p_needs + p_targets + p_money + p_bid)
        parts = {"needs": round(p_needs, 1), "targets": round(p_targets, 1), "money": round(p_money, 1), "bidding": round(p_bid, 1)}

        # ---- the three answers, in words
        fixed = sum(1 for a in after if a["status"] in ("proof", "form"))
        part = sum(1 for a in after if a["status"] == "potential")
        n = len(after)
        q1v = "Yes" if fixed == n else "Mostly" if fixed + part == n and fixed else "Partly" if fixed + part else "No"
        q1 = []
        for a, nd in zip(after, needs):
            walked = nd.get("walked") or 0
            noun = "runs" if a["key"].startswith("bat") else "overs"
            was = (f" ({ordinal(nd['rank'])} of 10 in 2026, then {round(100 * walked)}% of those {noun} walked out)" if nd.get("rank") and walked >= 0.15
                   else f" ({ordinal(nd['rank'])} of 10 in 2026)" if nd.get("rank") else "")
            if a["status"] == "proof":
                q1.append(f"{a['label']}{was}: covered by {a['by'][0]}, {a['detail']}.")
            elif a["status"] == "form":
                q1.append(f"{a['label']}{was}: covered on form by {a['by'][0]}, {a['detail']}. No IPL proof yet, so it counts a little less.")
            elif a["status"] == "potential" and a["key"] == "lead":
                q1.append(f"{a['label']}: {a['detail']}.")
            elif a["status"] == "leaky":
                q1.append(f"{a['label']}{was}: not fixed. {a['by'][0]} was bought for it, but {a['detail']}.")
            elif a["status"] == "potential":
                q1.append(f"{a['label']}{was}: {a['by'][0]} can do the job, but {a['detail']}; we rate it covered on potential, not proof.")
            else:
                q1.append(f"{a['label']}{was}: still open, {a['detail']}.")
        for a in also_after:
            if a["status"] in ("proof", "form"):
                q1.append(f"Also fixed: {a['label'].lower()}, by {a['by'][0]}, {a['detail']}.")
            elif a["status"] == "leaky":
                q1.append(f"Also weak, {a['label'].lower()}: {a['by'][0]} was bought, but {a['detail']}.")
        hits = [a["planHit"] for a in after if a["planHit"]]
        leaky_buys = [b for b in rows if (b.get("runs") or {}).get("plus", 0) >= LEAK]
        q2v = ("Took worse options" if ignored and leaky_buys else
               "Matched our plan" if hits and len(hits) == n else "Partly our plan" if hits else "Own route")
        q2 = []
        for nd, a in zip(needs, after):
            A_ = nd["plan"][0] if nd["plan"] else None
            if a["planHit"]:
                p = next(p for p in nd["plan"] if p["tier"] == a["planHit"])
                q2.append(f"{nd['label']}: got Plan {p['tier']}, {p['name']}, for {cr(p['went']['price'])}.")
            elif A_:
                went = A_["went"]
                where = (f"went to {went['team']} for {cr(went['price'])}" if isinstance(went, dict) else "went unsold" if went == "unsold" else "was not sold")
                tried = (f"they bid {A_['bid']['bids']} times, up to {cr(A_['bid']['last'])}" if A_["bid"] else "they did not bid")
                inst = [x for x in a["by"] if x not in [q["name"] for q in nd["plan"]]] if a["key"] != "lead" else []
                instead = f"; they took {' and '.join(inst[:2])} instead" if inst and a["status"] != "open" else ""
                q2.append(f"{nd['label']}: Plan A {A_['name']} {where}; {tried}{instead}.")
        for b in rows:
            was = W.prices.get(b["name"])
            if b["buyBack"] and was and was[0] - b["price"] >= 1:
                b["saved"] = round(was[0] - b["price"], 2)
                b["was"] = {"price": was[0], "season": was[1]}
                q2.append(f"Released {b['name']} and bought him back for {cr(b['price'])}: {cr(b['saved'])} less than his IPL {was[1]} price of {cr(was[0])}.")
        big = rows[0] if rows else None
        if big and not big["iplGames"] and big["price"] >= 5:
            what = "an international with no IPL games in 2025-26" if big["capped"] else "uncapped, with no IPL games yet in 2025-26"
            o = big.get("out")
            if o and "econ" in o:
                tail = (f" Outside the IPL in 2025-26 ({comps_text(o['comps'])}) he took {o['wkts']} wickets in {o['overs']} overs at economy {o['econ']:.2f} "
                        f"against an average of {o['par']:.2f}" + (", so the bet has numbers behind it." if o["plus"] <= SOUND else ", so it is a bet on what their scouts have seen."))
            elif o:
                tail = (f" Outside the IPL in 2025-26 ({comps_text(o['comps'])}) he scored {o['runs']} runs at a strike rate of {o['sr']:.0f} against an average of {o['parSr']:.0f}"
                        + (", so the bet has numbers behind it." if o["sr"] >= BAT_PROOF * o["parSr"] else ", so it is a bet on what their scouts have seen."))
            else:
                tail = " We found no T20 record for him in 2025-26 in the T20Is, SMAT or overseas leagues we hold, so it is a bet on what their scouts have seen."
            q2.append(f"Biggest buy: {big['name']} for {cr(big['price'])}, {what}.{tail}")
        for b in leaky_buys:
            r_ = b["runs"]
            q2.append(f"{b['name']} for {cr(b['price'])}: economy {r_['econ']:.2f} in 2025-26 against an average of {r_['par']:.2f} for the overs he bowled, "
                      f"{r_['plus']:.1f} runs per 4 overs more than average.")
        q3v = "Yes" if misses or ignored else "Maybe" if any(x["verdict"] in ("could", "chose") for x in lost) else "No"
        q3 = []
        for x in lost[:5]:
            if x["verdict"] == "miss":
                q3.append(f"{x['name']}: they stopped at {cr(x['last'])} and {x['winner']} took him for {cr(x['price'])}. They finished with {cr(left)} unspent, so one more bid ({cr(x['oneMore'])}) was there, and the job he does is not covered with proof.")
            elif x["verdict"] == "could":
                q3.append(f"{x['name']}: they stopped at {cr(x['last'])} ({x['winner']} paid {cr(x['price'])}). One more bid was affordable, but the job was already covered.")
            elif x["verdict"] == "chose":
                on = " and ".join(f"{y['name']} ({cr(y['price'])})" for y in x["spentOn"]) or "players later in the day"
                pct = round(100 * x["oneMore"] / x["purseThen"])
                q3.append(f"{x['name']}: they stopped at {cr(x['last'])}; {x['winner']} paid {cr(x['price'])}. One more bid ({cr(x['oneMore'])}) would have used {pct}% of the {cr(x['purseThen'])} they had then; they spent on {on} instead.")
            else:
                q3.append(f"{x['name']}: {x['winner']} paid {cr(x['price'])}; one more bid ({cr(x['oneMore'])}) was beyond the {cr(x['purseThen'])} they had at that moment.")
        for x in ignored:
            r_ = x["runs"]
            q3.append(f"Never bid on {x['name']}: {x['team']} got him for {cr(x['price'])} when they had {cr(x['purseThen'])}. "
                      f"For {x['label'].lower()} he gave economy {r_['econ']:.2f} in {PH_WORD[r_['where']]} in 2025-26 against an average of {r_['par']:.2f}"
                      f" ({abs(r_['plus']):.1f} runs per 4 overs fewer than average), and that weak spot is still not covered with proof.")
        if not lost:
            q3.append("They lost no bidding war: every player they bid on, they bought.")
        if left >= 3:
            empty = 25 - squad
            q3.append(f"They finished with {cr(left)} unspent" + (f" and {empty} place{'s' if empty != 1 else ''} empty." if empty > 0 else "."))
        head = self.headline(code, after, rows, left, lost, q1v, start, needs, ignored, leaky_buys)
        return {"code": code, "name": NAMES[code], "grade": grade(score), "score": score, "parts": parts, "headline": head,
                "before": before, "buys": rows, "after": after, "alsoAfter": also_after,
                "money": {"start": start, "spent": spent, "left": left, "squad": squad, "overseas": overseas,
                          "placesLeft": 25 - squad, "officialLeft": off.get("left")},
                "lost": lost, "ignored": ignored, "wonWars": [{"name": x["name"], "bids": x["bids"], "price": x["price"], "war": x["war"]} for x in won_wars],
                "answers": [{"q": "Did they fix their weaknesses?", "v": q1v, "lines": q1},
                            {"q": "Did they go after the right players?", "v": q2v, "lines": q2},
                            {"q": "Could they have gone harder?", "v": q3v, "lines": q3}]}

    def headline(self, code, after, rows, left, lost, q1v, start=0, needs=(), ignored=(), leaky=()):
        """One sentence: the best thing the team did and the biggest worry, from the facts above."""
        good, worry = [], []
        for a, nd in zip(after, needs):
            if a["planHit"] == "A":
                p = next(p for p in nd["plan"] if p["tier"] == "A")
                good.append(f"Plan A {p['name']} for {cr(p['went']['price'])}")
            elif a["status"] in ("proof", "form") and a["key"] != "lead" and any(b["name"] == a["by"][0] for b in rows):
                b = next(b for b in rows if b["name"] == a["by"][0])
                good.append(f"{b['name']} for {a['label'].lower()} at {cr(b['price'])}")
        for b in rows:
            if b.get("saved"):
                good.append(f"{b['name']} back for {cr(b['price'])} ({cr(b['was']['price'])} last time)")
        seen, uniq = set(), []
        for g in good:
            who = g.split(" for ")[0].replace("Plan A ", "")
            if who not in seen:
                seen.add(who); uniq.append(g)
        good = uniq
        top = rows[0] if rows else None
        if top and top["price"] >= 15 and top["iplGames"]:
            good.insert(0, f"{cr(top['price'])} on {top['name']}" + (", the costliest buy of the auction" if top.get("costliest") else ""))
        miss = next((x for x in lost if x["verdict"] == "miss"), None)
        def strong_out(b):
            o = b.get("out")
            return bool(o) and ((o.get("plus") is not None and o["plus"] <= SOUND and o["overs"] >= 15)
                                or (o.get("sr") is not None and o["sr"] >= BAT_PROOF * o["parSr"] and o["balls"] >= MIN_OUT))
        bet = next((b for b in rows if not b["iplGames"] and b["price"] >= 10 and not strong_out(b)), None)
        backed = next((b for b in rows if not b["iplGames"] and b["price"] >= 10 and strong_out(b)), None)
        if backed:
            o = backed["out"]
            good.append(f"{cr(backed['price'])} on {backed['name']}, backed by " +
                        (f"{o['wkts']} wickets at economy {o['econ']:.2f} outside the IPL" if "econ" in o else f"a strike rate of {o['sr']:.0f} outside the IPL"))
        opened = [a["label"].lower() for a in after if a["status"] == "open" and a["key"] != "lead"]
        if leaky and ignored:
            worry.append(f"{' and '.join(b['name'] for b in leaky[:2])} {'leak' if len(leaky) > 1 else 'leaks'} runs, and they never bid on {ignored[0]['name']}")
        elif leaky:
            worry.append(f"{' and '.join(b['name'] for b in leaky[:2])} {'leak' if len(leaky) > 1 else 'leaks'} runs")
        elif ignored:
            worry.append(f"never bid on {ignored[0]['name']}, who went to {ignored[0]['team']} for {cr(ignored[0]['price'])}")
        if bet:
            worry.append(f"{cr(bet['price'])} on {bet['name']}, who has no IPL games in 2025-26")
        if miss:
            worry.append(f"let {miss['name']} go at {cr(miss['last'])} with {cr(left)} unspent")
        elif start and left / start >= 0.3:
            worry.append(f"{cr(left)} left unspent")
        if opened:
            worry.append(f"{opened[0]} still open")
        chase = next((x for x in lost if x["last"] >= 5 and x["verdict"] in ("priced", "chose")), None)
        if not good and chase and not bet and not miss:
            good.append(f"chased {chase['name']} to {cr(chase['last'])} before {chase['winner']} won him")
        if good and worry:
            text = f"{', '.join(good[:2])}, but {worry[0]}."
        elif good:
            text = f"{', '.join(good[:3])}."
        elif worry:
            text = f"{worry[0]}" + (f"; {worry[1]}" if len(worry) > 1 else "") + "."
        else:
            text = f"{q1v} on the needs."
        return text[0].upper() + text[1:]

    def overview(self, teams):
        """The whole auction in numbers: where the money went, the uncapped premium, every bowler bought with a
        2025-26 record against par, and the purses left."""
        W, sold = self.W, self.sold
        spent = round(sum(x["price"] for x in sold), 2)
        role = {}
        for x in sold:
            r = ROLE.get(W.role.get(x["player"]) or x.get("role"), "Batter")
            e = role.setdefault(r, {"role": r, "n": 0, "cr": 0.0})
            e["n"] += 1; e["cr"] = round(e["cr"] + x["price"], 2)
        def capped(n):
            return W.final.get(n, {}).get("status") == "Capped" or bool(self.record(n)["m"]) or n in CAPPED
        unc = [x for x in sold if not capped(x["player"])]
        ovs = [x for x in sold if x.get("overseas")]
        bowl = []
        for x in sold:
            if (W.role.get(x["player"]) or x.get("role")) not in ("bowl", "ar"):
                continue
            st = self.par.stat(x["player"])
            if st and st["balls"] >= 2 * MIN_PHASE:
                bowl.append({"name": x["player"], "team": x["team"], "price": x["price"], "econ": st["econ"], "par": st["par"],
                             "plus": st["plus"], "wkts": st["wkts"], "overs": round(st["balls"] / 6, 1)})
        bowl.sort(key=lambda b: b["plus"])
        ignored = {}
        for c, t in teams.items():
            for g in t.get("ignored", []):
                e = ignored.setdefault(g["name"], {"name": g["name"], "team": g["team"], "price": g["price"], "plus": g["runs"]["plus"], "by": []})
                e["by"].append(c)
        mult = sorted((x for x in sold if x.get("base")), key=lambda x: -x["price"] / x["base"])[:5]
        return {
            "spent": spent,
            "roles": sorted(role.values(), key=lambda e: -e["cr"]),
            "overseas": {"n": len(ovs), "cr": round(sum(x["price"] for x in ovs), 2)},
            "uncapped": {"n": len(unc), "cr": round(sum(x["price"] for x in unc), 2),
                         "top": [{"name": x["player"], "team": x["team"], "price": x["price"], "base": x["base"]}
                                 for x in sorted(unc, key=lambda x: -x["price"])[:4]]},
            "bowlers": bowl,
            "ignored": sorted(ignored.values(), key=lambda e: (-len(e["by"]), e["plus"])),
            "multiples": [{"name": x["player"], "team": x["team"], "price": x["price"], "base": x["base"], "x": round(x["price"] / x["base"], 1)} for x in mult],
            "left": sorted(({"team": c, "left": t["money"]["left"], "start": t["money"]["start"]} for c, t in teams.items()), key=lambda e: -e["left"]),
        }

    def captain(self, code):
        """The 2027 captain and his last two IPL seasons: a captain plays every game, so his own form matters."""
        import csv
        c = (self.W.a.get("captains") or {}).get(code) or {}
        name = c.get("name")
        if not name:
            return None
        out = {"name": name, "status": c.get("status"), "seasons": []}
        for y in ("2025", "2026"):
            bat = [0, 0, 0]; lg = [0, 0]; bw = [0, 0, 0]; lb = [0, 0]
            for r in csv.DictReader(open(os.path.join(ROOT, "data", "seasons", y, "Batting.csv"), encoding="utf-8")):
                lg[0] += int(r["runs"]); lg[1] += int(r["balls"])
                if r["player"] == name:
                    bat[0] += int(r["runs"]); bat[1] += int(r["balls"]); bat[2] += 1
            for r in csv.DictReader(open(os.path.join(ROOT, "data", "seasons", y, "Bowling.csv"), encoding="utf-8")):
                o = float(r["overs"]); b = int(o) * 6 + round((o - int(o)) * 10)
                lb[0] += b; lb[1] += int(r["runs"])
                if r["player"] == name:
                    bw[0] += b; bw[1] += int(r["runs"]); bw[2] += int(r["wickets"])
            e = {"season": int(y), "inns": bat[2], "runs": bat[0], "sr": round(100 * bat[0] / bat[1], 1) if bat[1] else None,
                 "leagueSr": round(100 * lg[0] / lg[1], 1)}
            if bw[0] >= 60:
                e.update({"overs": bw[0] // 6, "wkts": bw[2], "econ": round(6 * bw[1] / bw[0], 2), "leagueEcon": round(6 * lb[1] / lb[0], 2)})
            out["seasons"].append(e)
        return out

    def build(self):
        problems = check_bids(self.bids, self.sold)
        if problems:
            raise SystemExit("bidding record does not reconcile with the official feed:\n  " + "\n  ".join(problems))
        teams = {c: self.team(c) for c in ORDER}
        for c in ORDER:
            teams[c]["captain"] = self.captain(c)
        for c, t in teams.items():                             # the money must equal the official feed's
            o = t["money"]["officialLeft"]
            if o is not None and abs(o - t["money"]["left"]) > 0.011:
                raise SystemExit(f"{c}: purse left {t['money']['left']} differs from the official {o}")
        top = sorted(self.sold, key=lambda s: -s["price"])[:5]
        wars = sorted(self.total_bids.items(), key=lambda kv: -kv[1])[:5]
        table = sorted(ORDER, key=lambda c: (-teams[c]["score"], ORDER.index(c)))
        overview = self.overview(teams)
        views = J(f"data/auction/views-{SEASON}.json") if os.path.exists(os.path.join(ROOT, "data", "auction", f"views-{SEASON}.json")) else {}
        for c, t in teams.items():
            v = (views.get("teams") or {}).get(c)
            if v:
                t["views"] = v
                rated = [e["rating"] for e in v.get("experts", []) if e.get("rating") is not None]
                if rated:
                    t["views"]["avg"] = round(sum(rated) / len(rated), 1)
        return {"season": int(SEASON), "generatedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
                "event": self.W.a["event"],
                "summary": {"sold": len(self.sold), "unsold": len(self.unsold), "spent": round(sum(s["price"] for s in self.sold), 2),
                            "overseas": sum(1 for s in self.sold if s.get("overseas")),
                            "top": [{"name": s["player"], "team": s["team"], "price": s["price"]} for s in top],
                            "wars": [{"name": n, "bids": b, "team": self.by_player[n]["team"], "price": self.by_player[n]["price"]} for n, b in wars]},
                "table": table, "teams": teams, "overview": overview,
                "viewsNote": views.get("note"), "viewsSources": views.get("sources", []),
                "method": {"needs": "Each team's needs before the auction come from its 2026 numbers by phase and what walked out since (the auction-table plan). Every phase where the team was in the bottom half in 2026 counts as a weak spot too. A need is covered with proof when a buy does that job and ranks in the top third of the auction pool on 2025-26 IPL numbers; on potential when he ranks lower or has no recent IPL record. A bowler counts as proof only if he gave no more than one run per 4 overs above the league average for that phase in 2025-26; one who gave two or more above it leaks runs and barely counts. A player with little or no IPL record is judged on his 2025-26 T20 internationals, Syed Mushtaq Ali Trophy and overseas league numbers, each against that competition's own average: 15 or more overs (or 90 balls) in the phase, at or under par for a bowler and 10% above the scoring rate for a batter, covers the job on form, which counts four-fifths of IPL proof. A bowler who came in a trade before the auction and is at par or better in that phase answers the need too.",
                           "grade": "Out of 100: needs covered (40), targets (20: half for buying our plan's Plan A, B or C, half for winning the players they chased themselves, three bids or more), money used well (20: big money on players with no IPL record and no strong outside record and an unspent purse with needs still open cost points) (money spent on bowlers who leak runs counts against it too) and bidding (20: a lost player who fitted an open need and was affordable costs 5; a proven bowler a run per 4 overs better than average who went elsewhere for less than the team had, while the team never bid on him and its bowling need stayed open, costs 4). A+ 85, A 78, B+ 70, B 62, C+ 55, C 48.",
                           "limits": "State T20 leagues (TNPL, MPL and others) are not in our ball-by-ball source, and a few players could not be matched by name, so some uncapped buys still count only on potential. The bidding record comes from the auction room's feed; the official site publishes only the winner and the price."},
                "sources": {"sales": self.live["source"]["label"], "bids": self.bids["source"], "plans": "Overlytix auction-table plans (16 Dec 2026, before the auction)"}}


def main():
    out = Review().build()
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("wrote", os.path.relpath(OUT, ROOT), "|", ", ".join(f"{c} {out['teams'][c]['grade']} {out['teams'][c]['score']}" for c in out["table"]))


if __name__ == "__main__":
    main()
