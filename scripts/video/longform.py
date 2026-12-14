#!/usr/bin/env python3
"""The long auction video: one team's whole auction plan as a narrated, chart-by-chart story (16:9, about 8 minutes).

Owner, 14 Dec 2026: the Shorts answer "who do they buy"; this answers "why", for viewers who want the working.
CSK first. The format is ours (our layout, wording and numbers); the genre is the long statistical team preview.

Every number comes from files in this repository:
  season, positions, 200-ball list   data/seasons/2026/{Schedule,Points,Batting,Bowling,FOW}.csv (official scorecards)
  phases, players by phase            data/auction/scout-2027.json (Cricsheet ball by ball, scripts/build_scout.py)
  seasons before 2026                 data/history/legends.json, data/history/seasons.json
  squad, purse, auction list, plans   data/auction/2027.json and scripts/video/scenario.py (the same engine as the Shorts)

The story itself (which findings matter, in what order, and the words) is written by hand for each team: YouTube
does not pay for templated videos, and a story needs a point of view. The words carry no numbers of their own:
each line is a template filled from facts(), and scripts/test_longform.py checks the facts against the files.

Players are named and shown as initials badges, teams as our own emblems. No photographs, no footage, no music.

    python scripts/video/longform.py --script          # print the voice script, chapter by chapter
    python scripts/video/longform.py                   # render videos/out/auction-story-csk-2027.mp4 (silent)
    python scripts/video/longform.py --frames 12,40    # preview frames of beats 12 and 40 into /tmp
    python scripts/video/longform.py --voice long*.m4a # the owner's voice, one clip a chapter -> ....voice.mp4
    python scripts/video/longform.py --voice long*.m4a --check   # only report the lines it found

Video files never go to GitHub; the finished file is sent to the owner in the chat.
"""
import argparse, csv, json, os, subprocess, sys, shutil, tempfile
from collections import defaultdict, Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_shorts as M
import scenario as SC

ROOT, SEASON, AUCTION = M.ROOT, SC.SEASON, SC.AUCTION
W_, H_, FPS = 1920, 1080, 30
WPS = 2.5                  # words a second assumed for the silent cut; the owner's recording sets the real lengths
LEAD, TAIL = 0.35, 0.45    # quiet before and after each line
MIN_BEAT = 2.4
SLOW_BALLS = SC.MIN_BALLS["bat_mid"]     # a batter counts in the middle-overs finding with this many balls there
PLAYOFFS_2024 = ("KKR", "SRH", "RR", "RCB")   # Cricsheet, IPL 2024: the teams in Qualifier 1, the Eliminator, Qualifier 2 and the final
XI = {"CSK": ["Sanju Samson", "Ruturaj Gaikwad", "Ayush Mhatre", "@bat_mid", "Shivam Dube", "Dewald Brevis", "Jamie Overton",
              "Akeal Hosein", "Noor Ahmad", "@bowl_pp", "Anshul Kamboj"]}          # "@need": the Plan A for that need
IMPACT = {"CSK": ["Urvil Patel", "Mukesh Choudhary"]}
HOME_CITY = {"CSK": "Chennai"}           # a home game is one played there: the schedule's first-named side is not always the host
REGULAR_PP = 60                          # a regular new-ball bowler: this many powerplay balls (ten overs) in the season
SPOKEN = {"CSK": "Chennai", "MI": "Mumbai", "RCB": "Bengaluru", "KKR": "Kolkata", "SRH": "Hyderabad", "RR": "Rajasthan", "PBKS": "Punjab",
          "DC": "Delhi", "GT": "Gujarat", "LSG": "Lucknow"}


def rows(season, name):
    return list(csv.DictReader(open(os.path.join(ROOT, "data", "seasons", season, name + ".csv"), encoding="utf-8-sig")))


def sr(r, b):
    return 100 * r / b if b else 0.0


def facts(code="CSK"):
    """Everything the story says, as numbers. Nothing here is rounded: the words round."""
    W = M.table_world()
    R = SC.plan(code, W)
    A, t = R["A"], R["A"]["team"]
    T = M.teams()
    F = {"code": code, "name": T[code]["name"], "color": T[code]["color"], "shown": M.shown(T[code]["color"])}

    # --- the season
    sched = [r for r in rows(SEASON, "Schedule") if code in (r["t1"], r["t2"]) and not r["stage"]]
    games = []
    for r in sched:
        opp = r["t2"] if r["t1"] == code else r["t1"]
        mine, theirs = (r["t1score"], r["t2score"]) if r["t1"] == code else (r["t2score"], r["t1score"])
        won = r["result"].startswith(code + " won")
        games.append({"no": int(r["no"]), "opp": opp, "won": won, "first": r["inn1_team"] == code, "mine": mine, "theirs": theirs,
                      "home": HOME_CITY[code] in r["venue"], "venue": r["venue"], "pom": r["pom"], "result": r["result"], "date": r["d"]})
    pts = rows(SEASON, "Points")
    pos = next(i for i, r in enumerate(pts, 1) if r["team"] == code)
    F["season"] = {"games": games, "won": sum(g["won"] for g in games), "lost": sum(not g["won"] for g in games), "pos": pos,
                   "pts": int(pts[pos - 1]["pts"]), "fourthPts": int(pts[3]["pts"]), "fourth": pts[3]["team"],
                   "winsShort": (int(pts[3]["pts"]) - int(pts[pos - 1]["pts"]) + 1) // 2}
    run = lambda gs: "".join("W" if g["won"] else "L" for g in gs)
    F["season"]["run"] = run(games)
    lost_def = [g for g in games if g["first"] and not g["won"]]
    F["season"]["notDefended"] = [{"runs": int(g["mine"].split("/")[0]), "opp": g["opp"], "home": g["home"], "no": g["no"]} for g in lost_def]
    hist = {s["season"]: s for s in M.J("data/history/seasons.json")}
    last_title = max(y for y, s in hist.items() if s["champion"] == code)
    po = {2024: set(PLAYOFFS_2024)}
    for y in ("2025", "2026"):
        po[int(y)] = {x for r in rows(y, "Schedule") if r["stage"] for x in (r["t1"], r["t2"])}
    F["season"]["lastTitle"] = last_title
    F["season"]["noPlayoffs"] = [y for y in sorted(po) if y > last_title and code not in po[y]]

    # --- batting by position (scorecard order) against the same position at the other nine teams
    bat = rows(SEASON, "Batting")
    pos_tot, pos_who = defaultdict(lambda: defaultdict(lambda: [0, 0])), defaultdict(lambda: defaultdict(Counter))
    per = defaultdict(lambda: [0, 0, ""])
    key, i = None, 0
    for r in bat:
        k = (r["match_no"], r["innings"])
        if k != key:
            key, i = k, 0
        i += 1
        if int(r["innings"]) > 2:
            continue
        e = pos_tot[r["batting_team"]][i]
        e[0] += int(r["runs"]); e[1] += int(r["balls"])
        pos_who[r["batting_team"]][i][r["player"]] += int(r["balls"])
        p = per[(r["player"], r["batting_team"])]
        p[0] += int(r["runs"]); p[1] += int(r["balls"])
    positions = []
    for p in range(1, 9):
        r_, b_ = pos_tot[code][p]
        orr = sum(pos_tot[c][p][0] for c in pos_tot if c != code); ob = sum(pos_tot[c][p][1] for c in pos_tot if c != code)
        order = sorted(pos_tot, key=lambda c: -sr(*pos_tot[c][p]))
        positions.append({"pos": p, "runs": r_, "balls": b_, "sr": sr(r_, b_), "rank": order.index(code) + 1, "others": sr(orr, ob),
                          "diff": r_ - b_ * orr / ob, "who": [n for n, _ in pos_who[code][p].most_common(2)],
                          "best": order[0], "bestSr": sr(*pos_tot[order[0]][p])})
    F["positions"] = positions
    big = sorted(((sr(r_, b_), n, c, r_, b_) for (n, c), (r_, b_, _) in per.items() if b_ >= 200))
    F["twoHundred"] = [{"name": n, "team": c, "runs": r_, "balls": b_, "sr": s} for s, n, c, r_, b_ in big]

    # --- phases and the middle overs
    F["ranks"] = {k: dict(v) for k, v in W.scout["teams"][code].items()}
    F["league"] = {k: sorted(((v[k]["rr" if k.startswith("bat") else "econ"], c) for c, v in W.scout["teams"].items()), reverse=k.startswith("bat"))
                   for k in ("bat_mid", "bowl_mid", "bowl_pp")}
    tot, me = SC.team_2026(W, code)
    show = {W.key(r["player"], r["batting_team"]): r["player"] for r in bat if r["batting_team"] == code}
    show.update({W.key(r["player"], r["bowling_team"]): r["player"] for r in rows(SEASON, "Bowling") if r["bowling_team"] == code})
    mid = sorted(({"name": show.get(k, k), "key": k, "runs": e["bat"]["mid"][0], "balls": e["bat"]["mid"][1], "sr": sr(*e["bat"]["mid"][:2])}
                  for k, e in me.items() if e["bat"]["mid"][1]), key=lambda x: -x["balls"])
    lg_r = sum(e[SEASON]["bat"]["mid"][0] for e in W.scout["players"].values() if SEASON in e)
    lg_b = sum(e[SEASON]["bat"]["mid"][1] for e in W.scout["players"].values() if SEASON in e)
    slow = [x for x in mid if x["balls"] >= SLOW_BALLS and x["sr"] < sr(lg_r, lg_b)]
    sr_, sb_ = sum(x["runs"] for x in slow), sum(x["balls"] for x in slow)
    ar_, ab_ = sum(x["runs"] for x in mid), sum(x["balls"] for x in mid)
    by_team = defaultdict(lambda: [0, 0])
    for e in W.scout["players"].values():
        x = e.get(SEASON)
        if x:
            by_team[x["team"]][0] += x["bat"]["mid"][0]; by_team[x["team"]][1] += x["bat"]["mid"][1]
    rest_sr = sr(ar_ - sr_, ab_ - sb_)
    F["middle"] = {"batters": mid, "slow": slow, "slowRuns": sr_, "slowBalls": sb_, "slowSr": sr(sr_, sb_), "balls": ab_, "runs": ar_,
                   "restRuns": ar_ - sr_, "restBalls": ab_ - sb_, "restSr": rest_sr, "leagueSr": sr(lg_r, lg_b),
                   "restRank": 1 + sum(1 for c, (r_, b_) in by_team.items() if c != code and sr(r_, b_) > rest_sr),
                   "teamSr": {c: sr(*v) for c, v in by_team.items()}}
    L = M.J("data/history/legends.json")["players"]
    cap = A["lead"]["captain"]["name"]
    ck = W.key(cap, code)
    F["captain"] = {"name": cap, "seasons": {int(y): {"runs": v[1], "balls": v[2], "sr": sr(v[1], v[2])} for y, v in L[ck]["bat"].items()},
                    "mid": next(x for x in mid if x["key"] == ck), "pos": next(p["pos"] for p in positions if cap in p["who"][:1])}
    lines2 = lambda n: W.lines(n)
    F["players"] = {}
    for n in ("Sanju Samson", "Ayush Mhatre", "Urvil Patel", "Kartik Sharma", "Dewald Brevis", "Shivam Dube", "Liam Livingstone"):
        k = W.key(n, code)
        e26 = W.scout["players"].get(k, {}).get(SEASON)
        e25 = W.scout["players"].get(k, {}).get(str(int(SEASON) - 1))
        tot_ = lambda e: (sum(e["bat"][p][0] for p in SC.PH), sum(e["bat"][p][1] for p in SC.PH)) if e else (0, 0)
        F["players"][n] = {"y26": {"runs": tot_(e26)[0], "balls": tot_(e26)[1], "sr": sr(*tot_(e26)), "mid": e26["bat"]["mid"][:2] if e26 else [0, 0], "m": e26["m"] if e26 else 0,
                                   "team": e26["team"] if e26 else None},
                           "y25": {"runs": tot_(e25)[0], "balls": tot_(e25)[1], "mid": e25["bat"]["mid"][:2] if e25 else [0, 0], "m": e25["m"] if e25 else 0, "team": e25["team"] if e25 else None}}
    F["players"]["Sanju Samson"]["pom"] = sum(1 for g in games if g["pom"] == "Sanju Samson")
    F["players"]["Sanju Samson"]["firstSeason"] = L[W.key("Sanju Samson", code)]["teams"].get(code) == F["players"]["Sanju Samson"]["y26"]["m"]
    noor = me[W.key("Noor Ahmad", code)]["bowl"]["mid"]
    F["noor"] = {"balls": noor[0], "runs": noor[1], "wkts": noor[2]}

    # --- the new ball
    fow = rows(SEASON, "FOW")
    inn_team = {(r["match_no"], r["innings"]): r["batting_team"] for r in bat}
    sch = {r["no"]: r for r in rows(SEASON, "Schedule")}
    ppw, league, extra = Counter(), Counter(), Counter()
    for m in sch.values():
        for c in (m["t1"], m["t2"]):
            (extra if m["stage"] else league)[c] += 1
    for r in fow:
        m = sch[r["match_no"]]
        if int(r["innings"]) <= 2 and int(float(r["over"])) < 6 and not m["stage"]:
            b_ = inn_team[(r["match_no"], r["innings"])]
            ppw[m["t2"] if b_ == m["t1"] else m["t1"]] += 1
    ppb = {}
    for c, v in W.scout["teams"].items():                        # the scout counts playoff games too: take them off
        b_ = v["bowl_pp"]["balls"]
        if extra[c]:
            if b_ != 36 * (league[c] + extra[c]):
                raise SystemExit(f"{c}: cannot split league powerplay balls from playoff ones ({b_} balls in {league[c] + extra[c]} games)")
            b_ -= 36 * extra[c]
        ppb[c] = b_
    per_w = sorted(((ppb[c] / ppw[c], c) for c in ppb))
    dep_keys = {d["key"] for d in A["deps"]}
    pp = sorted(({"name": show.get(k, k), "balls": e["bowl"]["pp"][0], "runs": e["bowl"]["pp"][1], "wkts": e["bowl"]["pp"][2], "left": k in dep_keys}
                 for k, e in me.items() if e["bowl"]["pp"][0]), key=lambda x: -x["balls"])
    F["newball"] = {"wkts": ppw[code], "fewer": sorted(c for c in ppw if ppw[c] < ppw[code]), "balls": ppb[code], "perWkt": ppb[code] / ppw[code],
                    "perWktRank": [c for _, c in per_w].index(code) + 1, "best": per_w[0][1], "bestPerWkt": per_w[0][0], "byTeam": dict(ppw),
                    "bowlers": pp, "leftBalls": sum(x["balls"] for x in pp if x["left"]), "allBalls": sum(x["balls"] for x in pp),
                    "champion": hist[int(SEASON)]["champion"], "leagueGames": league[code]}
    F["newball"]["champPerWkt"] = ppb[F["newball"]["champion"]] / ppw[F["newball"]["champion"]]
    reg = [x for x in pp if x["balls"] >= REGULAR_PP]
    F["newball"]["regular"] = [x["name"] for x in reg]
    F["newball"]["tightest"] = min(reg, key=lambda x: x["runs"] / x["balls"])["name"]

    def two(n, side, ph):                                        # a player's last two seasons in one phase
        ln = lines2(n)
        return ln[side][ph], ln["m"]
    plans = {}
    for w in R["wish"]:
        k = w["hole"]["key"]
        plans[k] = {"need": SC.NEED_TEXT[k], "plan": [], "rivals": [x["code"] for x in w["rivals"] if x["plan"]], "same": [x["code"] for x in w["rivals"] if not x["plan"]]}
        for r in w["plan"]:
            pr = W.prices.get(r["name"])
            ln = W.lines(r["name"])
            y26 = W.scout["players"].get(ln["key"], {}).get(SEASON)
            plans[k]["plan"].append({"name": r["name"], "overseas": r["overseas"], "base": r["base"], "d": r["d"], "hand": W.hand(r["name"]),
                                     "last": {"price": pr[0], "year": pr[1], "team": pr[2]} if pr else None, "talk": r["talk"],
                                     "y26": {"mid": y26["bat"]["mid"][:2], "pp": y26["bowl"]["pp"], "team": y26["team"]} if y26 else None,
                                     "death": ln["bowl"]["death"], "games": L.get(ln["key"], {}).get("teams", {}), "led": W.caps.get(r["name"], {}).get("m", 0)})
    F["plans"] = plans
    gone = [d for d in A["deps"] if d["key"] in me and me[d["key"]]["bowl"]["pp"][0]]
    top_gone = max(gone, key=lambda d: me[d["key"]]["bowl"]["pp"][0]) if gone else None
    if top_gone:
        (b_, r_, w_), _ = two(top_gone["name"], "bowl", "pp")
        F["newball"]["gone"] = {"name": top_gone["name"], "to": top_gone["to"], "balls": b_, "runs": r_, "wkts": w_,
                                "y26": me[top_gone["key"]]["bowl"]["pp"]}
    came = [r["name"] for r in t["retained"] if r.get("traded")]
    F["came"] = [{"name": n, "ipl": bool(W.key(n, code)), "price": W.prices.get(n)} for n in came]

    # --- the money and the room
    purses = sorted(((x["purseLeft"], c) for c, x in W.a["teams"].items()), reverse=True)
    war = M.war_price()
    late = [c for c, x in W.a["teams"].items() if x.get("purseNote")]
    listed = ", ".join(late[:-1]) + (" and " if len(late) > 1 else "") + late[-1] if late else ""
    F["money"] = {"note": f"{listed}: worked out from IPL advisories and reports. No new official table yet." if late else "", "purse": t["purseLeft"], "slots": t["slots"], "overseasSlots": t["overseasSlots"], "kept": len(t["retained"]), "min": SC.SQUAD_MIN,
                  "purses": purses, "richer": [c for v, c in purses if v > t["purseLeft"]], "war": war, "wars": int(t["purseLeft"] // war),
                  "rest": t["purseLeft"] - int(t["purseLeft"] // war) * war}
    overseas = [r["name"] for r in t["retained"] if r.get("overseas")]
    spin = {}
    for k, e in me.items():
        n = show.get(k, k)
        balls = sum(e["bowl"][p][0] for p in SC.PH)
        if balls and W.kind(n) == "spin":
            spin[n] = balls
    os_names = {r["name"] for x in W.a["teams"].values() for r in x["retained"] + x["released"] if r.get("overseas")}
    F["squeeze"] = {"overseas": overseas, "xi": W.a["rules"]["overseasInXI"], "spin": spin, "spinAll": sum(spin.values()), "spinOverseas": [n for n in spin if n in os_names],
                    "spinTop": sorted(((v, n) for n, v in spin.items() if n in overseas), reverse=True)[:2]}
    a_bat, a_bowl = plans.get("bat_mid", {}).get("plan", [None])[0], plans.get("bowl_pp", {}).get("plan", [None])[0]
    if a_bat and a_bowl and a_bat["last"] and a_bowl["last"]:
        bill = a_bat["last"]["price"] + a_bowl["last"]["price"]
        F["bill"] = {"sum": bill, "left": t["purseLeft"] - bill, "places": t["slots"] - 2}
    F["talk"] = [{"name": x["name"], "why": x["why"], "m": x.get("m"), "last": x.get("last"), "need": x.get("need"), "rank": x.get("rank")} for x in R["talk"]]
    F["big"] = {"name": A["big"]["name"], "m": A["big"]["m"], "games": A["big"]["franchiseGames"]} if A["big"] else None
    xi = [plans[n[1:]]["plan"][0]["name"] if n.startswith("@") else n for n in XI[code]]
    kept = {r["name"]: r for r in t["retained"]}
    F["xi"] = [{"name": n, "new": n not in kept, "overseas": bool((kept.get(n) or W.final.get(n) or {}).get("overseas")), "role": W.role.get(n, "bat")} for n in xi]
    F["impact"] = IMPACT[code]
    F["bench"] = [n for n in kept if n not in xi and n not in IMPACT[code]]
    return F


# ---------------------------------------------------------------------------------------------------------------------
# the story: chapters of beats. A beat is one spoken line and what the screen does while it is said.
# ---------------------------------------------------------------------------------------------------------------------
def rnd(x):
    return f"{x:.0f}"


def num(x, d=1):
    s = f"{x:.{d}f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def last_name(n):
    return n.split()[-1]


def story(code="CSK"):
    if code != "CSK":
        raise SystemExit("The long story is written team by team; only CSK's exists so far.")
    F = facts(code)
    S, P, Mi, C, N, Mo, Q = F["season"], {p["pos"]: p for p in F["positions"]}, F["middle"], F["captain"], F["newball"], F["money"], F["squeeze"]
    place = SPOKEN[code]
    samson, mhatre, urvil, kartik, brevis, living = (F["players"][n] for n in ("Sanju Samson", "Ayush Mhatre", "Urvil Patel", "Kartik Sharma", "Dewald Brevis", "Liam Livingstone"))
    A1, A2 = F["plans"]["bat_mid"], F["plans"]["bowl_pp"]
    a1, b1, c1 = A1["plan"][:3]
    a2, b2, c2 = A2["plan"][:3]
    slow = {x["name"]: x for x in Mi["slow"]}
    nd = sorted(S["notDefended"], key=lambda g: g["no"])[-2:]
    engine = sum(P[p]["diff"] for p in (4, 5, 6))
    gone = N["gone"]
    if N["tightest"] != gone["name"] or abs(P[2]["diff"] / engine - 2) > 0.1 or F["twoHundred"][0]["name"] != C["name"]:
        raise SystemExit("The story's words no longer match the numbers: rewrite the lines about the new ball, number two or the 200-ball list.")
    liv2 = (living["y26"]["runs"] + living["y25"]["runs"], living["y26"]["balls"] + living["y25"]["balls"])
    livm = (living["y26"]["mid"][0] + living["y25"]["mid"][0], living["y26"]["mid"][1] + living["y25"]["mid"][1])
    ov = lambda balls: balls / 6
    words = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine", 10: "ten"}
    ordw = M.ORD_WORD
    spin_top = sum(v for v, _ in Q["spinTop"])
    war = Mo["war"]

    ch = []                                                       # (chapter title, [(scene, line), ...])
    ch.append(("The question", [
        ("open", f"On Wednesday, {F['name']} walk into the auction with {rnd(Mo['purse'])} crore and {words[Mo['slots']]} places to fill."),
        ("open", f"They could buy {words[Mo['slots']]} players. The numbers say they need two."),
        ("open", "And their biggest problem is not for sale."),
        ("open", f"This is the whole plan, worked out from every ball of the {SEASON} season."),
    ]))
    ch.append(("The season", [
        ("season", f"Start with the season. Fourteen games. {words[S['won']].capitalize()} wins, {words[S['lost']]} defeats. {ordw[S['pos']].capitalize()} place."),
        ("season", "Three defeats to begin with."),
        ("season", f"Then six wins in eight games, and {place} were in the race."),
        ("season", f"Then three defeats to finish. They could not defend {nd[0]['runs']} in Lucknow, or {nd[1]['runs']} at home."),
        ("season", f"Fourth place needed {S['fourthPts']} points. {place} had {S['pts']}. {words[S['winsShort']].capitalize()} wins short."),
        ("season", f"That is {words[len(S['noPlayoffs'])]} seasons without the playoffs, for the team that won the title in {S['lastTitle']}."),
    ]))
    ch.append(("What worked", [
        ("worked", f"Not everything failed. Sanju Samson, in his first season in yellow: {samson['y26']['runs']} runs at a strike rate of {rnd(samson['y26']['sr'])}, and {words[samson['pom']]} Player of the Match awards."),
        ("worked", f"Number three, shared by Ayush Mhatre and Urvil Patel, scored at {rnd(P[3]['sr'])}. The fastest number three in the league."),
        ("worked", f"And with the ball, in overs seven to fifteen: {num(F['ranks']['bowl_mid']['econ'])} an over, {ordw[F['ranks']['bowl_mid']['rank']]} best in the league. Noor Ahmad took {F['noor']['wkts']} wickets there."),
    ]))
    ch.append(("Is Dhoni a hole?", [
        ("dhoni", f"Then the question every {place} fan is asking. Dhoni has retired. Is that a hole?"),
        ("dhoni", f"On the field, no. He did not play a game in {SEASON}. Samson kept wicket. Gaikwad was already the captain."),
        ("dhoni", f"So {place} do not need to buy a keeper, or a captain. The holes are somewhere else."),
    ]))
    r = F["ranks"]
    lg = F["league"]["bat_mid"]
    ch.append(("Hole one: the middle overs", [
        ("batphase", f"Here is {place}'s batting, phase by phase. Powerplay: {ordw[r['bat_pp']['rank']]}. Death overs: {ordw[r['bat_death']['rank']]}. The middle overs: {ordw[r['bat_mid']['rank']]} of ten."),
        ("league", f"{num(r['bat_mid']['rr'])} an over, from seven to fifteen. Only {SPOKEN[lg[-1][1]]} were slower. {SPOKEN[lg[0][1]]}, at the top, made {rnd(lg[0][0])}."),
        ("water", "So who lost those runs? I compared every batting position with the same position at the other nine teams, ball for ball."),
        ("water", f"Number one: level. Number three: {rnd(P[3]['diff'])} runs ahead."),
        ("water", f"Four, five and six: {rnd(-engine)} runs behind, between them."),
        ("water", f"And number two: {rnd(-P[2]['diff'])} runs behind. That one position cost twice as much as those three together."),
        ("captain", f"Number two was the captain. Ruturaj Gaikwad made {C['seasons'][int(SEASON)]['runs']} runs from {C['seasons'][int(SEASON)]['balls']} balls. A strike rate of {rnd(C['seasons'][int(SEASON)]['sr'])}."),
        ("captain", f"Thirty batters faced two hundred balls or more in {SEASON}. His was the lowest strike rate of all thirty."),
        ("captain", f"This is not about class. In 2023 he scored at {rnd(C['seasons'][2023]['sr'])}. In 2024, at {rnd(C['seasons'][2024]['sr'])}. In {SEASON}: {rnd(C['seasons'][int(SEASON)]['sr'])}."),
        ("captain", f"And in the middle overs: {C['mid']['runs']} runs from {C['mid']['balls']} balls."),
        ("three", f"He was not alone there. Kartik Sharma, in his first season: {rnd(slow['Kartik Sharma']['sr'])}. Dewald Brevis, who scored at {rnd(sr(*brevis['y25']['mid']))} the year before: {rnd(slow['Dewald Brevis']['sr'])}."),
        ("three", f"Those three faced {Mi['slowBalls']} of {place}'s {Mi['balls']} balls in the middle overs, and scored at {rnd(Mi['slowSr'])}. Everyone else scored at {rnd(Mi['restSr'])}."),
        ("three", f"At {rnd(Mi['restSr'])}, {place} would have been {ordw[Mi['restRank']]} in the league through the middle overs."),
        ("two", "So this hole is two different problems."),
        ("two", f"The first is tempo at the top. No auction fixes that. It is a decision about roles, and the fast scorers are already in the squad: Mhatre at {rnd(mhatre['y26']['sr'])}, Urvil Patel at {rnd(urvil['y26']['sr'])}."),
        ("two", "The second is the engine room: numbers four to six. That one can be bought."),
        ("living", f"{place} have already tried. They traded for Liam Livingstone. But in his last two IPL seasons he has {liv2[0]} runs from {liv2[1]} balls. In the middle overs: {livm[0]} from {livm[1]}."),
        ("living", "He may come good. He is not a plan. Hole one: a proven middle-overs hitter."),
    ]))
    ch.append(("Hole two: the new ball", [
        ("bowlphase", f"Now the bowling. On economy it looks healthy: {ordw[r['bowl_pp']['rank']]} in the powerplay, {ordw[r['bowl_mid']['rank']]} in the middle, {ordw[r['bowl_death']['rank']]} at the death."),
        ("ppw", f"But the new ball has two jobs, and {place} only did one of them. {N['wkts']} powerplay wickets in fourteen games. Only {' and '.join(SPOKEN[c] for c in N['fewer'])} took fewer."),
        ("ppw", f"A wicket every {rnd(N['perWkt'])} balls. The champions, {SPOKEN[N['champion']]}, took one every {rnd(N['champPerWkt'])}."),
        ("ppo", "And now look at who bowled those powerplay overs."),
        ("ppo", f"{rnd(ov(N['leftBalls']))} of the {rnd(ov(N['allBalls']))} have left. Khaleel Ahmed, traded to {SPOKEN[gone['to']]}. Spencer Johnson and Matt Henry, released."),
        ("ppo", f"Khaleel was the tightest of the regular new-ball bowlers: {num(6 * gone['y26'][1] / gone['y26'][0])} an over."),
        ("ppo", "Jack Edwards came the other way in that trade. He has not yet played an IPL match."),
        ("ppo", "Hole two: a new-ball bowler who takes wickets."),
    ]))
    ch.append((f"What {rnd(Mo['purse'])} crore buys", [
        ("money", f"Now the money. {rnd(Mo['purse'])} crore. {words[len(Mo['richer'])].capitalize()} teams have more."),
        ("money", f"At the last auction, the five biggest buys averaged {rnd(war)} crore. That is the price of a bidding war."),
        ("money", f"{place} can win one. Then {rnd(Mo['rest'])} crore is left for {words[Mo['slots'] - 1]} places."),
        ("money", f"But they do not have to fill all {words[Mo['slots']]}. They have kept {Mo['kept']} players, and a squad needs {Mo['min']}."),
        ("squeeze", f"And there is a squeeze. {words[len(Q['overseas'])].capitalize()} overseas players are already in the squad, and only {words[Q['xi']]} can play."),
        ("squeeze", f"And {place}'s spin is overseas. Noor Ahmad and Akeal Hosein bowled {rnd(ov(spin_top))} of their {rnd(ov(Q['spinAll']))} overs of spin."),
        ("squeeze", "So an overseas buy would be the seventh man for four seats. Both of my Plan As are Indian."),
    ]))
    y1 = a1["y26"]["mid"]
    fee = lambda v: num(v, 2) if (v * 100) % 10 else num(v, 1)
    half = lambda v: f"{int(v)} and a half" if abs(v - int(v) - 0.5) < 0.06 else num(v, 1)
    kh = (gone["balls"], gone["wkts"], 6 * gone["runs"] / gone["balls"])
    ca = (a2["d"]["balls"], a2["d"]["wkts"], a2["d"]["econ"])
    ch.append(("The plan", [
        ("plan1", f"Hole one, the middle overs. Plan A: {a1['name']}."),
        ("plan1", f"Left-handed. In the last two seasons he has scored at {rnd(a1['d']['sr'])} in the middle overs. In {SEASON} alone: {rnd(sr(*y1))}."),
        ("plan1", f"His base price is {rnd(a1['base'] * 100)} lakh. He earned {fee(a1['last']['price'])} crore at {SPOKEN[a1['last']['team']]} last season."),
        ("plan1", f"The catch: he averages {rnd(a1['d']['avg'])} there. He gets out. And two richer teams want him. {' and '.join(SPOKEN[c] for c in A1['rivals'][:2])} both need a captain, and he has led Kolkata before."),
        ("plan1", f"If he goes: {b1['name']}, then {c1['name']}. Both are overseas, so both run into the squeeze."),
        ("plan2", f"Hole two, the new ball. Plan A: {a2['name']}."),
        ("plan2", f"He played {a2['games'][code]} games for {place}. In the last two seasons, for {SPOKEN[a2['last']['team']]}: {rnd(ov(ca[0]))} powerplay overs, {ca[1]} wickets, {num(ca[2])} an over."),
        ("plan2", f"Now look at what {place} gave away. Khaleel, in the same two seasons: {rnd(ov(kh[0]))} powerplay overs, {kh[1]} wickets, {num(kh[2])} an over. Almost the same bowler."),
        ("plan2", f"The catch: he is a new-ball bowler only. At the death he goes at almost {rnd(6 * a2['death'][1] / a2['death'][0])}. And {' and '.join(SPOKEN[c] for c in A2['rivals'][:2])} need the same thing."),
        ("plan2", f"If he goes: {b2['name']}, then {c2['name']}."),
        ("bill", f"Here is why this plan works. At last season's fees, {last_name(a1['name'])} and {last_name(a2['name'])} cost {half(F['bill']['sum'])} crore together. Less than one bidding war."),
        ("bill", f"That leaves more than {int(F['bill']['left'])} crore for the last {words[F['bill']['places']]} places."),
    ]))
    tk = {x["name"]: x for x in F["talk"]}
    ch.append(("In the talk", [
        ("talk", f"Two names you will hear on auction day. Ben Stokes: {words[tk['Ben Stokes']['m']]} IPL games since 2021, and {place} do not need a captain."),
        ("talk", f"Matheesha Pathirana: a death bowler. {place}'s death bowling was {ordw[tk['Matheesha Pathirana']['rank']]}. It is not the hole."),
    ]))
    xi = [x["name"] for x in F["xi"]]
    ch.append(("The eleven", [
        ("xi", "So here is my eleven for 2027."),
        ("xi", f"Samson and Gaikwad open. Whether the captain bats at {rnd(C['seasons'][int(SEASON)]['sr'])} or at {rnd(C['seasons'][2024]['sr'])} is the {rnd(-P[2]['diff'])}-run question."),
        ("xi", f"Mhatre at three. {last_name(xi[3])} at four. Dube at five. Brevis at six."),
        ("xi", "Overton, Hosein and Noor Ahmad."),
        ("xi", f"{last_name(xi[9])} and Kamboj with the new ball."),
        ("xi", f"And {F['impact'][0]} or {F['impact'][1]} as the Impact Player."),
        ("xi", f"Four overseas players. Two buys. And {int(F['bill']['left'])} crore still in the bank."),
    ]))
    ch.append(("Your call", [
        ("close", "That is the plan the numbers give me. Two buys, and one hard conversation about tempo."),
        ("close", "What would you do with number two? Tell me in the comments."),
        ("close", "The auction is on Wednesday. The free Overlytix app tracks every sale live, and I will check this plan against what Chennai actually do."),
        ("close", "All ten teams are in the app. The link is on the channel page."),
    ]))
    # what the screen says while each line is spoken: kicker | headline (*amber*) | small line
    cy = C["seasons"]
    caps = [
        f"IPL {AUCTION} auction · Goa · 16 Dec|*₹{rnd(Mo['purse'])} crore.* {words[Mo['slots']].capitalize()} places.|", f"|{words[Mo['slots']].capitalize()} to buy. *Two* that matter.|", "|The biggest problem is *not for sale*.|",
        f"Every ball of IPL {SEASON}|The whole plan, *worked out*.|",
        f"The season|{words[S['won']].capitalize()} wins. {words[S['lost']].capitalize()} defeats. *{ordw[S['pos']].capitalize()}.*|", "The start|Three defeats *to begin*.|", "The middle|*Six wins* in eight.|",
        f"The finish|Three defeats *to end*.|{nd[0]['runs']} and {nd[1]['runs']} not defended", f"The table|*{words[S['winsShort']].capitalize()} wins* short.|Fourth place: {S['fourthPts']} points · {place}: {S['pts']}",
        f"Since the {S['lastTitle']} title|*{words[len(S['noPlayoffs'])].capitalize()} seasons*, no playoffs.|",
        f"What worked|Samson: *{samson['y26']['runs']} runs*.|", "What worked|The fastest *number three*.|", f"What worked|*{ordw[r['bowl_mid']['rank']].capitalize()} best* in the middle overs.|",
        "The big name|Dhoni has *retired*.|", "The big name|On the field, *no*.|", "The big name|The holes are *somewhere else*.|",
        f"Batting · IPL {SEASON}|The middle overs: *{M.ordinal(r['bat_mid']['rank'])} of 10*.|", f"Overs 7 to 15 · runs an over|*{num(r['bat_mid']['rr'])} an over.* Only {SPOKEN[lg[-1][1]]} were slower.|",
        "Runs against the other nine teams|Who *lost* the runs?|Each batting position, from the same number of balls", f"Runs against the other nine teams|Number three: *{rnd(P[3]['diff'])} ahead*.|",
        f"Runs against the other nine teams|Four, five, six: *{rnd(-engine)} behind*.|", f"Runs against the other nine teams|Number two: *{rnd(-P[2]['diff'])} behind*.|",
        f"Number two · IPL {SEASON}|*{cy[int(SEASON)]['runs']} runs*, {cy[int(SEASON)]['balls']} balls.|", f"200 balls or more · {len(F['twoHundred'])} batters|The *lowest strike rate* of all {len(F['twoHundred'])}.|",
        f"His strike rate by season|{rnd(cy[2023]['sr'])}. {rnd(cy[2024]['sr'])}. *{rnd(cy[int(SEASON)]['sr'])}.*|", f"Overs 7 to 15|*{C['mid']['runs']} runs* from {C['mid']['balls']} balls.|",
        "The middle overs|He was *not alone*.|", f"The middle overs|{Mi['slowBalls']} balls at *{rnd(Mi['slowSr'])}*. The rest: *{rnd(Mi['restSr'])}*.|", f"The middle overs|At {rnd(Mi['restSr'])}: *{ordw[Mi['restRank']]}* in the league.|",
        "Hole one|*Two* different problems.|", "Problem one|Tempo at the top: *not for sale*.|", "Problem two|The engine room: *can be bought*.|",
        f"Already tried|Livingstone: *{liv2[0]} runs*, {liv2[1]} balls.|His last two IPL seasons", "Hole one|A *proven* middle-overs hitter.|",
        f"Bowling · IPL {SEASON}|On economy: *healthy*.|", f"Powerplay wickets|*{N['wkts']} wickets* in 14 games.|", f"Balls per powerplay wicket|One every *{rnd(N['perWkt'])} balls*.|",
        f"Who bowled the powerplay|*{rnd(ov(N['allBalls']))} overs.*|", f"Who bowled the powerplay|*{rnd(ov(N['leftBalls']))} of {rnd(ov(N['allBalls']))}* have left.|",
        f"Who bowled the powerplay|Khaleel: *{num(6 * gone['y26'][1] / gone['y26'][0])} an over*.|The tightest of the {words[len(N['regular'])]} who bowled ten overs or more", "Came the other way|Edwards: *no IPL match* yet.|", "Hole two|A new-ball bowler who *takes wickets*.|",
        f"The purse|*₹{num(Mo['purse'], 2)} crore.* {words[len(Mo['richer'])].capitalize()} teams have more.|", f"The price of a bidding war|*₹{rnd(war)} crore.*|The average of the five biggest buys at the last auction",
        f"The purse|One war. Then *₹{rnd(Mo['rest'])} crore* for {words[Mo['slots'] - 1]}.|", f"The room|{Mo['kept']} kept. *{Mo['min']} is enough.*|They need not fill all {words[Mo['slots']]} places",
        f"The overseas squeeze|*{words[len(Q['overseas'])].capitalize()}* players. *{words[Q['xi']].capitalize()}* seats.|", f"Overs of spin in {SEASON}|*{rnd(ov(spin_top))} of {rnd(ov(Q['spinAll']))}* by Noor and Hosein.|Both overseas", "The overseas squeeze|Both Plan As are *Indian*.|",
        f"Hole one · middle-overs runs|Plan A: *{a1['name']}*.|", f"Plan A · overs 7 to 15|Strike rate *{rnd(a1['d']['sr'])}*. In {SEASON}: *{rnd(sr(*y1))}*.|", f"Plan A · the price|Base *₹{rnd(a1['base'] * 100)} lakh*. Last fee *₹{fee(a1['last']['price'])} crore*.|",
        f"Plan A · the catch|Averages *{rnd(a1['d']['avg'])}*. Two richer rivals.|", f"If he goes|*{last_name(b1['name'])}*, then *{last_name(c1['name'])}*.|Both overseas",
        f"Hole two · new-ball pace|Plan A: *{a2['name']}*.|", f"Plan A · the powerplay|{rnd(ov(ca[0]))} overs. *{ca[1]} wickets.* {num(ca[2])} an over.|", f"What {place} gave away|Almost *the same bowler*.|",
        "Plan A · the catch|New ball *only*.|", f"If he goes|*{last_name(b2['name'])}*, then *{last_name(c2['name'])}*.|",
        f"The bill, at last season's fees|*₹{num(F['bill']['sum'], 2)} crore* for both.|", f"The bill|*₹{num(F['bill']['left'], 1)} crore* left for {words[F['bill']['places']]} places.|",
        f"In the talk|Stokes: *{tk['Ben Stokes']['m']} IPL games* since 2021.|", "In the talk|Pathirana: *not the hole*.|",
        "The eleven|My eleven for *2027*.|", f"The eleven|The *{rnd(-P[2]['diff'])}-run* question.|", f"The eleven|{last_name(xi[3])} at *four*.|", "The eleven|Overton. Hosein. *Noor.*|",
        f"The eleven|*{last_name(xi[9])}* and Kamboj.|", "The eleven|The *Impact* Player.|", f"The eleven|Four overseas. *Two buys.* ₹{int(F['bill']['left'])} crore left.|",
        "The plan|Two buys. *One hard conversation.*|", "Your call|What would you do with *number two*?|Tell me in the comments", "16 December · live|Every sale, *live* in the app.|", "Overlytix|All ten teams. *Free.*|The link is on the channel page",
    ]
    beats, step = [], defaultdict(int)
    for ci, (title, lines) in enumerate(ch):
        for scene, line in lines:
            n = len(line.split())
            beats.append({"i": len(beats), "chapter": ci, "scene": scene, "step": step[scene], "say": line, "words": n,
                          "dur": round(max(MIN_BEAT, LEAD + n / WPS + TAIL), 2)})
            step[scene] += 1
    assert len(caps) == len(beats), (len(caps), len(beats))
    for b, c in zip(beats, caps):
        k, h, sub = c.split("|")
        b["cap"] = {"k": k, "h": h, "s": sub}
    return {"slug": f"auction-story-{code.lower()}-{AUCTION}", "code": code, "facts": F, "chapters": [c[0] for c in ch], "beats": beats}


def screens(F):
    """What each scene draws: display-ready values only, worked out in facts()."""
    code, T, ini = F["code"], M.teams(), M.initials
    S, Mi, C, N, Mo, Q, r = F["season"], F["middle"], F["captain"], F["newball"], F["money"], F["squeeze"], F["ranks"]
    P = {p["pos"]: p for p in F["positions"]}
    short = lambda n: n.split()[0] if n.split()[-1] in M.CALL_BY_FIRST and len(n.split()[0]) > 2 else n.split()[-1]
    ov = lambda b: f"{b // 6}" if b % 6 == 0 else f"{b // 6}.{b % 6}"
    pts = rows(SEASON, "Points")
    sc = {}
    sc["open"] = {"purse": M.cr(Mo["purse"]), "slots": Mo["slots"], "need": 2,
                  "parts": ["The season", "What worked", "Hole one", "Hole two", "The money", "The plan", "The eleven"]}
    sc["season"] = {"games": [{"opp": g["opp"], "won": g["won"], "mine": g["mine"], "theirs": g["theirs"], "home": g["home"]} for g in S["games"]],
                    "ladder": [{"pos": i + 1, "code": x["team"], "pts": int(x["pts"]), "w": int(x["w"])} for i, x in enumerate(pts) if i < 4 or x["team"] == code],
                    "years": [{"y": S["lastTitle"], "ok": True, "label": "Champions"}] + [{"y": y, "ok": False, "label": "No playoffs"} for y in S["noPlayoffs"]]}
    sam = F["players"]["Sanju Samson"]
    sc["worked"] = {"cards": [
        {"badge": ini("Sanju Samson"), "name": "Sanju Samson", "big": str(sam["y26"]["runs"]), "unit": "runs", "l1": f"Strike rate {sam['y26']['sr']:.0f}", "l2": f"{sam['pom']} Player of the Match awards"},
        {"badge": "3", "name": "Number three", "big": f"{P[3]['sr']:.0f}", "unit": "strike rate", "l1": " · ".join(P[3]["who"]), "l2": f"{M.ordinal(P[3]['rank'])} of 10 teams"},
        {"badge": "7–15", "name": "Middle-overs bowling", "big": f"{r['bowl_mid']['econ']:.2f}", "unit": "runs an over", "l1": f"{M.ordinal(r['bowl_mid']['rank'])} of 10 teams", "l2": f"Noor Ahmad: {F['noor']['wkts']} wickets"}]}
    big = M.spec_table(code)["big"]
    sc["dhoni"] = {"initials": big["initials"], "name": big["name"], "where": big["where"], "sub": big["sub"], "rows": big["rows"], "verdict": big["verdict"]}
    ph = lambda side, word: [{"phase": n, "value": f"{r[f'{side}_{k}'][word]:.2f}", "rank": r[f"{side}_{k}"]["rank"]} for k, n in (("pp", "Powerplay"), ("mid", "Middle overs"), ("death", "Death overs"))]
    sc["batphase"] = {"rows": ph("bat", "rr"), "hot": 1, "unit": "runs an over · rank of 10"}
    sc["bowlphase"] = {"rows": ph("bowl", "econ"), "hot": -1, "unit": "runs conceded an over · rank of 10"}
    sc["league"] = {"rows": [{"code": c, "v": v} for v, c in F["league"]["bat_mid"]], "unit": "runs an over, overs 7 to 15"}
    sc["water"] = {"rows": [{"pos": p["pos"], "diff": round(p["diff"]), "sr": round(p["sr"]), "who": " · ".join(short(n) for n in p["who"][:2]), "rank": p["rank"]} for p in F["positions"]]}
    y = C["seasons"]
    sc["captain"] = {"initials": ini(C["name"]), "name": C["name"], "runs": y[int(SEASON)]["runs"], "balls": y[int(SEASON)]["balls"], "sr": round(y[int(SEASON)]["sr"]),
                     "dots": [{"name": x["name"], "team": x["team"], "sr": round(x["sr"], 1)} for x in F["twoHundred"]],
                     "trend": [{"y": k, "sr": round(v["sr"]), "runs": v["runs"], "balls": v["balls"]} for k, v in sorted(y.items())],
                     "mid": [C["mid"]["runs"], C["mid"]["balls"], round(C["mid"]["sr"])]}
    b25 = F["players"]["Dewald Brevis"]["y25"]["mid"]
    notes = {"Kartik Sharma": "First IPL season", "Dewald Brevis": f"{sr(*b25):.0f} in {int(SEASON) - 1}", C["name"]: "Captain"}
    order = sorted(Mi["teamSr"].items(), key=lambda kv: -kv[1])
    ladder = [{"code": c, "sr": round(v)} for c, v in order if c != code]
    ladder.insert(Mi["restRank"] - 1, {"code": code, "sr": round(Mi["restSr"]), "me": True})
    sc["three"] = {"cards": [{"initials": ini(x["name"]), "name": x["name"], "sr": round(x["sr"]), "runs": x["runs"], "balls": x["balls"], "note": notes.get(x["name"], "")} for x in sorted(Mi["slow"], key=lambda x: (x["name"] != C["name"], -x["sr"]))],
                   "slowBalls": Mi["slowBalls"], "restBalls": Mi["restBalls"], "slowSr": round(Mi["slowSr"]), "restSr": round(Mi["restSr"]), "ladder": ladder[:6], "was": round(Mi["teamSr"][code]),
                   "wasRank": 1 + sum(1 for c, v in Mi["teamSr"].items() if v > Mi["teamSr"][code])}
    fast = [(n, F["players"][n]["y26"]["sr"]) for n in ("Ayush Mhatre", "Urvil Patel")]
    sc["two"] = {"fast": [{"initials": ini(n), "name": n, "sr": round(v)} for n, v in fast], "slow": {"initials": ini(C["name"]), "name": C["name"], "sr": round(y[int(SEASON)]["sr"])},
                 "engine": [{"pos": p, "sr": round(P[p]["sr"]), "rank": P[p]["rank"], "diff": round(P[p]["diff"])} for p in (4, 5, 6)]}
    lv = F["players"]["Liam Livingstone"]
    l2 = (lv["y26"]["runs"] + lv["y25"]["runs"], lv["y26"]["balls"] + lv["y25"]["balls"]); lm = (lv["y26"]["mid"][0] + lv["y25"]["mid"][0], lv["y26"]["mid"][1] + lv["y25"]["mid"][1])
    sc["living"] = {"initials": ini("Liam Livingstone"), "name": "Liam Livingstone", "from": f"Traded in from {T[lv['y26']['team']]['name']}",
                    "rows": [["Last two IPL seasons", f"{l2[0]} runs · {l2[1]} balls"], ["Strike rate", f"{sr(*l2):.0f}"], ["Overs 7 to 15", f"{lm[0]} runs · {lm[1]} balls"], ["Games", str(lv["y26"]["m"] + lv["y25"]["m"])]],
                    "hole": "A proven middle-overs hitter"}
    sc["ppw"] = {"rows": [{"code": c, "v": w} for c, w in sorted(N["byTeam"].items(), key=lambda kv: (-kv[1], kv[0] == code))], "unit": f"wickets in overs 1 to 6 · {N['leagueGames']} league games each",
                 "per": {"me": round(N["perWkt"]), "best": round(N["champPerWkt"]), "bestCode": N["champion"]}}
    g = N["gone"]
    sc["ppo"] = {"rows": [{"name": x["name"], "overs": ov(x["balls"]), "balls": x["balls"], "econ": f"{6 * x['runs'] / x['balls']:.1f}", "wkts": x["wkts"], "left": x["left"], "regular": x["balls"] >= REGULAR_PP} for x in N["bowlers"]],
                 "left": round(N["leftBalls"] / 6), "all": round(N["allBalls"] / 6), "tight": g["name"],
                 "came": {"initials": ini("Jack Edwards"), "name": "Jack Edwards", "line": "No IPL match yet", "from": f"From {SPOKEN[F['came'][0]['price'][2]]}, in the same trade"}, "hole": "A new-ball bowler who takes wickets"}
    sc["money"] = {"rows": [{"code": c, "v": v} for v, c in Mo["purses"]], "purse": Mo["purse"], "war": round(Mo["war"], 1), "rest": round(Mo["rest"], 1), "slots": Mo["slots"], "kept": Mo["kept"], "min": Mo["min"],
                   "max": W_squad_max(), "note": Mo["note"]}
    spin = sorted(Q["spin"].items(), key=lambda kv: -kv[1])
    sc["squeeze"] = {"players": [{"initials": ini(n), "name": short(n), "spin": n in Q["spin"]} for n in Q["overseas"]], "seats": Q["xi"],
                     "spin": [{"name": n, "overs": ov(b), "balls": b, "overseas": n in Q["spinOverseas"]} for n, b in spin],
                     "share": [round(sum(v for v, _ in Q["spinTop"]) / 6), round(Q["spinAll"] / 6)]}
    def card(pl, facts):
        return {"initials": ini(pl["name"]), "name": pl["name"], "overseas": pl["overseas"], "base": M.cr(pl["base"]), "last": M.cr(pl["last"]["price"]) if pl["last"] else "", "lastTeam": pl["last"]["team"] if pl["last"] else "",
                "facts": facts}
    A1, A2 = F["plans"]["bat_mid"], F["plans"]["bowl_pp"]
    a1, a2 = A1["plan"][0], A2["plan"][0]
    hand = lambda pl: {"L": "Left-hand bat", "R": "Right-hand bat"}.get(pl["hand"], "")
    sc["plan1"] = {"need": A1["need"], "a": card(a1, [f"Strike rate {a1['d']['sr']:.0f} in overs 7 to 15, last two seasons", f"{sr(*a1['y26']['mid']):.0f} there in {SEASON}"]),
                   "style": hand(a1), "catch": [f"Averages {a1['d']['avg']:.0f} in the middle overs", "Two richer teams want him"], "rivals": A1["rivals"][:2], "rivalWhy": "Both need a captain",
                   "bc": [{"tag": "Plan B", **card(A1["plan"][1], [f"Strike rate {A1['plan'][1]['d']['sr']:.0f} in overs 7 to 15"])}, {"tag": "Plan C", **card(A1["plan"][2], [f"Strike rate {A1['plan'][2]['d']['sr']:.0f} in overs 7 to 15"])}]}
    kh = (g["balls"], g["wkts"], 6 * g["runs"] / g["balls"])
    sc["plan2"] = {"need": A2["need"], "a": card(a2, [f"{a2['d']['balls'] // 6} powerplay overs in 2025–26", f"{a2['d']['wkts']} wickets there", f"Economy {a2['d']['econ']:.1f}"]),
                   "style": f"{a2['games'][code]} games for {code}", "catch": [f"Death overs: {6 * a2['death'][1] / a2['death'][0]:.1f} an over", "A new-ball bowler only"], "rivals": A2["rivals"][:2], "rivalWhy": "Same need",
                   "cmp": [{"name": g["name"], "initials": ini(g["name"]), "tag": f"Traded to {g['to']}", "overs": kh[0] // 6, "wkts": kh[1], "econ": f"{kh[2]:.1f}"},
                           {"name": a2["name"], "initials": ini(a2["name"]), "tag": "In the auction", "overs": a2["d"]["balls"] // 6, "wkts": a2["d"]["wkts"], "econ": f"{a2['d']['econ']:.1f}"}],
                   "bc": [{"tag": "Plan B", **card(A2["plan"][1], [f"{A2['plan'][1]['d']['wkts']} powerplay wickets, economy {A2['plan'][1]['d']['econ']:.1f}"])},
                          {"tag": "Plan C", **card(A2["plan"][2], [f"{A2['plan'][2]['d']['wkts']} powerplay wickets, economy {A2['plan'][2]['d']['econ']:.1f}"])}]}
    sc["bill"] = {"items": [{"name": short(a1["name"]), "fee": a1["last"]["price"]}, {"name": short(a2["name"]), "fee": a2["last"]["price"]}], "sum": round(F["bill"]["sum"], 2), "war": round(Mo["war"], 1),
                  "left": round(F["bill"]["left"], 1), "places": F["bill"]["places"], "purse": Mo["purse"]}
    tk = {x["name"]: x for x in F["talk"]}
    sc["talk"] = {"cards": [{"initials": ini("Ben Stokes"), "name": "Ben Stokes", "fact": f"{tk['Ben Stokes']['m']} IPL games since 2021", "read": "Chennai do not need a captain"},
                            {"initials": ini("Matheesha Pathirana"), "name": "Matheesha Pathirana", "fact": "A death bowler", "read": f"Chennai's death bowling was {M.ordinal(tk['Matheesha Pathirana']['rank'])} of 10: not the hole"}]}
    role = {"bat": "Batter", "wk": "Keeper-batter", "ar": "All-rounder", "bowl": "Bowler"}
    sc["xi"] = {"rows": [{"n": i + 1, "name": x["name"], "initials": ini(x["name"]), "role": role[x["role"]] + (" · captain" if x["name"] == C["name"] else ""), "overseas": x["overseas"], "new": x["new"]} for i, x in enumerate(F["xi"])],
                "impact": [{"name": n, "initials": ini(n)} for n in F["impact"]], "left": f"₹{int(F['bill']['left'])} cr left", "q": f"−{-round(P[2]['diff'])}"}
    sc["close"] = {"options": ["Gaikwad opens, and bats faster", "Mhatre opens with Samson", "Urvil Patel opens with Samson"], "live": "Every sale. Every purse. As it happens.", "app": "Live auction tracker · 16 December", "cta": "All 10 teams: every purse, squad and plan", "cta2": "Free app · link on our channel page"}
    return sc


def W_squad_max():
    return M.J(f"data/auction/{AUCTION}.json")["rules"]["squadMax"]


def spec(code="CSK"):
    st = story(code)
    F = st["facts"]
    T = M.teams()[code]
    return {"slug": st["slug"], "page": "story.html", "team": {"code": code, "name": T["name"], "color": T["color"], "shown": M.shown(T["color"]), "emblem": code.lower(), "place": SPOKEN[code]},
            "sub": f"IPL {AUCTION} auction · Goa · 16 Dec", "chapters": st["chapters"], "beats": [{k: b[k] for k in ("i", "chapter", "scene", "step", "dur", "cap")} for b in st["beats"]],
            "screens": screens(F), "note": f"Squads, purses and the auction list: official IPL releases. Numbers: IPL ball-by-ball records (Cricsheet). {M.NOTE}"}


def script_text(st):
    out, ci = [], -1
    for b in st["beats"]:
        if b["chapter"] != ci:
            ci = b["chapter"]
            out.append(f"\n## {ci + 1}. {st['chapters'][ci]}")
        out.append(f"{b['i'] + 1}. {b['say']}")
    return "\n".join(out).strip()


# ---------------------------------------------------------------------------------------------------------------------
# rendering: each beat is filmed while it moves, then its last frame is held. Fitting the owner's voice later only
# changes the holds, so nothing is filmed twice.
# ---------------------------------------------------------------------------------------------------------------------
ENC = ["-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-r", str(FPS), "-an"]


def parts_dir(slug):
    d = os.path.join(M.OUT, ".story", slug)
    os.makedirs(d, exist_ok=True)
    return d


def open_page(pw, base, sp):
    b = pw.chromium.launch(executable_path=M.CHROME, args=["--no-sandbox"]) if M.CHROME else pw.chromium.launch()
    ctx = b.new_context(viewport={"width": W_, "height": H_}, device_scale_factor=1)
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.add_init_script("window.SPEC = " + json.dumps(sp))
    page.goto(f"{base}/scripts/video/story.html", wait_until="load")
    page.evaluate("window.READY")
    if errs:
        raise RuntimeError("story.html: " + "; ".join(errs))
    return b, page


def settle(pw, base, sp):
    """No beat may be shorter than its own build-up: read each beat's build-up from the page and stretch where needed."""
    b, page = open_page(pw, base, sp)
    anim = [x["anim"] for x in page.evaluate("window.BEATS.map(function(b){ return {anim: b.anim}; })")]
    b.close()
    for beat, a in zip(sp["beats"], anim):
        beat["anim"] = round(a, 3)
        beat["dur"] = round(max(beat["dur"], a + 0.2), 2)
    return sp


def film(sp, first, last, log=None):
    """Beats first..last-1: the moving part of each as anim-NN.mp4 and its last frame as hold-NN.jpg."""
    from playwright.sync_api import sync_playwright
    d = parts_dir(sp["slug"])
    srv = M.serve(); base = f"http://127.0.0.1:{srv.server_address[1]}"
    with sync_playwright() as pw:
        b, page = open_page(pw, base, sp)
        starts, t = [], 0.0
        for beat in sp["beats"]:
            starts.append(t); t += beat["dur"]
        for i in range(first, last):
            beat = sp["beats"][i]
            n = max(2, int(round(beat["anim"] * FPS)))
            part = os.path.join(d, f"anim-{i:03d}.part.mp4")
            ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-"] + ENC + [part], stdin=subprocess.PIPE)
            shot = b""
            for f in range(n):
                page.evaluate("window.render(%f)" % (starts[i] + f / FPS))
                shot = page.screenshot(type="jpeg", quality=92)
                ff.stdin.write(shot)
            ff.stdin.close()
            if ff.wait() != 0:
                raise RuntimeError(f"ffmpeg failed on beat {i}")
            os.replace(part, os.path.join(d, f"anim-{i:03d}.mp4"))
            open(os.path.join(d, f"hold-{i:03d}.jpg"), "wb").write(shot)                   # the held picture is the last filmed frame, byte for byte
            if log:
                print(f"beat {i + 1}/{len(sp['beats'])} {beat['scene']} {n} frames", file=log, flush=True)
        b.close()
    srv.shutdown()


def assemble(sp, durs, mp4, audio=None):
    """Join every beat (its build-up, then its last frame held to the length asked) into one video; add the voice if given."""
    d = parts_dir(sp["slug"])
    listing = []
    for i, beat in enumerate(sp["beats"]):
        n = max(2, int(round(beat["anim"] * FPS)))
        hold = max(1, int(round(durs[i] * FPS)) - n)
        hp = os.path.join(d, f"hold-{i:03d}.part.mp4")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", os.path.join(d, f"hold-{i:03d}.jpg"),
                        "-vf", f"format=yuv420p,loop=-1:1,trim=end_frame={hold}"] + ENC + [hp], check=True)
        os.replace(hp, os.path.join(d, f"hold-{i:03d}.mp4"))
        listing += [f"file 'anim-{i:03d}.mp4'", f"file 'hold-{i:03d}.mp4'"]
    lst = os.path.join(d, "beats.txt")
    open(lst, "w").write("\n".join(listing) + "\n")
    tmp = mp4[:-4] + ".part.mp4"
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst]
    if audio:
        cmd += ["-i", audio, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest"]
    else:
        cmd += ["-c", "copy"]
    subprocess.run(cmd + ["-movflags", "+faststart", tmp], check=True)
    os.replace(tmp, mp4)
    return sum(max(2, int(round(b["anim"] * FPS))) + max(1, int(round(durs[i] * FPS)) - max(2, int(round(b["anim"] * FPS)))) for i, b in enumerate(sp["beats"])) / FPS


def settled_spec(code):
    from playwright.sync_api import sync_playwright
    sp = spec(code)
    srv = M.serve(); base = f"http://127.0.0.1:{srv.server_address[1]}"
    with sync_playwright() as pw:
        sp = settle(pw, base, sp)
    srv.shutdown()
    return sp


def preview(code, beats, out):
    """The last frame of the beats asked for, as one sheet."""
    from playwright.sync_api import sync_playwright
    from PIL import Image
    import io
    sp = settled_spec(code)
    srv = M.serve(); base = f"http://127.0.0.1:{srv.server_address[1]}"
    shots = []
    with sync_playwright() as pw:
        b, page = open_page(pw, base, sp)
        starts, t = [], 0.0
        for beat in sp["beats"]:
            starts.append(t); t += beat["dur"]
        for i in sorted(beats):
            page.evaluate("window.render(%f)" % (starts[i] + sp["beats"][i]["dur"] - 0.001))
            shots.append(Image.open(io.BytesIO(page.screenshot(type="jpeg", quality=90))))
        b.close()
    srv.shutdown()
    cols = 2 if len(shots) > 1 else 1
    w, h = 960, 540
    sheet = Image.new("RGB", (cols * w, -(-len(shots) // cols) * h), "#000")
    for k, im in enumerate(shots):
        sheet.paste(im.resize((w, h)), (k % cols * w, k // cols * h))
    sheet.save(out, quality=88)
    return sp


APP_URL = "https://prashobhpaul.github.io/OverlytiX/"
YT = {"CSK": {"title": "CSK's IPL 2027 Auction Plan: 2 Buys and a 154-Run Problem Not For Sale",
              "tags": ["csk auction 2027", "csk ipl 2027", "ipl auction 2027", "csk playing 11 2027", "chennai super kings", "ipl 2027 auction", "csk auction strategy",
                       "ipl mini auction 2027", "nitish rana", "deepak chahar", "ruturaj gaikwad", "sanju samson csk", "csk retained players 2027", "cricket analytics", "overlytix"]}}


def upload_text(st, durs):
    """Title, description (with chapter times from the lengths given) and tags for YouTube, as one block of text."""
    F, code = st["facts"], st["code"]
    Mo, A1, A2 = F["money"], F["plans"]["bat_mid"]["plan"], F["plans"]["bowl_pp"]["plan"]
    if len(YT[code]["title"]) > 100:
        raise SystemExit("YouTube titles stop at 100 characters")
    t, marks, seen = 0.0, [], set()
    for b, d in zip(st["beats"], durs):
        if b["chapter"] not in seen:
            seen.add(b["chapter"])
            marks.append(f"{int(t) // 60:02d}:{int(t) % 60:02d} {st['chapters'][b['chapter']]}")
        t += d
    words = {2: "two", 6: "six"}
    lines = [YT[code]["title"], "",
             f"{F['name']} go into the IPL {AUCTION} auction (16 December, Goa) with ₹{num(Mo['purse'], 2)} crore and {words.get(Mo['slots'], Mo['slots'])} places. "
             f"The numbers say they need two buys, and that their biggest problem cannot be bought.", "",
             f"Every number is worked out from the ball-by-ball record of IPL {SEASON}.", ""] + marks + ["",
             f"The plan: {A1[0]['name']} for the middle overs, {A2[0]['name']} for the new ball. If they go: {last_name(A1[1]['name'])} or {last_name(A1[2]['name'])}; {last_name(A2[1]['name'])} or {last_name(A2[2]['name'])}.", "",
             f"All ten teams' purses, squads and plans, and every sale on auction day, are in the free Overlytix app: {APP_URL}", "",
             f"Squads, purses and the auction list: official IPL releases. Numbers: IPL ball-by-ball records (Cricsheet). {M.NOTE} Players are named to identify them; no official logos, photographs or footage are used.", "",
             "#IPLAuction #CSK #IPL2027", "", "Tags: " + ", ".join(YT[code]["tags"])]
    return "\n".join(lines)


def voice(code, clips, check=False):
    """The owner's voice on the long video. He reads one clip for each chapter (long1 ... long11), with a pause between
    lines. Every beat becomes as long as its line, never shorter than its build-up; what was filmed is used again, so
    only the still part of each beat changes length. `clips` are the audio files; the number in each name is its chapter."""
    import array, re, wave
    import add_voice as V
    st = story(code)
    d = parts_dir(st["slug"])
    try:
        sp = json.load(open(os.path.join(d, "spec.json"), encoding="utf-8"))
    except FileNotFoundError:
        raise SystemExit("Render the silent cut first: python scripts/video/longform.py")
    same = lambda bs: [(b["scene"], b["step"], b["cap"]) for b in bs]
    if same(sp["beats"]) != same(st["beats"]) or sp["screens"] != json.loads(json.dumps(screens(st["facts"]))):
        raise SystemExit("The story has changed since the silent cut was filmed: render it again first.")
    by_ch = defaultdict(list)
    for b in st["beats"]:
        by_ch[b["chapter"]].append(b)
    number = lambda path: int(re.findall(r"\d+", os.path.basename(path))[-1])
    clips = sorted(clips, key=number)
    if [number(c) for c in clips] != list(range(1, len(st["chapters"]) + 1)):
        raise SystemExit(f"Need one clip for each of the {len(st['chapters'])} chapters, numbered 1 to {len(st['chapters'])}; got {[os.path.basename(c) for c in clips]}")
    tmp = tempfile.mkdtemp(prefix="longvoice-")
    durs, pieces, t, warned = [], [], 0.0, 0
    for ci, src in enumerate(clips):
        wav = os.path.join(tmp, f"chapter{ci + 1}.wav")
        V.clean(src, wav)
        lines, warn, total = V.find_lines(wav, len(by_ch[ci]))
        print(f"{ci + 1}. {st['chapters'][ci]}: {len(lines)} lines found in {total:.1f}s")
        for b, (a, e) in zip(by_ch[ci], lines):
            need = V.LEAD + (e - a) + V.PAD_IN + V.PAD_OUT + V.TAIL
            dur = round(max(need, sp["beats"][b["i"]]["anim"] + 0.15) * FPS) / FPS             # whole frames
            wps = b["words"] / max(0.1, e - a)
            odd = "" if 1.5 <= wps <= 4.8 else "   <-- check: an odd pace for this line, the split may be wrong"
            warned += bool(odd)
            print(f"  {b['i'] + 1:2d} {e - a:5.2f}s said -> {dur:5.2f}s ({wps:.1f} words/s)  {b['say'][:70]}{odd}")
            pieces.append((wav, a, e, t + V.LEAD)); durs.append(dur); t += dur
        if warn:
            warned += 1
            print("  WARNING: " + warn)
    durs[-1] += V.END_TAIL; t += V.END_TAIL
    print(f"total {t / 60:.2f} minutes (the silent cut was {sum(b['dur'] for b in sp['beats']) / 60:.2f}); {warned} thing(s) to check")
    if check:
        return None
    track = array.array("h", bytes(2 * int(round(t * V.RATE))))
    fade, loaded = int(0.012 * V.RATE), {}
    for wav, a, e, at in pieces:
        if wav not in loaded:
            with wave.open(wav) as w:
                loaded[wav] = array.array("h"); loaded[wav].frombytes(w.readframes(w.getnframes()))
        pcm = loaded[wav]
        piece = pcm[max(0, int((a - V.PAD_IN) * V.RATE)):min(len(pcm), int((e + V.PAD_OUT) * V.RATE))]
        for j in range(min(fade, len(piece))):                       # short fades, so the cuts do not click
            piece[j] = int(piece[j] * j / fade); piece[-1 - j] = int(piece[-1 - j] * j / fade)
        o = int(at * V.RATE)
        track[o:o + len(piece)] = piece[:max(0, len(track) - o)]
    wavout = os.path.join(tmp, "voice.wav")
    with wave.open(wavout, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(V.RATE); w.writeframes(track.tobytes())
    out = os.path.join(M.OUT, sp["slug"] + ".voice.mp4")
    secs = assemble(sp, durs, out, audio=wavout)
    print(f"-> {out} ({secs / 60:.2f} minutes, {os.path.getsize(out) / 1e6:.1f} MB)")
    open(out[:-4] + ".upload.txt", "w", encoding="utf-8").write(upload_text(st, durs))          # chapter times follow his voice
    return out, [round(x, 2) for x in durs]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", default="CSK")
    ap.add_argument("--script", action="store_true")
    ap.add_argument("--frames", default="", help="beat numbers (from 1), e.g. 1,2,22: their last frames into --out")
    ap.add_argument("--out", default="/tmp/story.jpg")
    ap.add_argument("--part", default="", help="film beats a:b only (used by the two render lanes)")
    ap.add_argument("--scenes", default="", help="film these scenes again (e.g. money,ppo) and join the video again")
    ap.add_argument("--voice", nargs="+", help="the owner's chapter clips (long1 ... long11): put his voice on the filmed video")
    ap.add_argument("--check", action="store_true", help="with --voice: only report the lines found in the clips")
    ap.add_argument("--upload", action="store_true", help="print the YouTube title, description and tags (chapter times of the silent cut)")
    a = ap.parse_args()
    if a.voice:
        voice(a.team, a.voice, a.check)
    elif a.upload:
        st = story(a.team)
        print(upload_text(st, [b["dur"] for b in st["beats"]]))
    elif a.script:
        st = story(a.team)
        print(script_text(st))
        print(f"\n{len(st['beats'])} lines, {sum(b['words'] for b in st['beats'])} words, about {sum(b['dur'] for b in st['beats']) / 60:.1f} minutes at {WPS} words a second")
    elif a.frames:
        preview(a.team, [int(x) - 1 for x in a.frames.split(",")], a.out)
        print(a.out)
    elif a.scenes:
        sp = settled_spec(a.team)
        json.dump(sp, open(os.path.join(parts_dir(sp["slug"]), "spec.json"), "w"), ensure_ascii=False)
        for scene in a.scenes.split(","):
            idx = [i for i, b in enumerate(sp["beats"]) if b["scene"] == scene]
            if not idx:
                raise SystemExit(f"no scene called {scene}")
            film(sp, idx[0], idx[-1] + 1, log=sys.stderr)                # a scene's beats are in a row, and it is filmed from its start
        mp4 = os.path.join(M.OUT, sp["slug"] + ".mp4")
        secs = assemble(sp, [b["dur"] for b in sp["beats"]], mp4)
        print(f"{sp['slug']}: {secs:.1f}s, {os.path.getsize(mp4) / 1e6:.1f} MB")
    else:
        sp = settled_spec(a.team)
        d = parts_dir(sp["slug"])
        json.dump(sp, open(os.path.join(d, "spec.json"), "w"), ensure_ascii=False)
        n = len(sp["beats"])
        if a.part:
            x, y = (int(v) for v in a.part.split(":"))
            film(sp, x, y, log=sys.stderr)
        else:
            half = min((i for i, b in enumerate(sp["beats"]) if b["step"] == 0), key=lambda i: abs(i - n // 2))   # a lane starts with a scene
            lanes = [subprocess.Popen([sys.executable, os.path.abspath(__file__), "--team", a.team, "--part", f"{x}:{y}"]) for x, y in ((0, half), (half, n))]
            if any(p.wait() for p in lanes):
                raise SystemExit("a render lane failed")
            mp4 = os.path.join(M.OUT, sp["slug"] + ".mp4")
            secs = assemble(sp, [b["dur"] for b in sp["beats"]], mp4)
            print(f"{sp['slug']}: {secs:.1f}s, {os.path.getsize(mp4) / 1e6:.1f} MB")
