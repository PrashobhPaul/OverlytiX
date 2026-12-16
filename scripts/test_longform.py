#!/usr/bin/env python3
"""Checks on the long auction video (scripts/video/longform.py): its numbers, worked out a second way from the data
files, and the words in the script that no formula writes (no rendering).

    python scripts/test_longform.py
"""
import csv, datetime, itertools, os, re, sys, unittest
from collections import Counter, defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "video"))
import longform as L
import make_shorts as M

CODE = "CSK"


def read(name):
    return list(csv.DictReader(open(os.path.join(M.ROOT, "data", "seasons", L.SEASON, name + ".csv"), encoding="utf-8-sig")))


class Story(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.st = L.story(CODE)
        cls.F = cls.st["facts"]
        cls.X = L.screens(cls.F)
        cls.say = [b["say"] for b in cls.st["beats"]]
        cls.text = " ".join(cls.say)
        cls.W = M.table_world()
        cls.team = cls.W.a["teams"][CODE]
        cls.sched = {r["no"]: r for r in read("Schedule")}
        cls.bat = read("Batting")

    def line(self, start):
        hit = [s for s in self.say if s.startswith(start)]
        self.assertEqual(len(hit), 1, start)
        return hit[0]

    # ---- shape
    def test_every_beat_has_a_line_a_headline_and_a_scene_step(self):
        st = self.st
        self.assertEqual(len(st["chapters"]), 11)
        seen = defaultdict(list)
        for b in st["beats"]:
            self.assertTrue(b["say"].strip() and b["cap"]["h"].strip(), b)
            self.assertLessEqual(len(re.sub(r"\*", "", b["cap"]["h"])), 44, b["cap"]["h"])        # a headline, not a sentence
            self.assertLessEqual(b["words"], 34, b["say"])                                         # sayable in a breath or two
            seen[b["scene"]].append(b["step"])
        for scene, steps in seen.items():
            self.assertEqual(steps, list(range(len(steps))), scene)                                # a scene's beats are in a row
            self.assertIn(scene, self.X, scene)
        minutes = sum(b["dur"] for b in st["beats"]) / 60
        self.assertTrue(7.5 <= minutes <= 10.5, minutes)

    def test_chapters_run_in_order_and_none_is_empty(self):
        ch = [b["chapter"] for b in self.st["beats"]]
        self.assertEqual(ch, sorted(ch))
        self.assertEqual(sorted(set(ch)), list(range(len(self.st["chapters"]))))

    # ---- the season
    def test_the_season_is_the_schedule(self):
        S = self.F["season"]
        mine = [r for r in self.sched.values() if CODE in (r["t1"], r["t2"]) and not r["stage"]]
        self.assertEqual(len(S["games"]), len(mine)); self.assertEqual(len(mine), 14)
        self.assertEqual(S["won"], sum(r["result"].startswith(CODE + " won") for r in mine))
        self.assertEqual(S["won"] + S["lost"], 14)
        self.assertEqual((S["won"], S["lost"], S["pos"]), (6, 8, 8))                    # "Six wins, eight defeats. Eighth place."
        self.assertEqual(S["run"][:3], "LLL"); self.assertEqual(S["run"][-3:], "LLL")   # "Three defeats to begin with", "to finish"
        self.assertEqual(S["run"][3:11].count("W"), 6)                                  # "six wins in eight games"
        pts = read("Points")
        self.assertEqual(pts[S["pos"] - 1]["team"], CODE)
        self.assertEqual(int(pts[3]["pts"]) - S["pts"], 2 * S["winsShort"])
        self.assertIn(f"needed {pts[3]['pts']} points", self.text)

    def test_a_home_game_is_one_played_at_home(self):
        home = [g for g in self.F["season"]["games"] if g["home"]]
        self.assertEqual(len(home), 7)
        for g in self.F["season"]["games"]:
            self.assertEqual(g["home"], "Chennai" in g["venue"], g["venue"])

    def test_the_two_totals_not_defended_were_in_lucknow_and_at_home(self):
        S = self.F["season"]
        a, b = sorted(S["notDefended"], key=lambda g: g["no"])[-2:]
        ga, gb = (next(g for g in S["games"] if g["no"] == x["no"]) for x in (a, b))
        self.assertIn("Lucknow", ga["venue"]); self.assertFalse(ga["home"]); self.assertTrue(gb["home"])
        self.assertEqual([g["no"] for g in S["games"]][-3:-1], [a["no"], b["no"]])      # back to back, in the last three
        self.assertIn(f"could not defend {a['runs']} in Lucknow, or {b['runs']} at home", self.text)
        for g in (ga, gb):                                                              # batted first, and lost
            r = self.sched[str(g["no"])]
            self.assertEqual(r["inn1_team"], CODE); self.assertFalse(r["result"].startswith(CODE + " won"))

    def test_three_seasons_without_playoffs_since_the_title(self):
        S = self.F["season"]
        self.assertEqual(S["lastTitle"], 2023); self.assertEqual(S["noPlayoffs"], [2024, 2025, 2026])
        for y in ("2025", "2026"):
            rows = list(csv.DictReader(open(os.path.join(M.ROOT, "data", "seasons", y, "Schedule.csv"), encoding="utf-8-sig")))
            self.assertFalse(any(CODE in (r["t1"], r["t2"]) for r in rows if r["stage"]), y)
        self.assertNotIn(CODE, L.PLAYOFFS_2024)

    # ---- batting positions, worked out again from the scorecards
    def test_runs_against_the_other_nine_teams(self):
        tot = defaultdict(lambda: [0, 0])
        for (m, inn), rows in itertools.groupby(self.bat, key=lambda r: (r["match_no"], r["innings"])):
            if int(inn) > 2:
                continue
            for pos, r in enumerate(rows, 1):
                tot[(r["batting_team"], pos)][0] += int(r["runs"]); tot[(r["batting_team"], pos)][1] += int(r["balls"])
        teams = {t for t, _ in tot}
        self.assertEqual(len(teams), 10)
        P = {p["pos"]: p for p in self.F["positions"]}
        for pos in range(1, 9):
            mine = tot[(CODE, pos)]
            others = [sum(tot[(t, pos)][i] for t in teams if t != CODE) for i in (0, 1)]
            self.assertAlmostEqual(P[pos]["diff"], mine[0] - mine[1] * others[0] / others[1], places=6)
            rank = 1 + sum(1 for t in teams if t != CODE and tot[(t, pos)][0] / tot[(t, pos)][1] > mine[0] / mine[1])
            self.assertEqual(P[pos]["rank"], rank, pos)
        self.assertEqual(P[3]["rank"], 1)                                   # "The fastest number three in the league"
        self.assertLess(abs(P[1]["diff"]), 10)                              # "Number one: level"
        engine = sum(P[p]["diff"] for p in (4, 5, 6))
        self.assertAlmostEqual(P[2]["diff"] / engine, 2, delta=0.1)         # "twice as much as those three together"
        self.assertEqual(P[2]["who"][0], self.F["captain"]["name"])         # "Number two was the captain"
        self.assertEqual(set(P[3]["who"]), {"Ayush Mhatre", "Urvil Patel"})

    def test_the_captain_has_the_lowest_strike_rate_of_the_200_ball_batters(self):
        per = defaultdict(lambda: [0, 0])
        for r in self.bat:
            if int(r["innings"]) <= 2:
                per[r["player"]][0] += int(r["runs"]); per[r["player"]][1] += int(r["balls"])
        big = sorted((100 * v[0] / v[1], n) for n, v in per.items() if v[1] >= 200)
        self.assertEqual(len(big), len(self.F["twoHundred"])); self.assertEqual(len(big), 30)   # "Thirty batters"
        self.assertEqual(big[0][1], "Ruturaj Gaikwad")
        C = self.F["captain"]["seasons"]
        self.assertEqual((C[2026]["runs"], C[2026]["balls"]), tuple(per["Ruturaj Gaikwad"]))
        self.assertTrue(C[2023]["sr"] > C[2024]["sr"] > C[2026]["sr"])
        self.assertEqual([t["y"] for t in self.X["captain"]["trend"]], sorted(C))               # every season is on the chart

    # ---- the middle overs
    def test_three_batters_slowed_the_middle_overs(self):
        Mi = self.F["middle"]
        self.assertEqual({x["name"] for x in Mi["slow"]}, {"Ruturaj Gaikwad", "Kartik Sharma", "Dewald Brevis"})
        self.assertEqual(Mi["slowBalls"] + Mi["restBalls"], Mi["balls"])
        self.assertEqual(Mi["slowRuns"] + Mi["restRuns"], Mi["runs"])
        team = self.W.scout["teams"][CODE]["bat_mid"]
        self.assertEqual(team["rank"], 9)
        better = sum(1 for c, v in Mi["teamSr"].items() if c != CODE and v > Mi["restSr"])
        self.assertEqual(Mi["restRank"], better + 1); self.assertEqual(Mi["restRank"], 4)
        self.assertEqual([c["name"] for c in self.X["three"]["cards"]], ["Ruturaj Gaikwad", "Kartik Sharma", "Dewald Brevis"])   # as they are said
        lg = self.W.a and M.J("data/history/legends.json")["players"]
        self.assertEqual(lg[self.W.key("Kartik Sharma", CODE)]["seasons"], [2026])              # "in his first season"
        self.assertTrue(self.F["players"]["Sanju Samson"]["firstSeason"])                       # "his first season in yellow"
        kept = {r["name"] for r in self.team["retained"]}
        self.assertTrue({"Ayush Mhatre", "Urvil Patel", "Sanju Samson", "Ruturaj Gaikwad"} <= kept)   # "already in the squad"

    def test_livingstone_retired_on_auction_day(self):
        """He came in a trade for Rs 6 cr and retired from the IPL on the morning of the auction (16 Dec 2026): off the
        retained list, his fee back in the purse. The long plan video was written before that and was not recorded."""
        self.assertNotIn("Liam Livingstone", {r["name"] for r in self.team["retained"]})
        self.assertEqual(self.W.a["exits"]["Liam Livingstone"]["status"], "retired")
        self.assertEqual(self.team["purseLeft"], 34.05)

    # ---- the new ball
    def test_powerplay_wickets_are_counted_over_the_same_fourteen_games(self):
        N = self.F["newball"]
        fow = read("FOW")
        inn = {(r["match_no"], r["innings"]): r["batting_team"] for r in self.bat}
        got = Counter()
        for r in fow:
            m = self.sched[r["match_no"]]
            if m["stage"] or int(r["innings"]) > 2 or float(r["over"]) >= 6:
                continue
            got[m["t1"] if inn[(r["match_no"], r["innings"])] == m["t2"] else m["t2"]] += 1
        self.assertEqual(dict(got), N["byTeam"])
        self.assertEqual(N["wkts"], 16); self.assertEqual(N["fewer"], ["DC"])                    # "Only Delhi took fewer"
        self.assertEqual(N["balls"], 14 * 36)
        self.assertAlmostEqual(N["perWkt"], 14 * 36 / 16)
        self.assertEqual(N["champion"], "RCB")
        self.assertAlmostEqual(N["champPerWkt"], 14 * 36 / got["RCB"])
        self.assertEqual({r["code"]: r["v"] for r in self.X["ppw"]["rows"]}, dict(got))

    def test_who_bowled_the_powerplay_and_who_left(self):
        N, rows = self.F["newball"], self.X["ppo"]["rows"]
        self.assertEqual(N["allBalls"], 14 * 36)
        gone = {d["name"] for k in ("released",) for d in self.team[k]} | {"Khaleel Ahmed"}
        left = [r for r in rows if r["left"]]
        self.assertEqual(sum(r["balls"] for r in left), N["leftBalls"])
        self.assertEqual(round(N["leftBalls"] / 6), self.X["ppo"]["left"])                       # every over that left is on the screen
        self.assertEqual(sum(r["balls"] for r in rows), N["allBalls"])
        for n in ("Spencer Johnson", "Matt Henry"):                                              # "released"
            self.assertIn(n, {r["name"] for r in self.team["released"]}); self.assertIn(n, {r["name"] for r in left})
        self.assertEqual(N["gone"]["name"], "Khaleel Ahmed"); self.assertEqual(N["gone"]["to"], "SRH")   # "traded to Hyderabad"
        self.assertEqual(N["tightest"], "Khaleel Ahmed")                                         # of those with ten overs or more
        self.assertEqual(len(N["regular"]), 4)
        came = {c["name"]: c for c in self.F["came"]}
        self.assertFalse(came["Jack Edwards"]["ipl"])                                            # "has not yet played an IPL match"
        self.assertFalse(any("Edwards" in k and k.startswith("J") for k in M.J("data/history/legends.json")["players"]))
        self.assertEqual(came["Jack Edwards"]["price"][2], "SRH")

    # ---- the money and the room
    def test_the_money(self):
        Mo = self.F["money"]
        self.assertEqual(Mo["purse"], self.team["purseLeft"]); self.assertEqual(Mo["slots"], self.team["slots"])
        self.assertEqual(len(Mo["richer"]), 4)                                                   # LSG, KKR, SRH, DC once Livingstone's Rs 6 cr came back
        self.assertAlmostEqual(Mo["war"], M.war_price())
        self.assertEqual(Mo["wars"], 2); self.assertAlmostEqual(Mo["rest"], Mo["purse"] - Mo["wars"] * Mo["war"])   # Rs 34.05 cr pays for two wars at that price
        self.assertEqual((Mo["kept"], Mo["min"]), (18, 18))
        self.assertEqual(len(self.team["retained"]), 18)
        late = [c for c, t in self.W.a["teams"].items() if t.get("purseNote")]
        self.assertTrue(all(c in self.X["money"]["note"] for c in late))                         # a reported purse is marked as one

    def test_the_overseas_squeeze(self):
        Q = self.F["squeeze"]
        self.assertEqual(len(Q["overseas"]), 5); self.assertEqual(Q["xi"], 4)
        self.assertEqual({n for _, n in Q["spinTop"]}, {"Noor Ahmad", "Akeal Hosein"})
        top, total = sum(v for v, _ in Q["spinTop"]), Q["spinAll"]
        shown = [round(s["balls"] / 6) for s in self.X["squeeze"]["spin"][:2]]
        self.assertEqual(sum(shown), round(top / 6))                                             # the bar adds up to the headline
        self.assertIn(f"bowled {round(top / 6)} of their {round(total / 6)} overs of spin", self.text)

    # ---- the plan
    def test_both_plan_as_are_indian_and_the_catches_are_true(self):
        A1, A2 = self.F["plans"]["bat_mid"], self.F["plans"]["bowl_pp"]
        a1, b1, c1 = A1["plan"][:3]
        a2 = A2["plan"][0]
        self.assertEqual((a1["name"], a2["name"]), ("Nitish Rana", "Deepak Chahar"))
        self.assertFalse(a1["overseas"] or a2["overseas"])
        self.assertEqual(a1["hand"], "L")                                                        # "Left-handed"
        self.assertTrue(b1["overseas"] and c1["overseas"])                                       # "Both are overseas"
        purse = {c: t["purseLeft"] for c, t in self.W.a["teams"].items()}
        for c in A1["rivals"][:2]:                                                               # "two richer teams ... both need a captain"
            self.assertGreater(purse[c], purse[CODE]); self.assertIsNone(self.W.a["captains"][c]["name"])
        self.assertEqual(set(A1["rivals"][:2]), {"LSG", "KKR"})
        self.assertIn("KKR", self.W.caps["Nitish Rana"]["teams"])                                # "he has led Kolkata before"
        self.assertEqual(a2["games"][CODE], 76)
        k = self.W.key("Deepak Chahar", CODE)
        self.assertEqual({self.W.scout["players"][k][y]["team"] for y in ("2025", "2026")}, {"MI"})   # "In the last two seasons, for Mumbai"
        self.assertEqual(set(A2["rivals"][:2]), {"SRH", "PBKS"})
        self.assertGreater(6 * a2["death"][1] / a2["death"][0], 12.5)                            # "almost 13"
        bill = a1["last"]["price"] + a2["last"]["price"]
        self.assertAlmostEqual(self.F["bill"]["sum"], bill); self.assertLess(bill, self.F["money"]["war"])
        self.assertEqual(self.F["bill"]["places"], self.team["slots"] - 2)

    def test_the_two_names_in_the_talk(self):
        tk = {x["name"]: x for x in self.F["talk"]}
        lg = M.J("data/history/legends.json")["players"]
        st = lg[self.W.key("Ben Stokes", CODE)]["bat"]
        self.assertEqual(sum(v[0] for y, v in st.items() if int(y) >= 2021), tk["Ben Stokes"]["m"])
        self.assertEqual(tk["Matheesha Pathirana"]["need"], "bowl_death")
        self.assertEqual(self.W.scout["teams"][CODE]["bowl_death"]["rank"], tk["Matheesha Pathirana"]["rank"])

    def test_the_eleven_can_take_the_field(self):
        xi = self.F["xi"]
        names = [x["name"] for x in xi]
        self.assertEqual(len(set(names)), 11)
        self.assertEqual(sum(x["overseas"] for x in xi), 4)
        self.assertEqual([x["name"] for x in xi if x["new"]], ["Nitish Rana", "Deepak Chahar"])
        kept = {r["name"] for r in self.team["retained"]}
        self.assertTrue(all(x["name"] in kept for x in xi if not x["new"]))
        self.assertTrue(all(n in kept for n in self.F["impact"]))
        self.assertEqual(sum(x["role"] == "wk" for x in xi), 1)
        self.assertGreaterEqual(sum(x["role"] in ("bowl", "ar") for x in xi), 5)

    # ---- words no formula writes
    def test_the_auction_is_on_a_wednesday_in_goa(self):
        ev = self.W.a["event"]
        self.assertEqual(datetime.date.fromisoformat(ev["date"]).strftime("%A %d %b"), "Wednesday 16 Dec")
        self.assertIn("Goa", ev["venue"])
        self.assertTrue(self.say[0].startswith("On Wednesday"))

    def test_dhoni_is_out_and_was_not_on_the_field(self):
        big = self.F["big"]
        self.assertIn("Dhoni", big["name"]); self.assertEqual(big["m"], 0)                       # "did not play a game in 2026"
        self.assertEqual(self.W.a["captains"][CODE]["name"], "Ruturaj Gaikwad")
        samson = self.W.role.get("Sanju Samson")
        self.assertEqual(samson, "wk")

    def test_every_number_said_is_also_on_the_screen_or_in_the_facts(self):
        """A line may only say numbers the scene shows: gather each scene's display values and look for the spoken ones."""
        import json
        blob = json.dumps(self.X, ensure_ascii=False) + " " + " ".join(b["cap"]["h"] + " " + b["cap"]["s"] for b in self.st["beats"])
        shown = set(re.findall(r"\d+(?:\.\d+)?", blob))
        shown.add(str(self.X["three"]["slowBalls"] + self.X["three"]["restBalls"]))     # the page adds these two up for its label
        ok = {"2021", "2023", "2024", "2026", "2027", "14"}          # years and the fourteen games
        for b in self.st["beats"]:
            for n in re.findall(r"\d+(?:\.\d+)?", b["say"]):
                self.assertTrue(n in shown or n in ok, (n, b["say"]))


    def test_the_upload_text_fits_youtube_and_lists_every_chapter(self):
        st = self.st
        text = L.upload_text(st, [b["dur"] for b in st["beats"]])
        title, rest = text.split("\n", 1)
        self.assertLessEqual(len(title), 100)
        body, tags = rest.rsplit("Tags: ", 1)
        self.assertLessEqual(len(body), 5000); self.assertLessEqual(len(tags), 500)
        marks = re.findall(r"^(\d\d):(\d\d) (.+)$", body, flags=re.M)
        self.assertEqual([m[2] for m in marks], st["chapters"])
        self.assertEqual(marks[0][:2], ("00", "00"))                                     # YouTube needs the first chapter at 0:00
        secs = [int(a) * 60 + int(b) for a, b, _ in marks]
        self.assertTrue(all(y - x >= 10 for x, y in zip(secs, secs[1:])), secs)          # and each chapter at least ten seconds long
        self.assertNotIn("<", body); self.assertNotIn(">", body)                         # not allowed in a description
        self.assertIn(L.APP_URL, body)


if __name__ == "__main__":
    unittest.main(verbosity=1)
