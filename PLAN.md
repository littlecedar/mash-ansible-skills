# PLAN.md — Proposed Changes to SKILLS.md

**Status:** PENDING HUMAN REVIEW — do not apply any change to `SKILLS.md` (or create the reference files) until this plan is explicitly approved.
**Date:** 2026-08-22
**Review basis:** `skill-creator` skill (skill structure, progressive disclosure, writing style, validation checklist).
**Current state:**

| Metric | Current | Target |
|---|---|---|
| File name | `SKILLS.md` | `SKILLS.md` (rename optional, see D1) |
| Body size | 637 lines / ~4,259 words | ~1,600–2,000 words |
| Structure | single monolithic file | `SKILLS.md` + `references/` (progressive disclosure) |
| `quick_validate.py` result | fails: "SKILL.md not found" | passes |
| Frontmatter description | imperative voice, no third-person trigger phrases | third person with concrete trigger phrases |
| Body voice | opens with second person ("You are an expert...") | imperative/infinitive throughout |

**Proposed end state:**

```
mash-ansible-skills/
├── SKILLS.md                          (lean core: MASH expertise, priorities, key concepts,
│                                       condensed workflow + coding quick reference,
│                                       pointers to references)
├── references/
│   ├── development-workflow.md        (project structure, version control, starting
│   │                                  approach, testing strategies, smoke testing)
│   ├── ansible-coding-standards.md    (YAML/Python/Markdown formatting, naming,
│   │                                  collections, roles, inventories, plugins,
│   │                                  playbooks, Jinja2, other files)
│   ├── principles.md                  (Zen of Ansible / Guiding Principles list)
│   └── glossary.md                    (FQCN, CMDB, SSOT)
└── import/                            (unchanged; provenance only)
    ├── MASH.md
    └── ansible-guidelines.md
```

Everything below is a checkbox. Items marked **[DECISION]** need an explicit reviewer call; items without that marker are recommended defaults.

---

## 1. Structure and progressive disclosure

- [ ] 1.1 Create `references/` directory.
- [ ] 1.2 Move "Development Workflow" details (Project structure, Version Control, Starting Approach, Testing and Validation incl. Testing Strategies and Smoke Testing) to `references/development-workflow.md`. Leave a short 5–8 bullet summary in `SKILLS.md` covering: collection vs playbook project choice, FQCN everywhere, idempotency + check mode, `just`/`mise` tooling, test before production.
- [ ] 1.3 Move all of "Coding Standards" except a condensed quick reference (see 1.4) to `references/ansible-coding-standards.md`, preserving all subsections (Formatting, Naming Conventions, Collections, Roles, Inventories and Variables, Plugins and modules, Playbooks, Python code, Jinja2 Templates, Other files).
- [ ] 1.4 Replace the moved detail in `SKILLS.md` with a "Coding Standards Quick Reference" of the ~10 rules that matter most for MASH role work (FQCNs, no plaintext secrets, idempotency + `changed_when`, role name prefixes, `.yml` extension, quoting rules, `setup-SERVICE`/`install-SERVICE`/`start`/`stop` tags, `template` over `copy`/`lineinfile`, no direct service restarts, lint gates: `ansible-lint`/`yamllint`/`ruff`/`mypy`). Each bullet links to the full rules in `references/ansible-coding-standards.md`.
- [ ] 1.5 Move the "Guiding Principles" (Zen of Ansible) list to `references/principles.md`; keep one sentence + link in `SKILLS.md`.
- [ ] 1.6 Move the "Glossary" (FQCN, CMDB, SSOT) to `references/glossary.md`; keep a one-line pointer in `SKILLS.md`.
- [ ] 1.7 Delete the in-body "Table of Contents" from `SKILLS.md` (no longer needed for a lean file) and add an "Additional Resources" section at the end that lists all four reference files with a one-line description of each (skill-creator "Reference Files" pattern).
- [ ] 1.8 Fix cross-references created by the split: in-text links like `[Roles](#roles)`, `[naming conventions](#naming-conventions)`, `[SSOT](#glossary)`, `[FQCNs](#collections)`, `[idempotency](#idempotency-and-check-mode)` must become links within the destination reference file (or plain text) so no link points to an anchor that no longer exists in `SKILLS.md`.

## 2. Frontmatter

- [ ] 2.1 Rewrite `description` in third person with concrete trigger phrases (skill-creator requirement). Proposed replacement:
  > This skill should be used when the user asks to create, review, modify, or debug MASH (Mother-of-All-Self-Hosting) Ansible roles, playbooks, templates, or plugins; mentions `com.devture` base roles (e.g. `systemd_docker_base`), MASH wiring to PostgreSQL, MariaDB, or Exim-relay, MASH tags (`setup-all`, `install-all`, `start`, `stop`), or `just`/`mise` MASH workflows. Covers Docker-in-systemd service roles and MASH Ansible coding standards (FQCNs, idempotency, naming, linting, Jinja2, Python).
- [ ] 2.2 Keep `name: mash-ansible-skills` (already matches directory name).
- [ ] 2.3 **[DECISION D2]** Keep the non-standard `compatibility:` and `metadata:` frontmatter fields. They are not part of the skill spec (only `name`, `description`, optional `triggers`), but they carry useful provenance (repository, sources, version). Recommendation: keep them; loaders that ignore unknown fields are unaffected. Alternative: move repository/sources into an "Additional Resources" note in the body and drop the fields.
- [ ] 2.4 **[DECISION D3]** Add an optional `triggers:` keyword list (e.g. `triggers: [mash, ansible, com.devture, systemd_docker_base]`) to improve activation. Recommendation: add.
- [ ] 2.5 Bump `metadata.version` from `"1.0"` to `"1.1"` as part of the change (do at apply time).

## 3. Body writing style (imperative, no second person)

- [ ] 3.1 Rewrite the intro paragraph. Current: "You are an expert in Python, Ansible, and MASH (Mother-of-All-Self-Hosting) Playbook development. Your goal is to help maintain and develop Ansible roles that follow the MASH ecosystem's standards for self-hosting services via Docker and systemd." Proposed: "Create, review, modify, and debug Ansible roles for the MASH Playbook (Mother-of-All-Self-Hosting) following MASH ecosystem standards for self-hosting services via Docker and systemd."
- [ ] 3.2 Scan the full body for residual second person ("you", "your") and rewrite affected sentences in imperative/infinitive form. (Known spot: the "Applying the Guidelines" closing line "for your specific use case" — rephrase to "for the specific use case and organization in question".)
- [ ] 3.3 Keep "MASH Expertise", "MASH Priorities", and "Key MASH Concepts" sections in `SKILLS.md` (core MASH-specific knowledge; they are short and always relevant when the skill triggers).

## 4. Content corrections and de-duplication

- [ ] 4.1 Fix glossary heading typo: "Full Qualified Collection Name (FQCN)" → "Fully Qualified Collection Name (FQCN)" (in `references/glossary.md`).
- [ ] 4.2 Merge the near-identical "Python Formatting" (under Formatting) and "Python code" (top-level under Coding Standards) sections into one "Python" section in `references/ansible-coding-standards.md`; drop the duplicated "Use valid Python identifiers with no special characters except underscore" bullet that also appears in General Naming Rules (keep it once, in the Python section).
- [ ] 4.3 Deduplicate YAML Formatting bullets: merge "Use proper spacing around colons, commas, and brackets" + "Ensure proper spacing before and after colons" + "Ensure proper spacing before and after commas" into a single spacing bullet; merge "Maintain proper indentation for comments aligned with content" + "Comment indentation should match content indentation".
- [ ] 4.4 Deduplicate Jinja2 bullets: merge "Maintain proper spacing around operators and filters" + "Ensure proper spacing around operators in Jinja expressions".
- [ ] 4.5 Deduplicate line-wrapping rules: "Wrap long Jinja expressions across multiple lines" appears in both Jinja2 Templates and Other files → Line Wrapping (keep in Jinja2; drop from Line Wrapping), and "Keep lines under 160 characters when possible" (YAML) overlaps "Avoid lines longer than 160 characters" (Line Wrapping) — keep one wording per reference file.
- [ ] 4.6 Deduplicate tag rules: "Control Flow and Handlers" and "Playbooks → Tags" both state "each tag achieves meaningful result when used alone / no non-standalone tags / no destructive tags". Keep the full set in Playbooks → Tags; reference it from the handler section.
- [ ] 4.7 Deduplicate module-usage rules: "All tasks must be idempotent with no changes on second run" and "Use `changed_when` with `command` and `shell` modules" appear in both "Module and Command Usage" and "Idempotency and Check Mode". Keep in "Idempotency and Check Mode".
- [ ] 4.8 Consolidate the FQCN rule stated twice in the MASH sections (MASH Expertise bullet 1 and MASH Priorities bullet 3) into one statement (keep the fuller one under MASH Priorities; reduce the Expertise bullet to a short mention).
- [ ] 4.9 **[OPTIONAL]** Fix heading capitalization inconsistency: "### Ansible specific" → "### Ansible-specific".
- [ ] 4.10 **[OPTIONAL]** Source file `import/MASH.md` ends with two trailing blank lines and its content is fully superseded by `SKILLS.md`; leave `import/` untouched (provenance) but note it here.

## 5. Renaming (skill standard)

- [ ] 5.1 **[DECISION D1]** Rename `SKILLS.md` → `SKILL.md`. The skill standard (and `quick_validate.py`) expects `SKILL.md`; the current name makes the validator fail with "SKILL.md not found". Recommendation: rename. If the file name must stay `SKILLS.md` (external consumers depend on it), skip this item and accept the validator failure.

## 6. Post-change validation (run at apply time)

- [ ] 6.1 `python3 .../skill-creator/scripts/quick_validate.py <dir>` passes (after 5.1).
- [ ] 6.2 `SKILLS.md`/`SKILL.md` body word count is between 1,500 and 2,500 (measure with `wc -w` excluding frontmatter).
- [ ] 6.3 All four `references/` files exist and are linked from the "Additional Resources" section.
- [ ] 6.4 No anchor in the main file or references is broken (grep for `](#` links and verify each target exists in the same file).
- [ ] 6.5 No second-person voice remains in the body (grep for `\byou\b`, `\byour\b`).
- [ ] 6.6 Frontmatter parses as valid YAML (`python3 -c` with `yaml.safe_load`).
- [ ] 6.7 No content lost in the move: every bullet from the original "Development Workflow" and "Coding Standards" sections exists either in `SKILLS.md` or in `references/` (diff-based check against the pre-change file).

---

## Out of scope

- No changes to `import/MASH.md` or `import/ansible-guidelines.md` (provenance sources stay as-is).
- No new `scripts/` or `assets/` (none identified as needed for this knowledge-only skill).
- No changes to the MASH technical content itself (tag names, variable patterns, wiring rules) — only structure, style, and de-duplication.

## Reviewer sign-off

- [ ] Approved as written (all items)
- [ ] Approved with modifications (strike through rejected items, note changes below)
- [ ] Rejected

Reviewer notes:

```
(leave blank)
```
