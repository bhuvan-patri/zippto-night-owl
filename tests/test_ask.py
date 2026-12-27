"""Exercise the deployed public aggregates. Run python -m unittest discover -s tests."""
import unittest
from pathlib import Path

import pandas as pd

from ask import HELP, respond


class AskTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = Path(__file__).resolve().parents[1] / "data"
        cls.facts = pd.read_parquet(data / "facts.parquet")
        cls.repeats = pd.read_parquet(data / "repeats.parquet")

    def ask(self, text, **overrides):
        scope = {"city": "All", "store": "All", "period": "Post",
                 "band": "All", "arm": "All", **overrides}
        original = scope.copy()
        answer = respond(text, scope, self.facts, self.repeats)
        self.assertEqual(scope, original)
        return answer

    def test_reference_answers_ignore_dashboard_filters(self):
        expected = ["316,981", "32,123,771.74", "16.89%", "475.08", "80.31%", "-₹21.52",
                    "Hyderabad", "85.72%", "2.72%", "3,702", "102,224", "14.85%"]
        for number, value in enumerate(expected, start=1):
            with self.subTest(number=number):
                text = self.ask(f"Q{number}", city="Mumbai", period="Pre")
                self.assertIn(value, text)
                self.assertIn("independent of filters", text)

    def test_recompute_from_facts(self):
        for query, value in [
            ("Delivered orders all 16 weeks", "316,981"),
            ("Net GMV by city", "Mumbai ₹29,164,027.49"),
            ("Compare day and night AOV in Bombay", "Day ₹575.08 · Night ₹472.94"),
            ("Night share", "16.89%"),
            ("Night on-time %", "80.31%"),
            ("Total night margin", "-₹631,513.43"),
            ("Why are night orders losing money?", "-₹21.52 contribution"),
            ("Night vs day margin per order", "Day ₹97.17 · Night -₹21.52"),
            ("What is the night refund rate?", "2.72%"),
            ("Show W12 on-time % in Bengaluru", "67.86%"),
            ("Night orders by week", "W16 3,538"),
        ]:
            with self.subTest(query=query):
                self.assertIn(value, self.ask(query))

    def test_filters_and_overrides(self):
        text = self.ask("Night orders in Bangalore", city="Mumbai", store="SMUM00",
                        period="W12", band="Day", arm="control")
        self.assertIn("553", text)
        self.assertIn("W12 · Bengaluru · Night · control", text)
        self.assertIn("16.89%", self.ask("Night share", band="Night"))
        self.assertIn("29,343", self.ask("Night orders since launch", period="Pre"))
        self.assertIn("No matching", self.ask("Night orders before launch"))

    def test_rankings_and_group_comparisons(self):
        text = self.ask("Which city has the worst night margin per order?",
                        city="Mumbai", store="SMUM02")
        self.assertIn("Hyderabad -₹52.14 · Gurugram -₹50.65", text)
        self.assertIn("Bengaluru -₹1.77", self.ask("Best city by night margin"))
        self.assertIn("control 13,589 · free delivery 15,754",
                      self.ask("Night orders by experiment group", arm="control"))
        self.assertIn("SMUM02 2,311", self.ask("Night orders by store in Mumbai"))

    def test_exact_repeat_cohorts(self):
        self.assertIn("85.72%", self.ask("Night repeat rate"))
        self.assertIn("7,687", self.ask("How many repeat night buyers?"))
        self.assertIn("8,968", self.ask("How many night buyers?"))
        self.assertIn("control 83.26% · free delivery 88.11%", self.ask("Night repeat by group"))
        self.assertIn("14.69%", self.ask("W12 Mumbai free delivery night repeat rate"))
        self.assertIn("36.61%", self.ask("Repeat rate in SMUM03"))
        self.assertIn("SHYD02 36.95%", self.ask("Night repeat rate by store in Hyderabad"))

    def test_whole_trial_and_forecast(self):
        self.assertIn("14.85%", self.ask("Did free delivery lift orders?"))
        self.assertIn("-₹12.48", self.ask("Did the fee waiver work?"))
        self.assertIn("95% CI", self.ask("Was conversion significant?"))
        self.assertIn("fixed capacity", self.ask("Experiment margin"))
        self.assertIn("7.46%", self.ask("Was there a novelty effect?"))
        self.assertIn("Observational", self.ask("Do night users order more during the day too?"))
        self.assertIn("14,152", self.ask("Forecast night orders"))
        self.assertIn("full network only", self.ask("Forecast night orders in Mumbai"))

    def test_unsupported_input(self):
        for query in ["", "x" * 301, "How many cancelled orders?", "Median night margin",
                      "GMV in Delhi", "Show Pune orders", "DROP TABLE orders", "Forecast for January"]:
            with self.subTest(query=query):
                self.assertEqual(HELP, self.ask(query))
        self.assertIn("W01 to W16", self.ask("Night orders in W17"))
        self.assertIn("valid store", self.ask("Orders for SMUM99"))
        self.assertIn("one dimension", self.ask("Compare day and night AOV by city"))


if __name__ == "__main__":
    unittest.main()
