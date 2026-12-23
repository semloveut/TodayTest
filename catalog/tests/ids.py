"""기능 · 테스트 ID 검사 — test_2_ids.py · test_3_ids.py가 함께 쓴다.

매핑(notes/FEATURE_MAP.md)과 테스트 바로 위 주석이 ID 규칙(CLAUDE.md 「이름 규칙」)대로이고 서로 맞는지 본다.
함수는 모두 오류 문장의 목록을 돌려준다(빈 목록 = 문제없음).
"""

import ast
import re
from collections import Counter
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
MAP_PATH = APP / "notes" / "FEATURE_MAP.md"

DOMAIN = r"(?:CATALOG|PRICING|PICKUP|COMMON)"
FEATURE_ID = re.compile(rf"F-{DOMAIN}-\d{{3}}")
TEST_ID = re.compile(rf"T-({DOMAIN}-\d{{3}})-(?:FUNC|REG|INT|PERF)-\d{{3}}")
ANY_FEATURE_ID = re.compile(r"\bF-[A-Z]+-[\w-]+")  # 형식이 틀린 것까지 찾는다
ANY_TEST_ID = re.compile(r"\bT-[A-Z]+-[\w-]+")


def read_map():
    return MAP_PATH.read_text(encoding="utf-8")


def map_rows(text):
    """「| 기능 ID |」로 시작하는 표의 행 → [칸 목록]."""
    rows, inside = [], False
    for line in text.splitlines():
        if line.startswith("| 기능 ID |"):
            inside = True
            continue
        if not line.startswith("|"):
            inside = False
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if inside and not set(cells[0]) <= set("-: "):
            rows.append(cells)
    return rows


def test_entries(cell):
    """테스트 칸 → [(테스트 ID, 라벨)]. 빈 칸은 빈 목록(아직 테스트를 만들기 전)."""
    entries = []
    for part in cell.split("<br>"):
        if part.strip():
            test_id, _, label = part.partition("→")
            entries.append((test_id.strip(), label.strip().strip("`")))
    return entries


def test_methods(source, module):
    """테스트 파일의 소스 → {라벨: 그 테스트 바로 위 주석 줄들}."""
    lines = source.splitlines()
    found = {}
    for cls in (node for node in ast.parse(source).body if isinstance(node, ast.ClassDef)):
        for func in cls.body:
            if not (isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)) and func.name.startswith("test_")):
                continue
            index = min([func.lineno, *(d.lineno for d in func.decorator_list)]) - 2
            comment = []
            while index >= 0 and lines[index].strip().startswith("#"):
                comment.insert(0, lines[index].strip())
                index -= 1
            found[f"{module}.{cls.name}.{func.name}"] = comment
    return found


def label_exists(label):
    parts = label.split(".")
    if len(parts) < 4:
        return False
    path = APP.joinpath(*parts[:-2]).with_suffix(".py")
    return path.exists() and label in test_methods(path.read_text(encoding="utf-8"), ".".join(parts[:-2]))


def duplicates(values, what):
    return [f"중복된 {what}: {value}" for value, count in Counter(values).items() if count > 1]


def map_errors(text):
    """매핑의 ID 형식 · 중복, 그리고 적힌 테스트가 실제로 있는지."""
    rows = map_rows(text)
    if not rows:
        return ["매핑에 「| 기능 ID |」 표의 행이 없다"]
    errors, feature_ids, test_ids, labels = [], [], [], []
    for cells in rows:
        if len(cells) != 5:
            errors.append(f"{cells[0]}: 칸이 5개가 아니라 {len(cells)}개다")
            continue
        feature_id = cells[0]
        feature_ids.append(feature_id)
        if not FEATURE_ID.fullmatch(feature_id):
            errors.append(f"기능 ID 형식이 아니다: {feature_id}")
        for test_id, label in test_entries(cells[3]):
            test_ids.append(test_id)
            labels.append(label)
            match = TEST_ID.fullmatch(test_id)
            if not match:
                errors.append(f"테스트 ID 형식이 아니다: {test_id}")
            elif f"F-{match.group(1)}" != feature_id:
                errors.append(f"{feature_id} 행에 다른 기능의 테스트 ID가 있다: {test_id}")
            if not label_exists(label):
                errors.append(f"{test_id}: 적힌 테스트가 없다 — {label}")
    return errors + duplicates(feature_ids, "기능 ID") + duplicates(test_ids, "테스트 ID") + duplicates(labels, "테스트 라벨")


def comment_errors(text, source, module):
    """테스트 파일 하나의 주석과 매핑이 어긋나는 곳."""
    mapped = {
        label: (cells[0], test_id)
        for cells in map_rows(text)
        if len(cells) == 5
        for test_id, label in test_entries(cells[3])
    }
    errors = []
    for label, comment in test_methods(source, module).items():
        joined = " ".join(comment)
        features, tests = ANY_FEATURE_ID.findall(joined), ANY_TEST_ID.findall(joined)
        if len(features) != 1 or len(tests) != 1 or not comment[-1].endswith(tests[0]):
            errors.append(f"{label}: 바로 위 주석에 기능 ID 하나와, 끝에 테스트 ID 하나가 있어야 한다")
        elif label not in mapped:
            errors.append(f"{label}: 매핑에 없다({features[0]} · {tests[0]})")
        elif mapped[label] != (features[0], tests[0]):
            errors.append(f"{label}: 주석 {features[0]} · {tests[0]} ≠ 매핑 {' · '.join(mapped[label])}")
    return errors


def problem_comment_errors(problem):
    """문제 N의 회귀 · 재현 테스트 파일 모두. 파일이 아직 없으면 빈 목록."""
    text, errors = read_map(), []
    for app in ("catalog", "reservations"):
        for kind in ("features", "problem"):
            path = APP / app / "tests" / f"test_{problem}_{kind}.py"
            if path.exists():
                errors += comment_errors(text, path.read_text(encoding="utf-8"), f"{app}.tests.{path.stem}")
    return errors
