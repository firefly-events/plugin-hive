"""Tests for hive/lib/decision_record.py (PANT-1746, decision-record skill)."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "hive" / "lib"))

import decision_record as dr  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures" / "decision-records"
PR = "https://github.com/mdostal/pantheon-v2/pull/900"


def spec(**over):
    base = {
        "ticket": "PANT-1900",
        "repo": "mdostal/pantheon-v2",
        "epic": "decision-records",
        "title": "Key decision records by ticket",
        "context": "Parallel agent PRs collide on sequential MADR numbers.",
        "options": [
            {"name": "Ticket key ids", "pros": ["never collide"], "cons": ["unticketed work needs a date slug"]},
            {"name": "NNNN sequential ids", "pros": ["MADR default"], "cons": ["collide across worktrees"]},
        ],
        "chosen": "Ticket key ids",
        "because": "ticket keys are unique across parallel branches.",
        "confirmation": "`scripts/check-decision-records.mjs` fails a record whose id is not its ticket.",
        "evidence": [
            "MADR numbering collisions are open upstream: https://github.com/adr/madr/issues/28",
            "id/ticket check: scripts/check-decision-records.mjs:36",
        ],
        "date": "2026-12-08",
    }
    base.update(over)
    return base


# ---- profile conformance ---------------------------------------------------


def test_profile_constants_match_vendored_pantheon_schema():
    schema = json.loads((FIXTURES / "decision-record.schema.json").read_text())
    assert set(schema["required"]) == set(dr.REQUIRED)
    assert set(schema["properties"]) == set(dr.FIELD_ORDER)
    assert tuple(schema["properties"]["status"]["enum"]) == dr.STATUSES
    assert schema["definitions"]["recordId"]["pattern"] == dr.RECORD_ID_RE.pattern
    assert schema["definitions"]["ticketKey"]["pattern"] == dr.TICKET_RE.pattern


def test_fixture_records_validate():
    for path in sorted((FIXTURES / "records").glob("*.md")):
        assert dr.validate_file(path) == [], path.name


@pytest.mark.parametrize(
    "mutation, message",
    [
        ({"status": "done"}, "/status"),
        ({"id": "PANT-2"}, "id must match"),
        ({"date": "2026-02-30"}, "valid calendar date"),
        ({"prs": ["https://example.com/x"]}, "/prs item"),
        ({"bogus": "x"}, "additional property"),
        ({"ticket": None}, "YYYY-MM-DD-slug"),
    ],
)
def test_validate_refuses_profile_violations(mutation, message):
    data = {"id": "PANT-1", "status": "proposed", "date": "2026-12-08", "ticket": "PANT-1",
            "prs": [], "supersedes": [], "repo": "o/r"}
    data.update(mutation)
    assert any(message in e for e in dr.validate(data)), dr.validate(data)


def test_front_matter_round_trip_preserves_data():
    text = (FIXTURES / "records" / "EXMPL-12-push-resume-for-parked-jobs.md").read_text()
    data, body = dr.split_record(text)
    again, body2 = dr.split_record(dr.render_front_matter(data) + body)
    assert again == data and body2 == body
    assert data["prs"] == ["https://github.com/example-org/example-repo/pull/34"]


# ---- flag (plan) -----------------------------------------------------------


@pytest.mark.parametrize(
    "path, reason",
    [
        ("contracts/l2/decision-surface.ts", "contract-change"),
        ("package.json", "new-dependency-or-god"),
        ("pantheon.gods.yaml", "new-dependency-or-god"),
        ("core/auth/session.ts", "security-boundary"),
        ("db/migrations/0042_drop_col.sql", "irreversible-migration"),
    ],
)
def test_flag_marks_each_checklist_item(path, reason):
    result = dr.flag([path])
    assert result["significant"] is True
    assert reason in {r["reason"] for r in result["reasons"]}


@pytest.mark.parametrize(
    "path",
    [".github/workflows/ci.yml", "./.github/workflows/release.yaml", "api/oauth_client.py", "svc/jwt-verify.ts"],
)
def test_flag_marks_security_paths(path):
    assert "security-boundary" in {r["reason"] for r in dr.flag([path])["reasons"]}


@pytest.mark.parametrize("path", ["docs/authors.md", "hive/lib/author_utils.py", "src/authoring/editor.tsx"])
def test_flag_ignores_auth_lookalikes(path):
    assert dr.flag([path]) == {"significant": False, "reasons": []}


def test_flag_leaves_ordinary_story_unflagged():
    result = dr.flag(["src/components/Button.tsx", "README.md"], "Tweak button padding")
    assert result == {"significant": False, "reasons": []}


def test_flag_reads_story_text():
    result = dr.flag([], "This is an irreversible data migration of tenants")
    assert {r["reason"] for r in result["reasons"]} == {"irreversible-migration"}


def test_flag_reads_story_yaml(tmp_path):
    story = tmp_path / "s.yaml"
    story.write_text(
        "id: s1\ntitle: Add queue\ndescription: plain\nfiles_to_modify:\n  - file: contracts/queue.ts\n    change: new\n"
    )
    paths, text = dr._story_inputs(story)
    assert "contracts/queue.ts" in paths
    assert dr.flag(paths, text)["significant"]


# ---- draft (grill) ---------------------------------------------------------


def test_draft_writes_valid_proposed_record(tmp_path):
    out = dr.draft(spec(), tmp_path)
    path = Path(out["path"])
    assert path.name == "PANT-1900-key-decision-records-by-ticket.md"
    data, body = dr.split_record(path.read_text())
    assert data["status"] == "proposed" and data["prs"] == [] and data["id"] == "PANT-1900"
    assert dr.validate(data, body, require_evidence=True) == []
    for heading in ("## Considered Options", "### Confirmation", "## Pros and Cons of the Options", "## Evidence"):
        assert heading in body


def test_draft_option_without_pros_or_cons_has_no_double_blank(tmp_path):
    options = [{"name": "Ticket key ids", "pros": ["never collide"]}, {"name": "NNNN sequential ids"}]
    body = Path(dr.draft(spec(options=options), tmp_path)["path"]).read_text()
    assert "\n\n\n" not in body
    assert "### NNNN sequential ids\n\n- No pros or cons recorded.\n" in body


def test_draft_wraps_bare_urls_but_not_code_or_links(tmp_path):
    evidence = ["upstream: https://github.com/adr/madr/issues/28.", "see [docs](https://example.com/a)",
                "`$ curl https://example.com/x` -> 200"]
    data, body = dr.split_record(Path(dr.draft(spec(evidence=evidence), tmp_path)["path"]).read_text())
    assert "- upstream: <https://github.com/adr/madr/issues/28>." in body
    assert "- see [docs](https://example.com/a)" in body
    assert "- `$ curl https://example.com/x` -> 200" in body
    assert dr.validate(data, body, require_evidence=True) == []


def test_draft_refuses_uncited_evidence(tmp_path):
    with pytest.raises(dr.RecordError, match="no citation"):
        dr.draft(spec(evidence=["Everyone knows sequential ids collide."]), tmp_path)
    assert not list(tmp_path.iterdir())


def test_draft_refuses_single_option_and_unknown_choice(tmp_path):
    with pytest.raises(dr.RecordError, match="two considered options"):
        dr.draft(spec(options=[{"name": "Ticket key ids"}]), tmp_path)
    with pytest.raises(dr.RecordError, match="not one of"):
        dr.draft(spec(chosen="Something else"), tmp_path)


def test_draft_refuses_unknown_supersedes(tmp_path):
    with pytest.raises(dr.RecordError, match="no record with that id"):
        dr.draft(spec(supersedes=["PANT-1"]), tmp_path)


def test_redraft_updates_proposed_but_not_accepted(tmp_path):
    dr.draft(spec(), tmp_path)
    dr.draft(spec(context="Revised after grill."), tmp_path)
    assert len(list(tmp_path.glob("*.md"))) == 1
    path = next(tmp_path.glob("*.md"))
    dr.accept(path, PR)
    with pytest.raises(dr.RecordError, match="already accepted"):
        dr.draft(spec(), tmp_path)


# ---- accept (ship) ---------------------------------------------------------


def test_accept_flips_status_fills_prs_and_writes_superseded_by(tmp_path):
    shutil.copy(FIXTURES / "records" / "EXMPL-12-push-resume-for-parked-jobs.md", tmp_path)
    new = Path(dr.draft(spec(supersedes=["EXMPL-12"]), tmp_path)["path"])
    result = dr.accept(new, PR)
    data, _ = dr.split_record(new.read_text())
    assert data["status"] == "accepted" and data["prs"] == [PR]
    old, _ = dr.split_record((tmp_path / "EXMPL-12-push-resume-for-parked-jobs.md").read_text())
    assert old["status"] == "superseded" and old["superseded-by"] == "PANT-1900"
    assert len(result["changed"]) == 2
    for path in tmp_path.glob("*.md"):
        assert dr.validate_file(path) == [], path.name


def test_accept_is_idempotent(tmp_path):
    path = Path(dr.draft(spec(), tmp_path)["path"])
    dr.accept(path, PR)
    before = path.read_text()
    assert dr.accept(path, PR)["changed"] == []
    assert path.read_text() == before


def test_accept_refuses_bad_pr_and_rejected_record(tmp_path):
    path = Path(dr.draft(spec(), tmp_path)["path"])
    with pytest.raises(dr.RecordError, match="pull request URL"):
        dr.accept(path, "https://github.com/o/r/issues/1")
    path.write_text(path.read_text().replace("status: proposed", "status: rejected"))
    with pytest.raises(dr.RecordError, match="only a proposed record"):
        dr.accept(path, PR)


def test_accept_refuses_record_already_superseded_by_another(tmp_path):
    shutil.copy(FIXTURES / "records" / "EXMPL-12-push-resume-for-parked-jobs.md", tmp_path)
    old = tmp_path / "EXMPL-12-push-resume-for-parked-jobs.md"
    data, body = dr.split_record(old.read_text())
    data.update({"status": "superseded", "superseded-by": "PANT-1800"})
    old.write_text(dr.render_front_matter(data) + body)
    new = Path(dr.draft(spec(supersedes=["EXMPL-12"]), tmp_path)["path"])
    with pytest.raises(dr.RecordError, match="already superseded by PANT-1800"):
        dr.accept(new, PR)
    assert dr.split_record(new.read_text())[0]["status"] == "proposed"


# ---- CLI -------------------------------------------------------------------


def test_cli_end_to_end(tmp_path, capsys):
    spec_file = tmp_path / "spec.json"
    spec_file.write_text(json.dumps(spec()))
    records = tmp_path / "docs" / "decisions"
    assert dr.main(["draft", "--spec", str(spec_file), "--dir", str(records)]) == 0
    path = json.loads(capsys.readouterr().out)["path"]
    assert dr.main(["validate", str(records), "--require-evidence"]) == 0
    capsys.readouterr()
    assert dr.main(["accept", path, "--pr", PR]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "accepted"
    assert dr.main(["validate", str(records)]) == 0
    capsys.readouterr()
    assert dr.main(["accept", path, "--pr", "nope"]) == 2
    capsys.readouterr()
    assert dr.main(["flag", "--paths", "contracts/x.ts"]) == 0
    assert json.loads(capsys.readouterr().out)["significant"] is True
