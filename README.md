# mash-ansible-skills

A toolkit of six agent skills for the [MASH playbook](https://github.com/mother-of-all-self-hosting/mash-playbook) and MASH-style Ansible role repos: the component and role contract, plus workflows to build a role, bump a pinned role, wire a component, audit a role, and split a service out of a multi-service role.

AGPL-3.0-or-later. Licensed under the AGPL-3.0; see [LICENSE](LICENSE).

## Skills

| Skill | Use |
| --- | --- |
| [mash-ansible-skills](skills/mash-ansible-skills/SKILL.md) | Umbrella contract: playbook components, `component.yml`, `wiring.yml`, `with/*.yml`, role repo contract, tags, `systemd_service_manager`, verification without Ansible. |
| [mash-build-role-for](skills/mash-build-role-for/SKILL.md) | Scaffold a new `ansible-role-mash-<svc>` role for an upstream service, with a mandatory Molecule scenario and gates; offers `mash-add-component` at the end. |
| [mash-bump-role](skills/mash-bump-role/SKILL.md) | Bump a pinned role or image-building role with an upstream `defaults/main.yml`/`validate_config.yml` variable-drift check, gates, and migration notes. |
| [mash-add-component](skills/mash-add-component/SKILL.md) | Wire an existing role into the playbook as a closed-set `components/<svc>/` directory and prove validation, generation, activation, and Jinja safety. |
| [audit-mash-ansible-role](skills/audit-mash-ansible-role/SKILL.md) | Read-only severity-ranked audit of an `ansible-role-mash-<svc>` role with coordinator-verified findings. |
| [split-service-out-of-ansible-role](skills/split-service-out-of-ansible-role/SKILL.md) | Extract one service out of a multi-service role into a standalone role with publish-before-cutover ordering. |

Each skill is a slash command `/skill:<name>`. Arguments are trailing text after the name (for example `/skill:mash-build-role-for https://github.com/example/app`); the skill body reads the trailing text and each description states the argument shape. The umbrella skill's `references/` hold the detail it links to.

## Install

Pick one route. The tarball is the default.

### A. Release tarball

```sh
tmp=$(mktemp -d)
curl -fsSL https://github.com/littlecedar/mash-ansible-skills/releases/latest/download/mash-ansible-skills.tar.gz \
  | tar -xz -C "$tmp"
mkdir -p ~/.omp/agent/skills
cp -r "$tmp"/mash-ansible-skills/skills/* ~/.omp/agent/skills/
rm -rf "$tmp"
omp skill list | grep -E '^(mash-ansible-skills|mash-build-role-for|mash-bump-role|mash-add-component|audit-mash-ansible-role|split-service-out-of-ansible-role)\b'
```

The tarball holds `mash-ansible-skills/skills/<name>/` for all six skills plus `LICENSE`. Pinned: swap `latest/download` for `download/v3.0.2`. Update: re-run with a newer tag. Remove: delete the six skill directories under `~/.omp/agent/skills/`.

### B. Clone and symlink

```sh
git clone https://github.com/littlecedar/mash-ansible-skills ~/.local/share/mash-ansible-skills
mkdir -p ~/.omp/agent/skills
for skill in ~/.local/share/mash-ansible-skills/skills/*/; do
  ln -sfn "$skill" ~/.omp/agent/skills/"$(basename "$skill")"
done
```

The symlink targets each skill directory, never the repo root, so `evals/`, `scripts/` and `.github/` cannot enter the skill namespace. Update: `git -C ~/.local/share/mash-ansible-skills pull`. Remove: delete the six symlinks.

### C. omp marketplace

```sh
omp plugin marketplace add littlecedar/mash-ansible-skills
omp plugin install mash-ansible-skills@littlecedar-skills
omp skill list
```

Installed copy: `~/.omp/plugins/cache/plugins/littlecedar-skills___mash-ansible-skills___3.0.2/skills/<name>/SKILL.md` for all six skills. Update: `omp plugin upgrade mash-ansible-skills@littlecedar-skills`. Remove: `omp plugin uninstall mash-ansible-skills@littlecedar-skills` and `omp plugin marketplace remove littlecedar-skills`.

## Version and tags

`metadata.version` in all six `skills/*/SKILL.md` files, the `version` in `.plugin/plugin.json`, `.codex-plugin/plugin.json` and `.claude-plugin/plugin.json`, the catalog `metadata.version` and the plugin entry's `version` in `.omp-plugin/marketplace.json` must be the same `MAJOR.MINOR.PATCH`. A release is the tag `v<that version>`; CI refuses a tag that disagrees with the files and publishes `mash-ansible-skills.tar.gz` plus `SHA256SUMS` for it. Bump all eleven sites, commit, then tag.

Every skill ships against one upstream commit, named in `metadata.sources` as `mash-playbook@<sha>`. CI checks out that commit through `MASH_PLAYBOOK_REF` in `.github/workflows/ci.yml` and runs the alignment check, so a pin move updates all six `SKILL.md` files and `ci.yml` together.

## Pin refresh

1. Resolve upstream `main` without stale refs: `git ls-remote https://github.com/mother-of-all-self-hosting/mash-playbook.git refs/heads/main | cut -f1` (pin the exact 40-character SHA; do not fall back to an older pin).
2. Fetch for inspection: `git clone --no-checkout https://github.com/mother-of-all-self-hosting/mash-playbook.git /tmp/mash-playbook && git -C /tmp/mash-playbook fetch origin main`.
3. Export a snapshot: `rm -rf /tmp/mash-playbook-pin && mkdir -p /tmp/mash-playbook-pin && git -C /tmp/mash-playbook archive <SHA> | tar -x -C /tmp/mash-playbook-pin`.
4. Update every pin reference to `<SHA>`: all six `skills/*/SKILL.md` files (`metadata.sources`), `skills/mash-ansible-skills/references/component-contract.md`, `.github/workflows/ci.yml` (`MASH_PLAYBOOK_REF`), and the local-check example below; search `mash-playbook@|MASH_PLAYBOOK_REF|--playbook-ref` for others.
5. Prove it: `skills/mash-ansible-skills/scripts/check-playbook-alignment.py /tmp/mash-playbook-pin` prints `OK` and `scripts/check-repo.py --playbook-ref <SHA>` prints `OK: 8 checks`. A miss is a canonical content fix, never a pin rollback.
6. Reconcile against the snapshot: compare `bin/optimize.py` constants (`COMPONENT_FILES`, `COMPONENT_KEYS`, `DOCS_KEYS`, `DOCS_SECTIONS`, `SETUP_KEYS`, `ACCEPTS_KEYS`, `DEFAULT_PRIORITY`) with `component-contract.md`; compare every `accepts`/`into` list and component priority in `components/*/component.yml`; compare `docs/developer-documentation.md`, `docs/extending-the-playbook.md`, `justfile`, `docs/playbook-tags.md`, `.pre-commit-config.yaml`, and `mise.toml` with `SKILL.md`, `playbook-operations.md`, and `ansible-conventions.md`. Any contradiction is a canonical content fix.

## Local checks

```sh
uv run --no-project --with pyyaml python scripts/check-repo.py --playbook-ref 260d4fe8a4ae58cefebec58948e5de55f3b420e4
uv run --no-project --with pyyaml python skills/mash-ansible-skills/scripts/check-playbook-alignment.py /path/to/mash-playbook
python -m py_compile scripts/check-repo.py skills/mash-ansible-skills/scripts/check-playbook-alignment.py
python scripts/check-repo.py --print-version
```

`scripts/check-repo.py` is repo-only: per-skill frontmatter, catalog, plugin manifests and shared version, reference and cross-skill links, prose style, the six eval corpora, the shared pin, the leak scan, and layout guards that keep repo-only material out of skill directories. Add `--print-version` to read the version the tag must mirror. CI validates all six eval corpora; model execution stays local and is not run in CI.

## Layout

```
.github/workflows/ci.yml          gate, daily drift, tag release
.omp-plugin/marketplace.json      catalog: one plugin at ./
.claude-plugin/plugin.json        legacy Claude Code and Qwen Code manifest
.plugin/plugin.json               legacy Copilot manifest
.codex-plugin/plugin.json         legacy Codex manifest
scripts/check-repo.py             repo checks (install routes ignore it)
skills/mash-ansible-skills/       umbrella SKILL.md, references/, scripts/
skills/mash-build-role-for/       role scaffolding skill
skills/mash-bump-role/            role pin bump skill
skills/mash-add-component/        component wiring skill
skills/audit-mash-ansible-role/   read-only role audit skill
skills/split-service-out-of-ansible-role/  service extraction skill
evals/<skill>.json                one eval corpus per skill (repo-only)
LICENSE
```
