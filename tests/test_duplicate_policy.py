import sys
import unittest
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from okki_mail_skill.duplicate_policy import group_similar_inquiries


class DuplicatePolicyTests(unittest.TestCase):
    def test_first_captured_mail_is_primary_and_followers_are_duplicate_only(self):
        records = [
            {
                "mail_id": "newer-mail",
                "preliminary_class": "valid",
                "customer_email": "buyer@example.com",
                "customer_name": "Buyer",
                "company_name": "Example Industrial",
                "body_text_raw": (
                    "Name: Buyer\nE-mail: buyer@example.com\n"
                    "Message: Please quote a 20 t/h grinding line.\n"
                    "From: https://site-a.example/grinding/"
                ),
                "website_source": "https://site-a.example/grinding/",
            },
            {
                "mail_id": "older-mail",
                "preliminary_class": "valid",
                "customer_email": "buyer@example.com",
                "customer_name": "Buyer",
                "company_name": "Example Industrial",
                "body_text_raw": (
                    "Name: Buyer\nE-mail: buyer@example.com\n"
                    "Message: Please quote a 20 t/h grinding line.\n"
                    "From: https://site-b.example/cement/"
                ),
                "website_source": "https://site-b.example/cement/",
            },
        ]

        decisions = group_similar_inquiries(records)

        self.assertEqual(decisions[0].role, "primary")
        self.assertEqual(decisions[0].duplicate_rank, 1)
        self.assertTrue(decisions[0].should_research)
        self.assertEqual(decisions[0].label_mode, "normal")
        self.assertEqual(decisions[1].role, "duplicate")
        self.assertEqual(decisions[1].duplicate_of_mail_id, "newer-mail")
        self.assertEqual(decisions[1].duplicate_rank, 2)
        self.assertGreater(decisions[1].similarity, 0.95)
        self.assertFalse(decisions[1].should_research)
        self.assertFalse(decisions[1].delete_allowed)
        self.assertEqual(decisions[1].planned_labels, ("重复邮件",))

    def test_same_text_from_different_customers_is_not_auto_duplicated(self):
        common_body = "Message: Please send price and specifications for a ball mill."
        records = [
            {
                "mail_id": "mail-a",
                "preliminary_class": "valid",
                "customer_email": "alice@example.com",
                "body_text_raw": common_body,
            },
            {
                "mail_id": "mail-b",
                "preliminary_class": "valid",
                "customer_email": "bob@example.com",
                "body_text_raw": common_body,
            },
        ]

        decisions = group_similar_inquiries(records)

        self.assertEqual([item.role for item in decisions], ["unique", "unique"])
        self.assertTrue(all(item.should_research for item in decisions))

    def test_missing_strong_customer_identity_is_not_auto_duplicated(self):
        records = [
            {
                "mail_id": "mail-a",
                "preliminary_class": "valid",
                "body_text_raw": "Message: Need a crusher.",
            },
            {
                "mail_id": "mail-b",
                "preliminary_class": "valid",
                "body_text_raw": "Message: Need a crusher.",
            },
        ]

        decisions = group_similar_inquiries(records)

        self.assertEqual([item.role for item in decisions], ["unique", "unique"])

    def test_similarity_must_be_strictly_greater_than_threshold(self):
        records = [
            {
                "mail_id": "mail-a",
                "preliminary_class": "valid",
                "customer_email": "buyer@example.com",
                "body_text_raw": "Message: identical requirement",
            },
            {
                "mail_id": "mail-b",
                "preliminary_class": "valid",
                "customer_email": "buyer@example.com",
                "body_text_raw": "Message: identical requirement",
            },
        ]

        decisions = group_similar_inquiries(records, similarity_threshold=1.0)

        self.assertEqual([item.role for item in decisions], ["unique", "unique"])

    def test_d_e_n_delete_precedence_over_duplicate_similarity(self):
        records = [
            {
                "mail_id": "spam-a",
                "preliminary_class": "D",
                "customer_email": "sender@example.com",
                "body_text_raw": "Postmaster storage warning with malicious release link",
            },
            {
                "mail_id": "spam-b",
                "preliminary_class": "D",
                "customer_email": "sender@example.com",
                "body_text_raw": "Postmaster storage warning with malicious release link",
            },
        ]

        decisions = group_similar_inquiries(records)

        self.assertEqual([item.role for item in decisions], ["non_valid", "non_valid"])
        self.assertTrue(all(item.delete_allowed for item in decisions))
        self.assertTrue(all(item.duplicate_of_mail_id is None for item in decisions))
        self.assertTrue(all(item.planned_labels == () for item in decisions))


if __name__ == "__main__":
    unittest.main()
