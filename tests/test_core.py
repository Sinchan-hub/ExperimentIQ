import unittest
import tempfile
from pathlib import Path
import pandas as pd
from core import validate, compare, analyze, sample_size, decide, revenue_impact, segment_analysis, revenue_test
from database import save_experiment, history, get_experiment
from generate_demo import make_demo

class StatisticsTests(unittest.TestCase):
    def test_known_example(self):
        r = compare(1000, 10000, 1150, 10000)
        self.assertAlmostEqual(r["uplift"], .015)
        self.assertAlmostEqual(r["relative_uplift"], .15)
        self.assertAlmostEqual(r["p_value"], .000616, delta=.00002)
        self.assertGreater(r["ci_low"], 0)
        self.assertLess(r["ci_low"], .015)
        self.assertGreater(r["ci_high"], .015)
    def test_equal_and_zero(self):
        self.assertEqual(compare(50,100,50,100)["p_value"], 1)
        r = compare(0,100,0,100)
        self.assertEqual(r["p_value"], 1)
        self.assertIsNone(r["relative_uplift"])
        self.assertLess(r["ci_low"], 0)
        self.assertGreater(r["ci_high"], 0)
    def test_sparse(self):
        self.assertIn("Fisher", compare(1,10,5,10)["test"])
    def test_size(self):
        self.assertGreater(sample_size(.1,.1),sample_size(.1,.2))
        self.assertGreater(sample_size(.1,.2,power=.9),sample_size(.1,.2,power=.8))
        with self.assertRaises(ValueError):
            sample_size(.9,.5)
    def test_validation(self):
        raw = pd.DataFrame({"user_id":["1","1","2","2","3","4","5"],
            "group":["control","control","control","treatment","treatment","control","treatment"],
            "converted":[1,1,0,1,2,0,1],
            "landing_page":["old_page","old_page","old_page","new_page","new_page","new_page","new_page"]})
        clean,audit = validate(raw)
        self.assertEqual(set(clean.user_id), {"1","5"})
        self.assertEqual(audit["exact_duplicates"],1)
        self.assertEqual(audit["conflicting_rows"],2)
        self.assertEqual(audit["invalid_rows"],1)
        self.assertEqual(audit["page_mismatch_rows"],1)
        self.assertTrue(audit["review_required"])
    def test_missing_columns(self):
        with self.assertRaises(ValueError): validate(pd.DataFrame({"group":["A"]}))
    def test_srm(self):
        raw = pd.DataFrame({"group":["control"]*90+["treatment"]*10, "converted":[0]*100})
        self.assertLess(analyze(raw)["srm_p"],.01)
    def test_decisions(self):
        r = compare(1000,10000,1400,10000); r["srm_p"]=1.
        audit={"review_required":False}
        self.assertEqual(decide(r,audit,.005,True,True,5000)[0],"CONSIDER ROLLOUT")
        self.assertEqual(decide(r,audit,.005,False,True,5000)[0],"HOLD")
        self.assertEqual(decide(r,audit,.005,True,False,5000)[0],"HOLD")
        self.assertEqual(decide(r,audit,.005,True,True,20000)[0],"HOLD")
        self.assertEqual(decide(r,{"review_required":True},.005,True,True,5000)[0],"INVESTIGATE")
        harm=compare(1400,10000,1000,10000); harm["srm_p"]=1.
        self.assertEqual(decide(harm,audit,.005,True,True,5000)[0],"RETAIN CONTROL")
    def test_revenue(self):
        r=compare(1000,10000,1150,10000)
        self.assertAlmostEqual(revenue_impact(r,100000,1000)["monthly"],1500000)
    def test_segment_and_revenue(self):
        df = make_demo()
        detail=segment_analysis(df,"device")
        self.assertEqual(len(detail),2)
        self.assertTrue((detail.holm_p>=detail.p_value).all())
        self.assertIsNotNone(revenue_test(df))
    def test_demo_and_database(self):
        df,audit=validate(make_demo()); r=analyze(df)
        self.assertEqual(audit["clean_rows"],20000)
        self.assertEqual(r["n_a"],10000)
        self.assertFalse(audit["review_required"])
        payload={"result":r,"decision":"HOLD"}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"db.sqlite"
            eid=save_experiment("Demo","Synthetic","Test",payload,path)
            self.assertEqual(history(path)[0][-1],20000)
            self.assertEqual(get_experiment(eid,path),payload)

if __name__ == "__main__":
    unittest.main()
