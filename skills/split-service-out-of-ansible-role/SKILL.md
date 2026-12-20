---
name: split-service-out-of-ansible-role
description: "Extracting one service (`<svc>`: image, container, tasks, templates, vars, docs) out of a monolithic Ansible role into a standalone MASH role, including publish-before-cutover ordering and molecule re-wiring. Invocation `/skill:split-service-out-of-ansible-role <role> <service>`."
license: AGPL-3.0-or-later
compatibility: ansible-core 2.15.1+; yamllint, ansible-lint, reuse-tool, shellcheck and markdownlint in a throwaway toolchain; Docker and molecule for the verification ladder.
metadata:
  repository: https://github.com/mother-of-all-self-hosting/mash-playbook
  sources: mash-playbook@260d4fe8a4ae58cefebec58948e5de55f3b420e4, ansible-role-echoip, ansible-role-readeck
  version: "3.0.0"
---

# Split a service out of an Ansible role into a standalone role

Use when one service (`<svc>`) inside a multi-container role must become its own role (`ansible-role-mash-<svc>`) with its own image, repository, release tag, and Molecule scenario. The trailing arguments are the source role and the service to extract. The ordering gates below are the whole point: get them wrong and the dependent `<consumer>` role's Molecule cannot resolve the new role's tag. Scaffolding the new role follows [mash-build-role-for](../mash-build-role-for/SKILL.md); wiring it into the playbook afterwards follows [mash-add-component](../mash-add-component/SKILL.md).

## Order that works

1. **A — build the new role** in its already-created, empty repository: copy the image build context and smoke test, write `defaults/`, `tasks/`, `templates/`, `meta/`, `docs/`, README, Molecule, and workflows.
2. **B — publish it, then tag**: push `main`, watch the publish run green (it must run the image smoke test and Molecule before pushing), confirm the GHCR package is public and anonymously pullable, and only then create the release tag (`v<ver>-0`).
3. **C — cut the old role over** (edits only; nothing pushed yet). Its Molecule `requirements.yml` installs the new role from that tag, so C cannot be pushed before B finishes.
4. **D — release the old role**: push, watch green, tag `v<ver+1>-0`.

## Moves that are pure transcription — copy, don't retype

For files that move verbatim apart from a variable prefix (`<old_role>_<svc>_*` → `<svc>_*`), copy then rewrite the prefix:

```sh
cp templates/svc.conf.j2        $dst/templates/
cp templates/systemd/svc.service.j2 $dst/templates/systemd/
sed -E -i 's/<old_role>_<svc>_/<svc>_/g' $dst/templates/*.j2 $dst/templates/systemd/*.j2
```

Then apply the handful of real edits by hand: unit `Description=`, dropped `--ip=`, `--network=` pointing at the new network variable, and the bind-mount path. Read the file back before trusting it — some readers mangle `{% for %}` blocks, so confirm with a render probe rather than by eye.

## The cross-role contract is the only coupling

Define it as a table in both READMEs: new role variable (with default) → old role variable (with `{{ ... | default('') }}` default). Typical set: `identifier` (container, unit name, and Docker DNS name), `container_network` (internal network consumers join), `token`, and a fixed port that stays out of the variable surface. Address by container name on a user-defined internal network, never by fixed IP — a `<svc>`-client re-resolves the URL host, and a name survives container re-creation.

Derive the consumer's systemd ordering from the same contract, for example:

```yaml
<consumer>_systemd_required_services_list_auto: "{{ [<svc>_hostname ~ '.service'] if (<svc>_enabled | default(false)) else [] }}"
```

so the unit gets `Requires=<svc>.service` only when the other role actually runs.

## Verification ladder (do all of it; each rung caught a real defect)

1. `yamllint . && ansible-lint && reuse lint` on both repos, plus shellcheck and markdownlint. Build a throwaway toolchain in `/tmp` (`uv venv --python 3.12`) plus `ansible-galaxy collection install -p /tmp/... community.docker ansible.posix`. Note that ansible-lint's `exclude_paths: [".*"]` still lets `yamllint .` see hidden files.
2. Image smoke test on the new role.
3. Render probe: a throwaway play with `vars_files: [defaults/main.yml]` and every `devture_*` variable stubbed, templating both files into `/tmp`. Then `systemd-analyze verify` (a complaint that `<svc>.service` is missing is expected and is itself proof the `Requires=` line rendered), then run the unit's own `docker create` command line by hand and check: ready log, DNS connect from a `busybox nc` peer on the network, `docker network inspect .Internal == true`, and `/proc/<pid>/status Uid:` equal to the configured uid.
4. `molecule test` on the new role, then on the old role after the new role's tag exists locally-installable (`ansible-galaxy role install -p /tmp/roles -r molecule/default/requirements.yml`).

## Traps that cost runs

- A Molecule scenario's `verify.yml` does not get the role's defaults: load them with `vars_files: - "{{ lookup('env', 'MOLECULE_PROJECT_DIRECTORY') }}/defaults/main.yml"` instead of duplicating identifiers, or assertions die with "'<var>' is undefined".
- Some editors and file writers drop the trailing newline: `yamllint`'s `new-line-at-end-of-file` and markdownlint MD047 both fire. Fix all files in one pass, not one at a time.
- A YAML plain scalar containing `: ` (for example an assertion with `token: "x"`) is a syntax error; single-quote the whole assertion (YAML `''` for inner quotes, so `\s` survives).
- `sed -i` or Python block surgery on YAML sections with banner comments: locate sections by `startswith('# NAME ')` on the banner line, assert the surrounding `#####` lines, splice by index, then read the result back.
- New GHCR packages are often already public, and the visibility PATCH returns 404 when the token lacks `admin:org`. Check `gh api /orgs/<org>/packages?package_type=container --jq '.[] | "\(.name) \(.visibility)"'` and prove it with an empty `DOCKER_CONFIG` plus `docker manifest inspect`.
- The component directory is a closed set (`component.yml`, `README.md`, `requirements.yml`, `wiring.yml`, `assets/`, `with/`, `roles/`); see the [component contract](../mash-ansible-skills/references/component-contract.md). Anything else fails the playbook's own check.

## Documentation sweep (the part everyone forgets)

Beyond the obvious README and docs sections: `meta/main.yml` description; the role's `docs/configuring-<svc>.md`; the playbook service page `components/<name>/README.md`; `component.yml` `description` and `docs: {name, url, section}`; the component `requirements.yml` pin and snippet; the wiring snippet (drop the moved secret); the Mermaid node, networks, and ports tables; the uninstall paragraph; the Molecule paragraph; and a new `### Upgrading from <old>` subsection giving the literal `systemctl disable --now` / `rm <unit>` / `daemon-reload` / `rm <conf>` / `docker network rm <old>` sequence. If the consumer's token came from the moved role, tell the operator to seed the new role's token with the old value — nothing stores bus state, so a changed token just needs both units restarted. Regenerate `docs/supported-services.md` with `bin/optimize.py --update-supported-services=docs/supported-services.md` or the `update-supported-services` hook, never by hand. Component wiring rules and acceptance gates live in [mash-add-component](../mash-add-component/SKILL.md).

## After the release

A doc-only correction that belongs to the same release can be shipped by re-pointing that release tag (`git tag -d`, `git push origin :refs/tags/<tag>`, re-tag, push again) — acceptable only while the tag is minutes old and nothing external has consumed it. State explicitly when the release tag is re-pointed.
