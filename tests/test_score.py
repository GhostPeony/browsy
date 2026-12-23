import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "bench"))
from score import SNAPSHOT, score  # noqa: E402

BEFORE = {"last": "", "state": "--", "ok": False, "city": "Reno", "search": ""}


def test_right_answers_are_perfect():
    after = BEFORE | {"last": "Rivera ", "state": "NV", "ok": True}
    assert score({"last": "Rivera", "state": "NV", "ok": True}, BEFORE, after)["perfect"]


def test_missed_wrong_and_touched_are_told_apart():
    after = BEFORE | {"last": "Cole", "search": "Rivera"}
    result = score({"last": "Rivera", "state": "NV", "ok": True}, BEFORE, after)
    assert (result["correct"], result["wrong"], result["touched"]) == (0, {"last": "Cole"}, {"search": "Rivera"})
    assert set(result["missed"]) == {"state", "ok"} and not result["perfect"]


def test_changing_a_field_that_should_stay_is_not_perfect():
    assert not score({"last": "Rivera"}, BEFORE, BEFORE | {"last": "Rivera", "city": "Elko"})["perfect"]


def test_letter_case_counts():
    assert not score({"last": "RIVERA"}, BEFORE, BEFORE | {"last": "Rivera"})["perfect"]


def test_boxes_after_a_several_files_box_are_seen(page):
    _, run = page("uploads.html")
    assert run(SNAPSHOT)["last"] == "Rivera"
