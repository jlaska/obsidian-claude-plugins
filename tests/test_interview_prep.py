"""Tests for the interview-prep skill scripts (no network: ntn is stubbed)."""

import re
import sys
from pathlib import Path

import pytest

SKILL = Path(__file__).parent.parent / "skills" / "interview-prep"
sys.path.insert(0, str(SKILL))
import interview_meetings as im  # noqa: E402
import prep_config  # noqa: E402
import sync_interview_docs as sid  # noqa: E402

PAGE_ID = "0123abcd-0000-4000-8000-00000000abcd"
RAW_V1 = "---\ntitle: Skip-Level Guide\n---\n\n<callout icon=\"💡\">\n\tA framework.\n</callout>\n### **Frame it.**\nBody text.\n"
RAW_V2 = RAW_V1 + "New paragraph.\n"


class FakeNotion:
    def __init__(self, raw=RAW_V1, edited="2026-09-23T13:35:00.000Z", title="Skip-Level Guide"):
        self.raw, self.edited, self.title = raw, edited, title
        self.page_calls = 0

    def meta(self, pid):
        return {"last_edited_time": self.edited, "url": f"https://app.notion.com/p/{pid.replace('-', '')}",
                "title": self.title, "in_trash": False}

    def page(self, pid):
        self.page_calls += 1
        return self.raw


@pytest.fixture(autouse=True)
def no_user_config(tmp_path, monkeypatch):
    monkeypatch.setenv("INTERVIEW_PREP_CONFIG", str(tmp_path / "missing.yaml"))


# ---------------------------------------------------------------------------
# sync_interview_docs
# ---------------------------------------------------------------------------

def test_normalize_id_from_url_and_dashed():
    assert sid.normalize_id("https://app.notion.com/p/Skip-Level-0123abcd00004000800000000000abcd") == PAGE_ID
    assert sid.normalize_id(PAGE_ID.upper()) == PAGE_ID
    assert sid.normalize_id("not an id") is None


def test_file_name_strips_emoji_and_wikilink_chars():
    assert sid.file_name("🎓 Supacademy: Certified [Training]") == "Supacademy - Certified Training"


def test_add_writes_frontmatter_and_body(tmp_path):
    fake = FakeNotion()
    out = sid.run_add(tmp_path, [PAGE_ID], fake.meta, fake.page, today="2026-12-17")
    assert out["counts"] == {"added": 1}
    text = (tmp_path / "Skip-Level Guide.md").read_text()
    assert f"notion_page_id: {PAGE_ID}" in text
    assert "notion_last_edited: 2026-09-23T13:35:00.000Z" in text
    assert f"content_sha256: {sid.content_hash(RAW_V1)}" in text
    assert "captured: 2026-12-17" in text
    assert "> [!note] A framework." in text
    assert "Body text." in text


def test_check_current_does_not_fetch_content(tmp_path):
    fake = FakeNotion()
    sid.run_add(tmp_path, [PAGE_ID], fake.meta, fake.page)
    fake.page_calls = 0
    out = sid.run_check(tmp_path, apply=False, get_meta=fake.meta, get_page=fake.page)
    assert [p["status"] for p in out["pages"]] == ["current"]
    assert fake.page_calls == 0


def test_check_touched_vs_changed_and_sync(tmp_path):
    fake = FakeNotion()
    sid.run_add(tmp_path, [PAGE_ID], fake.meta, fake.page, today="2026-12-01")
    f = tmp_path / "Skip-Level Guide.md"

    fake.edited = "2026-12-10T00:00:00.000Z"  # edit time moved, content the same
    out = sid.run_check(tmp_path, apply=False, get_meta=fake.meta, get_page=fake.page)
    assert out["pages"][0]["status"] == "touched"
    sid.run_check(tmp_path, apply=True, get_meta=fake.meta, get_page=fake.page)
    assert "notion_last_edited: 2026-12-10T00:00:00.000Z" in f.read_text()
    assert "captured: 2026-12-01" in f.read_text()

    fake.raw, fake.edited = RAW_V2, "2026-12-15T00:00:00.000Z"
    out = sid.run_check(tmp_path, apply=False, get_meta=fake.meta, get_page=fake.page)
    assert out["pages"][0]["status"] == "changed"
    assert "New paragraph." not in f.read_text()
    out = sid.run_check(tmp_path, apply=True, get_meta=fake.meta, get_page=fake.page, today="2026-12-17")
    assert out["pages"][0]["status"] == "updated"
    text = f.read_text()
    assert "New paragraph." in text and "captured: 2026-12-17" in text
    assert f"content_sha256: {sid.content_hash(RAW_V2)}" in text


def test_sync_handles_rename(tmp_path):
    fake = FakeNotion()
    sid.run_add(tmp_path, [PAGE_ID], fake.meta, fake.page)
    fake.title, fake.raw, fake.edited = "Renamed Guide", RAW_V2, "2026-12-15T00:00:00.000Z"
    sid.run_check(tmp_path, apply=True, get_meta=fake.meta, get_page=fake.page)
    assert sorted(p.name for p in tmp_path.glob("*.md")) == ["Renamed Guide.md"]


def test_errors_are_reported_per_page(tmp_path):
    fake = FakeNotion()
    sid.run_add(tmp_path, [PAGE_ID], fake.meta, fake.page)

    def boom(pid):
        raise RuntimeError("ntn api failed: unauthorized")

    out = sid.run_check(tmp_path, apply=False, get_meta=boom, get_page=fake.page)
    assert out["pages"][0]["status"] == "error"
    assert "unauthorized" in out["pages"][0]["reason"]
    bad = sid.run_add(tmp_path, ["nope"], fake.meta, fake.page)
    assert bad["pages"][0]["status"] == "error"


# ---------------------------------------------------------------------------
# interview_meetings
# ---------------------------------------------------------------------------

MEETING = """---
tags:
  - Meetings
start: 2026-12-16T16:30:00-05:00
gmeet: https://meet.google.com/abc
---

## Actions

## Agenda

View interview briefing at: https://app.ashbyhq.com/interview-briefings/00000000-1111-4222-8333-444444444444 Hi Interviewer, boilerplate.

## Notes from Notion

Training text.

## Recent Meetings

```base
views: []
```
"""


@pytest.fixture
def vault(tmp_path):
    d = tmp_path / "MEETINGS" / "2026" / "12-December"
    d.mkdir(parents=True)
    (d / "2026-12-16 - Interview Jane Doe for Engineering Productivity Engineer - Skip Level.md").write_text(MEETING)
    (d / "2026-12-18 - Interview Jane Doe for Engineering Productivity Engineer - Hiring Manager.md").write_text(MEETING)
    (d / "2026-12-16 - Team Standup.md").write_text(MEETING)
    return tmp_path


def test_list_parses_title(vault):
    cfg = prep_config.load_config()
    found = [i for i in im.interviews(vault, cfg) if i["date"] == "2026-12-16"]
    assert len(found) == 1
    i = found[0]
    assert (i["candidate"], i["role"], i["round"], i["round_type"]) == (
        "Jane Doe", "Engineering Productivity Engineer", "Skip Level", "skip-level")
    assert i["prepped"] is None
    assert i["ashby_briefing"].endswith("00000000-1111-4222-8333-444444444444")


def test_find_prefers_upcoming_then_past(vault):
    cfg = prep_config.load_config()
    assert im.find(vault, cfg, "jane  doe", None, today="2026-12-17")["round_type"] == "hiring-manager"
    assert im.find(vault, cfg, "Jane Doe", None, today="2026-12-20")["date"] == "2026-12-18"
    assert im.find(vault, cfg, "Jane Doe", "2026-12-16", today="2026-12-20")["round_type"] == "skip-level"
    assert im.find(vault, cfg, "Nobody", None) is None


@pytest.mark.parametrize("text,expected", [
    ("Skip Level", "skip-level"), ("Skip-Level", "skip-level"), ("HM", "hiring-manager"),
    ("Hiring Manager", "hiring-manager"), ("Bar Raiser", "bar-raiser"), ("Peer", "peer"), ("Chat", "unknown"),
])
def test_round_type(text, expected):
    assert im.round_type(text) == expected


def test_replace_agenda_marks_and_keeps_other_sections():
    new = im.replace_agenda(MEETING, "## Agenda\n\nPlan here.\n\n### Notes\n", "2026-12-16 09:00")
    assert "interview_prep: 2026-12-16 09:00" in new.split("\n---", 1)[0]
    assert "boilerplate" not in new
    assert "Plan here." in new
    assert "## Notes from Notion\n\nTraining text." in new
    assert new.count("## Agenda") == 1


def test_replace_agenda_rerun_keeps_notes_and_updates_marker():
    first = im.replace_agenda(MEETING, "## Agenda\n\nPlan v1.\n\n### Notes\n", "2026-12-16 09:00")
    with_notes = first.replace("### Notes\n", "### Notes\n\n- He mentioned X\n", 1)
    second = im.replace_agenda(with_notes, "## Agenda\n\nPlan v2.\n\n### Notes\n", "2026-12-16 10:00")
    assert "Plan v1." not in second and "Plan v2." in second
    assert "- He mentioned X" in second
    assert len(re.findall(r"^interview_prep:", second, re.M)) == 1
    assert "interview_prep: 2026-12-16 10:00" in second


def test_replace_agenda_inserts_when_missing():
    content = "---\ntags:\n  - Meetings\n---\n\n## Actions\n\n- [ ] x\n\n## Recent Meetings\n"
    new = im.replace_agenda(content, "## Agenda\n\nPlan.", "2026-12-16 09:00")
    assert new.index("## Actions") < new.index("## Agenda") < new.index("## Recent Meetings")


def test_replace_agenda_rejects_bad_content():
    with pytest.raises(ValueError):
        im.replace_agenda(MEETING, "Plan without heading", "x")


def test_write_scorecard_cli_is_idempotent(vault, tmp_path):
    f = next((vault / "MEETINGS").rglob("*Skip Level.md"))
    card = tmp_path / "card.md"
    card.write_text("## Interview Scorecard (draft)\n\n**Recommendation:** Yes\n")
    assert im.main(["write-scorecard", "--meeting-file", str(f), "--content-file", str(card)]) == 0
    once = f.read_text()
    im.main(["write-scorecard", "--meeting-file", str(f), "--content-file", str(card)])
    assert f.read_text() == once
    assert once.count("## Interview Scorecard (draft)") == 1
    assert once.index("## Interview Scorecard (draft)") < once.index("## Recent Meetings")
    assert im.meeting_info(f, re.compile(prep_config.DEFAULTS["title_regex"]))["has_scorecard"]


def test_config_overrides(tmp_path, monkeypatch):
    cfg_file = tmp_path / "c.yaml"
    cfg_file.write_text("docs_dir: X/Notion\ntitle_regex: '^(?P<nope>.+)$'\n")
    monkeypatch.setenv("INTERVIEW_PREP_CONFIG", str(cfg_file))
    cfg = prep_config.load_config()
    assert cfg["docs_dir"] == "X/Notion"
    assert cfg["title_regex"] == prep_config.DEFAULTS["title_regex"]  # invalid: no candidate group
