"""문제 2 회원가 — 재현 테스트(고치기 전 실패 · 고친 뒤 통과). 기준: harness/CONTRACT-2.md"""

from django.test import TestCase, override_settings

from catalog.tests.factories import make_category, make_product
from catalog.tests.pricing_flow import screen_prices
from harness.problems.p2_member_price import follow_report, source_report


class MemberPriceProblemTest(TestCase):
    def campagne(self):
        return make_product("호두 깜빠뉴", make_category(), price=4350).slug

    # 기능: 장바구니 단가도 상세 화면의 회원가와 같다 (C1) · F-PRICING-005 · T-PRICING-005-REG-001
    def test_c1_cart_price_same_as_detail(self):
        # Given
        slug = self.campagne()
        # When
        seen = screen_prices(self.client, slug, quantity=2, tier="gold")
        # Then
        self.assertEqual((seen["detail"], seen["cart_unit"]), ("3,910원", "3,910원"), "(상세 회원가, 장바구니 단가)")
        self.assertEqual((seen["cart_total"], seen["order_total"]), ("7,820원", "7,820원"), "(장바구니 합계, 주문 금액)")

    # 기능: 할인율 설정만 바꾸면 다섯 화면이 모두 따라간다 (G1) · F-PRICING-006 · T-PRICING-006-REG-001
    def test_g1_screens_follow_setting(self):
        # Given
        slug = self.campagne()
        # When
        with override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 15}):
            report = follow_report(screen_prices(self.client, slug, quantity=2, tier="gold"))
        # Then
        behind = {name: shown for name, (follows, shown) in report.items() if not follows}
        self.assertEqual(behind, {}, "할인율 15%를 따르지 않는 화면: 화면에 보인 값")

    # 기능: 할인율은 설정 한 곳에서만 읽고, 화면 코드에 숫자를 적지 않는다 (G2) · F-PRICING-007 · T-PRICING-007-REG-001
    def test_g2_rate_read_in_one_place(self):
        # Given: 앱 코드
        # When
        found = source_report()
        # Then
        self.assertEqual((len(found["setting_reads"]), found["literals"]), (1, []),
                         f"설정 참조 {found['setting_reads']} · 하드코딩 {found['literals']}")
