"""문제 3 — 기능 · 테스트 ID 검사. 검증 기준의 번호가 아니라 매핑과 주석을 본다(공통 로직: catalog/tests/ids.py)."""

from django.test import SimpleTestCase

from catalog.tests import ids


class IdTest(SimpleTestCase):
    def test_map_ids(self):
        self.assertEqual(ids.map_errors(ids.read_map()), [])

    def test_comments_match_map(self):
        self.assertEqual(ids.problem_comment_errors(3), [])
