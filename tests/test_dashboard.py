import unittest
from pathlib import Path
from unittest.mock import patch
import tempfile
from streamlit.testing.v1 import AppTest
import database

class DashboardTests(unittest.TestCase):
    def test_demo_dashboard_and_save(self):
        root=Path(__file__).resolve().parents[1]
        # Redirect default-path functions via app imports, avoiding persistent demo history.
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"test.db"
            orig_save,orig_history,orig_get=database.save_experiment,database.history,database.get_experiment
            with patch("database.save_experiment", side_effect=lambda *args:orig_save(*args,path=db)), \
                 patch("database.history", side_effect=lambda:orig_history(db)), \
                 patch("database.get_experiment", side_effect=lambda eid:orig_get(eid,db)):
                at=AppTest.from_file(str(root/"app.py"), default_timeout=30).run()
                self.assertFalse(at.exception, str(at.exception))
                self.assertTrue(any(m.label=="Valid users" and m.value=="20,000" for m in at.metric))
                self.assertTrue(any(w.value.startswith("HOLD") for w in at.warning))
                at.checkbox[0].check().run()
                at.checkbox[1].check().run()
                self.assertFalse(at.exception, str(at.exception))
                self.assertTrue(any("CONSIDER ROLLOUT" in s.value for s in at.success))
                next(b for b in at.button if b.label=="Save experiment to SQLite").click().run()
                self.assertFalse(at.exception, str(at.exception))
                self.assertEqual(len(orig_history(db)),1)
    def test_upload_empty(self):
        root=Path(__file__).resolve().parents[1]
        at=AppTest.from_file(str(root/"app.py"), default_timeout=30).run()
        at.radio[0].set_value("Upload CSV").run()
        self.assertFalse(at.exception, str(at.exception))

if __name__=="__main__":
    unittest.main()
