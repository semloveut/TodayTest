"""문제 1 상품 목록 — 회귀 테스트(지킬 기능: 고치기 전후 모두 통과). 기준: harness/CONTRACT-1.md"""

import re

from django.test import TestCase

from catalog.models import Review, Stock
from catalog.tests.factories import make_category, make_product, make_products, make_store
from catalog.tests.pages import by_name, names, read_rows

RATING_HEAD = re.compile(r"<h2>리뷰\s*<span[^>]*>(.*?)</span>", re.S)


class ListTestCase(TestCase):
    def rows(self, url="/products/"):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, f"{url} → 상태 코드 {response.status_code}")
        return read_rows(response.content)

    def html(self, url="/products/"):
        return self.client.get(url).content.decode("utf-8")


class ActiveProductTest(ListTestCase):
    # 판매 중인 상품만 목록에 보인다
    def test_r1_inactive_product_hidden(self):
        cake = make_category("케이크", "cake")
        for i in range(1, 6):
            make_product(f"판매 {i}", cake)
        make_product("중지 상품", cake, is_active=False)
        found = names(self.rows())
        self.assertEqual(found, [f"판매 {i}" for i in range(1, 6)], f"판매 중 5개 + 중지 1개 → {len(found)}줄")

    # 판매 중인 상품만 목록에 보인다
    def test_r1_all_active_products_on_one_page(self):
        make_products(101)
        count = len(self.rows())
        self.assertEqual(count, 101, f"판매 중 101개 → {count}줄(페이지를 나누지 않는다)")


class OrderTest(ListTestCase):
    # 종류 순서대로, 같은 종류 안에서는 상품명 가나다순으로 나열한다
    def test_r2_category_order_then_name(self):
        bread = make_category("식빵", "bread", display_order=2)
        cake = make_category("케이크", "cake", display_order=1)
        make_product("우유 식빵", bread)
        make_product("호두 롤", cake)
        make_product("녹차 롤", cake)
        found = names(self.rows())
        self.assertEqual(found, ["녹차 롤", "호두 롤", "우유 식빵"], f"줄 순서 → {', '.join(found)}")


class IngredientTest(ListTestCase):
    # 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다
    def test_r3_three_and_four_ingredients(self):
        cake = make_category("케이크", "cake")
        make_product("재료 셋", cake, ingredients=["호두", "버터", "밀가루"])
        make_product("재료 넷", cake, ingredients=["호두", "설탕", "버터", "밀가루"])
        rows = by_name(self.rows())
        three, four = rows["재료 셋"]["ingredients"], rows["재료 넷"]["ingredients"]
        self.assertEqual(three, "밀가루, 버터, 호두", f"재료 3개 → 「{three}」")
        self.assertEqual(four, "밀가루, 버터, 설탕 외 1개", f"재료 4개 → 「{four}」")


class StockTest(ListTestCase):
    # 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다
    def test_r4_open_store_stock_only(self):
        cake = make_category("케이크", "cake")
        main, gangnam = make_store("본점"), make_store("강남점")
        closed = make_store("수원점", is_open=False)
        make_product("합계", cake, stocks=[(main, 3), (gangnam, 4), (closed, 10)],
                     ingredients=["밀가루", "버터"], reviews=[4, 5])
        make_product("휴업만", cake, stocks=[(closed, 5)])
        make_product("영업 영", cake, stocks=[(main, 0)])
        make_product("영업 하나", cake, stocks=[(main, 1)])
        make_product("재고 없음", cake)
        rows = by_name(self.rows())
        expected = {"합계": "7개", "휴업만": "품절", "영업 영": "품절", "영업 하나": "1개", "재고 없음": "품절"}
        for name, stock in expected.items():
            with self.subTest(name=name):
                self.assertEqual(rows[name]["stock"], stock, f"{name} → 「{rows[name]['stock']}」(정답 「{stock}」)")


def make_rating_products():
    """R5 · R8 공용 데이터. {상품명: (slug, 규칙으로 계산한 별점 글자)}"""
    cake = make_category("케이크", "cake")
    cases = {
        "평균 4.25": ([4, 4, 5, 4, (1, True)], "4.3 (4)"),
        "평균 4.24": ([4] * 19 + [5] * 6, "4.2 (25)"),
        "리뷰 없음": ([], "리뷰 없음"),
        "숨김만": ([(5, True)], "리뷰 없음"),
        "리뷰 하나": ([5], "5.0 (1)"),
    }
    return {name: (make_product(name, cake, reviews=reviews).slug, expected)
            for name, (reviews, expected) in cases.items()}


class RatingTest(ListTestCase):
    # 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다
    def test_r5_list_rating(self):
        products = make_rating_products()
        rows = by_name(self.rows())
        for name, (_, expected) in products.items():
            with self.subTest(name=name):
                shown = rows[name]["rating"]
                self.assertEqual(shown, expected, f"{name} → 「{shown}」(정답 「{expected}」)")

    # 상품 상세의 별점도 목록과 같게 보인다
    def test_r8_detail_rating_same_as_list(self):
        products = make_rating_products()
        rows = by_name(self.rows())
        for name, (slug, expected) in products.items():
            with self.subTest(name=name):
                found = RATING_HEAD.search(self.html(f"/products/{slug}/"))
                detail = " ".join(found.group(1).split()) if found else None
                self.assertEqual((rows[name]["rating"], detail), (expected, expected),
                                 f"{name} → 목록 「{rows[name]['rating']}」 · 상세 「{detail}」(정답 「{expected}」)")


class LinkTest(ListTestCase):
    # 상품명을 누르면 그 상품의 상세 화면으로 간다
    def test_r6_name_links_to_detail(self):
        cake = make_category("케이크", "cake")
        make_product("호두 케이크", cake, slug="cake-001")
        make_product("딸기 케이크", cake, slug="cake-002")
        rows = by_name(self.rows())
        for name, slug in [("호두 케이크", "cake-001"), ("딸기 케이크", "cake-002")]:
            with self.subTest(name=name):
                href = rows[name]["href"]
                self.assertEqual(href, f"/products/{slug}/", f"{name} 링크 → {href}")
                self.assertIn(f'<h1 id="product-name">{name}</h1>', self.html(href))


class FreshValueTest(ListTestCase):
    # 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다
    def test_r7_changes_show_on_next_request(self):
        cake = make_category("케이크", "cake")
        main, gangnam = make_store("본점"), make_store("강남점")
        product = make_product("호두 케이크", cake, stocks=[(main, 3), (gangnam, 4)], reviews=[4])

        def shown():
            row = self.rows()[0]
            return row["stock"], row["rating"]

        self.assertEqual(shown(), ("7개", "4.0 (1)"))
        Stock.objects.filter(product=product, store=main).update(quantity=8)
        self.assertEqual(shown()[0], "12개", "본점 3 → 8개로 바꾼 다음 요청")
        review = Review.objects.create(product=product, rating=5)
        self.assertEqual(shown()[1], "4.5 (2)", "리뷰 5점 추가 다음 요청")
        Review.objects.filter(pk=review.pk).update(is_hidden=True)
        self.assertEqual(shown()[1], "4.0 (1)", "그 리뷰를 숨긴 다음 요청")
        Stock.objects.filter(product=product).update(quantity=0)
        self.assertEqual(shown()[0], "품절", "재고를 모두 0개로 바꾼 다음 요청")


class CellTest(ListTestCase):
    # 목록의 종류 칸과 정가 칸이 보인다
    def test_r9_category_and_price_cells(self):
        cake = make_category("케이크", "cake", display_order=1)
        bread = make_category("식빵", "bread", display_order=2)
        make_product("호두 케이크", cake, price=4350)
        make_product("우유 식빵", bread, price=12000)
        rows = by_name(self.rows())
        self.assertEqual((rows["호두 케이크"]["category"], rows["호두 케이크"]["price"]), ("케이크", "4,350원"))
        self.assertEqual((rows["우유 식빵"]["category"], rows["우유 식빵"]["price"]), ("식빵", "12,000원"))


class FilterTest(ListTestCase):
    # 제목의 상품 수와 종류 선택대로 목록이 보인다
    def test_r10_count_and_category_filter(self):
        cake = make_category("케이크", "cake", display_order=1)
        bread = make_category("식빵", "bread", display_order=2)
        make_category("쿠키", "cookie", display_order=3)
        make_product("호두 케이크", cake)
        make_product("딸기 케이크", cake)
        make_product("중지 케이크", cake, is_active=False)
        make_product("우유 식빵", bread)

        page = self.html()
        self.assertIn('id="row-count">3개<', page)
        self.assertIn("케이크 (2)</a>", page)
        self.assertIn("식빵 (1)</a>", page)

        page = self.html("/products/?category=cake")
        self.assertEqual(names(self.rows("/products/?category=cake")), ["딸기 케이크", "호두 케이크"])
        self.assertIn('id="row-count">2개<', page)
        self.assertRegex(page, r'\?category=cake" class="on">')

        page = self.html("/products/?category=cookie")
        self.assertIn('id="row-count">0개<', page)
        self.assertIn("판매 중인 상품이 없습니다.", page)
        self.assertEqual(self.client.get("/products/?category=none").status_code, 404)


class MemberPriceTest(ListTestCase):
    # 골드 회원에게는 목록에 회원가 칸이 보인다
    def test_r11_gold_member_price_column(self):
        make_product("호두 케이크", make_category("케이크", "cake"), price=4000)
        self.assertNotIn("member_price", self.rows()[0], "일반 등급 → 회원가 칸 없음")
        self.client.post("/member/tier/", {"tier": "gold"})
        row = self.rows()[0]
        self.assertEqual(row.get("member_price"), "3,600원", f"골드 · 정가 4,000원 → {row.get('member_price')}")
