"""The auction table: how one team should walk into the IPL 2027 auction, worked out from data only.

Everything here is a fact from our files or a rule applied to them; nothing is a guess:

  leadership   the 2027 captain as announced (data/auction/2027.json "captains", with sources) and the
               other players in the squad who have captained in the IPL (data/history/captains.json)
  departures   every player who played for the team in 2026 and is not in its 2027 squad, with the share
               of the team's 2026 runs and overs (by phase) that left with them (data/auction/scout-2027.json)
  big name     the best-known departure (captain, franchise icon, or biggest share) and whether the
               squad already covers him: no games in 2026, a retained player doing the same job, a captain named
  holes        the six phases (batting and bowling in the powerplay, middle and death overs). A phase is a
               hole if the team was in the bottom three of ten there in 2026, or a fifth of that phase's runs
               or overs left with the players who went, or it was in the bottom half and a tenth left;
               plus leadership (no captain), an Indian keeper (only overseas keepers) and spin (fewer than two)
  wish list    for each of the top holes, Plan A, B and C from the official auction list, ranked by the
               phase numbers that matter for that hole (2025-26 IPL; else the player's last IPL season,
               marked); players named by experts for this team (data/experts.json) get a small lift and a tag
  rivals       other teams with the same hole, an overseas place if needed, and the purse to fight for him
  in the talk  players the experts named for this team who are not in its plans, each with the reason from
               our numbers: no recent IPL record, a job that is not one of the team's holes, or others rank higher
  exits        why a big name is gone when it is not a plain release (data/auction/2027.json "exits", sourced);
               a second such player (retained, then retired: Marsh at Lucknow, Jansen at Punjab) is named in the
               hook too, and his main job gets its own wish list if the top needs do not already cover it
  money        purse, places, the squad minimum (18) and the most the team can bid on its first pick
               while still buying the rest of its Plan A at their base prices

Players are named, never drawn. Pace or spin and batting hand come from data/history/styles.json.
"""
import csv, json, math, os
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
AUCTION, SEASON = "2027", "2026"
PH = ("pp", "mid", "death")
PHASE = {"pp": "powerplay", "mid": "middle overs", "death": "death overs"}
SQUAD_MIN = 18
BASE_FLOOR = 0.3
EXPERT_LIFT = 1.0          # standard deviations: a pick named by an expert for this team, if the numbers also back him
STALE = 0.35               # per season since his last IPL season before 2025
OLDEST = 2024              # a player whose last IPL season is older is left out, unless an expert named him for the team
MIN_BALLS = {"bowl_pp": 60, "bowl_mid": 90, "bowl_death": 48, "bat_pp": 90, "bat_mid": 90, "bat_death": 60}
NEED_TEXT = {"bowl_pp": "New-ball pace", "bowl_mid": "Middle-overs spin", "bowl_death": "Death bowling",
             "bat_pp": "Powerplay runs", "bat_mid": "Middle-overs runs", "bat_death": "A finisher",
             "lead": "A captain", "wk": "An Indian keeper", "spin": "A spinner"}


def J(rel):
    return json.load(open(os.path.join(ROOT, rel), encoding="utf-8"))


def rows_csv(rel):
    return list(csv.DictReader(open(os.path.join(ROOT, rel), encoding="utf-8-sig")))


class World:
    """Every file the plans read, loaded once."""

    def __init__(self):
        self.a = J(f"data/auction/{AUCTION}.json")
        self.scout = J(f"data/auction/scout-{AUCTION}.json")
        self.styles = J("data/history/styles.json")["players"] if os.path.exists(os.path.join(ROOT, "data/history/styles.json")) else {}
        self.caps = {c["name"]: c for c in J("data/history/captains.json")["captains"]}
        for n, c in list(self.caps.items()):                       # the captains list writes "K. L. Rahul"; the squads "KL Rahul"
            self.caps.setdefault(n.replace(". ", "").replace(".", ""), c)
        self.experts = J("data/experts.json").get("teams", {})
        self.teams26 = {t["abbr"]: t for t in rows_csv(f"data/seasons/{SEASON}/Teams.csv")}
        self.final = {p["name"]: p for p in self.a["finalList"]["players"]}
        names = J("data/names.json")
        self.to_cs = {v: k for k, v in names["cricsheet"].items()}
        self.to_cs.update(self.a.get("cricsheetNames", {}))
        self.to_show = {v: k for k, v in self.to_cs.items()}
        self.role = self._roles()
        self.prices = self._prices()
        self.keys = set(self.scout["players"]) | set(self.scout["last"])
        self._key = {}
        self.hint = {}                                             # each player's team for telling two similar names apart: his 2026 side first
        for c, t in self.a["teams"].items():
            for r in t["retained"] + t["released"]:
                self.hint.setdefault(r["name"], c)
        for p in self.a["finalList"]["players"]:
            if p.get("ipl2026"):
                self.hint[p["name"]] = p["ipl2026"]
        for s in ("2025", "2026"):
            for r in rows_csv(f"data/seasons/{s}/Squads.csv"):
                self.hint[r["player"]] = r["team"]
        self.final_name = {}                                       # Cricsheet name -> his name on the auction list
        self.claimed = set(self.to_show)                           # short names that belong to a known full name
        self.manual = J("data/experts-manual.json").get("picks", [])
        self.exits = {k: v for k, v in self.a.get("exits", {}).items() if isinstance(v, dict)}
        for n in self.final:
            k = self.key(n)
            if k:
                self.final_name[k] = n
        by_key = {}                                                # the squad lists spell some names differently: T Natarajan, Lungi Ngidi
        for n, r in list(self.role.items()):
            k = self.key(n)
            if k:
                by_key.setdefault(k, r)
        for c, t in self.a["teams"].items():
            for x in t["retained"]:
                if x["name"] not in self.role:
                    k = self.key(x["name"], c)
                    ln = self.lines(x["name"], c)
                    bowled, faced = sum(ln["bowl"][p][0] for p in PH), sum(ln["bat"][p][1] for p in PH)
                    self.role[x["name"]] = by_key.get(k) or ("bowl" if bowled > faced else "bat")

    def _roles(self):
        role = {}
        for s in ("2025", "2026"):
            for r in rows_csv(f"data/seasons/{s}/Squads.csv"):
                v = r["role"].lower()
                if v:
                    role[r["player"]] = "wk" if "wicket" in v else "ar" if "allrounder" in v else "bowl" if v == "bowler" else "bat"
        sp = {"BATTER": "bat", "BOWLER": "bowl", "ALL-ROUNDER": "ar", "WICKETKEEPER": "wk"}
        for p in self.a["finalList"]["players"]:
            role[p["name"]] = sp.get(p["specialism"], role.get(p["name"], "bat"))
        return role

    def _prices(self):
        """Each player's last IPL auction price or retention fee: (price in crore, year, team, how)."""
        out = {}
        for y in ("2025", "2026"):
            for code, t in J(f"data/auction/{y}.json")["teams"].items():
                for r in t.get("retained", []):
                    out[r["name"]] = (r["price"], int(y), code, "retained")
                for r in t.get("bought", []):
                    out[r["name"]] = (r["price"], int(y), code, "bought")
        return out

    def key(self, name, team=None):
        """The Cricsheet name for a player shown by his full name ("Hardik Pandya" -> "HH Pandya"). A short name
        already claimed by someone else ("SA Yadav" is Suryakumar Yadav) is never used, and for a player on the
        auction list his 2026 IPL team (or none) must match the official list."""
        team = self.hint.get(name) or team                         # the same answer whoever asks
        if name in self._key:
            return self._key[name]
        k = next((k for k in (self.to_cs.get(name), name) if k and k in self.keys), None)
        if not k:
            w = name.split()
            said = {s.strip(".").lower() for s in w}
            hits = [x for x in self.keys if x.split()[-1] == w[-1] and x.split()[0][0] == w[0][0]
                    and self.to_show.get(x, name) == name and x not in self.claimed
                    and (x.split()[0].isupper() or x.split()[0] == w[0])    # "RG Sharma" yes; "Raghu Sharma" is not Rohit
                    and (x.split()[0] == w[0] or all(s.isupper() or any(s.lower() in v for v in said) for s in x.split()[:-1]))]
            # after initials, a given name must be part of his name: "P Simran Singh" is Prabhsimran; "M Shahrukh Khan" is not Mohd. Arshad Khan
            fl = self.final.get(name)
            if fl is not None:
                want = fl.get("ipl2026")
                team26 = lambda x: self.scout["players"].get(x, {}).get("2026", {}).get("team")
                hits = [x for x in hits if team26(x) in (None, want)]   # never someone who played 2026 for another team
            if len(hits) > 1 and team:
                hits = [x for x in hits if any(e.get("team") == team for e in self.scout["players"].get(x, {}).values() if isinstance(e, dict))] or hits
            k = hits[0] if len(hits) == 1 else None
        self._key[name] = k
        return k

    def lines(self, name, team=None):
        """2025-26 batting and bowling by phase, summed; else his last IPL season (marked by 'last')."""
        k = self.key(name, team)
        P = self.scout["players"].get(k) if k else None
        out = {"bat": {p: [0, 0, 0] for p in PH}, "bowl": {p: [0, 0, 0] for p in PH}, "m": 0, "last": None, "key": k, "teams": []}
        src = [P[s] for s in ("2025", "2026") if P and s in P] if P else ([self.scout["last"][k]] if k in self.scout["last"] else [])
        if not P and src:
            out["last"] = src[0]["season"]
        for e in src:
            out["m"] += e["m"]
            out["teams"].append(e["team"])
            for side in ("bat", "bowl"):
                for p in PH:
                    for i in range(3):
                        out[side][p][i] += e[side][p][i]
        return out

    def kind(self, name):
        k = self.styles.get(name, {}).get("bowl")
        if k:
            return k
        code = self.final.get(name, {}).get("setCode", "")      # the official list's set: FA/UF fast, SP/US spin
        return "pace" if code[:2] in ("FA", "UF") else "spin" if code[:2] in ("SP", "US") else None

    def hand(self, name):
        return self.styles.get(name, {}).get("bat")


def departures(W, code):
    """Everyone who played for the team in 2026 and is not in its 2027 squad (released, traded, retired)."""
    kept = {W.key(r["name"], code) or r["name"] for r in W.a["teams"][code]["retained"]}
    full = {}                                                  # Cricsheet name -> the full name the official lists use
    for c, t in W.a["teams"].items():
        for r in t["retained"] + t["released"]:
            k = W.key(r["name"], c)
            if k:
                full.setdefault(k, r["name"])
    for n in W.exits:                                          # retained, then retired: he is in neither official list any more
        k = W.key(n)
        if k:
            full.setdefault(k, n)
    out, seen = [], set()
    for k, e in W.scout["players"].items():
        if e.get(SEASON, {}).get("team") == code and k not in kept and e[SEASON]["m"] > 0:
            out.append(full.get(k) or W.to_show.get(k, k)); seen.add(k)
    for r in W.a["teams"][code]["released"]:                   # released players who did not play in 2026 (Dhoni)
        k = W.key(r["name"], code)
        if (k or r["name"]) not in seen:
            out.append(r["name"]); seen.add(k or r["name"])
    return out


def where_now(W, name):
    """'traded to <code>', 'in the auction', 'released', or 'retired'/'not in the auction'."""
    for code, t in W.a["teams"].items():
        for r in t["retained"]:
            if r["name"] == name or W.key(r["name"]) and W.key(r["name"]) == W.key(name):
                return ("traded", code)
    if name in W.final or any(W.key(p) and W.key(p) == W.key(name) for p in W.final if p.split()[-1] == name.split()[-1]):
        return ("auction", None)
    if name in W.exits:
        return (W.exits[name]["status"], None)                 # retired, opted out: with a source in the auction file
    return ("gone", None)


def team_2026(W, code):
    """Per phase: the team's 2026 batting runs and bowling balls, and each player's part of them."""
    tot = {"bat": {p: 0 for p in PH}, "bowl": {p: 0 for p in PH}}
    per = {}
    for k, e in W.scout["players"].items():
        x = e.get(SEASON)
        if x and x["team"] == code:
            per[k] = x
            for p in PH:
                tot["bat"][p] += x["bat"][p][0]
                tot["bowl"][p] += x["bowl"][p][0]
    return tot, per


def leadership(W, code):
    cap = W.a.get("captains", {}).get(code, {"status": "unknown"})
    rec = W.caps.get(cap.get("name") or "")
    backups = []
    for r in W.a["teams"][code]["retained"]:
        c = W.caps.get(r["name"])
        if c and r["name"] != cap.get("name") and c["m"] >= 10:
            backups.append({"name": r["name"], "m": c["m"], "w": c["w"], "teams": c["teams"], "titles": c["titles"]})
    backups.sort(key=lambda b: -b["m"])
    kept = [r["name"] for r in W.a["teams"][code]["retained"]]
    inside = ([{"name": cap["vice2026"], "vice": True}] if cap.get("vice2026") in kept else []) + \
             [dict(b, vice=False) for b in backups if b["name"] != cap.get("vice2026")]
    named = [o for o in cap.get("options", []) if o["name"] in kept]    # the team's own shortlist, kept by hand with its source
    if named:
        inside = [dict(W.caps.get(o["name"]) or {}, name=o["name"], note=o.get("note", ""), vice=False, named=True) for o in named]
    return {"captain": cap, "record": rec, "backups": backups, "inside": inside}


def analyse(W, code):
    """The full picture for one team; plain data, no wording."""
    t = W.a["teams"][code]
    tot, per = team_2026(W, code)
    deps = departures(W, code)
    dep_keys = {W.key(n, code) for n in deps}
    share = {"bat": {}, "bowl": {}}
    for side in ("bat", "bowl"):
        for p in PH:
            gone = sum(per[k][side][p][0] for k in per if k in dep_keys)
            share[side][p] = gone / tot[side][p] if tot[side][p] else 0
    ranks = W.scout["teams"][code]
    lead = leadership(W, code)
    # each departure's 2026 part
    dep_rows = []
    for n in deps:
        k = W.key(n, code)
        x = per.get(k)
        runs = sum(x["bat"][p][0] for p in PH) if x else 0
        balls = sum(x["bowl"][p][0] for p in PH) if x else 0
        wk = sum(x["bowl"][p][2] for p in PH) if x else 0
        status, to = where_now(W, n)
        dep_rows.append({"name": n, "key": k, "m": x["m"] if x else 0, "runs": runs, "balls": balls, "wkts": wk,
                         "runShare": runs / max(1, sum(tot["bat"].values())), "ballShare": balls / max(1, sum(tot["bowl"].values())),
                         "captain2026": W.teams26[code]["captain"] == n, "status": status, "to": to,
                         "franchiseGames": None, "role": W.role.get(n)})
    L = J("data/history/legends.json")["players"]
    for d in dep_rows:
        d["franchiseGames"] = L.get(d["key"] or "", {}).get("teams", {}).get(code, 0)
    # the big name: captain, else icon (100+ games), else biggest share
    def fame(d):
        return (d["captain2026"], d["franchiseGames"] >= 100, d["runShare"] + d["ballShare"])
    big = max(dep_rows, key=fame) if dep_rows else None
    if big and not (big["captain2026"] or big["franchiseGames"] >= 100 or big["runShare"] + big["ballShare"] >= BIG_SHARE):
        big = None
    cover = cover_for(W, code, big, lead, per) if big else None
    # a second player the team planned with and lost: retired or opted out (an "exits" entry) after playing half of 2026 or more.
    # The hook names him too, and his main job gets a wish list of its own if it is a hole the top needs do not cover.
    also = None
    late = [d for d in dep_rows if d is not big and d["name"] in W.exits and d["m"] >= ALSO_GAMES and d["key"] in per]
    if big and late:
        d = max(late, key=lambda d: d["runShare"] + d["ballShare"])
        x = per[d["key"]]
        side = "bat" if d["runShare"] >= d["ballShare"] else "bowl"
        ph = max(PH, key=lambda p: x[side][p][0] / max(1, tot[side][p]))
        also = {"name": d["name"], "key": d["key"], "status": d["status"], "m": d["m"], "runs": d["runs"], "balls": d["balls"], "wkts": d["wkts"],
                "runShare": d["runShare"], "ballShare": d["ballShare"], "job": f"{side}_{ph}",
                "jobShare": x[side][ph][0] / max(1, tot[side][ph])}
    # what came in by trade, phase by phase: a player who does the same job (fits) offsets what walked out
    came, came_who = {"bat": {p: 0 for p in PH}, "bowl": {p: 0 for p in PH}}, {}
    for r in t["retained"]:
        e = W.scout["players"].get(W.key(r["name"]) or "", {}).get(SEASON) if r.get("traded") else None
        for side in ("bat", "bowl") if e else ():
            for p in PH:
                if e[side][p][0] and fits(W, r["name"], f"{side}_{p}"):
                    came[side][p] += e[side][p][0]
                    came_who.setdefault(f"{side}_{p}", []).append((e[side][p][0], r["name"]))
    # holes
    holes = []
    for side, word in (("bat", "rr"), ("bowl", "econ")):
        for p in PH:
            r = ranks[f"{side}_{p}"]
            arrived = came[side][p] / tot[side][p] if tot[side][p] else 0
            net = max(0.0, share[side][p] - arrived)               # what walked out, less what the same kind of player brings in
            score = max(0.0, (r["rank"] - 5.5) / 4.5) + 2.5 * net  # weak last year, or walked out since and not replaced
            holes.append({"key": f"{side}_{p}", "side": side, "phase": p, "rank": r["rank"], "rate": r[word], "share": share[side][p], "net": net,
                          "came": arrived, "cameWho": [n for _, n in sorted(came_who.get(f"{side}_{p}", []), reverse=True)], "score": round(score, 3)})
    retained = [r["name"] for r in t["retained"]]
    if lead["captain"].get("status") == "vacant":
        holes.append({"key": "lead", "score": 3.0})
    wks = [n for n in retained if W.role.get(n) == "wk"]
    if wks and all(any(r["name"] == n and r.get("overseas") for r in t["retained"]) for n in wks):
        holes.append({"key": "wk", "score": 0.9, "keepers": wks})
    spinners = [n for n in retained if W.kind(n) == "spin" and W.role.get(n) in ("bowl", "ar")]   # not a batter's part-time style
    if len(spinners) < 2:
        holes.append({"key": "spin", "score": 0.8, "spinners": spinners})
    holes.sort(key=lambda h: -h["score"])
    return {"code": code, "team": t, "tot": tot, "per": per, "deps": dep_rows, "share": share, "ranks": ranks, "lead": lead,
            "big": big, "cover": cover, "also": also, "holes": holes, "retained": retained, "spinners": spinners}


def cover_for(W, code, big, lead, per):
    """The big name's jobs, one by one, and whether the squad already covers each: [{job, ok, text, name}]."""
    jobs, t = [], W.a["teams"][code]
    cap = lead["captain"]
    if big["captain2026"]:
        if cap.get("status") in ("named", "continuing", "reported") and cap.get("name"):
            jobs.append({"job": "captain", "ok": True, "name": cap["name"], "record": lead["record"]})
        else:
            jobs.append({"job": "captain", "ok": False, "vice": cap.get("vice2026")})
    if big["m"] == 0:
        jobs.append({"job": "noplay", "ok": True})
    if W.role.get(big["name"]) == "wk":
        kept = [r["name"] for r in t["retained"] if W.role.get(r["name"]) == "wk"]
        best = max(kept, key=lambda n: per.get(W.key(n, code), {}).get("m", 0), default=None)
        if best:
            x = per.get(W.key(best, code))
            jobs.append({"job": "keeper", "ok": True, "name": best, "runs": sum(x["bat"][p][0] for p in PH) if x else None, "m": x["m"] if x else 0})
    def in_2026(n):                                            # what a player who came in a trade did in 2026, for his old team
        e = W.scout["players"].get(W.key(n) or "", {}).get(SEASON)
        return {"name": n, "balls": sum(e["bowl"][p][0] for p in PH) if e else 0, "wkts": sum(e["bowl"][p][2] for p in PH) if e else 0,
                "runs": sum(e["bat"][p][0] for p in PH) if e else 0, "m": e["m"] if e else 0, "team": e["team"] if e else None}
    came = [in_2026(r["name"]) for r in t["retained"] if r.get("traded")]
    if big["m"] > 0:
        if big["balls"] >= 60:                                 # he bowled: did someone who came in bowl as much, the same kind of bowling?
            kind = W.kind(big["name"])
            best = max((x for x in came if W.kind(x["name"]) == kind and W.role.get(x["name"]) in ("bowl", "ar")), key=lambda x: x["balls"], default=None)
            if best and best["balls"] >= COVERS * big["balls"]:
                jobs.append({"job": "overs", "ok": True, "name": best["name"], "how": "trade", "wkts": best["wkts"]})
            else:                                              # the bowlers already there bowled their own overs: his are a gap
                jobs.append({"job": "overs", "ok": False, "part": best if best and best["balls"] else None})
        if big["runShare"] >= 0.08:                            # he was a main run-scorer: a loss unless a batter with as many runs came in
            best = max((x for x in came if W.role.get(x["name"]) in ("bat", "wk", "ar")), key=lambda x: x["runs"], default=None)
            if best and best["runs"] >= COVERS * big["runs"]:
                jobs.append({"job": "runs", "ok": True, "name": best["name"], "runs": best["runs"]})
            else:
                jobs.append({"job": "runs", "ok": False, "share": big["runShare"]})
    used = {j.get("name") for j in jobs}                       # who came the other way in the same trade, and is not already an answer above:
    gains = [x for x in came if big.get("to") and x["team"] == big["to"] and x["name"] not in used]   # a gain, but not a cover for his job
    return {"covered": bool(jobs) and all(j["ok"] for j in jobs), "partly": any(j["ok"] for j in jobs), "jobs": jobs, "gains": gains}


# ---------------------------------------------------------------- the wish list

def metric(W, name, need, relaxed=False):
    """(value, higher-is-better, balls, detail) for one candidate against one need; None if no data."""
    if need in ("lead",):
        c = W.caps.get(name)
        ln = W.lines(name)
        runs = sum(ln["bat"][p][0] for p in PH); balls = sum(ln["bat"][p][1] for p in PH)
        if not c or c["m"] < 5:
            return None                                        # only players who have captained in the IPL
        return (c["m"] + runs / 50, True, 999, {"capt": c, "runs": runs, "sr": 100 * runs / balls if balls else 0, "last": ln["last"], "m": ln["m"]})
    if need in ("wk",):
        ln = W.lines(name)
        r = sum(ln["bat"][p][0] for p in PH); b = sum(ln["bat"][p][1] for p in PH)
        return (r * (r / b if b else 0), True, b, {"runs": r, "sr": 100 * r / b if b else 0, "last": ln["last"], "m": ln["m"]}) if b >= 60 else None
    side, p = ("bowl", "mid") if need == "spin" else need.split("_")
    ln = W.lines(name)
    x = ln[side][p]
    if side == "bowl":
        balls, runs, w = x
        if balls < MIN_BALLS.get(need, 90) / (3 if relaxed else 1):
            return None
        econ = 6 * runs / balls
        return (-econ + 3 * w / (balls / 6), True, balls, {"econ": econ, "wkts": w, "balls": balls, "last": ln["last"], "m": ln["m"]})
    runs, balls, outs = x
    if balls < MIN_BALLS.get(need, 90) / (3 if relaxed else 1):
        return None
    sr = 100 * runs / balls
    avg = runs / outs if outs else runs
    return (sr + 0.4 * min(avg, 50), True, balls, {"sr": sr, "avg": avg, "runs": runs, "balls": balls, "last": ln["last"], "m": ln["m"]})


def fits(W, name, need):
    r, k = W.role.get(name), W.kind(name)
    if need == "bowl_mid" or need == "spin":
        return r in ("bowl", "ar") and k == "spin"
    if need in ("bowl_pp", "bowl_death"):
        return r in ("bowl", "ar") and k == "pace"
    if need.startswith("bat_"):
        return r in ("bat", "wk", "ar")
    if need == "wk":
        return r == "wk" and not W.final.get(name, {}).get("overseas")
    if need == "lead":
        return r in ("bat", "wk", "ar")
    return False


def named_by(W, code, name):
    """Expert channels that named this player for this team (titles, or the owner's notes from a video)."""
    out = set()
    for row in W.experts.get(code, []):
        if row["player"] == name:
            out |= {b["channel"] for b in row["by"] if b.get("kind", "expert") == "expert" or b.get("curated")}
    out |= {m["channel"] for m in W.manual if m.get("team") == code and m.get("player") == name}
    return sorted(out)


def candidates(W, code, need, overseas_ok=True, own_too=False):
    rows = []
    own = {r["name"] for r in W.a["teams"][code]["released"]}
    own |= {W.final_name.get(W.key(n, code)) for n in own}
    for name, p in W.final.items():
        if not overseas_ok and p.get("overseas"):
            continue
        if not fits(W, name, need):
            continue
        talk = named_by(W, code, name) if name not in own else []
        m = metric(W, name, need, relaxed=bool(talk))
        if not m:
            continue
        if m[3].get("last") and m[3]["last"] < OLDEST and not talk:
            continue                                           # a record from 2023 or earlier says little about 2027
        thin = bool(talk) and (metric(W, name, need) is None or bool(m[3].get("last") and m[3]["last"] < OLDEST))
        rows.append({"name": name, "v": m[0], "balls": m[2], "d": m[3], "overseas": bool(p.get("overseas")), "base": p["base"],
                     "talk": talk, "thin": thin, "own": name in own})
    backs = [r for r in rows if r["own"]]                      # the team's own released players: never a plan, but see buy_back()
    rows = [r for r in rows if not r["own"]]                   # a team does not shop for the players it just let go
    if not rows:
        return []
    mu = sum(r["v"] for r in rows) / len(rows)
    sd = math.sqrt(sum((r["v"] - mu) ** 2 for r in rows) / len(rows)) or 1
    for r in rows + backs:
        z = (r["v"] - mu) / sd
        z += 0.15 * math.log(max(1, r["balls"]) / 120)         # more evidence, a little more trust
        last = r["d"].get("last")
        if last:
            z -= STALE * (2025 - last)
        r["z0"] = z                                             # the numbers, the evidence and how recent it is
        if r["talk"]:
            z += EXPERT_LIFT
        r["z"], r["rankIn"], r["of"] = z, None, len(rows)
    rows.sort(key=lambda r: (r["thin"], -r["z"]))               # named by an expert on thin evidence: shown, but never first
    proven = [r for r in rows if not r["thin"]]
    for r in rows:
        r["of"] = len(proven)
    for i, r in enumerate(sorted(proven, key=lambda r: -r["z0"])):
        r["rankIn"] = i + 1                                    # his place before any lift for being named, among those with enough balls
    return rows + ([] if not own_too else sorted(backs, key=lambda r: -r["z0"]))


def buy_back(W, code, need, plan):
    """The team's own released player, if he is on the list and beats everyone in its plan for this need on the same
    numbers: the best answer to the hole is the player it let go, so buying him back is a real option (at what price, the room decides)."""
    played = lambda n: W.scout["players"].get(W.key(n) or "", {}).get(SEASON, {})
    backs = [r for r in candidates(W, code, need, own_too=True) if r["own"] and not r["thin"]
             and played(r["name"]).get("team") == code and played(r["name"]).get("m", 0) >= 3]   # he did this job for them in 2026
    best = max(backs, key=lambda r: r["z0"], default=None)
    return best if best and plan and best["z0"] > max(r["z0"] for r in plan) else None


ALSO_GAMES = 7             # a second exit is named in the hook only if he played half a league season for the team in 2026
BIG_SHARE = 0.12           # a departure is "the big name" if he was the captain, played 100 games for the team, or had this share of its 2026 runs plus overs
COVERS = 0.6               # a player who came in a trade covers a departed player's overs (or runs) if he had this much of them in 2026
BOTTOM = 8                 # bottom three of the ten teams in a phase in 2026
WALKED = 0.20              # or a fifth of that phase's runs or overs left with the players who went
HALF, HALF_WALKED = 6, 0.10   # or bottom half, and a tenth left


def is_hole(h):
    """A real hole, by a rule a fan can check: weak last year, or it walked out since. Anything else is an upgrade."""
    if h["key"] in ("lead", "wk", "spin"):
        return True
    left = h.get("net", h["share"])                            # net of what came in by trade for the same job
    return h["rank"] >= BOTTOM or left >= WALKED or (h["rank"] >= HALF and left >= HALF_WALKED)


def needs_of(A):
    """The team's needs in order: real holes first, then the phases it could upgrade (lowest-ranked first)."""
    real = [h for h in A["holes"] if is_hole(h)]
    rest = sorted((h for h in A["holes"] if h not in real), key=lambda h: (-h["rank"], -h.get("net", h["share"])))   # upgrades: its lowest-ranked phases first
    for h in real:
        h["real"] = True
    for h in rest:
        h["real"] = False
    return real + rest


THIRD = 0.8                # a third need gets its own wish list only if it scores this much


def wish_list(W, A, n_needs=3):
    """Plan A, B and C for the team's top needs (two, and a third if it is a big one), keeping the Plan As within
    its overseas places. One more list for the main job of a player lost after retention day (analyse: "also"),
    when that job is a real hole the top needs do not already cover."""
    code, t = A["code"], A["team"]
    out, used, os_left = [], set(), t["overseasSlots"]

    def add(h, extra=False):
        nonlocal os_left, used
        rows = [r for r in candidates(W, code, h["key"]) if r["name"] not in used]
        plan = []
        for r in rows:
            if not plan and (r["thin"] or (r["overseas"] and os_left <= 0)):
                continue                                       # Plan A must be proven and must fit an overseas place
            plan.append(r)
            if len(plan) == 3:
                break
        if not plan:
            return
        named = [r for r in rows if r["talk"] and r not in plan]
        if named and not any(r["talk"] for r in plan):         # a player the experts named for this need is always shown,
            plan = plan[:2] + [named[0]]                       # last of the three unless his numbers earned more
        if plan[0]["overseas"]:
            os_left -= 1
        used |= {r["name"] for r in plan}
        back = buy_back(W, code, h["key"], plan) if h["key"] != "lead" else None
        out.append({"hole": h, "plan": plan[:2] if back else plan, "back": back, "extra": extra})

    order = needs_of(A)
    for h in order:
        if len(out) >= n_needs or (len(out) >= 2 and (not h["real"] or h["score"] < THIRD)):
            break                                              # two lists; a third only for another big hole, never for an upgrade
        add(h)
    also = A.get("also")
    if also and also["job"] not in [w["hole"]["key"] for w in out]:
        h = next((h for h in order if h["key"] == also["job"] and h["real"]), None)
        if h:
            add(h, extra=True)
    return out


def talked(W, code, A, wl):
    """Players the experts named for this team who are not in its plans, each with the reason from our numbers:
    'norecord' (no IPL game since OLDEST to rank), 'notneed' (his job is not one of the team's top needs: its 2026
    rank there is given), 'lower' (he fits a need but others on the list rank higher) or 'thin' (too few balls in
    any one phase). Shown as named, never as our pick."""
    used = {r["name"] for w in wl for r in w["plan"]}
    top = [w["hole"]["key"] for w in wl]
    holes = {h["key"]: h for h in A["holes"]}
    names = [row["player"] for row in W.experts.get(code, [])] + [m["player"] for m in W.manual if m.get("team") == code]
    out = []
    for n in dict.fromkeys(names):
        if n in used or n not in W.final:
            continue
        ln = W.lines(n)
        row = {"name": n, "role": W.role.get(n), "kind": W.kind(n), "overseas": bool(W.final[n].get("overseas")),
               "base": W.final[n]["base"], "talk": named_by(W, code, n), "last": ln["last"], "m": ln["m"], "why": "thin"}
        if ln["m"] == 0 or (ln["last"] and ln["last"] < OLDEST):
            row["why"] = "norecord"
        else:
            jobs = [(k in top, holes[k]["score"], k) for k in holes if "rank" in holes[k] and fits(W, n, k) and metric(W, n, k)]
            if jobs:
                k = max(jobs)[2]                                # the need he would fill: a top need first, else the weakest phase
                row.update({"need": k, "d": metric(W, n, k)[3], "rank": holes[k]["rank"], "hole": is_hole(holes[k])})
                if k in top:
                    rows = candidates(W, code, k)
                    me = next((r for r in rows if r["name"] == n), None)
                    row.update({"why": "lower", "rankIn": me["rankIn"] if me else None, "of": me["of"] if me else None})
                else:
                    row["why"] = "notneed"
        out.append(row)
    order = {"norecord": 0, "notneed": 1, "lower": 2, "thin": 3}
    out.sort(key=lambda r: (-len(r["talk"]), order[r["why"]]))  # the most talked-about first
    return out


def rivals(W, code, player, need, wishes):
    """Other teams that want the same player: first those with him as their own Plan A or B, then teams with the
    same need. Each must have room (an overseas place if he needs one) and the purse to fight."""
    p = W.final[player]
    out = []
    for c, t in W.a["teams"].items():
        if c == code or t["slots"] == 0 or (p.get("overseas") and t["overseasSlots"] == 0) or t["purseLeft"] < p["base"] + 3:
            continue
        mine = [w for w in wishes.get(c, [])]
        want = next((i for w in mine for i, r in enumerate(w["plan"][:2]) if r["name"] == player), None)
        same = any(w["hole"]["key"] == need for w in mine)
        if want is not None or same:
            out.append({"code": c, "purse": t["purseLeft"], "plan": "AB"[want] if want is not None else None})
    out.sort(key=lambda r: (r["plan"] is None, r["plan"] or "", -r["purse"]))
    return out


def money(W, A, wl):
    t = A["team"]
    kept = len(t["retained"])
    must = max(0, SQUAD_MIN - kept)
    plan_as = [w["plan"][0] for w in wl]
    others = sum(r["base"] for r in plan_as[1:])
    fill = max(0, must - len(plan_as)) * BASE_FLOOR
    cap = t["purseLeft"] - others - fill
    return {"purse": t["purseLeft"], "slots": t["slots"], "overseas": t["overseasSlots"], "kept": kept, "must": must,
            "avg": t["purseLeft"] / t["slots"] if t["slots"] else 0, "cap": cap}


def all_wishes(W):
    if not getattr(W, "_wishes", None):
        W._wishes = {c: wish_list(W, analyse(W, c)) for c in W.a["teams"]}
    return W._wishes


def plan(code, W=None):
    W = W or World()
    A = analyse(W, code)
    wl = wish_list(W, A)
    wishes = all_wishes(W)
    for w in wl:
        w["rivals"] = rivals(W, code, w["plan"][0]["name"], w["hole"]["key"], wishes)
    return {"A": A, "wish": wl, "talk": talked(W, code, A, wl), "money": money(W, A, wl), "W": W}
