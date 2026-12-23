# 문제 2 원인 분석 — 골드 회원 금액이 화면마다 다르다

코드는 고치지 않았다. 「고친 뒤」의 결과는 코드를 읽고 계산한 **추측**이다.

## 1. 요청이 지나가는 길

| 화면 | 주소 → 뷰 | 계산 위치 | 템플릿 |
|---|---|---|---|
| 목록 | `/products/` → `views.product_list` | `catalog/templatetags/member.py:16-18` | `product_list.html:22` |
| 상세 | `/products/<slug>/` → `shop_views.product_detail` (`catalog/urls.py:10`) | `catalog/shop_views.py:17-19` | `product_detail.html:9` |
| 장바구니 | `/cart/` → `shop_views.cart_view` (`urls.py:12`) | `shop_views.py:68-73` | `cart.html:13-20` |
| 주문 | `/order/` → `shop_views.order_create` (`urls.py:15`) → `/order/<번호>/` | `shop_views.py:91-99` (저장) | `order_complete.html:12-19` (저장된 값 표시) |
| 배너 | 모든 화면 (`templates/base.html:57` include) | 없음(글자) | `partials/header_extra.html:11` |

## 2. 원인: 계산과 할인율을 화면마다 따로 적었다

| 위치 | 코드 | 4,350원의 계산 | 값 | 본 값 |
|---|---|---|---|---|
| 목록 `member.py:16-18` | 설정값, 10원 미만 버림 | 4350×90//100 = 3915 → 3915 − 5 | 3,910 | — |
| 상세 `shop_views.py:17-19` | 같은 식을 따로 적음 | 위와 같음 | 3,910 | 3,910 (일치) |
| 장바구니 `shop_views.py:70` | `Decimal(price*0.9).quantize(Decimal("1E1"), ROUND_HALF_UP)` | 3915 → 10원 단위 반올림 | **3,920** (2개 7,840) | 3,920 (일치) |
| 주문 `shop_views.py:92` | `int(price*0.9)//10*10` | 3915 → 391×10 | 3,910 (2개 7,820) | 요청서의 7,820 (일치) |
| 배너 `header_extra.html:11` | 「골드 회원 10% 할인」 글자 | 설정을 읽지 않음 | 10% 고정 | — |

- 3,910 / 3,920의 차이는 장바구니의 반올림(P2 위반) 때문이다.
- 0.9와 10%를 직접 적은 것은 제약 1 · 2 위반이다.
- `catalog/tests/pricing_flow.py:8-9`의 설명에도 같은 값(장바구니 3,920 / 주문 3,910)이 적혀 있다.

## 3. 고치는 방법 두 가지

| | 방법 A: `member.py`에 모은다 | 방법 B: 새 모듈 `catalog/pricing.py` |
|---|---|---|
| 내용 | 할인율 함수 하나만 설정을 읽는다. 뷰는 `member_price`를 가져다 쓰고, 배너는 같은 파일의 템플릿 필터로 할인율을 받는다 | 계산을 새 모듈로 옮기고 필터 · 뷰가 부른다. 배너의 할인율은 context processor가 넘긴다 |
| 바꾸는 파일 | **3개**: `catalog/templatetags/member.py` · `catalog/shop_views.py` · `templates/partials/header_extra.html` | 5개: `pricing.py`(새) · `member.py` · `shop_views.py` · `context_processors.py` · `header_extra.html` |
| 효과(추측) | 다섯 화면이 설정을 따름(5/5), 설정 참조 1곳, 하드코딩 0곳 | 같음 |
| 화면 값 | P1~P4대로 | 같음 |
| 주의 | 뷰가 템플릿 태그 모듈을 가져다 쓰게 된다 | 공용 context processor까지 바뀐다 |

**추천: 방법 A.** 새 파일 없이 파일이 가장 적고 업무 규칙과 제약 사항을 지킨다.

고칠 때 빠뜨리면 규칙이 깨지는 점

- 일반 등급은 `if tier == "gold"` 분기를 유지해 정가를 그대로 쓴다. 지금 식에 할인율 0을 넣으면 일의 자리가 있는 정가가 버려진다(P1).
- 설정 참조는 함수 한 곳에만 둔다(`member_price`도 그 함수를 부른다).
- `header_extra.html`에는 `{% load member %}`가 필요하다. 이 파일은 모든 화면이 실행하므로 틀리면 모든 화면이 깨진다.
- docstring과 HTML 주석에도 「10%」나 0.9를 적지 않는다. 검사 도구는 파이썬 `#` 주석만 빼고 글자를 찾는다(`harness/problems/p2_member_price.py:70-76`).
- 설정값(`bakery/settings.py:69`)은 바꾸지 않는다(제약 3).
- 저장된 과거 주문의 금액은 다시 계산하지 않는다(주문 완료 화면은 저장값을 보인다).

## 4. 수정 범위

- 수정 파일: `catalog/templatetags/member.py`(`member_price`, 새 할인율 필터) · `catalog/shop_views.py`(`product_detail`, `cart_view`, `order_create`) · `templates/partials/header_extra.html`
- 건드리지 않을 파일: `bakery/settings.py`, `catalog/context_processors.py`, `catalog/models.py`, `catalog/views.py`, 나머지 템플릿, `reservations/`, 검증 도구 · 테스트 도구 · seed
- 함께 영향받는 화면: 배너가 든 머리글을 쓰는 모든 화면(홈 · 목록 · 상세 · 장바구니 · 주문 완료 · 예약 · 예약 완료), `member_price`를 쓰는 목록의 회원가 칸

## 5. 할인율을 15%로 바꾸려면 — 지금 코드는 4곳

| # | 위치 | 지금 | 안 고치면 |
|---|---|---|---|
| 1 | `bakery/settings.py:69` | `"gold": 10` | (설정. 운영팀이 바꾼다) |
| 2 | `catalog/shop_views.py:70` | `product.price * 0.9` | 장바구니가 10% 할인 그대로 |
| 3 | `catalog/shop_views.py:92` | `product.price * 0.9` | 주문 금액이 10% 할인 그대로 |
| 4 | `templates/partials/header_extra.html:11` | `골드 회원 10% 할인` | 배너가 10% 그대로 |

- 목록(`member.py:16`)과 상세(`shop_views.py:17`)는 설정을 따른다. 지금 설정 반영 화면은 2/5다(추측: 코드 읽기).
- 주석 `shop_views.py:69` · `:92`의 「10%」도 낡게 되지만 동작과 무관해 세지 않았다.
- 고친 뒤에는 1곳(설정)이다(추측).
