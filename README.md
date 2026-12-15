# mash-ansible-skills

One agent skill for the [MASH playbook](https://github.com/mother-of-all-self-hosting/mash-playbook) and MASH-style Ansible role repos: components (`components/*/component.yml`, `wiring.yml`, `with/*.yml`, the service page), role trees, tags and the systemd manager. `SKILL.md` is the skill; `references/` holds the detail it links to.

AGPL-3.0-or-later. Licensed under the AGPL-3.0; see [LICENSE](LICENSE).

## Install

Pick one route. The tarball is the default.

### A. Release tarball

```sh
mkdir -p ~/.omp/agent/skills
curl -fsSL https://github.com/littlecedar/mash-ansible-skills/releases/latest/download/mash-ansible-skills.tar.gz \
  | tar -xz -C ~/.omp/agent/skills
omp skill list | awk -F'\t' '$1=="mash-ansible-skills"'
```

Pinned: swap `latest/download` for `download/v2.0.0`. Update: re-run with a newer tag. Remove: `rm -rf ~/.omp/agent/skills/mash-ansible-skills`.

### B. Clone and symlink

```sh
git clone https://github.com/littlecedar/mash-ansible-skills ~/.local/share/mash-ansible-skills
mkdir -p ~/.omp/agent/skills
ln -sfn ~/.local/share/mash-ansible-skills/skills/mash-ansible-skills ~/.omp/agent/skills/mash-ansible-skills
```

The symlink targets the skill directory, never the repo root, so `evals/`, `import/` and `PLAN.md` cannot enter the skill namespace. Update: `git -C ~/.local/share/mash-ansible-skills pull`. Remove: delete the symlink.

### C. omp marketplace

```sh
omp plugin marketplace add littlecedar/mash-ansible-skills
omp plugin install mash-ansible-skills@littlecedar-skills
omp plugin list
```

Installed copy: `~/.omp/plugins/cache/plugins/littlecedar-skills___mash-ansible-skills___2.0.0/skills/mash-ansible-skills/SKILL.md`. Update: `omp plugin upgrade mash-ansible-skills@littlecedar-skills`. Remove: `omp plugin uninstall mash-ansible-skills@littlecedar-skills` and `omp plugin marketplace remove littlecedar-skills`.

## Version and tags

`metadata.version` in `skills/mash-ansible-skills/SKILL.md`, the catalog `metadata.version` and the plugin entry's `version` in `.omp-plugin/marketplace.json` must be the same `MAJOR.MINOR.PATCH`. A release is the tag `v<that version>`; CI refuses a tag that disagrees with the file and publishes `mash-ansible-skills.tar.gz` plus `SHA256SUMS` for it. Bump all three, commit, then tag.

The skill ships against one upstream commit, named in `metadata.sources` as `mash-playbook@<sha>`. CI checks that commit, so a pin move is a content change, not a workflow edit.

## Local checks

```sh
uv run --no-project --with pyyaml python scripts/check-repo.py --playbook-ref 6191c4895cba2bc872f44bc80149acec77536f61
uv run --no-project --with pyyaml python skills/mash-ansible-skills/scripts/check-playbook-alignment.py /path/to/mash-playbook
python -m py_compile scripts/check-repo.py skills/mash-ansible-skills/scripts/check-playbook-alignment.py
```

`scripts/check-repo.py` is repo-only: frontmatter and catalog consistency, links inside the skill, prose style, the eval corpus, the pin, and the layout guard that keeps `import/`, `PLAN.md` and `evals/` out of `skills/`. Add `--print-version` to read the version the tag must mirror.

## Layout

```
.github/workflows/ci.yml        gate, daily drift, tag release
.omp-plugin/marketplace.json    catalog: one plugin at ./
scripts/check-repo.py           repo checks (routes A/B/C all ignore it)
skills/mash-ansible-skills/     the skill: SKILL.md, references/, scripts/
evals/  import/  PLAN.md        repo-only, never shipped
```
