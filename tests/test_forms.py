import json
import re

import pytest

from browsy.forms import Forms, _options


def number(listing: str, text: str, nth: int = 0) -> str:
    """The number of the nth line containing this text."""
    return [line.split()[0] for line in listing.splitlines() if text in line and line[0].isdigit()][nth]


def values(run, *names):
    return run("(n=>n.map(k=>{const e=document.querySelector(`[name=${k}]`);return e.type=='checkbox'?e.checked:e.value}))(%s)" % json.dumps(names))


def test_old_table_form_reads_labels_sections_and_parts(page):
    forms, _ = page("permit.html")
    text = forms.read()
    assert "# SECTION A - OWNER" in text and "# SECTION B - CONTRACTOR" in text
    assert text.index("SECTION A") < text.index("Last Name") < text.index("SECTION B")
    assert "Phone part 1 of 3 max 3" in text
    assert "Date of Birth (MM/DD/YYYY) part 1 of 3" in text
    assert "Work Type [pick any: Electrical | Plumbing | Roof]" in text
    assert "Owner Occupied? [pick one: Yes | No]" in text
    assert "State [pick one: -- | California | Nevada | Oregon]" in text


def test_old_table_form_fills_in_one_call(page):
    forms, run = page("permit.html")
    text = forms.read()
    report = forms.fill({number(text, "Last Name", 1): "Cole", number(text, "Phone part 2"): "010", number(text, "State"): "nevada",
                         number(text, "Work Type"): ["Plumbing", "Roof"], number(text, "Owner Occupied"): "Yes", number(text, "Describe"): "New roof"})
    assert report == "6 of 6 set and checked on the page.\nNo other field that was on the page changed."
    assert values(run, "t01", "t11", "p2", "s1", "c1", "c2", "c3", "x1") == ["", "Cole", "010", "NV", False, True, True, "New roof"]
    assert run("document.f1.r1.value") == "Y"


def test_choice_that_reloads_the_page_is_survived(page):
    forms, run = page("postback.html")
    text = forms.read()
    assert "Township" not in text
    report = forms.fill({number(text, "Account"): "Rivera", number(text, "County"): "Boone", number(text, "Notes"): "gate code"})
    assert report.startswith("3 of 3 set and checked on the page.")
    assert "Now available:" in report and "Township" in report
    assert values(run, "acct", "county", "notes") == ["Rivera", "02", "gate code"]
    assert forms.fill({number(report, "Township"): "Belvidere"}) == "1 of 1 set and checked on the page.\nNo other field that was on the page changed."
    assert values(run, "acct", "town") == ["Rivera", "8"]


def test_grid_rows_left_labels_and_labels_after(page):
    forms, run = page("grid.html")
    text = forms.read()
    assert re.search(r"Name row 1$", text, re.M) and re.search(r"Name row 2$", text, re.M)
    assert "Relation row 2 [pick one: -- | Child | Parent]" in text
    assert "[pick any: Roof | Siding]" in text
    assert "Student? row 2 (yes/no)" in text and "Roof (Employer" not in text
    assert "Home city" in text.splitlines()[[i for i, l in enumerate(text.splitlines()) if "Work city" in l][0] - 1]
    assert re.search(r"Student\? row 2 \(yes/no\) = \"no\"$", text, re.M)
    assert "Employer name" in text and "Employer city" in text
    forms.fill({number(text, "Employer city"): "Rockford", number(text, "Roof | Siding"): ["Siding"]})
    assert values(run, "after1", "after2", "roof", "siding") == ["", "Rockford", False, True]


def test_fields_that_should_not_be_touched(page):
    forms, run = page("grid.html")
    text = forms.read()
    assert "trap" not in text
    report = forms.fill({number(text, "Reference"): "x", number(text, "Code"): "toolong", "99": "x"})
    assert report.startswith("0 of 3 set and checked on the page.")
    for reason in ("read-only", "too long, max 3", "no field with this number"):
        assert reason in report
    assert values(run, "ro", "short") == ["keep", ""]


def test_a_password_is_never_shown_back(page):
    forms, run = page("grid.html")
    report = forms.fill({number(forms.read(), "Pass phrase"): "hunter22"})
    assert report == "1 of 1 set and checked on the page.\nNo other field that was on the page changed." and "hunter22" not in forms.read()
    assert values(run, "pw") == ["hunter22"]


def test_messy_layouts(page):
    text = page("messy.html")[0].read()
    assert "Street name (do not include suffix)" in text                                 # a label on two lines
    assert "Police called? [pick one: Yes | No]" in text and "Report #" in text          # a gap separates two labels
    assert "Flood plain? [pick one: Yes | No]" in text and "Utilities found? [pick one: Yes | No]" in text
    assert "Card type: [pick one: Junior | Adult | Senior (65 and up)]" in text          # an option that wraps
    assert "Story hour" not in text and "(Last name)" not in text and "Last name" in text  # a sidebar is not a label
    assert "Phone part 3 of 3" in text                                                   # a box that wraps
    assert text.index("# Ship to") < text.index("Company") < text.index("Item no. row 1")
    assert "Way home (mark one):" in text and " Find:" in text and "Pay" not in text
    assert "Born (MM) max" not in text and "Born (MM)" in text and "Born (DD)" in text and "Born (MM) row" not in text
    assert "Nurse may help: [pick one: Yes | No]" in text                                # options with their text on the left


def test_page_reformatting_is_reported_not_fought(page):
    forms, run = page("grid.html")
    report = forms.fill({number(forms.read(), "Last name"): "Rivera"})
    assert report.startswith("1 of 1 set and checked on the page.") and "RIVERA" not in report


def test_fill_says_whether_other_fields_changed(page):
    forms, run = page("permit.html")
    text = forms.read()
    state = number(text, "State")
    assert "No other field that was on the page changed." in forms.fill({state: "nowhere"})
    # The page changes a field nobody asked for while the form is being filled.
    run("""(() => { const s = document.getElementsByName('s1')[0], o = [...document.querySelectorAll('input')].find(e => e.type === 'text' && e !== s);
      s.addEventListener('input', () => { o.value = 'surprise'; }); s.addEventListener('change', () => { o.value = 'surprise'; }); })()""")
    report = forms.fill({state: "Nevada"})
    assert "The page also changed these other fields:" in report and "surprise" in report and "No other field" not in report


def test_unclear_choice_is_refused(page):
    forms, run = page("permit.html")
    text = forms.read()
    assert "no such option" in forms.fill({number(text, "State"): "Texas"})
    assert values(run, "s1") == [""]


def test_frames_are_read_and_survive_a_reload(page):
    forms, run = page("frames.html")
    text = forms.read()
    report = forms.fill({number(text, "Name"): "Ana", number(text, "Account"): "Rivera", number(text, "County"): "Adams"})
    assert report.startswith("3 of 3 set and checked on the page.") and "Township" in report
    assert run("[frames[0].document.querySelector('[name=n1]').value, frames[1].document.f.acct.value, frames[1].document.f.county.value]") == ["Ana", "Rivera", "01"]


def test_number_runs_are_shortened():
    assert _options(["Year", *map(str, range(1990, 2013))]) == "Year | 1990..2012"
    assert _options(["01", "02", "x"]) == "01 | 02 | x"


def test_a_box_that_another_answer_turns_on_is_filled_in_the_same_call(page):
    forms, run = page("switch.html")
    text = forms.read()
    assert "Company [disabled]" in text
    report = forms.fill({number(text, "Company"): "Acme", number(text, "Ship elsewhere"): True, number(text, "Damage"): "2350", number(text, "M.I."): "T.", number(text, "Phone"): "508-555-0127"})
    assert report.startswith("5 of 5 set") and 'Correct, in the page\'s own format: ' in report and '"2,350.00"' in report
    assert "Now available:" in report and "Attention" in report and "Company" not in report
    assert values(run, "ship", "co", "dmg", "mi", "ph") == [True, "Acme", "2,350.00", "T", "5085550127"]


def test_numbers_restart_on_a_different_page(page):
    forms, run = page("switch.html")
    forms.read()
    run("location.href = 'grid.html'")
    for _ in range(50):
        if run("location.pathname") == "/grid.html":
            break
    assert forms.read().splitlines()[2].startswith("1 Name")


def test_a_new_copy_of_browsy_can_fill_what_another_read(page):
    """NOCA starts a new process after every approval."""
    forms, run = page("switch.html")
    text = forms.read()
    report = Forms(forms.endpoint).fill({number(text, "Phone"): "5085550127", number(text, "Damage"): "2350"})
    assert report.startswith("2 of 2 set")
    assert values(run, "ph") == ["5085550127"]
    assert "2350" not in forms._file.read_text() and "5085550127" not in forms._file.read_text()


def test_filling_a_page_nobody_read_is_refused(page):
    forms, run = page("switch.html")
    assert forms.fill({"1": "x"}) == "Read the form first."
    text = forms.read()
    run("location.href = 'grid.html'")
    for _ in range(50):
        if run("location.pathname") == "/grid.html":
            break
    with pytest.raises(LookupError, match="different page"):
        Forms(forms.endpoint).fill({number(text, "Phone"): "5085550127"})
    assert values(run, "n1", "n2") == ["", ""]
