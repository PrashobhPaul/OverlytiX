#!/usr/bin/env python3
"""Checks on the debate Short's numbers and words, worked out from the real data files (no rendering).
    python scripts/test_make_shorts.py"""
from fractions import Fraction
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "video"))
import make_shorts as m


class Debate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = m.spec_debate()

    def test_contenders_are_the_three_teams_with_most_titles(self):
        tm = m.J("data/history/teams.json")
        codes = [t["code"] for t in self.s["teams"]]
        rest = [c for c, t in tm.items() if c not in codes and not t.get("defunct")]
        self.assertEqual(len(codes), 3)
        self.assertGreaterEqual(min(len(tm[c]["titles"]) for c in codes), max(len(tm[c]["titles"]) for c in rest))

    def test_every_point_goes_to_the_best_value(self):
        for r in self.s["rounds"]:
            if r["label"] == "Tiebreak" or not r["winners"]:
                continue
            best = max(r["values"].values())
            self.assertEqual(sorted(r["winners"]), sorted(c for c, v in r["values"].items() if v == best), r["label"])

    def test_score_adds_up_and_names_one_winner_or_none(self):
        for c, pts in self.s["score"].items():
            self.assertEqual(pts, sum(c in r["winners"] for r in self.s["rounds"]))
        top = max(self.s["score"].values())
        leaders = [c for c, v in self.s["score"].items() if v == top]
        self.assertEqual(self.s["winner"], leaders[0] if len(leaders) == 1 else None)

    def test_voiceover_follows_the_scenes(self):
        t = [x[0] for x in self.s["voiceover"]]
        self.assertEqual(t, sorted(t))
        tm = self.s["timing"]
        total = tm["hook"] + tm["round"] * len(self.s["rounds"]) + tm["final"] + (tm["twist"] if self.s["twist"] else 0) + tm["ask"] + tm["outro"]
        self.assertLess(t[-1], total)
        self.assertLessEqual(total, 180, "a Short can be at most three minutes")

    def test_upload_text_fits_youtube(self):
        yt = self.s["yt"]
        self.assertLessEqual(len(yt["title"]), 100)
        self.assertLessEqual(len(yt["description"] + m.FOOT), 5000)
        self.assertLessEqual(len(",".join(yt["tags"])), 500)
        self.assertIn("Overlytix", m.FOOT, "the app lists only uploads that name Overlytix")

    def test_players_appear_only_as_names(self):
        for r in self.s["rounds"]:
            for items in (r.get("items") or {}).values():
                for it in items if isinstance(items, list) else [items]:
                    self.assertFalse({"photo", "image", "img"} & set(it), r["label"])


class Captains(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = m.spec_captains()
        cls.cap = m.J("data/history/captains.json")

    def test_data_passed_its_checks_and_titles_match_the_finals(self):
        self.assertTrue(self.cap["checks"]["passed"])
        won = {}
        for f in self.cap["finals"]:
            won[f["winnerCaptain"]] = won.get(f["winnerCaptain"], 0) + 1
        for c in self.cap["captains"]:
            self.assertEqual(won.get(c["name"], 0), c["titles"], c["name"])

    def test_contenders_are_the_captains_with_most_titles(self):
        names = [t["name"] for t in self.s["teams"]]
        rest = [c["titles"] for c in self.cap["captains"] if c["name"] not in names]
        self.assertGreaterEqual(min(c["titles"] for c in self.cap["captains"] if c["name"] in names), max(rest))

    def test_every_point_goes_to_the_best_value(self):
        for r in self.s["rounds"]:
            best = (min if r.get("lower") else max)(r["values"].values())
            self.assertEqual(sorted(r["winners"]), sorted(c for c, v in r["values"].items() if v == best), r["label"])

    def test_a_level_score_is_called_a_dead_heat(self):
        top = max(self.s["score"].values())
        leaders = [c for c, v in self.s["score"].items() if v == top]
        if len(leaders) > 1:
            self.assertIsNone(self.s["winner"]); self.assertTrue(self.s["finalLine"].startswith("Dead heat"))
        else:
            self.assertEqual(self.s["winner"], leaders[0])

    def test_players_are_initials_badges_and_text_fits_youtube(self):
        for t in self.s["teams"] + self.s["extra"]:
            self.assertTrue(t["initials"].isalpha() and t["initials"].isupper())
        self.assertLessEqual(len(self.s["yt"]["title"]), 100)
        self.assertLessEqual(len(self.s["yt"]["description"] + m.FOOT), 5000)



class Profiles(unittest.TestCase):
    """One captain against every team: the numbers must add up to his ESPNcricinfo record and to each other."""
    @classmethod
    def setUpClass(cls):
        cls.cap = m.J("data/history/captains.json")
        cls.specs = {n: m.spec_profile(n) for n in m.PROFILES}

    def test_opponent_records_add_up_to_the_captains_record(self):
        listed = {c["name"]: c for c in self.cap["captains"]}
        for n, s in self.specs.items():
            rows = s["rows"] + s["old"]
            c, miss = listed[n], self.cap["led"]["records"][n]["notInCricsheet"]
            self.assertEqual(sum(r["w"] for r in rows), c["w"], n)
            self.assertEqual(sum(r["l"] for r in rows), c["l"], n)
            self.assertEqual(sum(r["p"] for r in rows) + miss, c["m"], n)

    def test_favourite_and_toughest_are_the_best_and_worst_rates_over_eight_games(self):
        for n, s in self.specs.items():
            big = [r for r in s["rows"] + s["old"] if r["w"] + r["l"] >= 8]
            rate = lambda r: Fraction(r["w"], r["w"] + r["l"])
            self.assertEqual(rate(s["fav"]), max(rate(r) for r in big), n)
            self.assertEqual(rate(s["tough"]), min(rate(r) for r in big), n)
            self.assertNotEqual(s["fav"]["code"], s["tough"]["code"], n)

    def test_finals_match_the_official_finals(self):
        for n, s in self.specs.items():
            mine = [f for f in self.cap["finals"] if n in (f["winnerCaptain"], f["runnerUpCaptain"])]
            self.assertEqual([f["y"] for f in s["finals"]], [f["season"] for f in mine], n)
            self.assertEqual(sum(f["won"] for f in s["finals"]), [c for c in self.cap["captains"] if c["name"] == n][0]["titles"], n)

    def test_head_to_head_records_mirror_each_other(self):
        rec = {n: {r["code"]: (r["w"], r["l"]) for r in s["rivals"]} for n, s in self.specs.items()}
        code = {n: s["me"]["code"] for n, s in self.specs.items()}
        for a in self.specs:
            for b in self.specs:
                if a != b and code[b] in rec[a]:
                    self.assertEqual(rec[a][code[b]], tuple(reversed(rec[b][code[a]])), (a, b))

    def test_each_video_has_its_own_slug_and_finding_and_fits_youtube(self):
        slugs = [s["slug"] for s in self.specs.values()]
        self.assertEqual(len(set(slugs)), len(slugs))
        self.assertEqual(len({(s["fav"]["code"], s["tough"]["code"], s["fav"]["pct"]) for s in self.specs.values()}), len(self.specs))
        for s in self.specs.values():
            self.assertTrue(s["me"]["initials"].isalpha() and s["me"]["initials"].isupper())
            self.assertLessEqual(len(s["yt"]["title"]), 100)
            self.assertLessEqual(len(s["yt"]["description"] + m.FOOT), 5000)



class Legends(unittest.TestCase):
    """Greatest overseas / Indian batter and bowler: who is in, who scores, and what the twist claims."""
    @classmethod
    def setUpClass(cls):
        cls.L = m.J("data/history/legends.json")
        cls.ST = m.legend_stats()
        cls.specs = {(k, g): m.spec_legend(k, g) for k, g in m.LEGENDS}

    def test_records_were_checked_and_nationality_is_right_for_known_players(self):
        self.assertEqual(self.L["checks"]["playersMatchPlayersJson"], len(m.J("data/history/players.json")))
        nat = {n: p["nat"] for n, p in self.L["players"].items()}
        for n, g in {"V Kohli": "IND", "JJ Bumrah": "IND", "DA Warner": "OVS", "AB de Villiers": "OVS", "Rashid Khan": "OVS", "SP Narine": "OVS"}.items():
            self.assertEqual(nat[n], g, n)

    def test_contenders_rank_best_across_the_seven_measures_among_the_top_ten(self):
        for (k, g), s in self.specs.items():
            vol = "runs" if k == "bat" else "wkts"
            pool = {n: x for n, x in self.ST.items() if k in x and x["nat"] == g and len(x["seasons"]) >= m.LEGEND_MIN_SEASONS}
            field = sorted(pool, key=lambda n: -pool[n][k][vol])[:10]
            total = {n: 0.0 for n in field}
            for _, higher, get in m.LEGEND_MEASURES[k]:
                v = {n: float(get(pool[n][k])) for n in field}
                order = sorted(v.values(), reverse=higher)
                for n in field:
                    idx = [i + 1 for i, x in enumerate(order) if x == v[n]]
                    total[n] += sum(idx) / len(idx)
            inv = {v[0]: n for n, v in m.LEGEND_NAMES.items()}
            chosen = [inv[t["name"]] for t in s["teams"]]
            self.assertTrue(all(n in field for n in chosen), (k, g))
            self.assertLessEqual(max(total[n] for n in chosen), min(total[n] for n in field if n not in chosen), (k, g, total))
        names = {t["name"] for t in self.specs[("bat", "IND")]["teams"]}
        self.assertIn("Suresh Raina", names)

    def test_every_point_goes_to_the_best_value_and_the_score_adds_up(self):
        for key, s in self.specs.items():
            for r in s["rounds"]:
                best = (min if r.get("lower") else max)(r["values"].values())
                self.assertEqual(sorted(r["winners"]), sorted(c for c, v in r["values"].items() if v == best), (key, r["label"]))
            for c, pts in s["score"].items():
                self.assertEqual(pts, sum(c in r["winners"] for r in s["rounds"]), key)

    def test_twist_players_qualify_and_beat_all_three(self):
        inv = {v[0]: n for n, v in m.LEGEND_NAMES.items()}
        for (k, g), s in self.specs.items():
            names = [inv[t["name"]] for t in s["teams"]]
            for x in s["twist"]:
                n = inv[next(e["name"] for e in s["extra"] if e["code"] == x["team"])]
                st = self.ST[n]
                self.assertEqual(st["nat"], g); self.assertNotIn(n, names)
                self.assertGreaterEqual(len(st["seasons"]), m.LEGEND_MIN_SEASONS); self.assertGreaterEqual(st[k]["balls"], m.LEGEND_MIN_BALLS)

    def test_text_fits_youtube(self):
        for s in self.specs.values():
            self.assertLessEqual(len(s["yt"]["title"]), 100, s["yt"]["title"])
            self.assertLessEqual(len(s["yt"]["description"] + m.FOOT), 5000)
            self.assertEqual(len({t["code"] for t in s["teams"] + s["extra"]}), len(s["teams"]) + len(s["extra"]))



class ImpactPlayers(unittest.TestCase):
    """Best Impact Player batters and bowlers: who qualifies, the order, and what the rows say."""
    def test_every_appearance_is_an_impact_substitution_since_2023(self):
        L = m.J("data/history/legends.json")["players"]
        apps = [a for p in L.values() for a in p.get("impact", [])]
        self.assertGreater(len(apps), 500)
        self.assertTrue(all(a[0] >= "2023" for a in apps))

    def test_lists_follow_the_rule(self):
        R = m.impact_records()
        for kind in ("bat", "bowl"):
            order, rating, _ = m.impact_ranking(kind, R)
            s = m.spec_impact(kind); key = "balls" if kind == "bat" else "bb"
            for n in order:
                self.assertGreaterEqual(len(R[n]["seasons"]), m.IMPACT_MIN_SEASONS)
                self.assertGreaterEqual(R[n][key], m.IMPACT_MIN_BALLS)
            self.assertEqual([r["value"] for r in s["rows"]], sorted([r["value"] for r in s["rows"]], reverse=True))
            self.assertEqual(len(s["rows"]), 5)
            self.assertLessEqual(len(s["yt"]["title"]), 100)


class Keepers(unittest.TestCase):
    """Keeper-batters: the owner's line-up, official keeping figures, the debate and the rating."""
    @classmethod
    def setUpClass(cls):
        cls.KJ = m.J("data/history/keepers.json"); cls.KS = m.keeper_stats()
        cls.s, cls.r = m.spec_keepers(), m.spec_keepers_rank()

    def test_official_figures_and_cricsheet_stumpings_agree(self):
        for n, o in self.KJ["official"].items():
            if "st" in o:
                self.assertEqual(self.KJ["stumpings"][n], o["st"], n)
        self.assertEqual((self.KS["MS Dhoni"]["dis"], self.KS["MS Dhoni"]["st"], self.KS["MS Dhoni"]["ct"]), (201, 47, 154))
        self.assertEqual((self.KS["KD Karthik"]["dis"], self.KS["KD Karthik"]["ct"]), (174, 137))

    def test_line_up_is_the_owners_pick_and_contenders_rank_best(self):
        N, order, places = m.keeper_contenders(self.KS)
        self.assertEqual(sorted(order), sorted(m.KEEPER_LINEUP))
        self.assertNotIn("RV Uthappa", order); self.assertNotIn("WP Saha", order)
        self.assertEqual(N, order[:3])
        self.assertTrue(all(places[a] <= places[b] for a, b in zip(order, order[1:])))
        self.assertEqual(sum(places.values()), len(m.KEEPER_MEASURES) * sum(range(1, len(order) + 1)))   # places 1..n each round

    def test_every_point_goes_to_the_best_value_and_the_score_adds_up(self):
        for r in self.s["rounds"]:
            best = max(r["values"].values())
            self.assertEqual(sorted(r["winners"]), sorted(c for c, v in r["values"].items() if v == best), r["label"])
        self.assertEqual(sum(self.s["score"].values()), sum(len(r["winners"]) for r in self.s["rounds"]))

    def test_twist_names_only_the_line_up_and_rating_is_ordered(self):
        names = {m.LEGEND_NAMES[n][0] for n in m.KEEPER_LINEUP}
        for x in self.s["extra"]:
            self.assertIn(x["name"], names)
        vals = [r["value"] for r in self.r["rows"]]
        self.assertEqual(vals, sorted(vals, reverse=True)); self.assertEqual(len(vals), len(m.KEEPER_LINEUP))
        for s in (self.s, self.r):
            self.assertLessEqual(len(s["yt"]["title"]), 100)
            self.assertLessEqual(len(s["yt"]["description"] + m.FOOT), 5000)


M = m


class AuctionTable(unittest.TestCase):
    """The auction-table Shorts (spec_table, scenario.py): every number from the data, and the rules a fan can check."""
    @classmethod
    def setUpClass(cls):
        cls.W = M.table_world()
        cls.a = M.J(f"data/auction/{M.AUCTION}.json")
        cls.specs = {c: M.spec_table(c) for c in M.TABLE_TEAMS}
        cls.plans = {c: M.SC.plan(c, cls.W) for c in cls.a["teams"]}

    def test_squad_and_open_places_make_the_full_squad(self):
        for c, s in self.specs.items():
            t = self.a["teams"][c]
            self.assertEqual(len(s["squad"]), len(t["retained"]))
            self.assertEqual((s["open"], s["openOverseas"]), (t["slots"], t["overseasSlots"]))
            self.assertLessEqual(len(s["squad"]) + s["open"], 25)
            self.assertEqual(len({p["short"] for p in s["squad"]}), len(s["squad"]), c + ": two players share a short name")
            for p in s["squad"]:
                self.assertEqual(p["initials"], M.initials(p["name"]))

    def test_a_captain_is_on_record_for_every_team_with_a_video(self):
        self.assertEqual(set(self.a["captains"]) - {"_note"}, set(self.a["teams"]))
        for c in self.a["teams"]:
            cap = self.a["captains"][c]
            self.assertIn(cap["status"], ("named", "continuing", "reported", "vacant"))
            self.assertTrue(cap["source"] and cap["url"].startswith("https://"))
            if cap["status"] != "vacant":
                self.assertIn(cap["name"], [r["name"] for r in self.a["teams"][c]["retained"]])
        for n, e in self.W.exits.items():                        # an exit on record has a source and is not in any squad or the auction
            self.assertTrue(e["source"] and e["url"].startswith("https://") and e["label"] and e["say"])
            self.assertFalse(any(r["name"] == n for t in self.a["teams"].values() for r in t["retained"]))
            self.assertNotIn(n, self.W.final)

    def test_csk_dhoni_is_covered_by_samson_and_gaikwad_leads(self):
        s = self.specs["CSK"]; b = s["big"]
        self.assertEqual((b["name"], b["verdict"], b["tone"]), ("MS Dhoni", "Covered", "ok"))
        self.assertEqual(b["where"], self.W.exits["MS Dhoni"]["label"])
        self.assertEqual(b["sub"], "5 titles as CSK's captain")
        self.assertEqual(sum(1 for f in M.J("data/history/captains.json")["finals"] if f["winner"] == "CSK" and f["winnerCaptain"] == "MS Dhoni"), 5)
        bat = [r for r in M.rows_csv("data/seasons/2026/Batting.csv") if r["player"] == "Sanju Samson" and r["batting_team"] == "CSK"]
        runs, games = sum(int(r["runs"] or 0) for r in bat), len({r["match_no"] for r in bat})
        self.assertFalse([r for r in M.rows_csv("data/seasons/2026/Batting.csv") + M.rows_csv("data/seasons/2026/Bowling.csv") if r["player"] == "MS Dhoni"])
        texts = [(r["ok"], r["text"], r["sub"]) for r in b["rows"]]
        self.assertIn((True, "He played no game in 2026", "CSK have already played a season without him"), texts)
        self.assertIn((True, "Sanju Samson is the keeper-batter", f"{runs} runs in {games} games in 2026"), texts)
        self.assertIn((True, "Captain: Ruturaj Gaikwad", "cover: Sanju Samson, 67 IPL games as captain"), texts)
        self.assertEqual(s["title"], ["Dhoni has retired.", "What do CSK buy now?"])

    def test_the_other_big_names_read_the_full_picture(self):
        mi, kkr, srh, rcb = (self.specs[c] for c in ("MI", "KKR", "SRH", "RCB"))
        self.assertEqual((mi["big"]["name"], mi["big"]["tone"], mi["big"]["where"]), ("Hardik Pandya", "mid", "Traded to Punjab Kings"))
        self.assertTrue(any(r["ok"] and r["text"] == "Captain: Rohit Sharma, named for 2027" for r in mi["big"]["rows"]))   # not "who replaces the captain?"
        self.assertEqual((kkr["big"]["name"], kkr["big"]["tone"]), ("Ajinkya Rahane", "bad"))
        self.assertEqual((kkr["wish"][0]["need"], kkr["title"][1]), ("A captain", "Who leads KKR now?"))
        lead = kkr["wish"][0]["plans"]                             # a captain need not be bought: the 2026 vice-captain first
        self.assertEqual([(p["name"], bool(p.get("own"))) for p in lead], [("Rinku Singh", True), ("Nitish Rana", False)])
        self.assertFalse(kkr["wish"][0]["rivals"])
        self.assertNotIn("Rinku", kkr["ask"])                      # nobody bids for a player already in the squad
        self.assertEqual((srh["big"]["name"], srh["big"]["tone"], srh["big"]["where"]), ("Travis Head", "bad", "Opted out of IPL 2027"))
        self.assertIsNone(rcb["big"])
        self.assertFalse(rcb["anyHole"] or any(w["real"] for w in rcb["wish"]))

    def test_a_hole_is_weak_last_year_or_walked_out_since(self):
        S = M.SC
        for c, R in self.plans.items():
            A = R["A"]
            for h in A["holes"]:
                if "rank" not in h:
                    continue
                left = h["net"]                                    # what walked out, less what a trade for the same job brought in
                want = h["rank"] >= 8 or left >= 0.20 or (h["rank"] >= 6 and left >= 0.10)
                self.assertEqual(S.is_hole(h), want, (c, h["key"]))
                self.assertTrue(1 <= h["rank"] <= 10 and 0 <= h["net"] <= h["share"] <= 1)
                self.assertAlmostEqual(h["net"], max(0, h["share"] - h["came"]))
        for c, s in self.specs.items():
            flagged = {(b["side"], b["phase"]) for b in s["bars"] if b["hole"]}
            ph = {"pp": "Powerplay", "mid": "Middle", "death": "Death"}
            real = {(h["side"], ph[h["phase"]]) for h in self.plans[c]["A"]["holes"] if "rank" in h and S.is_hole(h)}
            self.assertEqual(flagged, real, c)

    def test_a_trade_for_the_same_job_counts_against_what_left(self):
        hole = lambda c, k: next(h for h in self.plans[c]["A"]["holes"] if h["key"] == k)
        rr = hole("RR", "bowl_pp")                                  # Shami bowled 30 powerplay overs for Lucknow in 2026: more than left Rajasthan
        self.assertEqual(rr["cameWho"][0], "Mohammed Shami")
        self.assertTrue(rr["came"] > rr["share"] and not M.SC.is_hole(rr))
        self.assertNotIn("New-ball pace", [w["need"] for w in self.specs["RR"]["wish"] if w["real"]])
        dc = hole("DC", "bat_mid")                                  # Pant's middle-overs runs came the other way
        self.assertTrue("Rishabh Pant" in dc["cameWho"] and not M.SC.is_hole(dc))
        srh = hole("SRH", "bowl_mid")                               # the need there is spin: the fast bowlers who came in do not count
        self.assertTrue(srh["came"] == 0 and not srh["cameWho"] and M.SC.is_hole(srh))
        mi = hole("MI", "bowl_pp")                                  # still a hole with Arshdeep counted: ninth of ten, and more left than came
        self.assertEqual(mi["cameWho"], ["Arshdeep Singh"])
        self.assertTrue(M.SC.is_hole(mi) and 0 < mi["net"] < mi["share"])
        self.assertIn("Arshdeep came in", self.specs["MI"]["wish"][0]["why"])
        self.assertIn("Khaleel came in", self.specs["SRH"]["wish"][0]["why"])
        for c, R in self.plans.items():                             # every arrival counted is a traded player doing that job
            traded = {r["name"] for r in self.a["teams"][c]["retained"] if r.get("traded")}
            for h in R["A"]["holes"]:
                for n in h.get("cameWho", []):
                    self.assertIn(n, traded)
                    self.assertTrue(M.SC.fits(self.W, n, h["key"]))

    def test_who_came_the_other_way_is_a_gain_not_a_cover(self):
        got = {c: [r["text"] for r in s["big"]["rows"] if r.get("gain")] for c, s in self.specs.items() if s["big"]}
        self.assertEqual({c: v for c, v in got.items() if v}, {"PBKS": ["Hardik Pandya came the other way"], "DC": ["Rishabh Pant came the other way"],
                                                               "LSG": ["Kuldeep Yadav came the other way"]})   # Arshdeep covers Hardik's overs at MI: a cover, not a gain
        for c in ("PBKS", "DC"):                                    # the verdict is on his job, whatever came the other way
            self.assertEqual((self.specs[c]["big"]["tone"], self.specs[c]["big"]["verdict"]), ("bad", "A real hole"))
        self.assertIn("But Arshdeep's 53 overs are not replaced", self.specs["PBKS"]["facts"]["say"]["big"])   # not "his": Hardik was just named
        self.assertLessEqual(max(len(s["big"]["rows"]) for s in self.specs.values() if s["big"]), 4)
        hardik = self.W.scout["players"][self.W.key("Hardik Pandya")][M.SEASON]
        self.assertEqual(hardik["team"], "MI")
        self.assertIn(f"{sum(hardik['bat'][p][0] for p in M.SC.PH)} runs", next(r["sub"] for r in self.specs["PBKS"]["big"]["rows"] if r.get("gain")))

    def test_a_player_lost_after_retention_day_is_named_and_his_job_is_answered(self):
        """Marco Jansen (PBKS, 30 Nov 2026) and Mitchell Marsh (LSG, 13 Dec 2026) retired from the IPL after being retained."""
        for c, n in (("PBKS", "Marco Jansen"), ("LSG", "Mitchell Marsh")):
            t = self.a["teams"][c]
            self.assertNotIn(n, [r["name"] for r in t["retained"]])
            self.assertEqual((len(t["retained"]) + t["slots"], sum(1 for r in t["retained"] if r.get("overseas")) + t["overseasSlots"]), (25, 8))
            self.assertTrue(self.a["exits"][n]["status"] == "retired" and self.a["exits"][n]["url"].startswith("https://") and t["purseNote"])
            also = self.plans[c]["A"]["also"]
            self.assertEqual(also["name"], n)                       # shown by his full name, not his scorecard name
            self.assertIn(n, [d["name"] for d in self.plans[c]["A"]["deps"]])
            self.assertGreaterEqual(also["m"], M.SC.ALSO_GAMES)
        self.assertEqual({c: (R["A"]["also"] or {}).get("name") for c, R in self.plans.items() if R["A"]["also"]}, {"PBKS": "Marco Jansen", "LSG": "Mitchell Marsh"})
        lsg, pbks = self.specs["LSG"], self.specs["PBKS"]
        self.assertEqual((lsg["title"][0], pbks["title"][0]), ("Pant traded. Marsh retired.", "Arshdeep traded. Jansen retired."))
        marsh = self.W.scout["players"]["MR Marsh"][M.SEASON]
        runs = sum(marsh["bat"][p][0] for p in M.SC.PH)
        self.assertIn(f"And Marsh's {runs} runs have gone too.", lsg["facts"]["say"]["holes"])
        jansen = self.W.scout["players"]["M Jansen"][M.SEASON]
        self.assertIn(f"And Jansen's {sum(jansen['bowl'][p][0] for p in M.SC.PH) // 6} overs have gone too.", pbks["facts"]["say"]["holes"])
        # Marsh opened: powerplay runs get a list of their own at Lucknow; Jansen's new-ball overs were already a top need at Punjab
        self.assertEqual([w["hole"]["key"] for w in self.plans["LSG"]["wish"] if w["extra"]], ["bat_pp"])
        self.assertEqual(lsg["needs"][-1], "Powerplay runs")
        self.assertFalse([w for w in self.plans["PBKS"]["wish"] if w["extra"]])
        self.assertIn("bowl_pp", [w["hole"]["key"] for w in self.plans["PBKS"]["wish"]])
        self.assertIn("Mitchell Marsh", lsg["left"]["names"])
        self.assertIn("Marco Jansen", pbks["left"]["names"])
        # and the richest team now chasing an opener is a rival wherever Nissanka is Plan A
        for c in ("RCB", "KKR", "SRH"):
            w = next(w for w in self.plans[c]["wish"] if w["plan"][0]["name"] == "Pathum Nissanka")
            self.assertIn("LSG", [r["code"] for r in w["rivals"]])

    def test_a_team_that_named_its_captaincy_options_gets_all_of_them_unranked(self):
        lsg, cap = self.specs["LSG"], self.a["captains"]["LSG"]
        self.assertTrue(cap["status"] == "vacant" and cap["optionsSource"] and cap["optionsUrl"].startswith("https://"))
        kept = {r["name"] for r in self.a["teams"]["LSG"]["retained"]}
        first = lsg["wish"][0]["plans"][0]
        self.assertEqual([o["name"] for o in first["options"]], [o["name"] for o in cap["options"]])
        self.assertTrue(first["own"] and all(o["name"] in kept for o in first["options"]) and not lsg["wish"][0]["rivals"])
        self.assertIn("led Hyderabad in 13 IPL games", next(o["note"] for o in first["options"] if o["name"] == "Aiden Markram"))
        self.assertEqual(lsg["ask"], "Markram or Pooran?")           # Marsh, the third name, retired from the IPL on 13 Dec 2026: only kept players are options
        self.assertNotIn("Mitchell Marsh", [o["name"] for o in first["options"]])
        self.assertIn("Two options are already inside: Markram and Pooran.", lsg["facts"]["say"]["wish1"])
        self.assertEqual([p["name"] for p in self.specs["KKR"]["wish"][0]["plans"]], ["Rinku Singh", "Nitish Rana"])   # no options named: the vice-captain
        led = {n: self.W.caps[n]["m"] for n in self.W.final if n in self.W.caps}   # who on the auction list has captained in the IPL, and how often
        self.assertEqual(led["Nitish Rana"], 14)
        self.assertTrue(len(led) > 1 and all(m < 5 for n, m in led.items() if n != "Nitish Rana"))   # Karun Nair led three games: "only Rana has led" would be false
        for c in ("KKR", "LSG"):
            line = self.specs[c]["facts"]["say"]["wish1"]
            self.assertIn("only Nitish Rana has captained a full IPL season.", line)
            self.assertNotIn("has led in the IPL", line)

    def test_a_plan_a_who_cost_more_than_the_purse_is_flagged(self):
        seen = []
        for c, s in self.specs.items():
            purse = self.a["teams"][c]["purseLeft"]
            for w in s["wish"]:
                for p in w["plans"]:
                    price = self.W.prices.get(p["name"])
                    want = p["tag"] == "Plan A" and bool(price) and price[0] > purse
                    self.assertEqual(bool(p.get("dear")), want, (c, p["name"]))
                    if want:
                        seen.append((c, p["name"]))
                        self.assertIn("whole purse", p["facts"][-1])
                        self.assertIn("Only if his price falls.", s["facts"]["say"][f"wish{w['n']}"])
        self.assertEqual(seen, [("GT", "Trent Boult")])

    def test_phase_numbers_match_the_overs_file(self):
        """The scout file (Cricsheet) against the season's over-by-over file: each team's runs per phase, batting and bowling."""
        sched = {r["no"]: r for r in M.rows_csv("data/seasons/2026/Schedule.csv")}
        runs = {}
        for r in M.rows_csv("data/seasons/2026/Overs.csv"):
            m = sched[r["match_no"]]
            if int(r["innings"]) > 2:
                continue
            bat = m["inn1_team"] if r["innings"] == "1" else m["inn2_team"]
            bowl = m["t2"] if bat == m["t1"] else m["t1"]          # the other side, also when rain meant it never batted
            o = int(r["over"])
            p = "pp" if o <= 6 else "mid" if o <= 15 else "death"
            for k in ((bat, "bat", p), (bowl, "bowl", p)):
                runs[k] = runs.get(k, 0) + int(r["runs"])
        for c, t in self.W.scout["teams"].items():
            for side, word in (("bat", "rr"), ("bowl", "econ")):
                for p in ("pp", "mid", "death"):
                    x = t[f"{side}_{p}"]
                    self.assertLess(abs(runs[(c, side, p)] - x[word] * x["balls"] / 6), 1.01, (c, side, p))
        for k in ("bat_pp", "bat_mid", "bat_death", "bowl_pp", "bowl_mid", "bowl_death"):
            self.assertEqual(sorted(t[k]["rank"] for t in self.W.scout["teams"].values()), list(range(1, 11)), k)

    def test_names_are_never_matched_to_another_player(self):
        W = self.W
        self.assertEqual(W.key("Suryakumar Yadav"), "SA Yadav")
        self.assertNotEqual(W.key("Sachin Yadav"), "SA Yadav")             # the short name is already Suryakumar's
        self.assertEqual((W.key("Rohit Sharma", "MI"), W.key("Rinku Singh", "KKR")), ("RG Sharma", "RK Singh"))
        self.assertEqual(W.key("Hardik Pandya"), "HH Pandya")
        self.assertEqual(sum(self.W.scout["players"]["SV Samson"]["2026"]["bat"][p][0] for p in ("pp", "mid", "death")), 477)
        self.assertEqual((W.key("Mohd. Arshad Khan", "GT"), W.key("Shahrukh Khan", "GT")), ("Arshad Khan", "M Shahrukh Khan"))
        self.assertEqual(W.key("Prabhsimran Singh"), "P Simran Singh")
        self.assertEqual((W.role["T. Natarajan"], W.role["Mohammad Siraj"], W.role["Lungisani Ngidi"]), ("bowl", "bowl", "bowl"))
        for c, R in self.plans.items():
            t = self.a["teams"][c]
            keys = [W.key(r["name"], c) for r in t["retained"]]
            kept = set(keys) - {None}
            self.assertEqual(len(kept), len([k for k in keys if k]), c + ": two kept players matched to one record")
            self.assertFalse(kept & {d["key"] for d in R["A"]["deps"]}, c)             # nobody the team kept is counted as gone
            played = {k for k, e in W.scout["players"].items() if e.get("2026", {}).get("team") == c and e["2026"]["m"] > 0}
            self.assertFalse(played - kept - {d["key"] for d in R["A"]["deps"]}, c)   # everyone who played in 2026 is kept or gone
            released = {W.key(r["name"], c) for r in t["released"]} | {r["name"] for r in t["released"]}
            elsewhere = {W.key(r["name"], o) for o, ot in self.a["teams"].items() if o != c for r in ot["retained"]}
            for d in R["A"]["deps"]:                                                   # and everyone gone was released or traded, or retired after being kept (exits)
                if d["m"] > 0:
                    self.assertTrue(d["key"] in released or d["name"] in released or d["key"] in elsewhere or d["name"] in W.exits, (c, d["name"]))

    def test_wish_lists_come_from_the_official_list_and_fit_the_room(self):
        for c, R in self.plans.items():
            t = self.a["teams"][c]
            own = {r["name"] for r in t["released"]}
            seen, plan_as = set(), []
            for w in R["wish"]:
                self.assertTrue(1 <= len(w["plan"]) <= 3)
                self.assertFalse(w["plan"][0]["thin"], (c, w["plan"][0]["name"]))      # named on thin evidence: never Plan A
                plan_as.append(w["plan"][0])
                for r in w["plan"]:
                    self.assertIn(r["name"], self.W.final)
                    self.assertNotIn(r["name"], own, c)             # a team does not shop for the players it just let go
                    self.assertNotIn(r["name"], seen, c); seen.add(r["name"])
                    self.assertTrue(M.SC.fits(self.W, r["name"], w["hole"]["key"]))
                for x in w["rivals"]:
                    o = self.a["teams"][x["code"]]
                    self.assertTrue(x["code"] != c and o["slots"] > 0 and o["purseLeft"] >= self.W.final[w["plan"][0]["name"]]["base"] + 3)
                    if w["plan"][0]["overseas"]:
                        self.assertGreater(o["overseasSlots"], 0)
                back = w["back"]                                    # a buy-back: the team's own released player, and better than its whole plan
                if back:
                    self.assertTrue(back["name"] in own or self.W.key(back["name"]) in {self.W.key(n, c) for n in own})
                    self.assertGreater(back["z0"], max(r["z0"] for r in w["plan"]))
                    self.assertLessEqual(len(w["plan"]), 2)
            self.assertLessEqual(sum(1 for r in plan_as if r["overseas"]), t["overseasSlots"], c)
            self.assertLessEqual(len([w for w in R["wish"] if not w.get("extra")]), 3)
            self.assertLessEqual(len([w for w in R["wish"] if w.get("extra")]), 1)
        mi = {w["need"]: [p["name"] for p in w["plans"] if p.get("back")] for w in self.specs["MI"]["wish"]}
        self.assertEqual(mi, {"New-ball pace": ["Deepak Chahar"], "A finisher": [], "Middle-overs spin": []})   # Lomror never played for MI in 2026; Ghazanfar does not beat the plan
        dc = {w["need"]: [p["name"] for p in w["plans"] if p.get("back")] for w in self.specs["DC"]["wish"]}
        self.assertEqual(dc["Powerplay runs"], ["Pathum Nissanka"])
        for s in self.specs.values():                               # what a buy-back costs is for the room to decide: never promised
            self.assertFalse(any("for less" in line for _, line in s["voiceover"]) or "for less" in s["yt"]["description"])
        self.assertFalse(any(p.get("back") for w in self.specs["CSK"]["wish"] for p in w["plans"]))

    def test_players_in_the_talk_were_named_for_the_team_and_are_not_our_picks(self):
        for c, R in self.plans.items():
            named = {row["player"] for row in self.W.experts.get(c, [])} | {m["player"] for m in self.W.manual if m.get("team") == c}
            picked = {r["name"] for w in R["wish"] for r in w["plan"]}
            for x in R["talk"]:
                self.assertIn(x["name"], named); self.assertNotIn(x["name"], picked); self.assertIn(x["name"], self.W.final)
                self.assertTrue(x["talk"])
                self.assertIn(x["why"], ("norecord", "notneed", "lower", "thin"))
                if x["why"] == "norecord":
                    self.assertTrue(x["m"] == 0 or x["last"] < M.SC.OLDEST)
                if x["why"] == "notneed":
                    self.assertNotIn(x["need"], [w["hole"]["key"] for w in R["wish"]])
        csk = {x["name"]: x for x in self.specs["CSK"]["talk"]}
        self.assertEqual(csk["Ben Stokes"]["fact"], "Only 3 IPL games since 2021")
        self.assertIn("6th of 10", csk["Matheesha Pathirana"]["read"])
        for s in self.specs.values():                            # discussed, never "recommended"
            self.assertNotIn("recommend", str(s).lower())

    def test_money_is_the_purse_against_last_years_bidding_wars(self):
        buys = sorted((r["price"] for t in M.J("data/auction/2026.json")["teams"].values() for r in t.get("bought", [])), reverse=True)[:5]
        self.assertAlmostEqual(M.war_price(), sum(buys) / 5)
        for c, s in self.specs.items():
            t, f = self.a["teams"][c], s["facts"]
            must = max(0, 18 - len(t["retained"]))
            self.assertEqual(f["wars"], int((t["purseLeft"] - must * 0.3) // f["war"]))
            self.assertAlmostEqual(f["rest"], t["purseLeft"] - f["wars"] * f["war"])
            self.assertGreaterEqual(f["rest"], 0)
            self.assertEqual(s["money"]["purse"], f"{t['purseLeft']:.2f}")
            self.assertIn(str(len(t["retained"])) + " kept", s["money"]["room"])

    def test_every_scene_has_a_line_and_lasts_as_long_as_it_takes_to_say(self):
        for c, s in self.specs.items():
            tm, vo, say = s["timing"], s["voiceover"], s["facts"]["say"]
            self.assertEqual(set(tm), set(say))
            self.assertEqual(len(vo), len(tm))
            self.assertEqual([x[0] for x in vo], sorted(x[0] for x in vo))
            for k, d in tm.items():
                self.assertGreaterEqual(d + 1e-9, len(say[k].split()) / M.WPS, (c, k))
            self.assertLessEqual(sum(tm.values()), 70, c)
            self.assertEqual(len([k for k in tm if k.startswith("wish")]), len(s["wish"]))
            self.assertEqual("talk" in tm, bool(s["talk"]))

    def test_text_fits_youtube(self):
        for c, s in self.specs.items():
            yt = s["yt"]
            self.assertLessEqual(len(yt["title"]), 100); self.assertLessEqual(len(yt["description"] + M.FOOT), 5000)
            self.assertLessEqual(len(",".join(yt["tags"])), 500)
            self.assertEqual(len(set(yt["tags"])), len(yt["tags"]))
            self.assertEqual(s["slug"], f"auction-plan-{c.lower()}-{M.AUCTION}")


if __name__ == "__main__":
    unittest.main(verbosity=1)
