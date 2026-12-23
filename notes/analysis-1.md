# 문제 1 원인 분석 — 상품 목록이 느리다

코드는 고치지 않았다. 아래의 「고친 뒤」 숫자는 코드를 읽고 계산한 **추측**이다.

## 1. 요청이 지나가는 길

| 순서 | 위치 | 하는 일 |
|---|---|---|
| 주소 | `catalog/urls.py:9` | `/products/` → `views.product_list` |
| 뷰 | `catalog/views.py:27-40` | 판매 중 상품을 종류 순 · 이름 순으로 조회. 관련 데이터는 함께 읽지 않는다(`:29`) |
| 템플릿 | `templates/catalog/product_list.html:17-31` | 상품마다 한 줄씩 그리며 종류 · 재료 · 재고 · 별점을 읽는다 |
| 모델 | `catalog/models.py:51-72` | 재료 · 재고 · 별점 속성이 부를 때마다 새 쿼리를 실행한다 |

## 2. 원인: 상품 한 줄마다 쿼리 5개 (N+1)

| 칸 | 템플릿 | 코드 | 상품당 쿼리 |
|---|---|---|---|
| 종류 | `product_list.html:20` `product.category.name` | `views.py:29`에 `select_related`가 없다 | 1 |
| 주요 재료 | `:23` `product.ingredient_names` | `models.py:54` `self.ingredients.order_by("name")` | 1 |
| 재고 | `:24` `{% with stock=product.stock_total %}` | `models.py:62` `aggregate` | 1 (`with`로 한 번만 부른다) |
| 별점 | `:27` `product.rating_summary`를 **두 번** 부른다(class 비교, 글자 출력) | `models.py:68` `aggregate`. `@property`라 결과를 기억하지 않는다 | 2 |
| 합계 | | | **5** |

줄과 무관한 쿼리는 상품 조회 1번(`views.py:29`, `product_list.html:5`의 `length`에서 실행), 종류 필터 1번(`views.py:11`), 종류를 고른 때의 종류 조회 1번(`views.py:33`)이다. 회원가 칸(`:22`)은 설정값만 읽어 쿼리가 없다(`member.py:14-18`).

### 계산과 측정의 비교

| 화면 | 식 | 계산 | 측정 |
|---|---|---|---|
| 케이크 (20개) | 3 + 5 × 20 | 103 | 103 |
| 식빵·하드빵 (120개) | 3 + 5 × 120 | 603 | 603 |
| 전체 (600개) | 2 + 5 × 600 | 3,002 | 3,002 |

세 화면 모두 일치한다.

## 3. 고치는 방법 두 가지

| | 방법 A: 미리 읽기(prefetch) | 방법 B: DB에서 집계(annotate) |
|---|---|---|
| 내용 | 뷰가 `select_related("category")`와 `prefetch_related`로 재료 · 영업 매장 재고 · 보이는 리뷰를 한꺼번에 읽는다. 모델 속성은 미리 읽은 값이 있으면 그것으로 계산하고, 없으면 지금처럼 조회한다 | 뷰가 `Subquery`로 재고 합 · 별점 합 · 리뷰 수를 상품에 붙이고 재료만 prefetch한다. 템플릿은 새 이름의 값을 읽는다 |
| 바꾸는 파일 | **2개**: `catalog/views.py` · `catalog/models.py` | 3개: 위 2개 + `product_list.html` |
| 전체 목록 쿼리(추측) | 5개 (종류 선택 시 6개) | 3개 (종류 선택 시 4개) |
| 화면 값 | 계산 · 반올림 코드를 그대로 쓴다 | 같게 만들 수 있지만 형식 코드를 새 값에 맞춰 옮겨야 한다 |
| 주의 | 리뷰 · 재고 행을 모두 메모리에 올린다(지금 데이터 크기에서는 문제없다고 본다 — 추측) | 재고와 리뷰를 JOIN으로 함께 집계하면 합계가 부풀려진다. `Subquery`로 나눠야 한다 |

**추천: 방법 A.** 바꾸는 파일이 적고, R3 · R5의 계산 코드가 한 곳(모델)에 그대로 남는다. G1의 조건(상품 수와 무관, 8개 이하)도 만족한다(추측).

### 파일 1개로 끝내는 방법을 추천하지 않는 이유

`views.py` 하나만 바꿔, 뷰에서 화면용 dict를 만들어 넘기는 방법도 가능하다. 파일 수는 가장 적지만 R3 · R4 · R5 규칙이 뷰와 모델 두 곳에 생긴다. 상세 화면은 계속 모델의 별점을 쓰므로 한쪽만 바뀌면 화면마다 값이 달라진다.

### 방법 A로 고칠 때 지킬 것

- 영업 매장 · 숨김 리뷰 조건은 `models.py` 한 곳에만 적고 뷰와 속성이 함께 쓴다. 두 곳에 적으면 한쪽만 바뀔 수 있고, 뮤테이션(`closed-store-stock`)이 목록에 안 걸릴 수 있다.
- 재료는 DB에서 이름순으로 정렬해 미리 읽는다(R3).
- 상품 상세는 미리 읽지 않으므로 속성의 기존 조회 경로를 남긴다.
- 화면을 캐시하거나 값을 저장하지 않는다(제약 2, R7). 페이지를 나누지 않는다(제약 1).

## 4. 수정 범위

- 수정 파일: `catalog/views.py`, `catalog/models.py`
- 건드리지 않을 파일: `templates/`, `catalog/shop_views.py`, `catalog/templatetags/`, `catalog/context_processors.py`, `reservations/`, `bakery/`, `catalog/seeding.py`, `harness/`의 `.py`, 마이그레이션(모델 필드는 바꾸지 않는다)

## 5. 함께 영향받는 화면과 기능

| 화면 | 영향 | 근거 |
|---|---|---|
| 상품 목록(전체 · 종류 선택) | 모든 칸과 줄 순서 | `views.py:29`, `models.py:51-72` |
| 상품 상세 | 리뷰 머리의 별점 | `product_detail.html:21` → `models.py:66` |

- `ingredient_names` · `stock_total`을 쓰는 곳은 목록 템플릿뿐이다. 상세의 재료 · 매장별 재고는 `shop_views.py:24-25`가 따로 조회한다.
- 홈(`category_nav`), 장바구니, 주문, 픽업 예약은 바꿀 코드를 쓰지 않는다.
- 기능별 목록은 `harness/CONTRACT-1.md` 「영향 범위」 표에 있다.
