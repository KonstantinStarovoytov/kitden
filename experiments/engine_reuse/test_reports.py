"""Small reports based on the pinned releases and the synthetic project."""

from unittest import TestCase

from .reports import UnsupportedReport, cost_summary, skill_summary


class Skills(TestCase):
    def setUp(self):
        target = {"name": "agents", "mode": "merge"}
        self.status = {
            "version": "0.38.7",
            "source": {"exists": True, "path": "/hidden", "skillignore": {"active": False}},
            "skill_count": 3,
            "duplicate_count": 0,
            "targets": [dict(target, status="merged", skills_enabled=True, synced_count=1)],
        }
        self.items = [
            {"name": name, "kind": "skill", "action": action, "is_sync": sync}
            for name, action, sync in [
                ("private", "remove", False),
                ("review", "modify", True),
                ("notes", "add", True),
            ]
        ]
        self.comparison = dict(target, synced=False, items=self.items)
        self.diff = {"targets": [self.comparison]}

    def test_local_copy_stays_local(self):
        self.assertEqual(
            skill_summary(self.status, self.diff),
            {
                "source_count": 3,
                "linked_count": 1,
                "differences": {"review": "review", "private": "keep local", "notes": "missing"},
            },
        )

    def test_unknown_action_has_no_advice(self):
        self.items[0]["is_sync"] = True
        self.assertEqual(skill_summary(self.status, self.diff)["differences"]["private"], "unknown")

    def test_ambiguous_reports(self):
        for change in (
            {"name": "another"},
            {"exclude": ["private"]},
            {"synced": True},
            {"items": self.items * 2},
            {"mode": "copy"},
        ):
            with self.subTest(change=change), self.assertRaises(UnsupportedReport):
                skill_summary(self.status, {"targets": [self.comparison | change]})
        for change in ({"version": "next"}, {"duplicate_count": 1}, {"skill_count": -1}):
            with self.subTest(change=change), self.assertRaises(UnsupportedReport):
                skill_summary(self.status | change, self.diff)


class Usage(TestCase):
    def setUp(self):
        self.period = {
            "coverage": {"unpriced": 0, "unmetered": 0},
            "incompleteRequestCount": 0,
            "totalTokens": 12000,
            "costUSD": 0.03,
            "provenance": "listPriceEstimate",
        }
        self.data = {
            "schemaVersion": 1,
            "currencyCode": "USD",
            "provider": "codex",
            "historyDays": 7,
            "historyCoverageIsEstablished": True,
            "bucketTimeZone": "UTC",
            "updatedAt": "2026-12-19T10:38:56Z",
            "history": self.period,
            "today": self.period,
            "account": "hidden",
        }

    def test_today_is_already_in_history(self):
        self.assertEqual(
            cost_summary([self.data]),
            {
                "days": 7,
                "scope": "host",
                "zone": "UTC",
                "coverage": "complete",
                "tokens": 12000,
                "estimate_usd": 0.03,
                "as_of": "2026-12-19T10:38:56+00:00",
            },
        )

    def test_waiting_is_different_from_measured_zero(self):
        self.period.update(totalTokens=0, costUSD=0, provenance="unknown")
        zero = cost_summary([self.data])
        self.assertEqual(
            (zero["coverage"], zero["tokens"], zero["estimate_usd"]), ("complete", 0, 0)
        )
        result = cost_summary([self.data | {"historyCoverageIsEstablished": False}])
        self.assertEqual(
            (result["coverage"], result["tokens"], result["estimate_usd"]), ("partial", None, None)
        )

    def test_partial_price_is_hidden(self):
        for change in (
            {"incompleteRequestCount": 1},
            {"coverage": {"unpriced": 1, "unmetered": 0}},
            {"totalTokens": None},
            {"costUSD": None},
            {"provenance": "unknown"},
        ):
            with self.subTest(change=change):
                result = cost_summary([self.data | {"history": self.period | change}])
                self.assertEqual((result["coverage"], result["estimate_usd"]), ("partial", None))

    def test_wrong_report(self):
        for change in (
            {"schemaVersion": 2},
            {"provider": "other"},
            {"historyDays": 1},
            {"updatedAt": "invalid"},
            {"history": self.period | {"costUSD": -1}},
        ):
            with self.subTest(change=change), self.assertRaises(UnsupportedReport):
                cost_summary([self.data | change])
