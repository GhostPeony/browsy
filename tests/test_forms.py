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
    assert report.startswith("6 of 6 set and checked on the page.\n") and report.endswith("\nNo other field that was on the page changed.")
    # Which box got what, under the page's own headings.
    assert report.index("# SECTION A") < report.index("Phone part 2 of 3 = \"010\"") < report.index("# SECTION B") < report.index("Last Name = \"Cole\"")
    assert 'State = "Nevada"' in report and 'Work Type = "Plumbing, Roof"' in report and "California" not in report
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
    assert forms.fill({number(report, "Township"): "Belvidere"}) .startswith("1 of 1 set and checked on the page.")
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
    assert report.startswith("1 of 1 set and checked on the page.") and ": set, not shown" in report
    assert "hunter22" not in report and "hunter22" not in forms.read()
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
    assert report.startswith("1 of 1 set and checked on the page.") and 'Last name = "RIVERA"' in report and "in the page's own format" not in report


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
    assert "Now available:" in report and "Attention" in report and "Company" not in report.split("Now available:")[1]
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


def test_a_short_name_inside_the_box_beats_a_paragraph(page):
    text = page("names.html")[0].read()
    assert "1 Enter your name (optional) (Use this form" in text and "2 Enter your email (optional) (Use this form" in text
    assert "should know about today" not in text


def test_fields_can_be_filled_by_name_but_never_by_a_guess(page):
    forms, run = page("names.html")
    text = forms.read()
    report = forms.fill({"Name": "Ana Cole", "email": "ana@example.com", "Renting?": "Yes"})
    assert report.startswith("3 of 3 set") and '1 Enter your name (optional) = "Ana Cole"' in report and 'Renting? = "Yes"' in report
    assert values(run, "who", "mail", "receipt") == ["Ana Cole", "ana@example.com", ""]
    # Two boxes have this name, one only shares a word, and one is not there. All three are refused with something to go on.
    report = forms.fill({"Phone": "5085550127", "Receipt": "x", "Fax": "1"})
    owner, tenant = number(text, "Phone"), number(text, "Phone", 1)
    assert report.startswith("0 of 3 set")
    assert f"more than one field has this name. Use a number: {owner} Phone (Owner); {tenant} Phone (Tenant)" in report
    assert "no field has exactly this name. Use a number: 3 Email address for the receipt" in report
    assert "no field has this name, use a number from read_form" in report
    assert values(run, "receipt", "p1", "p2") == ["", "", ""]


def test_a_number_and_a_name_for_the_same_field_do_not_fight(page):
    forms, run = page("names.html")
    forms.read()
    assert "field 1 was already given a value" in forms.fill({"1": "Ana", "Name": "Bo"})
    assert values(run, "who") == ["Ana"]


def test_a_form_emptied_by_a_reload_is_pointed_out(page):
    forms, run = page("names.html")
    forms.read()
    assert "WARNING" not in forms.fill({"1": "Ana", "2": "ana@example.com", "3": "x"})
    assert "WARNING" not in forms.read()
    forms.fill({"3": ""})  # emptied on purpose, so not a surprise later
    run("document.forms[0].reset()")
    again = Forms(forms.endpoint)
    assert "WARNING: 2 of the 2 fields filled earlier are empty again" in again.read() and "Fill these again: 1, 2" in again.read()
    assert "Fill these again: 2" in again.fill({"1": "Ana"})
    assert "WARNING" not in again.fill({"2": "ana@example.com"})
    assert "ana@" not in forms._file.read_text()


@pytest.mark.parametrize("written, held", [("08/14/1991", "1991-08-14"), ("1991-08-14", "1991-08-14"), ("August 14, 1991", "1991-08-14"),
                                           ("14/08/1991", "1991-08-14"), ("8-4-1991", "1991-08-04")])
def test_a_calendar_box_takes_a_date_as_people_write_it(page, written, held):
    forms, run = page("names.html")
    assert "Birth date (YYYY-MM-DD)" in forms.read()
    if run("navigator.language") != "en-US" and written == "8-4-1991":
        pytest.skip("reads this date in another order")
    report = forms.fill({"Birth date": written})
    assert report.startswith("1 of 1 set") and f'Birth date = "{held}"' in report
    assert values(run, "born") == [held]


@pytest.mark.parametrize("written", ["02/30/1991", "next week", "1991", "August 1991"])
def test_something_that_is_not_a_date_is_refused(page, written):
    forms, run = page("names.html")
    forms.read()
    assert "not a date, write it as YYYY-MM-DD" in forms.fill({"Birth date": written})
    assert values(run, "born") == [""]


def test_radio_buttons_with_no_height_are_read_and_set(page):
    forms, run = page("flat-radios.html")
    shown = forms.read()
    line = next(x for x in shown.splitlines() if "[pick one: Yes | No]" in x)
    assert forms.fill({line.split()[0]: "No", "Who has a key?": "Tobias"}).startswith("2 of 2 set and checked on the page.")
    assert run("[document.querySelector('[name=home]:checked').value, document.forms[0].key.value].join()") == "No,Tobias"


def test_a_name_copied_with_our_own_notes_is_found(page):
    forms, run = page("notes.html")
    text = forms.read()
    assert "1 Contact time (e.g., weekday mornings)" in text and "2 Details (long text)" in text
    report = forms.fill({"Contact time (e.g., weekday mornings)": "Mon", "Details (long text)": "The door sticks."})
    assert report.startswith("2 of 2 set and checked on the page.")
    assert values(run, "time", "details") == ["Mon", "The door sticks."]


def test_text_beside_a_form_is_not_its_heading(page):
    forms, _ = page("beside.html")
    text = forms.read()
    assert "It is quick" not in text and "It is free" not in text and "Why sign up" not in text
    assert text.index("# Boat permit") < text.index("Boat name") < text.index("Harbor") < text.index("# Skipper") < text.index("Full name")
