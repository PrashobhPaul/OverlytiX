#!/usr/bin/env python3
"""Tests for scripts/build_auction_review.py (the IPL 2027 auction report card).

Run: python3 scripts/test_auction_review.py
"""
import copy, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_auction_review as R  # noqa: E402

ROOT = os.path.dirname(HERE)


def J(rel):
    return json.load(open(os.path.join(ROOT, rel), encoding="utf-8"))


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.R = R.Review()
        cls.out = cls.R.build()
        cls.live = J("data/auction/live-2027.json")

    def test_bids_reconcile_with_official_sales(self):
        self.assertEqual(R.check_bids(self.R.bids, self.R.sold), [])

    def test_a_wrong_bid_is_refused(self):
        bad = copy.deepcopy(self.R.bids)
        bad["teams"]["CSK"][0]["last"] = 0.35                   # Daksh Kamra was sold for 30 lakh
        self.assertTrue(R.check_bids(bad, self.R.sold))
        bad = copy.deepcopy(self.R.bids)
        bad["teams"]["CSK"].append({"player": "Matheesha Pathirana", "bids": 1, "last": 30.0, "won": False})   # above the sale
        self.assertTrue(R.check_bids(bad, self.R.sold))

    def test_money_matches_the_official_feed(self):
        for c, t in self.out["teams"].items():
            self.assertAlmostEqual(t["money"]["left"], self.live["purses"][c]["official"]["left"], places=2, msg=c)
            self.assertAlmostEqual(t["money"]["spent"], sum(s["price"] for s in self.live["sold"] if s["team"] == c), places=2)
        self.assertEqual(self.out["summary"]["sold"], len(self.live["sold"]))

    def test_csk_purse_includes_livingstone_refund(self):
        """Livingstone retired on the morning of the auction: Rs 6 cr went back, 34.05 in all (official retained total 95.95)."""
        csk = self.out["teams"]["CSK"]
        self.assertEqual(csk["before"]["purse"], 34.05)
        self.assertIn("Liam Livingstone", [e["name"] for e in csk["before"]["exits"]])
        a = J("data/auction/2027.json")
        self.assertNotIn("Liam Livingstone", [r["name"] for r in a["teams"]["CSK"]["retained"]])
        self.assertEqual(a["exits"]["Liam Livingstone"]["status"], "retired")

    def test_every_team_answers_three_questions(self):
        self.assertEqual(sorted(self.out["teams"]), sorted(R.ORDER))
        self.assertEqual(sorted(self.out["table"]), sorted(R.ORDER))
        for c, t in self.out["teams"].items():
            self.assertEqual([a["q"] for a in t["answers"]], ["Did they fix their weaknesses?", "Did they go after the right players?", "Could they have gone harder?"])
            self.assertTrue(all(a["lines"] for a in t["answers"]), c)
            self.assertIn(t["grade"], [g for _, g in R.GRADES])
            self.assertLessEqual(abs(sum(t["parts"].values()) - t["score"]), 1)
            self.assertTrue(t["headline"] and t["headline"][0].isupper() or t["headline"][0] == "₹", c)

    def test_table_is_ordered_by_score(self):
        s = [self.out["teams"][c]["score"] for c in self.out["table"]]
        self.assertEqual(s, sorted(s, reverse=True))

    def test_bid_steps(self):
        self.assertEqual([R.step(x) for x in (0.6, 1.5, 3.0, 8.8, 27.75)], [0.05, 0.1, 0.2, 0.2, 0.25])

    def test_lost_wars_read_the_purse_at_that_moment(self):
        lost = lambda c, n: next(x for x in self.out["teams"][c]["lost"] if x["name"] == n)
        # CSK had the money for one more bid on Pathirana when he was sold, not at the end
        self.assertEqual(lost("CSK", "Matheesha Pathirana")["verdict"], "chose")
        # LSG stopped one bid short of RR on Nahid Rana and finished with 16.8 unspent; since 17 Dec their death
        # bowling counts as covered (Chameera's form outside the IPL), so it is "could", no longer a "miss"
        self.assertEqual(lost("LSG", "Nahid Rana")["verdict"], "could")
        # RCB had 14.15 when Stokes went for 14; the next bid, 14.25, was beyond them
        self.assertEqual(lost("RCB", "Ben Stokes")["verdict"], "priced")

    def test_plan_hits_and_buy_back(self):
        csk = self.out["teams"]["CSK"]
        self.assertEqual(next(a for a in csk["after"] if a["key"] == "bat_mid")["planHit"], "A")       # Nitish Rana
        veer = next(b for b in csk["buys"] if b["name"] == "Prashant Veer")
        self.assertTrue(veer["buyBack"])
        self.assertEqual(veer["was"]["price"], 14.2)

    def test_no_link_or_markup_in_text(self):
        text = json.dumps(self.out, ensure_ascii=False)
        for bad in ("http://", "https://", "<", ">"):
            self.assertNotIn(bad, json.dumps([t["answers"] for t in self.out["teams"].values()], ensure_ascii=False))
        self.assertIn("₹", text)

    def test_runs_against_par_agree_with_the_scorecards(self):
        """Overall economy from the scout splits equals the season bowling cards (a second way of counting)."""
        import csv
        def balls(o):
            o = float(o); w = int(o); return w * 6 + round((o - w) * 10)
        for name in ("Avesh Khan", "Tushar Deshpande", "Deepak Chahar", "Trent Boult"):
            b = r = 0
            for y in ("2025", "2026"):
                for row in csv.DictReader(open(os.path.join(ROOT, "data", "seasons", y, "Bowling.csv"), encoding="utf-8")):
                    if row["player"] == name:
                        b += balls(row["overs"]); r += int(row["runs"])
            st = self.R.par.stat(name)
            self.assertEqual((st["balls"], st["runs"]), (b, r), name)

    def test_bowlers_who_leak_runs_are_not_proof(self):
        csk = self.out["teams"]["CSK"]
        pp = next(a for a in csk["after"] if a["key"] == "bowl_pp")
        self.assertEqual(pp["status"], "leaky")
        leaks = {b["name"] for b in csk["buys"] if (b.get("runs") or {}).get("plus", 0) >= R.LEAK}
        self.assertEqual(leaks, {"Avesh Khan", "Tushar Deshpande"})
        for t in self.out["teams"].values():
            for a in t["after"] + t["alsoAfter"]:
                if a["status"] == "proof" and a["key"] in R.BOWL_NEEDS:
                    job = self.R.par.for_job(a["by"][0], a["key"])
                    self.assertTrue(job is None or job["plus"] <= R.SOUND, (t["code"], a))

    def test_never_bid_on_is_affordable_unbid_and_clearly_better(self):
        bids = J("data/auction/bids-2027.json")["teams"]
        for c, t in self.out["teams"].items():
            mine = {r["player"] for r in bids.get(c, [])}
            for g in t["ignored"]:
                self.assertNotIn(g["name"], mine)
                self.assertLessEqual(g["price"], g["purseThen"])
                self.assertLessEqual(g["runs"]["plus"], -1.0)
                self.assertNotEqual(g["team"], c)
        self.assertIn("Deepak Chahar", [g["name"] for g in self.out["teams"]["CSK"]["ignored"]])

    def test_every_team_has_sourced_views(self):
        for c, t in self.out["teams"].items():
            self.assertTrue(t.get("views") and t["views"]["experts"], c)
            for e in t["views"]["experts"]:
                self.assertIn(e["when"], ("before", "after"))
                self.assertNotRegex(e["said"], r"https?://")
        self.assertTrue(self.out["viewsSources"])

    def test_overview_adds_up(self):
        O = self.out["overview"]
        self.assertAlmostEqual(sum(r["cr"] for r in O["roles"]), O["spent"], places=2)
        self.assertEqual(sum(r["n"] for r in O["roles"]), len(self.live["sold"]))
        self.assertEqual([b["plus"] for b in O["bowlers"]], sorted(b["plus"] for b in O["bowlers"]))

    def test_outside_ipl_numbers_are_matched_and_measured_fairly(self):
        O = J("data/auction/scout-other-2027.json")
        self.assertEqual(O["players"]["Sonny Baker"]["cricsheet"], "S Baker")
        self.assertIn("t20i", O["players"]["Sonny Baker"]["comps"])
        for code, c in O["comps"].items():
            for ph, v in c["bowlPar"].items():
                self.assertTrue(1.0 < v < 2.0, (code, ph, v))          # runs per ball: a T20 average, not a typo
        for t in self.out["teams"].values():
            for a in t["after"] + t["alsoAfter"]:
                if a["status"] == "form":
                    self.assertIn("outside the IPL", a["detail"])

    def test_a_proven_bowler_traded_in_answers_the_need(self):
        mi = next(a for a in self.out["teams"]["MI"]["after"] if a["key"] == "bowl_pp")
        self.assertEqual((mi["status"], mi["by"][0]), ("proof", "Arshdeep Singh"))

    def test_captains_form_comes_from_the_scorecards(self):
        c = self.out["teams"]["CSK"]["captain"]
        self.assertEqual(c["name"], "Ruturaj Gaikwad")
        s26 = next(s for s in c["seasons"] if s["season"] == 2026)
        self.assertLess(s26["sr"], s26["leagueSr"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
