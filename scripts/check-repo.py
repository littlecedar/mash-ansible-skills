#!/usr/bin/env python3
"""Check that this repo stays installable as one omp plugin with six skills.

Eight checks, all local (no network):
  1. Every `skills/<name>/SKILL.md` frontmatter parses, carries the discovery
     keys, a semver `version`, a `mash-playbook@<sha>` source pin, a unique
     `name` matching its directory, and an existing `alignment_check` when one
     is declared.
  2. `.omp-plugin/marketplace.json` parses; one plugin `mash-ansible-skills` at
     `./`; `.plugin/plugin.json`, `.codex-plugin/plugin.json` and
     `.claude-plugin/plugin.json` parse and name the same plugin; catalog,
     plugin-entry, plugin manifests and every SKILL.md carry the same version;
     names obey the marketplace naming rules.
  3. Every `references/*.md` is linked from its SKILL.md; every relative link
     inside a skill directory resolves; `..` links pointing under `skills/`
     resolve to an existing sibling skill file, while other `..` links point at
     a consumer's playbook and are not checked.
  4. Prose has no second person and no hard-wrapped paragraphs.
  5. `evals/<skill>.json` exists for every skill and is a well-formed eval
     corpus; no legacy or orphan files sit in `evals/`.
  6. `--playbook-ref` names the commit every skill ships against, and all six
     pins agree.
  7. Leak scan: no host path, fork name, or harness remark in the skills or the
     README.
  8. Layout guards: no SKILL.md at the repo root; skill directories hold only
     `SKILL.md`, `references/*.md`, and `scripts/*.py`.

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
SKILLS_DIR = ROOT / "skills"
CATALOG = ROOT / ".omp-plugin" / "marketplace.json"
MANIFESTS = (
    ROOT / ".plugin" / "plugin.json",
    ROOT / ".codex-plugin" / "plugin.json",
    ROOT / ".claude-plugin" / "plugin.json",
)
EVALS_DIR = ROOT / "evals"
PLUGIN_NAME = "mash-ansible-skills"

# omp marketplace naming rules: ASCII alnum at both ends, alnum/dot/hyphen inside, <=64.
NAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9.-]{0,62}[A-Za-z0-9])?$")
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")
SHA_RE = re.compile(r"^[0-9a-f]{40}$")
LINK_RE = re.compile(r"\[[^\]]*\]\(\s*<?([^)>\s]+)>?(?:\s+\"[^\"]*\")?\s*\)")
RULE_RE = re.compile(r"^\s*(```|~~~)")
BULLET_RE = re.compile(r"^([-*+]|\d+[.)])\s")
SECOND_PERSON_RE = re.compile(r"\b(you|your|yours)\b", re.I)
LEAK_RE = re.compile(r"/home/|~/src|Syncthing|this harness|shell readers are blocked|siv/", re.I)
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


def discover_skills():
    """Return {directory name: {dir, path, frontmatter, metadata, body}}."""
    if not SKILLS_DIR.is_dir():
        miss("skills/: missing")
        return {}
    skills = {}
    for directory in sorted(SKILLS_DIR.iterdir()):
        if not directory.is_dir():
            miss("skills/{0}: unexpected file in skills/".format(directory.name))
            continue
        skill_md = directory / "SKILL.md"
        if not skill_md.is_file():
            miss("skills/{0}/SKILL.md: missing".format(directory.name))
            continue
        data, body = split_frontmatter(skill_md)
        if data is None:
            continue
        metadata = data.get("metadata")
        skills[directory.name] = {
            "dir": directory,
            "path": skill_md,
            "frontmatter": data,
            "metadata": metadata if isinstance(metadata, dict) else None,
            "body": body,
        }
    if not skills:
        miss("skills/: no skill directories with SKILL.md")
    return skills


def check_skill_frontmatter(skills):
    """Validate per-skill frontmatter; return (versions dict, pin set)."""
    names = {}
    versions = {}
    pins = set()
    for directory_name, skill in sorted(skills.items()):
        data = skill["frontmatter"]
        relative = "skills/{0}/SKILL.md".format(directory_name)

        name = data.get("name")
        if name != directory_name:
            miss("{0}: name {1!r} does not match directory {2!r}".format(relative, name, directory_name))
        if isinstance(name, str) and not NAME_RE.match(name):
            miss("{0}: name {1!r} is not a valid skill name".format(relative, name))
        if isinstance(name, str):
            if name in names:
                miss("{0}: name {1!r} duplicates skills/{2}/".format(relative, name, names[name]))
            names[name] = directory_name

        description = data.get("description")
        if not isinstance(description, str) or not description.strip():
            miss("{0}: description is missing or empty".format(relative))
        elif len(description) > 1024:
            miss("{0}: description is {1} characters (max 1024)".format(relative, len(description)))

        for key in ("license", "compatibility"):
            value = data.get(key)
            if not isinstance(value, str) or not value.strip():
                miss("{0}: {1} is missing or empty".format(relative, key))

        metadata = skill["metadata"]
        if metadata is None:
            miss("{0}: metadata is missing or not a mapping".format(relative))
            continue
        for key in ("repository", "sources", "version"):
            value = metadata.get(key)
            if not isinstance(value, str) or not value.strip():
                miss("{0}: metadata.{1} is missing or empty".format(relative, key))

        version = metadata.get("version")
        if isinstance(version, str):
            if not SEMVER_RE.match(version):
                miss("{0}: metadata.version {1!r} is not MAJOR.MINOR.PATCH".format(relative, version))
            else:
                versions[relative] = version

        sources = metadata.get("sources")
        match = re.search(r"mash-playbook@([0-9a-f]{7,40})", sources) if isinstance(sources, str) else None
        if not match:
            miss("{0}: metadata.sources names no mash-playbook@<sha>".format(relative))
        else:
            pins.add(match.group(1))

        if "alignment_check" in metadata:
            alignment = metadata.get("alignment_check")
            if not isinstance(alignment, str) or not alignment.strip():
                miss("{0}: metadata.alignment_check is empty".format(relative))
            else:
                target = skill["dir"] / alignment
                if not target.is_file():
                    miss("{0}: metadata.alignment_check {1!r} does not exist".format(relative, alignment))

    distinct_versions = set(versions.values())
    if len(distinct_versions) > 1:
        miss("version mismatch across skills: " + ", ".join(
            "{0}={1}".format(k, v) for k, v in sorted(versions.items())))
    if len(pins) > 1:
        miss("skill pins disagree: " + ", ".join(sorted(pins)))
    return versions, pins


def load_catalog():
    if not CATALOG.is_file():
        miss(".omp-plugin/marketplace.json: missing")
        return None
    try:
        return json.loads(CATALOG.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        miss(".omp-plugin/marketplace.json does not parse: {0}".format(error))
        return None


def load_manifest(path):
    relative = path.relative_to(ROOT).as_posix()
    if not path.is_file():
        miss(relative + ": missing")
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        miss("{0} does not parse: {1}".format(relative, error))
        return None


def check_catalog(skills, versions):
    catalog = load_catalog()
    if catalog is None:
        return
    manifest_versions = {}
    for path in MANIFESTS:
        manifest = load_manifest(path)
        if manifest is None:
            continue
        relative = path.relative_to(ROOT).as_posix()
        if manifest.get("name") != PLUGIN_NAME:
            miss("{0}: name {1!r} is not {2!r}".format(
                relative, manifest.get("name"), PLUGIN_NAME))
        manifest_versions[relative + " version"] = manifest.get("version")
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
    if entry_name != PLUGIN_NAME:
        miss("marketplace.json: plugin name {0!r} is not {1!r}".format(entry_name, PLUGIN_NAME))
    if isinstance(entry_name, str) and not NAME_RE.match(entry_name):
        miss("marketplace.json: plugin name {0!r} is not valid".format(entry_name))
    if entry.get("source") != "./":
        miss("marketplace.json: plugin source {0!r} is not './'".format(entry.get("source")))

    catalog_metadata = catalog.get("metadata")
    all_versions = {
        "catalog metadata.version": catalog_metadata.get("version")
        if isinstance(catalog_metadata, dict) else None,
        "plugin entry version": entry.get("version"),
    }
    all_versions.update(manifest_versions)
    for relative, version in sorted(versions.items()):
        all_versions[relative + " metadata.version"] = version
    for directory_name, skill in sorted(skills.items()):
        if not skill["metadata"] or not isinstance(skill["metadata"].get("version"), str):
            all_versions["skills/{0}/SKILL.md metadata.version".format(directory_name)] = None
    distinct = set(all_versions.values())
    if len(distinct) != 1:
        miss("version mismatch: " + ", ".join("{0}={1!r}".format(k, v) for k, v in all_versions.items()))


def iter_link_targets(text):
    """Yield link targets outside fenced code blocks, line by line."""
    in_fence = False
    for raw in text.splitlines():
        if RULE_RE.match(raw):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        for target in LINK_RE.findall(raw):
            yield target


def check_links(skills):
    skills_root = SKILLS_DIR.resolve()
    for directory_name, skill in sorted(skills.items()):
        skill_root = skill["dir"].resolve()
        skill_md = skill["path"]
        references = sorted((skill["dir"] / "references").glob("*.md"))
        linked = set()
        for target in iter_link_targets(skill["body"]):
            if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("#"):
                continue
            linked.add(target.split("#", 1)[0])
        for reference in references:
            relative = "references/{0}".format(reference.name)
            if relative not in linked:
                miss("skills/{0}/SKILL.md: never links {1}".format(directory_name, relative))

        for source in [skill_md, *references]:
            for target in iter_link_targets(source.read_text(encoding="utf-8")):
                if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith("#"):
                    continue
                target = target.split("#", 1)[0]
                if not target:
                    continue
                resolved = (source.parent / target).resolve()
                relative = source.relative_to(ROOT)
                if target.startswith(".."):
                    # Sibling skill links must exist; other `..` links point at a consumer's playbook.
                    if skills_root in resolved.parents or resolved == skills_root:
                        if not resolved.exists():
                            miss("{0}: cross-skill link {1!r} does not resolve".format(relative, target))
                    continue
                if skill_root not in resolved.parents and resolved != skill_root:
                    miss("{0}: link {1!r} escapes the skill directory".format(relative, target))
                elif not resolved.exists():
                    miss("{0}: link {1!r} does not resolve".format(relative, target))


def check_prose(skills):
    for directory_name, skill in sorted(skills.items()):
        documents = [(skill["path"], skill["body"])]
        documents += [
            (path, path.read_text(encoding="utf-8"))
            for path in sorted((skill["dir"] / "references").glob("*.md"))
        ]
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


def check_evals(skills):
    if not EVALS_DIR.is_dir():
        miss("evals/: missing")
        return
    expected = {"{0}.json".format(name): name for name in skills}
    for entry in sorted(EVALS_DIR.iterdir()):
        if entry.name == "evals.json":
            miss("evals/evals.json: legacy corpus; each skill has its own evals/<skill>.json")
        elif entry.is_dir() or entry.name not in expected:
            miss("evals/{0}: orphan entry without a matching skill".format(entry.name))
    for filename, skill_name in sorted(expected.items()):
        path = EVALS_DIR / filename
        relative = "evals/{0}".format(filename)
        if not path.is_file():
            miss("{0}: missing eval corpus for skill {1!r}".format(relative, skill_name))
            continue
        try:
            corpus = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            miss("{0} does not parse: {1}".format(relative, error))
            continue
        if not isinstance(corpus, dict):
            miss("{0}: top level is not an object".format(relative))
            continue
        if corpus.get("skill_name") != skill_name:
            miss("{0}: skill_name {1!r} is not {2!r}".format(relative, corpus.get("skill_name"), skill_name))
        evals = corpus.get("evals")
        if not isinstance(evals, list) or not evals:
            miss("{0}: no evals".format(relative))
            continue
        seen = set()
        for position, item in enumerate(evals):
            label = "{0}: eval #{1}".format(relative, position)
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


def check_pin(pins, playbook_ref):
    if playbook_ref is None:
        return
    if not SHA_RE.match(playbook_ref):
        miss("--playbook-ref {0!r} is not a 40-character SHA".format(playbook_ref))
        return
    for pin in sorted(pins):
        if not pin.startswith(playbook_ref[:8]):
            miss("--playbook-ref {0} does not match metadata.sources mash-playbook@{1}".format(playbook_ref, pin))


def check_leaks():
    targets = [ROOT / "README.md"]
    if SKILLS_DIR.is_dir():
        targets += sorted(path for path in SKILLS_DIR.rglob("*") if path.is_file())
    for path in targets:
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            match = LEAK_RE.search(line)
            if match:
                miss("{0}:{1}: leak scan matched {2!r}".format(path.relative_to(ROOT), number, match.group(0)))


def check_layout(skills):
    if (ROOT / "SKILL.md").exists():
        miss("SKILL.md sits at the repo root; skills belong in skills/<name>/")
    if not SKILLS_DIR.is_dir():
        return
    for directory in sorted(SKILLS_DIR.iterdir()):
        if not directory.is_dir():
            continue
        for child in sorted(directory.iterdir()):
            if child.name == "__pycache__":
                continue
            relative = "skills/{0}/{1}".format(directory.name, child.name)
            if child.name not in ("SKILL.md", "references", "scripts"):
                miss("{0}: repo-only or stray entry inside a skill directory".format(relative))
                continue
            if child.name == "SKILL.md":
                continue
            if not child.is_dir():
                miss("{0}: expected a directory".format(relative))
                continue
            suffix = ".md" if child.name == "references" else ".py"
            for item in sorted(child.iterdir()):
                if item.name == "__pycache__":
                    continue
                if not item.is_file() or item.suffix != suffix:
                    miss("{0}/{1}: only *{2} files belong in {3}/".format(
                        relative, item.name, suffix, child.name))
    if not skills:
        return


def main():
    parser = argparse.ArgumentParser(
        description="Check the repo is a consistent, installable omp plugin of MASH skills.")
    parser.add_argument("--playbook-ref", help="upstream mash-playbook commit the skills ship against")
    parser.add_argument("--print-version", action="store_true", help="print metadata.version and exit")
    arguments = parser.parse_args()

    skills = discover_skills()
    versions, pins = check_skill_frontmatter(skills)
    if arguments.print_version:
        distinct = set(versions.values())
        if len(skills) == 0 or len(versions) != len(skills) or len(distinct) != 1:
            print("error: skills disagree on metadata.version", file=sys.stderr)
            return 1
        print(next(iter(distinct)))
        return 0

    checks = 8
    check_catalog(skills, versions)
    check_links(skills)
    check_prose(skills)
    check_evals(skills)
    check_pin(pins, arguments.playbook_ref)
    check_leaks()
    check_layout(skills)

    if misses:
        print("\n".join(misses))
        return 1
    print("OK: {0} checks".format(checks))
    return 0


if __name__ == "__main__":
    sys.exit(main())
