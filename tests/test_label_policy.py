import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from okki_mail_skill.label_policy import plan_customer_labels


class LabelPolicyTests(unittest.TestCase):
    def test_customer_provided_country_wins_and_missing_label_has_no_color_instruction(self):
        plan = plan_customer_labels(
            customer_provided_country="Philippines",
            company_country="New Zealand",
            products=["生物炭"],
            catalog={"生物炭": {"category": "product", "color": "red"}},
        )

        self.assertEqual(plan.country_label, "菲律宾")
        self.assertEqual(plan.country_source, "customer_provided")
        self.assertEqual(plan.existing_labels, ("生物炭",))
        self.assertEqual(
            plan.labels_to_create,
            ({"name": "菲律宾", "category": "country"},),
        )

    def test_missing_product_is_created_without_a_color_requirement(self):
        plan = plan_customer_labels(
            customer_provided_country="菲律宾",
            company_country=None,
            products=["热解设备"],
            catalog={"菲律宾": {"category": "country", "color": "green"}},
        )

        self.assertEqual(plan.existing_labels, ("菲律宾",))
        self.assertEqual(
            plan.labels_to_create,
            ({"name": "热解设备", "category": "product"},),
        )

    def test_company_country_is_fallback_when_customer_country_is_missing(self):
        plan = plan_customer_labels(
            customer_provided_country=None,
            company_country="New Zealand",
            products=[],
            catalog={},
        )

        self.assertEqual(plan.country_label, "新西兰")
        self.assertEqual(plan.country_source, "company_research")
        self.assertEqual(
            plan.labels_to_create,
            ({"name": "新西兰", "category": "country"},),
        )


if __name__ == "__main__":
    unittest.main()
