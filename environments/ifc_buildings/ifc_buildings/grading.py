"""Code-only grader: read the last <answer> tag and compare it with the key. Reward is 1.0 or 0.0."""

from __future__ import annotations

import re

ANSWER_RE = re.compile(r"<answer>(.*?)</answer>", re.DOTALL | re.IGNORECASE)
NUMBER_RE = re.compile(r"-?\d+(?:\.\d+)?")


def extract_answer(text: str | None) -> str | None:
    """The text inside the last <answer></answer> tag, or None if there is none."""
    if not text:
        return None
    found = ANSWER_RE.findall(text)
    return found[-1].strip() if found else None


def _numbers(text: str) -> list[float]:
    cleaned = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)   # 1,234.5 -> 1234.5
    cleaned = re.sub(r"(?<=\d)\s*(?:m\s*\^\s*2|m2|m²|sqm)", " ", cleaned)   # drop a unit after a number
    return [float(x) for x in NUMBER_RE.findall(cleaned)]


FIELD_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)\s*[=:]\s*")


def _fields(answer: str) -> dict[str, str]:
    """'a=1; b=2.5' (or 'a: 1, b: 2.5', one per line, ...) -> {'a': '1', 'b': '2.5'}. A value runs to the next 'name='."""
    found = list(FIELD_RE.finditer(answer))
    out = {}
    for i, m in enumerate(found):
        end = found[i + 1].start() if i + 1 < len(found) else len(answer)
        out[m.group(1).lower()] = answer[m.end():end].strip().strip(",;").strip()
    return out


def grade(text: str | None, answer_type: str, key) -> float:
    answer = extract_answer(text)
    if answer is None:
        return 0.0
    if answer_type == "record":                            # several named fields, each graded by its own type; all must pass
        got = _fields(answer)
        return float(all(name in got and grade(f"<answer>{got[name]}</answer>", t, v) == 1.0
                         for name, (t, v) in key.items()))
    if answer_type == "text_set":                          # IFC GlobalIds: same set, any order (case-sensitive)
        if answer.strip().strip("`'\"").lower() in {"none", "[]", ""}:
            return float(len(key) == 0)
        got = {x.strip("`'\"[]() ") for x in re.split(r"[,;\s]+", answer)}   # GlobalIds never contain whitespace
        return float({g for g in got if g} == {str(k) for k in key})
    if answer_type == "text":                              # e.g. an apartment_id: exact, ignoring case/quotes
        clean = answer.strip().strip("`'\" ").lower()
        return float(clean == str(key).strip().lower())
    if answer_type == "id_list":
        if answer.strip().lower() in {"none", "[]", ""}:
            return float(len(key) == 0)
        nums = [float(x) for x in NUMBER_RE.findall(answer)]
        if not nums or any(x != int(x) for x in nums):     # ids are integers (304145.0 is fine)
            return 0.0
        return float({int(x) for x in nums} == {int(k) for k in key})
    nums = _numbers(answer)
    if len(nums) != 1:                                     # no number, or several: no credit
        return 0.0
    value = nums[0]
    if answer_type == "number":
        return float(abs(value - float(key)) <= max(0.05, 0.005 * abs(float(key))))
    if answer_type == "integer":
        return float(value == int(key))
    raise ValueError(f"unknown answer_type {answer_type!r}")


def format_answer(answer_type: str, value) -> str:
    """How a correct answer is written (used by the reference solver and in tests)."""
    if answer_type == "text":
        return str(value)
    if answer_type == "record":
        return "; ".join(f"{name}={format_answer(t, v)}" for name, (t, v) in value.items())
    if answer_type == "text_set":
        return ", ".join(sorted(value))
    if answer_type == "number":
        return f"{float(value):.2f}"
    if answer_type == "integer":
        return str(int(value))
    return ", ".join(str(int(v)) for v in sorted(value)) if value else "none"
