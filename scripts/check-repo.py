#!/usr/bin/env python3
"""Check that this repo stays installable as one omp skill.

Seven checks, all local (no network):
  1. `skills/mash-ansible-skills/SKILL.md` frontmatter parses, carries every
     discovery key, a semver `version`, and an existing `alignment_check`.
  2. `.omp-plugin/marketplace.json` parses; one plugin `mash-ansible-skills` at
     `./`; catalog, plugin-entry and SKILL.md all carry the same version; names
     obey the marketplace naming rules.
  3. Every `references/*.md` is linked from SKILL.md and every relative link
     inside the skill directory resolves. Links starting `..` point at a
     consumer's playbook, not at this repo, so they are not checked.
  4. Prose has no second person and no hard-wrapped paragraphs.
  5. `evals/evals.json` is a well-formed eval corpus.
  6. `--playbook-ref` names the commit the skill ships against.
  7. Layout guards: no SKILL.md at the repo root; `import/`, `PLAN.md` and
     `evals/` stay out of the skill directory.

Requires PyYAML. Run with:
    uv run --no-project --with pyyaml python scripts/check-repo.py --playbook-ref <40-char sha>
    python scripts/check-repo.py --print-version

Prints `OK: <n> checks` and exits 0, or one miss per line and exits 1.
Read-only: writes nothing.
"""

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SKILL_NAME = "mash-ansible-skills"
SKILL_DIR = ROOT / "skills" / SKILL_NAME
SKILL_MD = SKILL_DIR / "SKILL.md"
CATALOG = ROOT / ".omp-plugin" / "marketplace.json"
EVALS = ROOT / "evals" / "evals.json"

# omp marketplace naming rules: ASCII alnum at both ends, alnum/dot/hyphen inside, <=64.
NAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9.-]{0,62}[A-Za-z0-9])?$")
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
LINK_RE = re.compile(r"\[[^\]]*\]\(\s*<?([^)>\s]+)>?(?:\s+\"[^\"]*\")?\s*\)")
RULE_RE = re.compile(r"^\s*(```|~~~)")
BULLET_RE = re.compile(r"^([-*+]|\d+[.)])\s")
SECOND_PERSON_RE = re.compile(r"\b(you|your|yours)\b", re.I)
# A prose line that is followed by another must end in one of these.
PROSE_END = set('.:;!?)]"`')

misses = []


def miss(message):
    misses.append(message)


def split_frontmatter(path):
    """Return (metadata dict or None, body text)."""
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            try:
                data = yaml.safe_load("\n".join(lines[1:index]))
            except Exception as error:  # noqa: BLE001 - reported, not raised
                miss("{0}: frontmatter does not parse: {1}".format(path.relative_to(ROOT), error))
                return None, "\n".join(lines[index + 1:])
            if not isinstance(data, dict):
                miss("{0}: frontmatter is not a mapping".format(path.relative_to(ROOT)))
                return None, "\n".join(lines[index + 1:])
            return data, "\n".join(lines[index + 1:])
    miss("{0}: frontmatter is not closed".format(path.relative_to(ROOT)))
    return None, ""


def load_catalog():
    if not CATALOG.is_file():
        miss(".omp-plugin/marketplace.json: missing")
        return None
    try:
        return json.loads(CATALOG.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        miss(".omp-plugin/marketplace.json does not parse: {0}".format(error))
        return None


def check_skill_frontmatter():
    if not SKILL_MD.is_file():
        miss("skills/{0}/SKILL.md: missing".format(SKILL_NAME))
        return None
    data, body = split_frontmatter(SKILL_MD)
    if data is None:
        return None

    name = data.get("name")
    if name != SKILL_NAME:
        miss("SKILL.md: name {0!r} does not match directory {1!r}".format(name, SKILL_NAME))
    if isinstance(name, str) and not NAME_RE.match(name):
        miss("SKILL.md: name {0!r} is not a valid skill name".format(name))

    description = data.get("description")
    if not isinstance(description, str) or not description.strip():
        miss("SKILL.md: description is missing or empty")
    elif len(description) > 1024:
        miss("SKILL.md: description is {0} characters (max 1024)".format(len(description)))

    for key in ("license", "compatibility"):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            miss("SKILL.md: {0} is missing or empty".format(key))

    metadata = data.get("metadata")
    if not isinstance(metadata, dict):
        miss("SKILL.md: metadata is missing or not a mapping")
        return None
    for key in ("repository", "sources", "version", "alignment_check"):
        value = metadata.get(key)
        if not isinstance(value, str) or not value.strip():
            miss("SKILL.md: metadata.{0} is missing or empty".format(key))

    version = metadata.get("version")
    if isinstance(version, str) and not SEMVER_RE.match(version):
        miss("SKILL.md: metadata.version {0!r} is not MAJOR.MINOR.PATCH".format(version))

    alignment = metadata.get("alignment_check")
    if isinstance(alignment, str) and alignment.strip():
        target = SKILL_DIR / alignment
        if not target.is_file():
            miss("SKILL.md: metadata.alignment_check {0!r} does not exist".format(alignment))

    return {"frontmatter": data, "metadata": metadata, "body": body}


def check_catalog(metadata):
    catalog = load_catalog()
    if catalog is None:
        return
    name = catalog.get("name")
    if not isinstance(name, str) or not name:
        miss("marketplace.json: name is missing")
    elif not NAME_RE.match(name):
        miss("marketplace.json: name {0!r} is not a valid marketplace name".format(name))

    owner = catalog.get("owner")
    if not isinstance(owner, dict) or not isinstance(owner.get("name"), str) or not owner["name"]:
        miss("marketplace.json: owner.name is missing")

    plugins = catalog.get("plugins")
    if not isinstance(plugins, list):
        miss("marketplace.json: plugins is missing or not a list")
        return
    if len(plugins) != 1:
        miss("marketplace.json: expected exactly one plugin, found {0}".format(len(plugins)))
    entry = plugins[0] if plugins and isinstance(plugins[0], dict) else None
    if entry is None:
        miss("marketplace.json: plugin entry is not an object")
        return

    entry_name = entry.get("name")
    if entry_name != SKILL_NAME:
        miss("marketplace.json: plugin name {0!r} is not {1!r}".format(entry_name, SKILL_NAME))
    if isinstance(entry_name, str) and not NAME_RE.match(entry_name):
        miss("marketplace.json: plugin name {0!r} is not valid".format(entry_name))
    if entry.get("source") != "./":
        miss("marketplace.json: plugin source {0!r} is not './'".format(entry.get("source")))

    versions = {
        "catalog metadata.version": (catalog.get("metadata") or {}).get("version")
        if isinstance(catalog.get("metadata"), dict)
        else None,
        "plugin entry version": entry.get("version"),
        "SKILL.md metadata.version": (metadata or {}).get("version"),
    }
    distinct = set(versions.values())
    if len(distinct) != 1:
        miss("version mismatch: " + ", ".join("{0}={1!r}".format(k, v) for k, v in versions.items()))


def check_links(skill_body):
    references = sorted((SKILL_DIR / "references").glob("*.md"))
    linked = set()
    for target in LINK_RE.findall(skill_body):
        if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("#"):
            continue
        linked.add(target.split("#", 1)[0])
    for reference in references:
        relative = "references/{0}".format(reference.name)
        if relative not in linked:
            miss("SKILL.md: never links {0}".format(relative))

    skill_root = SKILL_DIR.resolve()
    for source in [SKILL_MD, *references]:
        for target in LINK_RE.findall(source.read_text(encoding="utf-8")):
            if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I):
                continue
            target = target.split("#", 1)[0]
            if not target or target.startswith(".."):
                continue
            resolved = (source.parent / target).resolve()
            if skill_root not in resolved.parents and resolved != skill_root:
                miss("{0}: link {1!r} escapes the skill directory".format(source.relative_to(ROOT), target))
            elif not resolved.exists():
                miss("{0}: link {1!r} does not resolve".format(source.relative_to(ROOT), target))


def check_prose(skill_body):
    documents = [(SKILL_MD, skill_body)]
    documents += [(path, path.read_text(encoding="utf-8")) for path in sorted((SKILL_DIR / "references").glob("*.md"))]
    for path, text in documents:
        in_fence = False
        previous = None
        for index, raw in enumerate(text.splitlines()):
            number = index + 1
            stripped = raw.strip()
            if RULE_RE.match(raw):
                in_fence = not in_fence
                previous = None
                continue
            if in_fence:
                previous = None
                continue
            second_person = SECOND_PERSON_RE.search(stripped)
            if second_person:
                miss("{0}:{1}: second person ({2!r})".format(
                    path.relative_to(ROOT), number, second_person.group(0)))
            if not stripped or stripped[0] in "#>|" or BULLET_RE.match(stripped):
                previous = None
                continue
            if previous and index == previous[0] + 1 and previous[1][-1] not in PROSE_END:
                miss("{0}:{1}: hard-wrapped prose (next line continues it)".format(
                    path.relative_to(ROOT), number - 1))
            previous = (index, stripped)


def check_evals():
    if not EVALS.is_file():
        miss("evals/evals.json: missing")
        return
    try:
        corpus = json.loads(EVALS.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        miss("evals/evals.json does not parse: {0}".format(error))
        return
    if not isinstance(corpus, dict):
        miss("evals/evals.json: top level is not an object")
        return
    if corpus.get("skill_name") != SKILL_NAME:
        miss("evals/evals.json: skill_name {0!r} is not {1!r}".format(corpus.get("skill_name"), SKILL_NAME))
    evals = corpus.get("evals")
    if not isinstance(evals, list) or not evals:
        miss("evals/evals.json: no evals")
        return
    seen = set()
    for position, item in enumerate(evals):
        label = "evals/evals.json: eval #{0}".format(position)
        if not isinstance(item, dict):
            miss("{0} is not an object".format(label))
            continue
        identifier = item.get("id")
        if not isinstance(identifier, int) or isinstance(identifier, bool):
            miss("{0} has no integer id".format(label))
        elif identifier in seen:
            miss("{0} repeats id {1}".format(label, identifier))
        else:
            seen.add(identifier)
        for key in ("prompt", "expected_output"):
            if not isinstance(item.get(key), str) or not item[key].strip():
                miss("{0} has no {1}".format(label, key))
        expectations = item.get("expectations")
        if not isinstance(expectations, list) or not expectations:
            miss("{0} has no expectations".format(label))
        elif not all(isinstance(entry, str) and entry.strip() for entry in expectations):
            miss("{0} has an empty expectation".format(label))


def check_pin(metadata, playbook_ref):
    sources = (metadata or {}).get("sources")
    match = re.search(r"mash-playbook@([0-9a-f]{7,40})", sources) if isinstance(sources, str) else None
    if not match:
        miss("SKILL.md: metadata.sources names no mash-playbook@<sha>")
        return
    if not playbook_ref:
        return
    if not SHA_RE.match(playbook_ref):
        miss("--playbook-ref {0!r} is not a 40-character SHA".format(playbook_ref))
        return
    if not match.group(1).startswith(playbook_ref[:8]):
        miss("--playbook-ref {0} does not match metadata.sources mash-playbook@{1}".format(
            playbook_ref, match.group(1)))


def check_layout():
    if (ROOT / "SKILL.md").exists():
        miss("SKILL.md sits at the repo root; it belongs in skills/{0}/".format(SKILL_NAME))
    for stray in ("import", "PLAN.md", "evals"):
        if (SKILL_DIR / stray).exists():
            miss("skills/{0}/{1}: repo-only material inside the skill directory".format(SKILL_NAME, stray))


def main():
    parser = argparse.ArgumentParser(description="Check the repo is a consistent, installable omp skill.")
    parser.add_argument("--playbook-ref", help="upstream mash-playbook commit the skill ships against")
    parser.add_argument("--print-version", action="store_true", help="print metadata.version and exit")
    arguments = parser.parse_args()

    skill = check_skill_frontmatter()
    metadata = skill["metadata"] if skill else None
    if arguments.print_version:
        version = (metadata or {}).get("version")
        if not version:
            print("error: no metadata.version in SKILL.md", file=sys.stderr)
            return 1
        print(version)
        return 0

    checks = 7
    check_catalog(metadata)
    check_links(skill["body"] if skill else "")
    check_prose(skill["body"] if skill else "")
    check_evals()
    check_pin(metadata, arguments.playbook_ref)
    check_layout()

    if misses:
        print("\n".join(misses))
        return 1
    print("OK: {0} checks".format(checks))
    return 0


if __name__ == "__main__":
    sys.exit(main())
