"""decision-record helper: MADR 4 records with the Pantheon front-matter profile.

The `decision-record` skill (skills/decision-record/SKILL.md) uses this module
at four lifecycle points:

- ``flag``     (plan)    decide whether a story is significant enough to need a record
- ``draft``    (grill)   render a ``proposed`` MADR from the option debate, with evidence
- ``validate`` (execute) check a record against the profile before committing it
- ``accept``   (ship)    flip it to ``accepted``, add the merged PR, write superseded-by

The profile mirrors ``schemas/decision-record.schema.json`` and
``scripts/check-decision-records.mjs`` in mdostal/pantheon-v2 (PANT-1745). The
front matter is flat, so this module reads and writes it with a small stdlib
parser instead of depending on PyYAML (CLAUDE.md: Python stdlib-first).

CLI: ``python3 hive/lib/decision_record.py <flag|draft|validate|accept> --help``.
Every command prints JSON on stdout and exits non-zero on a refusal.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import fnmatch
import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable

STATUSES = ("proposed", "accepted", "rejected", "deprecated", "superseded")
REQUIRED = ("id", "status", "date", "ticket", "prs", "supersedes", "repo")
LIST_FIELDS = ("prs", "supersedes", "decision-makers", "consulted", "informed")
# Emission order for front matter; unknown keys are refused by validate().
FIELD_ORDER = (
    "id",
    "status",
    "date",
    "ticket",
    "epic",
    "prs",
    "supersedes",
    "superseded-by",
    "consus_decision",
    "repo",
    "decision-makers",
    "consulted",
    "informed",
)
TICKET_RE = re.compile(r"^[A-Z][A-Z0-9]*-[1-9][0-9]*$")
RECORD_ID_RE = re.compile(
    r"^([A-Z][A-Z0-9]*-[1-9][0-9]*|[0-9]{4}-[0-9]{2}-[0-9]{2}-[a-z0-9]+(-[a-z0-9]+)*)$"
)
DATE_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
PR_RE = re.compile(r"^https://[^/\s]+/[^/\s]+/[^/\s]+/pull/[1-9][0-9]*$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")

# An evidence citation is a repo path with a line (`core/api/server.ts:42`,
# `a/b.py:10-20`), a command with its observed result (`$ cmd` -> result), or
# a URL. Bare assertions do not count.
CITATION_RES = (
    re.compile(r"[A-Za-z0-9_.\-/]+\.[A-Za-z0-9]+:[0-9]+(-[0-9]+)?"),
    re.compile(r"`\$ [^`]+`\s*(->|→|returned|printed|output)"),
    re.compile(r"https?://\S+"),
)

# Significance checklist (competitors.md §1 day 2-3): contract change, new
# dependency or god, security boundary, irreversible migration.
SIGNIFICANCE_RULES: dict[str, tuple[str, ...]] = {
    "contract-change": (
        "contracts/*",
        "*/contracts/*",
        "schemas/*",
        "*.schema.json",
        "*/openapi*.yaml",
        "openapi*.yaml",
        "*.proto",
    ),
    "new-dependency-or-god": (
        "package.json",
        "*/package.json",
        "pyproject.toml",
        "*/pyproject.toml",
        "requirements*.txt",
        "*/requirements*.txt",
        "go.mod",
        "Cargo.toml",
        "pantheon.gods.yaml",
        "plugins.manifest.yaml",
        "pantheon.web-plugins.json",
    ),
    "security-boundary": (
        "*/permissions*",
        "*secret*",
        "*credential*",
        "*middleware*",
        "*/rbac*",
        "*/acl*",
        ".github/workflows/*",
        "*sandbox*",
    ),
    "irreversible-migration": (
        "*migrations/*",
        "*/migrate*",
        "*.sql",
    ),
}
# Path segments (split on / . _ -) that mark the same classes. A token match
# is stricter than a substring glob: `core/auth/session.ts` and
# `api/oauth_client.py` flag, `docs/authors.md` and `author_utils.py` do not.
SIGNIFICANCE_TOKENS: dict[str, frozenset[str]] = {
    "security-boundary": frozenset(
        {"auth", "authn", "authz", "authentication", "authorization", "oauth", "oauth2", "oidc", "saml", "sso", "jwt"}
    ),
}
# Free-text markers in a story description that mean the same thing.
SIGNIFICANCE_TEXT: dict[str, tuple[str, ...]] = {
    "contract-change": ("contract change", "breaking change", "public api", "wire format"),
    "new-dependency-or-god": ("new dependency", "new god", "add dependency", "new library"),
    "security-boundary": ("security boundary", "authentication", "authorization", "trust boundary", "credential"),
    "irreversible-migration": ("irreversible", "data migration", "schema migration", "backfill", "drop table"),
}


class RecordError(ValueError):
    """A record or request that the profile refuses."""


# --------------------------------------------------------------------------- #
# Front matter: parse / emit (flat profile only)
# --------------------------------------------------------------------------- #

_FM_RE = re.compile(r"\A---[ \t]*\r?\n(.*?)^---[ \t]*\r?$\n?", re.S | re.M)


def _scalar(raw: str) -> Any:
    raw = raw.strip()
    if raw in ("null", "~", ""):
        return None
    if raw == "[]":
        return []
    if raw.startswith("[") and raw.endswith("]"):
        return [_scalar(part) for part in raw[1:-1].split(",") if part.strip()]
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
        return raw[1:-1]
    return raw


def split_record(text: str) -> tuple[dict[str, Any], str]:
    """Return (front matter, body). Raises RecordError without front matter."""
    match = _FM_RE.match(text)
    if not match:
        raise RecordError("Expected YAML front matter at the start of the record.")
    data: dict[str, Any] = {}
    current: str | None = None
    for line in match.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        item = re.match(r"^\s+-\s*(.*)$", line)
        if item:
            if current is None or not isinstance(data.get(current), list):
                raise RecordError(f"List item without a list key: {line!r}")
            data[current].append(_scalar(item.group(1)))
            continue
        pair = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not pair:
            raise RecordError(f"Unsupported front-matter line: {line!r}")
        key, raw = pair.group(1), pair.group(2)
        if key in data:
            raise RecordError(f"Duplicate front-matter key {key}.")
        data[key] = [] if raw.strip() == "" else _scalar(raw)
        current = key
    return data, text[match.end():]


def _emit_scalar(value: Any) -> str:
    if value is None:
        return "null"
    text = str(value)
    if DATE_RE.match(text) or re.search(r"[:#\[\]{}]|^\s|\s$", text) or text in ("null", "true", "false"):
        return json.dumps(text)
    return text


def render_front_matter(data: dict[str, Any]) -> str:
    keys = [k for k in FIELD_ORDER if k in data] + sorted(k for k in data if k not in FIELD_ORDER)
    lines = ["---"]
    for key in keys:
        value = data[key]
        if isinstance(value, list):
            if not value:
                lines.append(f"{key}: []")
            else:
                lines.append(f"{key}:")
                lines.extend(f"  - {_emit_scalar(v)}" for v in value)
        else:
            lines.append(f"{key}: {_emit_scalar(value)}")
    lines.append("---")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #


def has_citation(text: str) -> bool:
    return any(rx.search(text) for rx in CITATION_RES)


def evidence_items(body: str) -> list[str]:
    """Bullet items under the `## Evidence` heading."""
    match = re.search(r"^## Evidence[ \t]*\n(.*?)(?=^## |\Z)", body, re.S | re.M)
    if not match:
        return []
    return [m.group(1).strip() for m in re.finditer(r"^\s*[-*]\s+(.+)$", match.group(1), re.M)]


def validate(data: dict[str, Any], body: str = "", *, require_evidence: bool = False) -> list[str]:
    """Return a list of problems; empty means the record matches the profile."""
    errors: list[str] = []
    for key in REQUIRED:
        if key not in data:
            errors.append(f"/ must have required property '{key}'")
    for key in data:
        if key not in FIELD_ORDER:
            errors.append(f"/ must NOT have additional property '{key}'")
    for key in LIST_FIELDS:
        if key in data:
            value = data[key]
            if not isinstance(value, list):
                errors.append(f"/{key} must be array")
            elif len(set(map(str, value))) != len(value):
                errors.append(f"/{key} must NOT have duplicate items")
    status = data.get("status")
    if "status" in data and status not in STATUSES:
        errors.append(f"/status must be one of {', '.join(STATUSES)}")
    date = data.get("date")
    if "date" in data:
        if not isinstance(date, str) or not DATE_RE.match(date):
            errors.append("/date must match YYYY-MM-DD")
        else:
            try:
                _dt.date.fromisoformat(date)
            except ValueError:
                errors.append("date must be a valid calendar date.")
    ticket = data.get("ticket")
    record_id = data.get("id")
    if "ticket" in data and ticket is not None and not (isinstance(ticket, str) and TICKET_RE.match(ticket)):
        errors.append("/ticket must be a ticket key (e.g. PANT-123) or null")
    if "id" in data:
        if not (isinstance(record_id, str) and RECORD_ID_RE.match(record_id)):
            errors.append("/id must be a ticket key or a YYYY-MM-DD-slug")
        elif ticket is None and not re.match(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}-", record_id):
            errors.append("/id must be a YYYY-MM-DD-slug when ticket is null")
        elif ticket is not None and record_id != ticket:
            errors.append("id must match the originating ticket key.")
    for pr in data.get("prs") or [] if isinstance(data.get("prs"), list) else []:
        if not (isinstance(pr, str) and PR_RE.match(pr)):
            errors.append(f"/prs item {pr!r} must be a pull request URL")
    for sid in data.get("supersedes") or [] if isinstance(data.get("supersedes"), list) else []:
        if not (isinstance(sid, str) and RECORD_ID_RE.match(sid)):
            errors.append(f"/supersedes item {sid!r} must be a record id")
    if "superseded-by" in data and not (isinstance(data["superseded-by"], str) and RECORD_ID_RE.match(data["superseded-by"])):
        errors.append("/superseded-by must be a record id")
    if "repo" in data and not (isinstance(data["repo"], str) and REPO_RE.match(data["repo"])):
        errors.append("/repo must be OWNER/NAME")
    for key in ("epic", "consus_decision"):
        if key in data and not (isinstance(data[key], str) and data[key].strip()):
            errors.append(f"/{key} must be a non-empty string")
    if require_evidence:
        # Agent-draft rules, stricter than the profile: historical records
        # (ticket: null, no PR) stay valid, new agent drafts must not be.
        if status == "superseded" and "superseded-by" not in data:
            errors.append("a superseded record must name superseded-by")
        items = evidence_items(body)
        if not items:
            errors.append("## Evidence must list at least one citation (file:line, `$ command` -> result, or URL)")
        uncited = [item for item in items if not has_citation(item)]
        for item in uncited:
            errors.append(f"evidence item has no citation: {item[:80]!r}")
        if not re.search(r"^## Considered Options", body, re.M):
            errors.append("missing ## Considered Options (record what was rejected)")
        if not re.search(r"^### Confirmation", body, re.M):
            errors.append("missing ### Confirmation (how verify checks compliance)")
    return errors


def validate_file(path: Path, *, require_evidence: bool = False) -> list[str]:
    try:
        data, body = split_record(path.read_text(encoding="utf-8"))
    except RecordError as exc:
        return [str(exc)]
    return validate(data, body, require_evidence=require_evidence)


# --------------------------------------------------------------------------- #
# flag (plan)
# --------------------------------------------------------------------------- #


def _normalize(path: str) -> str:
    # Drop a leading "./" only; str.lstrip("./") would also eat the dot of
    # ".github/..." and break the CI-workflow rule.
    path = path.strip()
    while path.startswith("./"):
        path = path[2:]
    return path


def _match(path: str, patterns: Iterable[str]) -> bool:
    path = _normalize(path)
    return any(fnmatch.fnmatch(path, p) or fnmatch.fnmatch(path.lower(), p) for p in patterns)


def _has_token(path: str, tokens: frozenset[str]) -> bool:
    return any(t in tokens for t in re.split(r"[/._\-]+", _normalize(path).lower()) if t)


def flag(paths: Iterable[str], text: str = "", new_files: Iterable[str] = ()) -> dict[str, Any]:
    """Apply the significance checklist to a story's planned files and prose.

    ``new_files`` marks paths the story creates; a new manifest only counts
    when it is new, and an existing manifest counts as a dependency change.
    """
    reasons: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for path in [*paths, *new_files]:
        for reason, patterns in SIGNIFICANCE_RULES.items():
            hit = _match(path, patterns) or _has_token(path, SIGNIFICANCE_TOKENS.get(reason, frozenset()))
            if hit and (reason, path) not in seen:
                seen.add((reason, path))
                reasons.append({"reason": reason, "evidence": f"files_to_modify: {path}"})
    lowered = text.lower()
    for reason, markers in SIGNIFICANCE_TEXT.items():
        for marker in markers:
            if marker in lowered and (reason, marker) not in seen:
                seen.add((reason, marker))
                reasons.append({"reason": reason, "evidence": f"story text: {marker!r}"})
    return {"significant": bool(reasons), "reasons": reasons}


def _story_inputs(story_path: Path) -> tuple[list[str], str]:
    try:
        import yaml  # type: ignore
    except Exception as exc:  # pragma: no cover - PyYAML ships with hive tooling
        raise RecordError("flag --story needs PyYAML; pass --paths and --text instead") from exc
    story = yaml.safe_load(story_path.read_text(encoding="utf-8")) or {}
    paths = [str(f.get("file", "")) for f in story.get("files_to_modify") or [] if isinstance(f, dict)]
    paths += [str(k.get("path", "")) for k in (story.get("context") or {}).get("key_files") or [] if isinstance(k, dict)]
    text = " ".join(
        str(story.get(k, "")) for k in ("title", "description")
    ) + " " + " ".join(str(d.get("decision", "")) for d in story.get("design_decisions") or [] if isinstance(d, dict))
    return [p for p in paths if p], text


# --------------------------------------------------------------------------- #
# draft (grill)
# --------------------------------------------------------------------------- #


def slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return "-".join(slug.split("-")[:8]) or "decision"


def record_filename(record_id: str, title: str) -> str:
    if TICKET_RE.match(record_id):
        return f"{record_id}-{slugify(title)}.md"
    return f"{record_id}.md"


def find_record(directory: Path, record_id: str) -> Path | None:
    if not directory.is_dir():
        return None
    for path in sorted(directory.rglob("*.md")):
        try:
            data, _ = split_record(path.read_text(encoding="utf-8"))
        except (RecordError, OSError):
            continue
        if data.get("id") == record_id:
            return path
    return None


_BARE_URL_RE = re.compile(r"(?<![(<\w])(https?://[^\s<>()`]+[^\s<>()`.,;:!?'\"])")


def _autolink(text: str) -> str:
    """Wrap bare URLs in <...> outside code spans (markdownlint MD034)."""
    parts = str(text).split("`")
    return "`".join(_BARE_URL_RE.sub(r"<\1>", p) if i % 2 == 0 else p for i, p in enumerate(parts))


def render_body(spec: dict[str, Any]) -> str:
    """Render the MADR 4 minimal body plus Pros/Cons and Evidence."""
    options = spec.get("options") or []
    chosen = spec.get("chosen")
    lines = [f"# {spec['title']}", "", "## Context and Problem Statement", "", spec["context"].strip(), ""]
    drivers = spec.get("drivers") or []
    if drivers:
        lines += ["## Decision Drivers", ""] + [f"- {d}" for d in drivers] + [""]
    lines += ["## Considered Options", ""] + [f"- {o['name']}" for o in options] + [""]
    lines += [
        "## Decision Outcome",
        "",
        f"Chosen option: \"{chosen}\", because {spec['because'].strip()}",
        "",
    ]
    consequences = spec.get("consequences") or []
    if consequences:
        lines += ["### Consequences", ""] + [f"- {c}" for c in consequences] + [""]
    lines += ["### Confirmation", "", spec["confirmation"].strip(), ""]
    if any(o.get("pros") or o.get("cons") for o in options):
        lines += ["## Pros and Cons of the Options", ""]
        for o in options:
            items = [f"- Good, because {p}" for p in o.get("pros") or []]
            items += [f"- Bad, because {c}" for c in o.get("cons") or []]
            # An option with no pros or cons still gets a line, so the section
            # never has two blank lines in a row (markdownlint MD012).
            lines += [f"### {o['name']}", ""] + (items or ["- No pros or cons recorded."]) + [""]
    lines += ["## Evidence", ""] + [f"- {e}" for e in spec.get("evidence") or []] + [""]
    more = spec.get("more_information")
    if more:
        lines += ["## More Information", "", more.strip(), ""]
    return "\n".join(_autolink(line) for line in lines)


def draft(spec: dict[str, Any], directory: Path, *, today: str | None = None, overwrite: bool = False) -> dict[str, Any]:
    """Write a ``proposed`` record from a grill spec. Refuses uncited drafts."""
    missing = [k for k in ("ticket", "repo", "title", "context", "options", "chosen", "because", "confirmation", "evidence") if not spec.get(k)]
    if missing:
        raise RecordError(f"draft spec is missing: {', '.join(missing)}")
    names = [o.get("name") for o in spec["options"]]
    if len(names) < 2:
        raise RecordError("draft needs at least two considered options (record what was rejected)")
    if spec["chosen"] not in names:
        raise RecordError(f"chosen option {spec['chosen']!r} is not one of the considered options")
    ticket = spec["ticket"]
    front: dict[str, Any] = {
        "id": ticket,
        "status": "proposed",
        "date": spec.get("date") or today or _dt.date.today().isoformat(),
        "ticket": ticket,
        "prs": [],
        "supersedes": list(spec.get("supersedes") or []),
        "repo": spec["repo"],
    }
    for key in ("epic", "consus_decision", "decision-makers", "consulted", "informed"):
        if spec.get(key):
            front[key] = spec[key]
    body = render_body(spec)
    errors = validate(front, body, require_evidence=True)
    for sid in front["supersedes"]:
        if find_record(directory, sid) is None:
            errors.append(f"supersedes {sid}: no record with that id in {directory}")
    if errors:
        raise RecordError("; ".join(errors))
    existing = find_record(directory, ticket)
    path = existing or directory / record_filename(ticket, spec["title"])
    if existing and not overwrite:
        existing_data, _ = split_record(existing.read_text(encoding="utf-8"))
        if existing_data.get("status") != "proposed":
            raise RecordError(f"{existing} is already {existing_data.get('status')}; supersede it with a new ticket instead")
    directory.mkdir(parents=True, exist_ok=True)
    path.write_text(render_front_matter(front) + "\n" + body, encoding="utf-8")
    return {"path": str(path), "id": ticket, "status": "proposed"}


# --------------------------------------------------------------------------- #
# accept (ship)
# --------------------------------------------------------------------------- #


def _write(path: Path, data: dict[str, Any], body: str) -> None:
    path.write_text(render_front_matter(data) + body if body.startswith("\n") else render_front_matter(data) + "\n" + body, encoding="utf-8")


def accept(path: Path, pr_url: str, directory: Path | None = None, *, today: str | None = None) -> dict[str, Any]:
    """Flip a record to accepted, add the merged PR, write superseded-by.

    Idempotent: re-running with the same PR changes nothing.
    """
    if not PR_RE.match(pr_url):
        raise RecordError(f"{pr_url!r} is not a pull request URL")
    data, body = split_record(path.read_text(encoding="utf-8"))
    if data.get("status") not in ("proposed", "accepted"):
        raise RecordError(f"{path} is {data.get('status')}; only a proposed record can be accepted")
    directory = directory or path.parent
    changed: list[str] = []
    data["status"] = "accepted"
    prs = list(data.get("prs") or [])
    if pr_url not in prs:
        prs.append(pr_url)
    data["prs"] = prs
    errors = validate(data, body)
    targets: list[tuple[Path, dict[str, Any], str]] = []
    for sid in data.get("supersedes") or []:
        old_path = find_record(directory, sid)
        if old_path is None:
            errors.append(f"supersedes {sid}: no record with that id in {directory}")
            continue
        old, old_body = split_record(old_path.read_text(encoding="utf-8"))
        prior = old.get("superseded-by")
        if prior and prior != data["id"]:
            errors.append(f"{sid} is already superseded by {prior}")
            continue
        targets.append((old_path, old, old_body))
    if errors:
        raise RecordError("; ".join(errors))
    original = path.read_text(encoding="utf-8")
    _write(path, data, body)
    if path.read_text(encoding="utf-8") != original:
        changed.append(str(path))
    for old_path, old, old_body in targets:
        before = old_path.read_text(encoding="utf-8")
        old["status"] = "superseded"
        old["superseded-by"] = data["id"]
        _write(old_path, old, old_body)
        if old_path.read_text(encoding="utf-8") != before:
            changed.append(str(old_path))
    return {"path": str(path), "id": data["id"], "status": "accepted", "prs": prs, "changed": changed}


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def _out(payload: dict[str, Any], code: int = 0) -> int:
    print(json.dumps(payload, indent=2))
    return code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="decision_record", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_flag = sub.add_parser("flag", help="significance check for a story (plan)")
    p_flag.add_argument("--story", type=Path, help="story YAML (files_to_modify, key_files, description)")
    p_flag.add_argument("--paths", nargs="*", default=[], help="planned file paths")
    p_flag.add_argument("--text", default="", help="story title/description text")

    p_draft = sub.add_parser("draft", help="write a proposed MADR from a grill spec (grill)")
    p_draft.add_argument("--spec", type=Path, required=True, help="JSON spec (see skills/decision-record/SKILL.md)")
    p_draft.add_argument("--dir", type=Path, default=Path("docs/decisions"))
    p_draft.add_argument("--overwrite", action="store_true", help="replace an existing non-proposed record")

    p_val = sub.add_parser("validate", help="check records against the profile (execute / CI)")
    p_val.add_argument("paths", nargs="+", type=Path, help="record files or directories")
    p_val.add_argument("--require-evidence", action="store_true", help="also apply the agent-draft rules")

    p_acc = sub.add_parser("accept", help="flip to accepted, add PR, write superseded-by (ship)")
    p_acc.add_argument("record", type=Path)
    p_acc.add_argument("--pr", required=True, help="merged PR URL")
    p_acc.add_argument("--dir", type=Path, help="records directory (default: the record's folder)")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "flag":
            paths, text = list(args.paths), args.text
            if args.story:
                story_paths, story_text = _story_inputs(args.story)
                paths += story_paths
                text = f"{text} {story_text}"
            return _out(flag(paths, text))
        if args.cmd == "draft":
            spec = json.loads(args.spec.read_text(encoding="utf-8"))
            return _out(draft(spec, args.dir, overwrite=args.overwrite))
        if args.cmd == "validate":
            files: list[Path] = []
            for p in args.paths:
                files += sorted(p.rglob("*.md")) if p.is_dir() else [p]
            results: dict[str, list[str]] = {}
            ids: dict[str, str] = {}
            for f in files:
                errs = validate_file(f, require_evidence=args.require_evidence)
                try:
                    rid = split_record(f.read_text(encoding="utf-8"))[0].get("id")
                except RecordError:
                    rid = None
                if rid and rid in ids:
                    errs.append(f"Duplicate id {rid} (also in {ids[rid]}).")
                elif rid:
                    ids[rid] = str(f)
                if errs:
                    results[str(f)] = errs
            if not files:
                return _out({"ok": False, "errors": {"": ["no Markdown decision records found"]}}, 1)
            return _out({"ok": not results, "checked": len(files), "errors": results}, 1 if results else 0)
        if args.cmd == "accept":
            return _out(accept(args.record, args.pr, args.dir))
    except (RecordError, OSError, json.JSONDecodeError) as exc:
        return _out({"ok": False, "error": str(exc)}, 2)
    return 2  # pragma: no cover


if __name__ == "__main__":
    sys.exit(main())
