"""문제 2 — 기능 · 테스트 ID 검사. 검증 기준의 번호가 아니라 매핑과 주석을 본다(공통 로직: ids.py)."""

from django.test import SimpleTestCase

from catalog.tests import ids


class IdTest(SimpleTestCase):
    def test_map_ids(self):
        self.assertEqual(ids.map_errors(ids.read_map()), [])

    def test_comments_match_map(self):
        self.assertEqual(ids.problem_comment_errors(2), [])


class IdCheckerTest(SimpleTestCase):
    """검사가 잘못을 실제로 잡는지 — 일부러 틀린 매핑과 주석을 넣는다."""

    HEAD = "| 기능 ID | 기능 | 코드 | 테스트 | 번호 |\n|---|---|---|---|---|\n"
    SOURCE = "class A:\n    # 기능: 예 (P1) · F-PRICING-001 · T-PRICING-001-FUNC-001\n    def test_p1_x(self):\n        pass\n"
    LABEL = "catalog.tests.test_2_features.A.test_p1_x"

    def row(self, feature_id, cell=""):
        return f"| {feature_id} | 예 | 코드 | {cell} | P1 |\n"

    def test_catches_bad_format_and_duplicate(self):
        errors = "\n".join(ids.map_errors(self.HEAD + self.row("F-PRICE-1") + self.row("F-PRICE-1")))
        self.assertIn("형식이 아니다", errors)
        self.assertIn("중복된 기능 ID", errors)

    def test_skips_empty_test_cell(self):
        self.assertEqual(ids.map_errors(self.HEAD + self.row("F-PRICING-001")), [])

    def test_catches_comment_mismatch(self):
        def check(test_id):
            text = self.HEAD + self.row("F-PRICING-001", f"{test_id} → `{self.LABEL}`")
            return ids.comment_errors(text, self.SOURCE, "catalog.tests.test_2_features")

        self.assertEqual(check("T-PRICING-001-FUNC-001"), [])
        self.assertEqual(len(check("T-PRICING-001-FUNC-002")), 1)
