from ifc_buildings.grading import format_answer, grade

A, B = "2tMe7qG7n4XhDG_TV6Qihh", "2tMe7qG7n4XhDG_TV6Qihi"
C = "1aj$VJZFn2TxepZUBcKp$i"                     # GlobalIds use the characters 0-9 A-Z a-z _ $


def test_text_set():
    assert grade(f"<answer>{A}, {B}</answer>", "text_set", [A, B]) == 1.0
    assert grade(f"<answer>{B},{A}</answer>", "text_set", [A, B]) == 1.0           # any order
    assert grade(f"<answer>['{A}', '{B}']</answer>", "text_set", [A, B]) == 1.0
    assert grade(f"<answer>{A}</answer>", "text_set", [A, B]) == 0.0                # missing one
    assert grade(f"<answer>{A.lower()}, {B}</answer>", "text_set", [A, B]) == 0.0   # GlobalIds are case-sensitive


def test_text_set_separators_and_dollar_ids():
    assert grade(f"<answer>{A}\n{B}\n{C}</answer>", "text_set", [A, B, C]) == 1.0  # one per line
    assert grade(f"<answer>{A} {C}</answer>", "text_set", [A, C]) == 1.0           # space-separated
    assert grade(f"<answer>{A}; {C}</answer>", "text_set", [A, C]) == 1.0
    assert grade(f"<answer>{C}</answer>", "text_set", [C]) == 1.0
    assert grade(f"<answer>{A}, {B}, {C}</answer>", "text_set", [A, C]) == 0.0     # one extra id


def test_text_set_empty():
    assert grade("<answer>none</answer>", "text_set", []) == 1.0
    assert grade("<answer>None</answer>", "text_set", []) == 1.0
    assert grade("<answer>[]</answer>", "text_set", []) == 1.0
    assert grade("<answer>none</answer>", "text_set", [A]) == 0.0
    assert grade(f"<answer>{A}</answer>", "text_set", []) == 0.0


def test_reference_format_round_trips():
    for key in ([A, B, C], [C], []):
        assert grade(f"<answer>{format_answer('text_set', key)}</answer>", "text_set", key) == 1.0


def test_numbers_still_work():
    assert grade("<answer>179.81</answer>", "number", 179.81) == 1.0
    assert grade("<answer>1,935.46 m²</answer>", "number", 1935.46) == 1.0
    assert grade("<answer>2024.21</answer>", "number", 188.05) == 0.0             # unconverted square feet
    assert grade("<answer>5</answer>", "integer", 5) == 1.0


REC = {"doors": ["integer", 12], "door_area": ["number", 25.4], "wwr": ["number", 18.32]}


def test_record_all_fields_must_match():
    assert grade("<answer>doors=12; door_area=25.40; wwr=18.32</answer>", "record", REC) == 1.0
    assert grade("<answer>wwr = 18.3\ndoors = 12\ndoor_area = 25.41 m²</answer>", "record", REC) == 1.0  # any order
    assert grade("<answer>doors: 12, door_area: 25.40, wwr: 18.32%</answer>", "record", REC) == 1.0
    assert grade("<answer>doors=11; door_area=25.40; wwr=18.32</answer>", "record", REC) == 0.0   # one field wrong
    assert grade("<answer>doors=12; door_area=25.40</answer>", "record", REC) == 0.0              # one field missing


def test_record_format_round_trips():
    assert grade(f"<answer>{format_answer('record', REC)}</answer>", "record", REC) == 1.0
