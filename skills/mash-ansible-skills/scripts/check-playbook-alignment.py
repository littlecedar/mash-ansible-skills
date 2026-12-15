#!/usr/bin/env python3
"""Check that the MASH skill still describes the playbook it points at.

Six silent-rot checks, all against SKILL.md + references/*.md:
  * `accepts.<list>.into` — a provider renamed its `into` variable (or gained a
    list) and the skill still names the old one.
  * public `just` recipes — a recipe added or renamed upstream is invisible to an
    agent following the skill unless it appears as `just <name>`.
  * tags in docs/playbook-tags.md — upstream truth for tags; a new tag never
    reaches the skill unless it appears in backticks.
  * `COMPONENT_FILES` in bin/optimize.py — the closed set of allowed component
    files; a file type added upstream leaves the skill calling it invalid.
  * `COMPONENT_KEYS` in bin/optimize.py — a key added or renamed upstream leaves
    the skill documenting the old set.
  * `DOCS_SECTIONS` in bin/optimize.py — the generated tables' sections; a new
    section upstream is missing from the skill.

Requires PyYAML. Run with:
    uv run --no-project --with pyyaml python skills/mash-ansible-skills/scripts/check-playbook-alignment.py /path/to/mash-playbook

This is a maintenance check for the skill author, not something an agent runs while
following the skill: nothing in SKILL.md asks for it to be executed.

Read-only: writes nothing.
"""

import glob
import re
import sys
from pathlib import Path

import yaml

skill_root = Path(__file__).resolve().parent.parent
playbook = None
skill_dir = skill_root
args = sys.argv[1:]
while args:
    arg = args.pop(0)
    if arg == "--skill-dir":
        skill_dir = Path(args.pop(0))
    elif arg.startswith("--skill-dir="):
        skill_dir = Path(arg.split("=", 1)[1])
    else:
        playbook = Path(arg)
# No argument: the sibling checkout beside the repo root (skill root is three levels down).
playbook = playbook or skill_root.parents[2] / "mash-playbook"
if not playbook.is_dir():
    sys.exit("error: {0} is not a directory".format(playbook))

skill_text = "".join(
    path.read_text(encoding="utf-8") + "\n"
    for path in [skill_dir / "SKILL.md", *map(Path, sorted(glob.glob(str(skill_dir / "references" / "*.md"))))]
    if path.is_file()
)

misses = []
counts = []

into_values = {}
for path in sorted(glob.glob(str(playbook / "components" / "*" / "component.yml"))):
    try:
        manifest = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except Exception:
        continue
    accepts = manifest.get("accepts") if isinstance(manifest, dict) else None
    if not isinstance(accepts, dict):
        continue
    for name, accepted in accepts.items():
        if isinstance(accepted, dict) and accepted.get("into"):
            into_values.setdefault(str(accepted["into"]), "{0}: accepts.{1}.into".format(path, name))
counts.append("{0} accepts.<list>.into".format(len(into_values)))
for into, source in sorted(into_values.items()):
    if into not in skill_text:
        misses.append("{0} names {1!r}, which the skill never mentions".format(source, into))

recipes = set()
for line in (playbook / "justfile").read_text(encoding="utf-8").splitlines():
    match = re.match(r"^([a-z][a-z0-9-]*)(\s[^:]*)?:(?!=)", line)
    if match and not match.group(1).startswith("_") and match.group(1) != "default":
        recipes.add(match.group(1))
counts.append("{0} just recipes".format(len(recipes)))
for recipe in sorted(recipes):
    if "just {0}".format(recipe) not in skill_text:
        misses.append("justfile recipe {0!r}: the skill never says `just {0}`".format(recipe))

tags = set(re.findall(r"^- `([a-z-]+)`", (playbook / "docs" / "playbook-tags.md").read_text(encoding="utf-8"), re.M))
counts.append("{0} documented tags".format(len(tags)))
for tag in sorted(tags):
    if "`{0}`".format(tag) not in skill_text:
        misses.append("docs/playbook-tags.md tag {0!r}: the skill never mentions `{0}`".format(tag))

optimize = (playbook / "bin" / "optimize.py").read_text(encoding="utf-8")
block = re.search(r"COMPONENT_FILES\s*=\s*\{(.*?)\}", optimize, re.S)
component_files = set(re.findall(r"[\"']([^\"']+)[\"']", block.group(1) if block else ""))
counts.append("{0} COMPONENT_FILES entries".format(len(component_files)))
for entry in sorted(component_files):
    if entry not in skill_text:
        misses.append("bin/optimize.py COMPONENT_FILES entry {0!r}: the skill never mentions it".format(entry))

# Keys and sections are named in backticks by the skill, so match that form: a bare
# substring test would pass for a renamed `activation_prefix_`.
block = re.search(r"COMPONENT_KEYS\s*=\s*\{(.*?)\}", optimize, re.S)
component_keys = set(re.findall(r"[\"']([^\"']+)[\"']", block.group(1) if block else ""))
counts.append("{0} COMPONENT_KEYS entries".format(len(component_keys)))
for entry in sorted(component_keys):
    if "`{0}`".format(entry) not in skill_text:
        misses.append("bin/optimize.py COMPONENT_KEYS entry {0!r}: the skill never mentions `{0}`".format(entry))

block = re.search(r"DOCS_SECTIONS\s*=\s*\((.*?)\)", optimize, re.S)
docs_sections = set(re.findall(r"[\"']([^\"']+)[\"']", block.group(1) if block else ""))
counts.append("{0} DOCS_SECTIONS entries".format(len(docs_sections)))
for entry in sorted(docs_sections):
    if "`{0}`".format(entry) not in skill_text:
        misses.append("bin/optimize.py DOCS_SECTIONS entry {0!r}: the skill never mentions `{0}`".format(entry))

print("coverage: {0}".format(", ".join(counts)))
if misses:
    print("\n".join(misses))
    sys.exit(1)
print("OK: {0} matches {1}".format(skill_dir, playbook))