"""문제 3 픽업 예약 — 회귀 테스트(지킬 기능: 고치기 전후 모두 통과). 기준: harness/CONTRACT-3.md

지금 시각은 2026-12-01(화) 14:00(서울)으로 고정한다. 휴무 요일 판단이 결과를 정하는 날짜는 화~토요일로 잡는다.
"""

import re

from django.test import TestCase
from django.utils.html import strip_tags

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import at, frozen_now, make_pickup_store, reserve, saved_counts

NOW = "2026-12-01 14:00"
DONE = "예약 완료"
MSG_HOURS = "픽업 시각은 08:00~19:30 사이여야 합니다."
MSG_LEAD = "픽업은 지금부터 2시간 뒤부터 예약할 수 있습니다."
MSG_DAYS = "픽업은 오늘부터 7일 이내로만 예약할 수 있습니다."
MSG_QUANTITY = "한 번에 1~10개까지 예약할 수 있습니다."
MSG_OVER = "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 {}개)."
MSG_INPUT = "입력을 확인해 주세요(매장, 상품, 수량, 날짜, 시각)."


class PickupTestCase(TestCase):
    def setUp(self):
        self.store = make_pickup_store("본점", opens=8, closes=20, closed_weekday=0)
        self.bread = make_product("호두 깜빠뉴", make_category(), slug="walnut-campagne")

    def check_rows(self, rows):
        """정답 데이터셋의 행 (픽업 날짜, 시각, 수량, 규칙으로 정한 결과)마다 빈 예약에서 시작한다."""
        for date, time, quantity, expected in rows:
            with self.subTest(date=date, time=time, quantity=quantity):
                Reservation.objects.all().delete()  # Given
                with frozen_now(NOW):
                    result = reserve(self.client, self.store, "walnut-campagne", quantity, date, time)  # When
                shown = DONE if result["ok"] else result["message"]
                count = 1 if expected == DONE else 0
                self.assertEqual((shown, saved_counts()), (expected, {"reservations": count, "notifications": count}))  # Then


class AcceptTest(PickupTestCase):
    # 기능: 규칙을 모두 지킨 예약은 받고, 예약 1건과 매장 알림 1건을 저장한다 (OK) · F-PICKUP-001 · T-PICKUP-001-FUNC-001
    def test_ok_saves_one_reservation_and_notification(self):
        # Given 지금 = 화 14:00 / When 수요일 11:00, 2개 / Then 예약 완료 · 예약 1건 · 알림 1건
        self.check_rows([("2026-12-02", "11:00", 2, DONE)])


class HoursTest(PickupTestCase):
    # 기능: 픽업 시각은 영업시간 안, 마감 30분 전까지만 받는다 (RP2) · F-PICKUP-002 · T-PICKUP-002-FUNC-001
    def test_rp2_open_and_last_pickup_boundaries(self):
        # Given 08:00~20:00 매장 / When 수요일의 경계 시각 / Then 받음 또는 영업시간 안내
        self.check_rows([
            ("2026-12-02", "19:30", 1, DONE),
            ("2026-12-02", "19:31", 1, MSG_HOURS),
            ("2026-12-02", "08:00", 1, DONE),
            ("2026-12-02", "07:59", 1, MSG_HOURS),
        ])


class LeadTimeTest(PickupTestCase):
    # 기능: 픽업은 지금부터 2시간 뒤부터 받는다 (RP3) · F-PICKUP-003 · T-PICKUP-003-FUNC-001
    def test_rp3_two_hours_boundary(self):
        # Given 지금 = 14:00 / When 오늘의 경계 시각 / Then 받음 또는 2시간 안내
        self.check_rows([
            ("2026-12-01", "16:00", 1, DONE),
            ("2026-12-01", "15:59", 1, MSG_LEAD),
        ])


class DateRangeTest(PickupTestCase):
    # 기능: 픽업 날짜는 오늘부터 7일 이내만 받는다 (RP4) · F-PICKUP-004 · T-PICKUP-004-FUNC-001
    def test_rp4_today_to_seventh_day(self):
        # Given 오늘 = 12-01 / When 범위의 양 끝과 한 칸 밖 / Then 받음 또는 7일 안내
        self.check_rows([
            ("2026-12-01", "16:00", 1, DONE),
            ("2026-11-30", "16:00", 1, MSG_DAYS),
            ("2026-12-08", "11:00", 1, DONE),
            ("2026-12-09", "11:00", 1, MSG_DAYS),
        ])


class QuantityTest(PickupTestCase):
    # 기능: 한 번에 1~10개만 받는다 (RP5) · F-PICKUP-005 · T-PICKUP-005-FUNC-001
    def test_rp5_one_to_ten(self):
        # Given 한도 기본 20개 / When 수량의 경계 / Then 받음 또는 1~10개 안내
        self.check_rows([
            ("2026-12-02", "11:00", 1, DONE),
            ("2026-12-02", "11:00", 0, MSG_QUANTITY),
            ("2026-12-02", "11:00", 10, DONE),
            ("2026-12-02", "11:00", 11, MSG_QUANTITY),
        ])


class DailyLimitTest(PickupTestCase):
    # 기능: 같은 시각에 몰린 예약이 하루 한도를 넘으면 남은 수량을 안내하고 거절한다 (RP6) · F-PICKUP-006 · T-PICKUP-006-FUNC-001
    def test_rp6_limit_at_same_time(self):
        for quantity, expected in [(2, DONE), (3, MSG_OVER.format(2))]:
            with self.subTest(quantity=quantity):
                # Given 한도 12개, 11:00에 10개
                Reservation.objects.all().delete()
                DailyCapacity.objects.update_or_create(store=self.store, product=self.bread, defaults={"daily_limit": 12})
                with frozen_now(NOW):
                    reserve(self.client, self.store, "walnut-campagne", 10, "2026-12-02", "11:00")
                    # When 같은 11:00에 더 예약
                    result = reserve(self.client, self.store, "walnut-campagne", quantity, "2026-12-02", "11:00")
                # Then
                count = 2 if expected == DONE else 1
                self.assertEqual(DONE if result["ok"] else result["message"], expected)
                self.assertEqual(saved_counts(), {"reservations": count, "notifications": count})

    # 기능: 같은 시각에 몰린 예약이 하루 한도를 넘으면 남은 수량을 안내하고 거절한다 (RP6) · F-PICKUP-006 · T-PICKUP-006-FUNC-002
    def test_rp6_default_limit_counts_same_product_only(self):
        # Given 한도를 정하지 않음(20개), 호두 깜빠뉴 20개와 같은 시각의 다른 상품
        make_product("우유 식빵", make_category(), slug="milk-bread")
        with frozen_now(NOW):
            reserve(self.client, self.store, "walnut-campagne", 10, "2026-12-02", "11:00")
            reserve(self.client, self.store, "walnut-campagne", 10, "2026-12-02", "11:00")
            # When
            same = reserve(self.client, self.store, "walnut-campagne", 1, "2026-12-02", "11:00")
            other = reserve(self.client, self.store, "milk-bread", 10, "2026-12-02", "11:00")
        # Then
        self.assertEqual((same["message"], other["ok"]), (MSG_OVER.format(0), True))
        self.assertEqual(saved_counts(), {"reservations": 3, "notifications": 3})


class PriorityTest(PickupTestCase):
    # 기능: 여러 규칙을 함께 어기면 우선순위가 가장 높은 안내 하나만 보인다 (PRIO) · F-PICKUP-007 · T-PICKUP-007-FUNC-001
    def test_prio_first_broken_rule_only(self):
        # Given 한도 1개 / When 두 규칙 이상을 어기는 예약 / Then 앞선 규칙의 안내 하나
        DailyCapacity.objects.create(store=self.store, product=self.bread, daily_limit=1)
        self.check_rows([
            ("2026-12-09", "11:00", 11, MSG_QUANTITY),  # 수량 > 날짜 범위
            ("2026-12-07", "11:00", 11, MSG_QUANTITY),  # 수량 > 휴무(월)
            ("2026-12-14", "11:00", 2, MSG_DAYS),  # 날짜 범위 > 휴무(월)
            ("2026-12-09", "19:45", 2, MSG_DAYS),  # 날짜 범위 > 영업시간
            ("2026-12-01", "07:00", 2, MSG_HOURS),  # 영업시간 > 2시간
            ("2026-12-02", "19:45", 2, MSG_HOURS),  # 영업시간 > 한도
            ("2026-12-01", "15:00", 2, MSG_LEAD),  # 2시간 > 한도
        ])


class StatusTableTest(PickupTestCase):
    # 기능: 「예약 현황」 표에 저장된 예약이 날짜 · 매장 · 상품별 합계와 한도로 보인다 (STAT) · F-PICKUP-010 · T-PICKUP-010-FUNC-001
    def test_stat_sums_by_date_store_product(self):
        for earlier, total, state in [([("08:00", 2)], 5, "정상"), ([("08:00", 10)], 13, "한도 초과")]:
            with self.subTest(total=total):
                # Given 한도 12개, 같은 날 이른 시각에 저장된 예약
                Reservation.objects.all().delete()
                DailyCapacity.objects.update_or_create(store=self.store, product=self.bread, defaults={"daily_limit": 12})
                for time, quantity in earlier:
                    Reservation.objects.create(store=self.store, product=self.bread, quantity=quantity,
                                               pickup_at=at(f"2026-12-02 {time}"), created_at=at(NOW))
                Reservation.objects.create(store=self.store, product=self.bread, quantity=3,
                                           pickup_at=at("2026-12-02 11:00"), created_at=at(NOW))
                # When 픽업 예약 화면 열기
                with frozen_now(NOW):
                    html = self.client.get("/reservations/new/").content.decode("utf-8")
                # Then
                cells = [strip_tags(cell).strip() for cell in re.findall(r'data-col="\w+">(.*?)</td>', html, re.S)]
                self.assertEqual(cells, ["12-02(수)", "본점 (08:00~20:00, 월요일 휴무)", "호두 깜빠뉴",
                                         f"{total}개", "12개", state])


class InputErrorTest(PickupTestCase):
    # 기능: 입력이 잘못되면 「입력을 확인해 주세요」를 안내한다 (INPUT) · F-PICKUP-011 · T-PICKUP-011-FUNC-001
    def test_input_bad_values_are_rejected(self):
        good = {"product_slug": "walnut-campagne", "quantity": 2, "pickup_date": "2026-12-02", "pickup_time": "11:00"}
        for field, value in [("quantity", "두 개"), ("pickup_date", ""), ("pickup_time", ""), ("product_slug", "none"), ("store", None)]:
            with self.subTest(field=field):
                # Given 한 칸만 잘못된 입력(store는 영업하지 않는 매장)
                values = {**good, "store": self.store}
                if field == "store":
                    values["store"] = make_pickup_store("휴업점")
                    values["store"].is_open = False
                    values["store"].save()
                else:
                    values[field] = value
                # When
                with frozen_now(NOW):
                    result = reserve(self.client, **values)
                # Then
                self.assertEqual((result["status"], result["message"]), (400, MSG_INPUT))
                self.assertEqual(saved_counts(), {"reservations": 0, "notifications": 0})


class MenuTest(PickupTestCase):
    # 기능: 메뉴에서 픽업 예약 화면이 열린다 (MENU) · F-COMMON-002 · T-COMMON-002-FUNC-001
    def test_menu_opens_reservation_page(self):
        # Given 첫 화면
        home = self.client.get("/")
        self.assertContains(home, '<a href="/reservations/new/" id="nav-reservation">픽업 예약</a>', html=True)
        # When 메뉴의 주소를 연다
        with frozen_now(NOW):
            page = self.client.get("/reservations/new/")
        # Then
        self.assertContains(page, "<h1>픽업 예약</h1>", html=True)
