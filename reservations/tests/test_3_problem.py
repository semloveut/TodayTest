"""문제 3 픽업 예약 — 재현 테스트(고치기 전에는 실패가 정상). 기준: harness/CONTRACT-3.md

지금 시각은 2026-12-01(화) 14:00(서울)으로 고정한다.
"""

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import frozen_now, make_pickup_store, reserve, saved_counts

NOW = "2026-12-01 14:00"
DONE = "예약 완료"


class ClosedDayTest(TestCase):
    # 기능: 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다 (C1) · F-PICKUP-008 · T-PICKUP-008-REG-001
    def test_c1_closed_weekday_only_is_rejected(self):
        # Given 월요일 휴무 본점, 일요일 휴무 강남점
        main = make_pickup_store("본점", closed_weekday=0)
        gangnam = make_pickup_store("강남점", closed_weekday=6)
        make_product("호두 깜빠뉴", make_category(), slug="walnut-campagne")
        main_closed = "선택한 날(월요일)은 본점 휴무일입니다."
        for store, date, time, expected in [
            (main, "2026-12-07", "11:00", main_closed),  # 월
            (main, "2026-12-06", "11:00", DONE),  # 일
            (main, "2026-12-07", "19:45", main_closed),  # 휴무 > 영업시간(제약 1)
            (gangnam, "2026-12-06", "11:00", "선택한 날(일요일)은 강남점 휴무일입니다."),
            (gangnam, "2026-12-05", "11:00", DONE),  # 토
        ]:
            with self.subTest(store=store.name, date=date, time=time):
                Reservation.objects.all().delete()
                # When
                with frozen_now(NOW):
                    result = reserve(self.client, store, "walnut-campagne", 2, date, time)
                # Then
                count = 1 if expected == DONE else 0
                shown = DONE if result["ok"] else result["message"]
                self.assertEqual((shown, saved_counts()), (expected, {"reservations": count, "notifications": count}))


class DailyTotalTest(TestCase):
    # 기능: 하루 한도는 시각이 달라도 그날 합계로 센다 (C2) · F-PICKUP-009 · T-PICKUP-009-REG-001
    def test_c2_limit_counts_whole_day(self):
        store = make_pickup_store("본점", closed_weekday=0)
        bread = make_product("호두 깜빠뉴", make_category(), slug="walnut-campagne")
        DailyCapacity.objects.create(store=store, product=bread, daily_limit=12)
        over = "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개)."
        for earlier_date, earlier_time, quantity, expected in [
            ("2026-12-02", "11:00", 3, over),
            ("2026-12-02", "11:00", 2, DONE),
            ("2026-12-02", "08:00", 3, over),  # 서울 08:00은 UTC로 전날이다
            ("2026-12-03", "08:00", 10, DONE),  # 다른 날은 세지 않는다
        ]:
            with self.subTest(earlier=f"{earlier_date} {earlier_time}", quantity=quantity):
                # Given 먼저 있던 예약 10개
                Reservation.objects.all().delete()
                with frozen_now(NOW):
                    reserve(self.client, store, "walnut-campagne", 10, earlier_date, earlier_time)
                    # When 12-02(수) 12:00 예약
                    result = reserve(self.client, store, "walnut-campagne", quantity, "2026-12-02", "12:00")
                # Then
                count = 2 if expected == DONE else 1
                shown = DONE if result["ok"] else result["message"]
                self.assertEqual((shown, saved_counts()), (expected, {"reservations": count, "notifications": count}))
