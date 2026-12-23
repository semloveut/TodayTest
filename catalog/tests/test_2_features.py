"""문제 2 회원가 — 회귀 테스트(지킬 기능: 고치기 전후 모두 통과). 기준: harness/CONTRACT-2.md"""

from django.test import TestCase

from catalog.models import Order, OrderLine
from catalog.tests.factories import make_category, make_product, make_store
from catalog.tests.pages import by_name, read_rows
from catalog.tests.pricing_flow import _rows, _text, screen_prices, set_tier
from reservations.tests.flow import frozen_now, make_pickup_store


def open_all_screens(client, slug, store):
    """머리글이 있는 일곱 화면을 연다 → {화면 이름: 응답}. 주문 1건과 예약 1건을 만든다."""
    screens = {
        "홈": client.get("/"),
        "목록": client.get("/products/"),
        "상세": client.get(f"/products/{slug}/"),
    }
    client.post(f"/cart/add/{slug}/", {"quantity": 1})
    screens["장바구니"] = client.get("/cart/")
    screens["주문 완료"] = client.post("/order/", follow=True)
    screens["픽업 예약"] = client.get("/reservations/new/")
    with frozen_now("2026-12-01 14:00"):
        screens["예약 완료"] = client.post("/reservations/new/", {
            "store": store.pk, "product": slug, "quantity": 1, "pickup_date": "2026-12-02", "pickup_time": "11:00",
        })
    return screens


class PriceTest(TestCase):
    # 기능: 일반 등급에는 모든 화면에서 정가가 보인다 (P1) · F-PRICING-001 · T-PRICING-001-FUNC-001
    def test_p1_basic_sees_list_price(self):
        unit = ("list", "detail", "cart_unit", "order_unit")
        rows = [  # 정답 데이터셋 한 줄 = 한 행
            (4350, "basic", 2, {**dict.fromkeys(unit, "4,350원"), "banner": ""}),
            (4350, "gold", 2, dict.fromkeys(("list", "detail", "order_unit"), "3,910원")),  # 장바구니 단가는 C1
            (2995, "basic", 3, {**dict.fromkeys(unit, "2,995원"), "banner": "",
                                **dict.fromkeys(("cart_line", "cart_total", "order_total"), "8,985원")}),
        ]
        for price, tier, quantity, expected in rows:
            with self.subTest(price=price, tier=tier):
                # Given
                slug = make_product(f"빵 {price} {tier}", make_category(), price=price).slug
                # When
                seen = screen_prices(self.client, slug, quantity=quantity, tier=tier)
                # Then
                self.assertEqual({key: seen[key] for key in expected}, expected)

    # 기능: 골드 회원가는 정가에서 할인율만큼 깎고 10원 미만을 버린 값이다 (P2) · F-PRICING-002 · T-PRICING-002-FUNC-001
    def test_p2_gold_price(self):
        rows = [  # 정답 데이터셋 한 줄 = 한 행. 4,350원의 장바구니 단가는 C1
            (4350, "3,910원", ("list", "detail", "order_unit")),
            (5000, "4,500원", ("list", "detail", "cart_unit", "order_unit")),
        ]
        for price, expected, screens in rows:
            with self.subTest(price=price):
                # Given
                slug = make_product(f"빵 {price}", make_category(), price=price).slug
                # When
                seen = screen_prices(self.client, slug, tier="gold")
                # Then
                self.assertEqual({key: seen[key] for key in screens}, dict.fromkeys(screens, expected))

    # 기능: 줄 금액은 단가 × 수량이고, 합계는 줄 금액을 더한 값이다 (P3) · F-PRICING-003 · T-PRICING-003-FUNC-001
    def test_p3_line_and_total(self):
        rows = [  # ([(정가, 수량)], 줄 금액, 합계). 4,345원의 회원가는 3,910원
            ([(4345, 2)], ["7,820원"], "7,820원"),
            ([(4345, 2), (5000, 1)], ["7,820원", "4,500원"], "12,320원"),
        ]
        set_tier(self.client, "gold")
        for items, line_totals, total in rows:
            with self.subTest(total=total):
                # Given
                for price, quantity in items:
                    slug = make_product(f"빵 {price}", make_category(), price=price).slug
                    self.client.post(f"/cart/add/{slug}/", {"quantity": quantity})
                # When
                cart = self.client.get("/cart/").content.decode("utf-8")
                order = self.client.post("/order/", follow=True).content.decode("utf-8")
                # Then
                self.assertEqual([row["line_total"] for row in _rows(cart, "data-line")], line_totals)
                self.assertEqual([row["line_total"] for row in _rows(order, "data-line")], line_totals)
                self.assertEqual((_text(cart, "cart-total"), _text(order, "order-total")), (total, total))


class HeaderTest(TestCase):
    # 기능: 헤더 배너의 할인율은 실제로 적용하는 할인율과 같다 (P4) · F-PRICING-004 · T-PRICING-004-FUNC-001
    def test_p4_banner_rate(self):
        # Given
        slug = make_product("호두 깜빠뉴", make_category(), price=4350).slug
        store = make_pickup_store()
        for tier, banner in [("gold", "골드 회원 10% 할인"), ("basic", "")]:
            with self.subTest(tier=tier):
                # When
                set_tier(self.client, tier)
                screens = open_all_screens(self.client, slug, store)
                # Then
                seen = {name: _text(page.content.decode("utf-8"), "member-banner") for name, page in screens.items()}
                self.assertEqual(seen, dict.fromkeys(screens, banner))

    # 기능: 머리글에서 고른 회원 등급이 적용되고 선택이 유지된다 (P5) · F-PRICING-009 · T-PRICING-009-FUNC-001
    def test_p5_tier_choice_kept(self):
        # Given
        slug = make_product("호두 깜빠뉴", make_category(), price=4350).slug
        for tier, member_price in [("gold", "3,910원"), ("basic", "")]:
            with self.subTest(tier=tier):
                # When
                changed = self.client.post("/member/tier/", {"tier": tier, "next": "/cart/"})
                pages = [self.client.get(url).content.decode("utf-8")
                         for url in ("/products/", f"/products/{slug}/", "/cart/")]
                # Then
                self.assertEqual(changed.headers["Location"], "/cart/")
                for page in pages:
                    self.assertIn(f'<option value="{tier}" selected>', page)
                self.assertEqual(_text(pages[1], "member-price"), member_price)

    # 기능: 모든 화면이 머리글과 함께 열린다 (P8) · F-COMMON-001 · T-COMMON-001-FUNC-001
    def test_p8_all_screens_open(self):
        # Given
        slug = make_product("호두 깜빠뉴", make_category(), price=4350).slug
        store = make_pickup_store()
        for tier in ("gold", "basic"):
            with self.subTest(tier=tier):
                # When
                set_tier(self.client, tier)
                screens = open_all_screens(self.client, slug, store)
                # Then
                for name, page in screens.items():
                    self.assertContains(page, 'id="tier-form"', msg_prefix=name)


class OrderTest(TestCase):
    # 기능: 장바구니에 담은 상품과 수량이 그대로 주문되고, 주문하면 장바구니가 비워진다 (P6) · F-PRICING-010 · T-PRICING-010-FUNC-001
    def test_p6_cart_becomes_order(self):
        # Given
        category = make_category()
        campagne = make_product("호두 깜빠뉴", category, price=4350)
        bread = make_product("우유 식빵", category, price=5000)
        self.client.post(f"/cart/add/{campagne.slug}/", {"quantity": 2})
        self.client.post(f"/cart/add/{bread.slug}/", {"quantity": 1})
        # When
        order = self.client.post("/order/", follow=True).content.decode("utf-8")
        cart = self.client.get("/cart/").content.decode("utf-8")
        # Then
        lines = [(row["name"], row["quantity"]) for row in _rows(order, "data-line")]
        self.assertEqual(lines, [("호두 깜빠뉴", "2"), ("우유 식빵", "1")])
        self.assertEqual((Order.objects.count(), OrderLine.objects.count()), (1, 2))
        self.assertIn("장바구니가 비어 있습니다.", cart)


class DetailTest(TestCase):
    # 기능: 상품 상세에 재료 · 영업 매장 재고 · 숨기지 않은 리뷰가 보인다 (P7) · F-CATALOG-012 · T-CATALOG-012-FUNC-001
    def test_p7_detail_information(self):
        # Given
        main, closed = make_store("본점"), make_store("수원점", is_open=False)
        slug = make_product("호두 깜빠뉴", make_category(), ingredients=["호두", "버터", "밀가루"],
                            stocks=[(main, 3), (closed, 10)], reviews=[5, (1, True)]).slug
        # When
        page = self.client.get(f"/products/{slug}/")
        # Then
        self.assertContains(page, "재료: 밀가루, 버터, 호두")
        self.assertContains(page, "본점: 3개")
        self.assertNotContains(page, "수원점")
        self.assertContains(page, "★5")
        self.assertNotContains(page, "★1")

    # 기능: 상품 상세의 별점도 목록과 같게 보인다 (P9) · F-CATALOG-008 · T-CATALOG-008-FUNC-002
    def test_p9_detail_rating(self):
        for reviews, expected in [([4, 4, 5, 4, (1, True)], "4.3 (4)"), ([], "리뷰 없음")]:
            with self.subTest(expected=expected):
                # Given
                name = f"빵 {expected}"
                slug = make_product(name, make_category(), reviews=reviews).slug
                # When
                listing = self.client.get("/products/").content
                detail = self.client.get(f"/products/{slug}/")
                # Then
                self.assertEqual(by_name(read_rows(listing))[name]["rating"], expected)
                self.assertContains(detail, f'<span class="muted">{expected}</span>')
