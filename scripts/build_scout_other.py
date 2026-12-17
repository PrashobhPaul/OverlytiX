"""Every auction-pool player's T20 numbers outside the IPL in 2025-26 (owner, 17 Dec 2026: "check their T20I
performances ... SMAT and other state leagues, national and international performance and form").

Reads Cricsheet's ball-by-ball files for men's T20 internationals between full members, the Syed Mushtaq Ali Trophy
and the overseas leagues (BBL, PSL, SA20, CPL, ILT20, T20 Blast, Super Smash, LPL, BPL, MLC). For each competition it
works out the average (par) by phase: runs per legal ball for bowlers, runs per ball faced for batters. For each pool
player it keeps his balls, runs and wickets by phase and competition, so a bowler can be measured against the
competition he bowled in, as the review does with IPL numbers.

Names: Cricsheet writes "SJ Baker" where the IPL writes "Sonny Baker". A pool player is matched to a Cricsheet name
only when exactly one name with his surname and first initial played for his country (an overseas player) or for an
Indian side (an Indian player) in these files; anything else is left out and listed in "unmatched".

  python scripts/build_scout_other.py --dir /tmp/t20      (folder holding <code>_json.zip; downloads when missing)
Writes data/auction/scout-other-2027.json.
"""
import argparse
import io
import json
import os
import urllib.request
import zipfile
from collections import defaultdict
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEASON = "2027"
FROM, TO = "2025-01-01", "2026-12-15"
OUT = os.path.join(ROOT, "data", "auction", f"scout-other-{SEASON}.json")
COMPS = {
    "t20i": ("t20s_male", "T20 internationals"),
    "smat": ("sma", "Syed Mushtaq Ali Trophy"),
    "bbl": ("bbl", "Big Bash League"),
    "psl": ("psl", "Pakistan Super League"),
    "sa20": ("sat", "SA20"),
    "cpl": ("cpl", "Caribbean Premier League"),
    "ilt20": ("ilt", "ILT20"),
    "blast": ("ntb", "T20 Blast"),
    "smash": ("ssm", "Super Smash"),
    "lpl": ("lpl", "Lanka Premier League"),
    "bpl": ("bpl", "Bangladesh Premier League"),
    "mlc": ("mlc", "Major League Cricket"),
}
FULL = {"India", "Australia", "England", "South Africa", "New Zealand", "Pakistan", "Sri Lanka", "West Indies",
        "Bangladesh", "Afghanistan", "Zimbabwe", "Ireland"}
NOT_BOWLER = {"run out", "retired hurt", "retired out", "obstructing the field", "retired not out"}


def phase(over):
    return "pp" if over < 6 else "mid" if over < 15 else "death"


def matches(zpath):
    with zipfile.ZipFile(zpath) as z:
        for n in z.namelist():
            if n.endswith(".json"):
                yield json.load(z.open(n))


def build(folder):
    par = defaultdict(lambda: {p: [0, 0, 0, 0] for p in ("pp", "mid", "death")})   # balls, runs, faced, bat runs
    rec = defaultdict(lambda: defaultdict(lambda: {"m": 0, "bowl": {}, "bat": {}}))
    plays = defaultdict(set)                                                       # name -> teams played for
    n_matches = defaultdict(int)
    for code, (file, _) in COMPS.items():
        zp = os.path.join(folder, f"{file}_json.zip")
        if not os.path.exists(zp):
            urllib.request.urlretrieve(f"https://cricsheet.org/downloads/{file}_json.zip", zp)
        for m in matches(zp):
            info = m["info"]
            d = info["dates"][0]
            if not (FROM <= d <= TO) or info.get("gender") != "male" or info.get("overs", 20) != 20:
                continue
            if code == "t20i" and not set(info.get("teams", [])) <= FULL:
                continue
            n_matches[code] += 1
            for team, names in info.get("players", {}).items():
                for name in names:
                    rec[name][code]["m"] += 1
                    plays[name].add("India-domestic" if code == "smat" else team)
            for inn in m.get("innings", []):
                if inn.get("super_over"):
                    continue
                for ov in inn.get("overs", []):
                    ph = phase(ov["over"])
                    for b in ov["deliveries"]:
                        ex = b.get("extras", {})
                        wide, nb = ex.get("wides", 0), ex.get("noballs", 0)
                        legal = not wide and not nb
                        conceded = b["runs"]["batter"] + wide + nb
                        P = par[code][ph]
                        P[1] += b["runs"]["total"]
                        if legal:
                            P[0] += 1
                        if not wide:
                            P[2] += 1
                            P[3] += b["runs"]["batter"]
                        bw = rec[b["bowler"]][code]["bowl"].setdefault(ph, [0, 0, 0])
                        bw[0] += 1 if legal else 0
                        bw[1] += conceded
                        bt = rec[b["batter"]][code]["bat"].setdefault(ph, [0, 0, 0])
                        bt[0] += b["runs"]["batter"]
                        bt[1] += 0 if wide else 1
                        for w in b.get("wickets", []):
                            if w.get("kind") not in NOT_BOWLER:
                                bw[2] += 1
                            if w.get("player_out") == b["batter"]:
                                bt[2] += 1
    return par, rec, plays, n_matches


def match_pool(rec, plays):
    A = json.load(open(os.path.join(ROOT, "data", "auction", f"{SEASON}.json"), encoding="utf-8"))
    cs = A.get("cricsheetNames", {})
    by_surname = defaultdict(list)
    for name in rec:
        by_surname[name.split()[-1].lower()].append(name)
    import sys
    sys.path.insert(0, os.path.join(ROOT, "scripts", "video"))
    import scenario
    W = scenario.World()
    pool, matched, unmatched = {p["name"]: p for p in A["finalList"]["players"]}, {}, []
    for official, p in pool.items():
        k = cs.get(official) or W.key(official)                  # the IPL name already checked for this player
        if k and k in rec:
            matched[official] = k
            continue
        if official in rec:
            matched[official] = official
            continue
        parts = official.split()
        home = p["country"] if p.get("overseas") else None
        cands, loose = [], []
        for c in by_surname.get(parts[-1].lower(), []):
            first = c.split()[0]
            if not (first[0] == parts[0][0] and (first.isupper() or first == parts[0])):
                continue
            teams = plays[c]
            indian = bool({"India", "India-domestic"} & teams)
            if not home:
                if indian:
                    cands.append(c)
                continue
            if indian:
                continue
            (cands if home in teams else loose).append(c)
        if not cands and home and len(loose) == 1:      # an overseas player who plays only in leagues now
            cands = loose
        if len(cands) == 1:
            matched[official] = cands[0]
        else:
            unmatched.append({"name": official, "candidates": cands[:4]})
    return matched, unmatched


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="/tmp/t20")
    a = ap.parse_args()
    os.makedirs(a.dir, exist_ok=True)
    par, rec, plays, n = build(a.dir)
    matched, unmatched = match_pool(rec, plays)
    comps = {}
    for code, (_, name) in COMPS.items():
        P = par[code]
        comps[code] = {"name": name, "matches": n[code],
                       "bowlPar": {ph: round(v[1] / v[0], 4) for ph, v in P.items() if v[0]},
                       "batPar": {ph: round(v[3] / v[2], 4) for ph, v in P.items() if v[2]}}
    players = {}
    for official, c in sorted(matched.items()):
        r = {k: v for k, v in rec[c].items() if v["m"]}
        if r:
            players[official] = {"cricsheet": c, "comps": r}
    out = {"season": int(SEASON), "from": FROM, "to": TO,
           "generatedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
           "source": "Cricsheet ball-by-ball (cricsheet.org): men's T20Is between full members, Syed Mushtaq Ali Trophy and ten overseas leagues",
           "fields": {"bowl": "phase -> [legal balls, runs conceded (bat + wides + no-balls), wickets]",
                      "bat": "phase -> [runs, balls faced, outs]",
                      "bowlPar": "runs per legal ball, all runs", "batPar": "batter runs per ball faced"},
           "comps": comps, "players": players, "unmatched": unmatched}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, separators=(",", ":"))
    print(f"wrote {os.path.relpath(OUT, ROOT)}: {len(players)} pool players matched, {len(unmatched)} not;",
          ", ".join(f"{k} {v['matches']}" for k, v in comps.items()))


if __name__ == "__main__":
    main()
