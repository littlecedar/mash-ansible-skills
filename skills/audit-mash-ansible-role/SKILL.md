---
name: audit-mash-ansible-role
description: Audit a MASH/Devture Ansible role (ansible-role-mash-<svc>) for deployment-breaking issues using parallel reviewers and coordinator-side upstream/sibling verification. Read-only severity-ranked report. Invocation `/skill:audit-mash-ansible-role <path-or-url>`.
license: AGPL-3.0-or-later
compatibility: ansible-core 2.15.1+; yamllint, ansible-lint and reuse-tool available locally or in a throwaway venv; Docker and systemd on target hosts.
metadata:
  repository: https://github.com/mother-of-all-self-hosting/mash-playbook
  sources: mash-playbook@260d4fe8a4ae58cefebec58948e5de55f3b420e4, ansible-role-echoip, ansible-role-readeck, ansible-role-nextcloud
  version: "3.0.0"
---

# Audit a MASH/Devture Ansible role

Use for a read-only issue audit of an `ansible-role-mash-<svc>` role that wraps Docker containers in systemd units for the MASH playbook. The trailing argument is a role path or repository URL. Deliver a severity-ranked report; do not edit role files unless asked. Playbook and role-contract questions are answered by the canonical [mash-ansible-skills](../mash-ansible-skills/SKILL.md) skill: [role repo](../mash-ansible-skills/references/role-repo.md) and [component contract](../mash-ansible-skills/references/component-contract.md). A MASH role ships no `meta/argument_specs.yml`.

## 1. Recon and gates

- Read the repo `AGENTS.md` and `README.md`; run `git status --short --branch`; identify tracked role files.
- Run the check-only trio: `yamllint .`, `ansible-lint`, `reuse lint`. Treat green lint as syntax proof only. These roles often have no `justfile` or `mise.toml`, and some install `default_install_hook_types: [pre-push]`, so run the tools directly or from a throwaway venv.
- Never run `pre-commit run --all-files` during research: its fixers mutate the tree.

## 2. Dispatch parallel read-only slices

Send one `task` batch, 5–6 reviewers, explicit paths per slice:

1. `tasks/main.yml`, `install.yml`, `validate_config.yml`, `uninstall.yml`, `remove_service.yml` — tags, idempotency, check mode, pull mode, disabled-unit lifecycle, restart flag.
2. `defaults/main.yml`, `meta/main.yml` — variable contract, `_default/_auto/_custom` tiers, types, image chains, required-input guards.
3. `templates/env.j2`, `templates/labels.j2`, per-unit templates (web server, app server, init, scheduler, worker, cache, message bus) — env keys, Traefik syntax, ports, mounts, aliases.
4. Remaining units — oneshot lifecycle, restart policy, cleanup, data ownership.
5. `README.md`, `docs/`, `meta/main.yml`, `.pre-commit-config.yaml`, `REUSE.toml` — doc/code contradictions, standalone prerequisites, packaging, tooling.
6. Security — secrets in diff/logs, container users, published ports, network attachment, uninstall data/network deletion.

Each prompt: read-only, no formatters/gates/edits; require exact `file:line`, mechanism, impact, fix, and confidence; mark `UNCERTAIN`; no secrets printed.

## 3. Coordinator verification (required)

Clone/inspect the authoritative sources; never publish a finding from an agent alone:

- **Image entrypoint.** Fetch the pinned tag's entrypoint from the upstream repo. Check env defaults and exact comparisons: env values rendered from booleans must match the exact string the image compares (`"true"` rather than `True`), conditional blocks must render the intended value when the default is empty, and `to_json` filters must produce the format the image expects.
- **MASH integration.** Clone `mother-of-all-self-hosting/mash-playbook` `main` (or inspect a local checkout) and inspect `components/*/component.yml` (`description`, `docs`, `activation_prefix`, `setup`, `accepts`, `inject`), `components/*/wiring.yml`, `components/*/with/*.yml`, and `bin/optimize.py`. Root `requirements.yml`, `setup.yml`, and generated `group_vars/mash_servers/` are outputs of `bin/optimize.py` and must never be hand-edited; a component is active only when the inventory sets a variable starting with its `activation_prefix` (or `''`). Check whether the role has a component, whether `description` is present, whether the service page `components/<name>/README.md` exists, and whether `just install-service <name>` resolves to a real `systemd_service_manager` entry; a missing or inactive component makes the documented command a no-op. The tables in `docs/supported-services.md` are generated and never hand-edited.
- **Devture base roles.** Clone `com.devture.ansible.role.systemd_docker_base` for `container_image_pull_method`/`container_network_creation_method`; clone `systemd_service_manager` for verification/restart semantics.
- **Mature sibling roles.** Compare against upstream `ansible-role-echoip`, `ansible-role-readeck`, and `ansible-role-nextcloud`. Before flagging a convention as a bug, check whether it is ecosystem-wide: `enabled: true`, `base_path: "/{{ identifier }}"`, empty `_container_additional_networks_auto`, `traefik.docker.network: "{{ container_network }}"`, mutable tags, `dependencies: []`, and `min_ansible_version: "2.1"` recur across roles; current roles use `min_ansible_version: "2.15"` and an empty `dependencies: []` list is not a defect.
- **service_facts oneshot.** `systemctl list-units --type service --all --plain` shows `active exited`; Ansible `service_facts` only sets `running` when the SUB field is `running`, so a oneshot init appears `stopped` to MASH's `up_verification_enabled`.

## 4. Scratch probes (no repo edits)

- Create `/tmp/<role>-syntax.yml` with `roles: [{role: /abs/path}]`; run `ansible-playbook -i localhost, --syntax-check`.
- Create a render play that `include_vars`es `defaults/main.yml`, sets fake `devture_*` vars and required inputs, then templates all `templates/*.j2` and `templates/systemd/*.j2` into `/tmp`.
- Read the regenerated files; do not `sed`/`head` copies.
- Run `systemd-analyze verify /tmp/.../*.service`.
- Probe booleans twice: `-e key=false` arrives as the string `"false"`; `-e '{"key": false}'` gives a real bool. Inspect rendered env/labels for `"false"`, `True`, or wrong branches. Include string extra-vars for every boolean gate.
- Confirm null validation: `lookup('vars', 'x', default='') | string` yields `"None"` (length 4) for `x: null`.
- Render optional-dependency expressions with `jinja2.StrictUndefined` (see the canonical [component contract](../mash-ansible-skills/references/component-contract.md)).

## 5. Recurring findings checklist

- Reverse-proxy scheme env var not set behind TLS termination (for example an app `HTTP_TYPE` left at `http`) -> the app sees plain HTTP and CSRF or login fails.
- `POSTGRESQL_DB_CREATE` omitted -> image default applies; a YAML boolean rendered as `True` does not match the exact string `"true"`.
- `community.docker.docker_image_pull` ignores `devture_systemd_docker_base_container_image_pull_method`; sibling roles branch for `command`, so command-mode hosts fail.
- Disabled optional services: unit deleted but service left running; uninstall then skips or fails on `docker network rm` because the unit file is gone.
- Uninstall stops but does not `enabled: false` -> dangling wants symlinks.
- Raw Jinja truthiness (`{% if var %}`, `{{ var | to_json }}`) vs `| bool` -> string `"false"` (for example from `-e flag=false`) treated as true.
- `lookup('vars', name, default='') | string` turns JSON null into `"None"` (length 4) and passes non-empty validation.
- Declared component ports never rendered (`<SVC>_SERVER_PORT`, `<SVC>_WEBSOCKET_PORT`).
- Documented component hostnames not passed as `--network-alias`.
- Oneshot init (`Type=oneshot` + `RemainAfterExit=yes`) appears `active (exited)`; Ansible `service_facts` reports it stopped, so MASH up-verification skips/misreads it; also check `Restart=on-failure`, `ExecStopPost` cleanup, and timeout.
- Optional cache documented but required by the app; disabling it omits the cache server env var.
- Secret env template lacks `no_log`; `--diff` leaks the database password (or a separate secret file is missing).
- Standalone docs omit `devture_systemd_docker_base_*`, `devture_playbook_help_*`, `community.docker`, and the service-manager start step.

## 6. Report

Rank P1 (default/documented deployment or security broken), P2 (functional bug under a supported option), P3 (hardening/maintainability). Each row: location, mechanism, impact, concrete fix. Add a **Verified non-issues** section naming the sibling conventions checked and the probes that passed. State which checks were run and that no files were changed.
