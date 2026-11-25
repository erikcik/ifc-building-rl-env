import pytest

from swiss_dwellings.grading import extract_answer, format_answer, grade



@pytest.mark.parametrize("text,expected", [
    ("<answer>37.33</answer>", 1.0),
    ("<answer>37.33 m^2</answer>", 1.0),
    ("<answer>37.33 m²</answer>", 1.0),
    ("<answer>37.3</answer>", 1.0),          # within 0.05 m^2
    ("<answer>37.40</answer>", 1.0),         # 0.07 off, inside 0.5% of 37.33 (0.19)
    ("<answer>37.55</answer>", 0.0),         # 0.22 off, outside both tolerances
    ("<answer>37.33 or 38</answer>", 0.0),   # two numbers
    ("37.33", 0.0),                          # no tag
    ("<answer>about 37</answer>", 0.0),
    ("<answer>1</answer> then <answer>37.33</answer>", 1.0),  # last tag wins
])
def test_number(text, expected):
    assert grade(text, "number", 37.33) == expected


def test_number_relative_tolerance_for_large_areas():
    assert grade("<answer>1,000.00</answer>", "number", 1004.0) == 1.0     # 0.4% off
    assert grade("<answer>990</answer>", "number", 1004.0) == 0.0          # 1.4% off


@pytest.mark.parametrize("text,expected", [
    ("<answer>3</answer>", 1.0), ("<answer>3.0</answer>", 1.0), ("<answer>4</answer>", 0.0),
    ("<answer>3 rooms</answer>", 1.0), ("<answer>2 or 3</answer>", 0.0), ("<answer></answer>", 0.0),
])
def test_integer(text, expected):
    assert grade(text, "integer", 3) == expected


@pytest.mark.parametrize("text,key,expected", [
    ("<answer>304145</answer>", [304145], 1.0),
    ("<answer>304145.0</answer>", [304145], 1.0),
    ("<answer>[304145]</answer>", [304145], 1.0),
    ("<answer>304146, 304145</answer>", [304145, 304146], 1.0),   # order doesn't matter
    ("<answer>304145</answer>", [304145, 304146], 0.0),           # missing one
    ("<answer>none</answer>", [], 1.0),
    ("<answer>None</answer>", [304145], 0.0),
    ("<answer>304145.5</answer>", [304145], 0.0),
])
def test_id_list(text, key, expected):
    assert grade(text, "id_list", key) == expected


def test_format_answer_round_trips():
    for t, v in [("number", 37.333), ("integer", 4), ("id_list", [3, 1]), ("id_list", [])]:
        key = round(v, 2) if t == "number" else (sorted(v) if t == "id_list" else v)
        assert grade(f"<answer>{format_answer(t, v)}</answer>", t, key) == 1.0


def test_extract_answer():
    assert extract_answer(None) is None
    assert extract_answer("no tag") is None
    assert extract_answer("<ANSWER> 5 </ANSWER>") == "5"


def test_text():
    key = "d02625f0b53bb5cb07e1aa9cfcd56060"
    assert grade(f"<answer>{key}</answer>", "text", key) == 1.0
    assert grade(f"<answer>`{key.upper()}`</answer>", "text", key) == 1.0
    assert grade("<answer>d02625f0</answer>", "text", key) == 0.0
