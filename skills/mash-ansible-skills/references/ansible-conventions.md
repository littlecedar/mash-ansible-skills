# Ansible conventions

The coding rules that apply to MASH role and component YAML, Jinja2, Python and Markdown — including the widely repeated rules that do **not** apply here, so they are not reintroduced. Back to [the skill](../SKILL.md).

## House bias

Four preferences decide most arguments:

- Declarative over imperative: describe the outcome, let the module find the steps.
- Convention over configuration: follow the pattern the neighbouring component or role already uses.
- Readable over clever: the next reader is debugging at 3am.
- Simple over complex: a `when:` and two tasks beat a lookup, a filter plugin and a handler.

## YAML

- Two-space indentation, list items indented under their key. `.editorconfig` sets two spaces for `*.yml`; four is the default for everything else, and tabs are the default indent style outside YAML.
- Start every YAML file with `---`, after any SPDX comment block.
- Use `.yml`, never `.yaml`.
- Lowercase `true` / `false`. `yes`, `no`, `True` and `False` are not in use.
- Quote octal-looking values; `.yamllint` forbids both implicit and explicit octal spellings.
- One space inside braces: `{ a: b }`. At least one space before a trailing comment.
- Comments may be indented freely — `comments-indentation` is disabled — but align them with the content they explain.
- No trailing whitespace, and exactly one newline at end of file. Both are enforced by hooks.
- There is no line-length limit in YAML, Markdown or documentation. Wrapped prose is the exception, not the rule: a paragraph is one long line.
- Double quotes for Jinja strings, matching the hand-written files and the strings `bin/optimize.py` itself emits. `.yamllint` sets no quoting rule, and the "single quotes for Jinja" convention from generic Ansible style guides is not the convention here.
- Spell task arguments in YAML style, never `key=value`.
- Break long `when:` conditions into a list rather than one long expression.

## Jinja2

- `{{ value }}` — one space inside the braces, always.
- Drop the braces in `when`, `changed_when`, `failed_when` and `until`; they take expressions, not templates.
- Cast bare variables in `when` with `| bool`, `| int` or `| float` instead of relying on truthiness.
- Guard cross-component variables with `| default(false)`; injected entries are evaluated even for disabled components on Ansible before 2.19.
- Validate with filters rather than regex when possible: `| string | length == 0`, `| string | length in [16, 24, 32]`.
- Compose lists and dicts with filters — `selectattr`, `rejectattr`, `map`, `dict2items`, `items2dict`, `combine` — instead of long inline conditionals. The component generator materialises injected entries exactly this way.
- Break a long expression across lines inside a `>-` or `|` block; do not compress it onto one line to avoid wrapping.
- Use `~` for string concatenation, and only outside formatted expressions where `+` reads better for lists.
- Keep data out of templates: if a transformation is complex, it belongs in a role default, a lookup or a filter plugin.

## Naming

- `snake_case` for files, variables, arguments and dictionary keys; no dashes in role or component names.
- Every role default is prefixed with the role name; role-internal defaults use a `__` prefix. The playbook's own variables use the `mash_playbook_` prefix instead, which is why ansible-lint's `var-naming[no-role-prefix]` rule is skipped for this repository.
- Follow `object[_feature]_action` ordering so related names sort together, and avoid unnecessary abbreviations; capitalise unavoidable ones.
- Task names are imperative, start with a capital, are unique within a play, and put Jinja at the end rather than the beginning. Prefix tasks in sub-task files with their file's subject.
- Name every task, play and block.
- FQCN applies to **modules and plugins** (`ansible.builtin.template`, `community.docker.docker_network`); it is not how roles are referenced here. A role is `galaxy/<name>` when installed from a pin, `mash/<name>` when it lives in the playbook, or `./roles/<name>` inside a component.
- Do not number roles, playbooks or task files.

## Idempotency

- Every task must be idempotent: a second run reports no changes.
- Pair every `command` or `shell` with `changed_when` and, where a failure is expected and handled, `failed_when`. Asserting on stdout text is normal, e.g. a pull task changing only when the output reports a new image.
- Prefer `creates` / `removes` when they express the condition better than a check task.
- Prefer a module over `command`, and `command` over `shell`. Add a comment justifying each `command` or `shell` that remains.
- State the desired state explicitly — `state: present`, `state: started`, `state: absent` — rather than relying on defaults.
- Pass lists to package and other list-accepting modules instead of looping.
- Where a `devture_systemd_docker_base_*_method` variable selects between the Ansible module and the host CLI, write both branches. The module branch is the default; the CLI branch exists for hosts where the module cannot reach the daemon.
- Prefer `notify` and handlers over `when: <result> is changed`, and never use `meta: end_play` (`meta: end_host` if a host must stop).
- Be careful with `ignore_errors`, especially around blocks containing asserts: it hides the assert.
- Register results only when they are read, and treat check mode explicitly: tasks must not fail there, and must report changes honestly.

## Python

Only relevant where a role ships `filter_plugins/` or `module_utils/`:

- Standard library only, unless the plugin genuinely needs a dependency and the collection documents it.
- Type hints on public functions, a docstring explaining intent, and error messages that name the offending value.
- `snake_case`, module-level constants in upper case.
- There is no ruff, mypy or pydoclint gate in the playbook or in the MASH roles. Do not add one, and do not describe the codebase as if it had one.

## Markdown and docs style

- American spelling. Proper nouns capitalised (Ansible, Docker, Traefik, Postgres) — except projects that brand themselves in lowercase, which keep their spelling even at the start of a sentence.
- One line per paragraph; no hard wrapping.
- Sequential ordered lists (`1.`, `2.`, `3.`), `-` for unordered lists.
- Backticks around variables, paths, commands, domains and service names; fenced code blocks with a language hint.
- Relative links between documentation pages, and links to a role's documentation instead of copied instructions.
- Preserve copyright and SPDX headers when moving or reusing content, and never present reused work as original.

## Lint and gates as they exist

The hook runner is prek, not pre-commit, pinned in `mise.toml` and invoked through `just prek-run-on-staged` or `just prek-run-on-all`. CI runs the latter inside an Arch container.

| Hook | Scope | Catches |
| --- | --- | --- |
| `check-added-large-files`, `check-case-conflict`, `check-merge-conflict`, `check-json`, `check-toml`, `check-shebang-scripts-are-executable`, `trailing-whitespace`, `end-of-file-fixer` | all tracked files | file hygiene |
| `detect-private-key` | all tracked files | committed private keys; the only secret scan |
| `markdownlint` | Markdown | structure; line length, inline HTML, link fragments and descriptive link text are disabled |
| `codespell` | all tracked files | typos, with a small ignore list |
| `reuse` | all tracked files | missing SPDX headers; `REUSE.toml` covers exemptions |
| `yamllint` | all YAML | style per `.yamllint` |
| `ansible-lint` | `roles/mash/` only | task and role problems; `components/` is never linted |
| `check-components` | `components/`, `bin/optimize.py` | component structure, keys, `accepts`/`inject`, duplicate variables |
| `update-supported-services` | every commit (`always_run`); rewrites `docs/supported-services.md` from `components/` | a `docs` row added, changed or removed; the tables are always regenerated |
| `check-components-jinja` | `components/**/*.yml` | Jinja syntax inside component YAML values |
| `check-components-user-variables` | `components/*/wiring.yml`, `components/*/with/*.yml` | the playbook setting a user-owned variable |
| `test-optimize`, `test-install-roles`, `test-ansible-python` | their own paths | the generator, the role installer and the Ansible interpreter wrapper |

Two consequences: component YAML gets no ansible-lint coverage, so `check-components` (`bin/optimize.py --check`), `check-components-jinja` and `check-components-user-variables` are the whole static gate there, with `update-supported-services` only regenerating the tables rather than checking anything; and because link-fragment checking is disabled for Markdown, a moved heading leaves links broken with nothing reporting it — check anchors by hand after moving a section.