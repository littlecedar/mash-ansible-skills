---
name: mash-ansible-skills
description: Create, review, and debug MASH (Mother-of-All-Self-Hosting) playbook components and standalone MASH-style Ansible role repos — `components/*/component.yml`, `wiring.yml`, `with/*.yml`, the service page `components/*/README.md`, and the role's own defaults, tagged `tasks/`, systemd unit and `validate_config.yml`. Use whenever the user mentions the MASH playbook, `mash-playbook`, component wiring, `activation_prefix`, `accepts`/`inject`, `group_vars/mash_servers`, `supported-services.md`, MASH tags (`setup-all`, `install-all`, `setup-SERVICE`, `install-SERVICE`, `start`, `stop`), `just install-service`, `just run-tags`, `devture_systemd_docker_base`, `systemd_service_manager`, or `restart_necessary`; and whenever the task is to add, wire, upgrade, or document a Docker-based service in a self-hosted Ansible playbook, even if no MASH term is named.
license: AGPL-3.0-or-later
compatibility: ansible-core 2.15.1+ (2.19+ recommended for lazy inject evaluation and strict boolean conditionals; 2.21+ requires pre-confirmed SSH host keys and ssh-agent); the playbook uses just, mise and prek (prek pinned in mise.toml); role repos vary (ansible-role-mash-nextcloud-talk-hpb, ansible-role-mash-nats and ansible-role-mash-zammad install a pre-push hook and have no justfile or mise.toml); Docker and systemd on target hosts.
metadata:
  repository: https://github.com/mother-of-all-self-hosting/mash-playbook
  sources: mash-playbook@260d4fe8a4ae58cefebec58948e5de55f3b420e4 (service docs live in components/; docs/developer-documentation.md is the component and role contract in prose), ansible-role-echoip, ansible-role-miniflux
  version: "3.0.0"
  alignment_check: scripts/check-playbook-alignment.py
---

# MASH role and component work

The MASH playbook (`mother-of-all-self-hosting/mash-playbook`) consumes separately maintained Ansible role repos; it never holds a service's role source. Each role is wired in by exactly one *component*: the directory `components/<role>/`, which pins the role, sets the playbook-side defaults for it, wires it to other components, and documents it.

Every task belongs to one of three places. Pick the place first, because a change in the wrong one is silently inert:

| Place | Holds |
| --- | --- |
| Role repo (`ansible-role-<svc>`) | defaults, tagged tasks, templates, systemd unit, `validate_config.yml`, staleness check, the role's own `docs/` |
| Component `components/<role>/` | role pin, playbook defaults, cross-component wiring, the service page |
| Playbook-wide (`docs/`, `CHANGELOG.md`, `roles/mash/`) | install/upgrade/just/tag documentation, removals and admin actions, the in-repo base roles |

Variables flow across four Ansible precedence layers, lowest to highest:

1. Role `defaults/main.yml` — sets `<svc>_enabled: true` and role defaults (standalone role runs enabled).
2. Playbook generated `group_vars/mash_servers/<role>/` (`wiring.yml`, `with/*.yml`, `injected.yml`) — overrides to `<svc>_enabled: false` and wires playbook paths, networks, databases, and Traefik.
3. Inventory `host_vars/<host>/vars.yml` and `group_vars/` — operator overrides (`<svc>_enabled: true`, hostnames, secrets); this is the layer `activation_prefix` scans.
4. `--extra-vars` / `-e` — highest runtime precedence, **but ignored by component optimization** (a service enabled only via `-e` is skipped unless `just optimize-disable` is active).

## Work loop

```sh
just roles                           # regenerate from components/, install pins
just prek-run-on-all                 # the whole shape gate
just install-service <svc>           # install-<svc>,start-group: conditional restart
just setup-service <svc>             # setup-<svc>,start-group: unconditional restart
just list-services-all               # the name install-service and setup-service take
just run-tags install-<svc>,start    # raw tags, no implicit start
```

Iterate by symlinking the checkout into `roles/galaxy/<name>`, which the playbook never replaces or deletes; `just roles --force` resets a role edited in place ([playbook operations](references/playbook-operations.md)).

## Task workflows

Each workflow has its own skill; the contract and decision tables below stay authoritative.

- `/skill:mash-build-role-for <upstream-url> [role-name] [license]` — scaffold a new standalone `ansible-role-mash-<svc>` role with a mandatory Molecule scenario and acceptance gates, then offer playbook wiring ([mash-build-role-for](../mash-build-role-for/SKILL.md)).
- `/skill:mash-bump-role <role-or-component> <target-tag>` — bump a pinned role or image-building role with a variable-drift check, gates, and migration notes ([mash-bump-role](../mash-bump-role/SKILL.md)).
- `/skill:mash-add-component <role-repo-url-or-path> [component-name] [playbook-path]` — create the closed-set `components/<svc>/` directory, wire it, and verify validation, generation, activation, and Jinja safety without running Ansible ([mash-add-component](../mash-add-component/SKILL.md)).
- `/skill:audit-mash-ansible-role <path-or-url>` — read-only severity-ranked audit of an `ansible-role-mash-<svc>` role ([audit-mash-ansible-role](../audit-mash-ansible-role/SKILL.md)).
- `/skill:split-service-out-of-ansible-role <role> <service>` — extract one service out of a multi-service role into a standalone role with publish-before-cutover ordering ([split-service-out-of-ansible-role](../split-service-out-of-ansible-role/SKILL.md)).

A new service component starts with a role: `ansible-role-echoip` for single-unit, `ansible-role-miniflux` for Postgres-backed, and upstream multi-unit roles for several units ([role repo](references/role-repo.md)). The component itself is `components/<role>/` with `component.yml` (`description`, `docs`, `activation_prefix`, `inject`), `requirements.yml` (exact single pin with `name: <role>`), `wiring.yml`, any needed `with/<other>.yml` overlays (`traefik.yml`, `postgres.yml`, `mariadb.yml`, `exim_relay.yml`, `hubsite.yml`), and `README.md`. There is no `with/valkey.yml` or `with/redis.yml` overlay: Valkey and Redis integration is documented in the service README with user-owned `_custom` variables ([component contract](references/component-contract.md)). Every new file except `requirements.yml` carries an SPDX header; `bin/optimize.py --components-path=components --check` and `just prek-run-on-all` are the gates, and a routine addition needs no `CHANGELOG.md` entry.

A role bump diffs the upstream role's `defaults/main.yml` and `tasks/validate_config.yml` between tags, updates `components/<role>/requirements.yml`, rewrites any `wiring.yml`, `with/*.yml`, `component.yml`, or `README.md` references a renamed or removed variable touches, and skips `CHANGELOG.md` when `validate_config.yml` already fails with an actionable error; an administrator action (data migration, backup, unhandled inventory change) still needs the entry. Symlink a role into a playbook checkout's `roles/galaxy/<role>` to test real installation against a disposable host.

### Extend a playbook locally without forking

Place custom components under `inventory/components/<name>/` using the same closed file set and `component.yml` schema, choosing a name that does not collide with any playbook component (`ansible.cfg` ignores `^components$` as an inventory source). Use `./roles/<role>` in `setup.entry` with explicit tags and `when:` ([component contract](references/component-contract.md)).

## Where documentation lives

Service documentation is `components/<role>/README.md`, next to the wiring it describes. Keep it to current configuration and lasting procedures; it is not a release changelog for the role. The per-service pages that used to live under `docs/` were folded into the components (upstream commit `7a301475`), so no service page belongs in `docs/` any more.

`docs/` keeps the operator guide (`docs/README.md`), the developer, extending, `just` and tag pages, `supported-services.md` (generated) and the maintenance/interoperability pages.

A role's own documentation stays in the role repo as `docs/configuring-<service>.md`; the component page links to it instead of copying it.

Adding a service therefore means a component directory with a `README.md`, a `description` and a `docs` row in `component.yml`; the supported-services table is generated. It needs no `CHANGELOG.md` entry.

## Component contract

- The component's contents are a closed set: `component.yml`, `README.md`, `requirements.yml`, `wiring.yml`, `assets/`, `with/`, `roles/`. Anything else fails the playbook's own check.
- `component.yml` accepts only `description` (required), `docs`, `activation_prefix`, `setup`, `accepts`, `inject`. An unknown key fails the check; a missing `description` does too.
- `activation_prefix` decides whether the component is in use: the inventory must set a variable whose name starts with it (`''` means always in use).
- With no `setup`, the component runs `galaxy/<name>` at priority 1000. `setup: []` marks a component that only contributes configuration.
- `inject` adds entries to another component's `accepts` list; `with/<other>.yml` applies only while `<other>` is in use too.
- `requirements.yml` holds exactly one role named after the directory; its `version:` is the pin.
- Generated outputs — `requirements.yml`, `setup.yml`, `group_vars/mash_servers/` at the playbook root — are written by `bin/optimize.py` before every run.

Full detail, including every failure message: [component contract](references/component-contract.md). Wiring an existing role end to end, with its acceptance checks: [mash-add-component](../mash-add-component/SKILL.md).

## Role contract

The component can only wire variables the role already has. A single-service role must expose, at minimum:

- `<svc>_enabled`, `<svc>_identifier`, `<svc>_base_path`, `<svc>_uid` and `<svc>_gid` (default `""`, so `validate_config.yml` fails loudly when unset).
- `<svc>_restart_necessary`, computed with `set_fact` at the end of `tasks/install.yml` from support files, image pull/build, network creation, systemd unit changes, and container staleness (`tasks/util/determine_container_staleness.yml`); the component passes it to the service manager.
- `<svc>_systemd_required_services_list` and `<svc>_systemd_wanted_services_list`, each as `_default` + `_auto` + `_custom`.
- `<svc>_container_additional_networks` (`_auto` + `_custom`), `<svc>_container_network`, the `<svc>_container_labels_traefik_*` family, and the `<svc>_container_image*` chain ending in `<svc>_container_image_registry_prefix_upstream_default`.
- If it talks to a database, the `<svc>_database_*` family: the role owns `_name`, `_username` and `_socket_enabled`; the playbook supplies `_hostname`, `_port`, `_password`, `_sslmode` and `_socket_path_host` from `with/postgres.yml` or `with/mariadb.yml`.
- `tasks/validate_config.yml`, which must name the variable and the fix.

Setting anything else is a no-op that nothing reports.

The unit a role renders is `<svc>_identifier.service`, which under the default prefix is `mash-<suffix>.service`. The suffix is the role's own default and can differ from the directory name: `backup_borg` → `mash-backup-borg`, `apisix` → `mash-apisix-gateway`.

Full tree, variable families and unit template: [role repo](references/role-repo.md). Scaffolding a role: [mash-build-role-for](../mash-build-role-for/SKILL.md); bumping a pin: [mash-bump-role](../mash-bump-role/SKILL.md); auditing a role: [audit-mash-ansible-role](../audit-mash-ansible-role/SKILL.md); extracting one service: [split-service-out-of-ansible-role](../split-service-out-of-ansible-role/SKILL.md).

## Base components

These are components like any other; a role consumes their variables and must not depend on them through `meta/main.yml`.

| Component | Provides |
| --- | --- |
| `playbook_help` | shared retry counts and delays (`devture_playbook_help_container_retries_count`), `geturl` defaults |
| `systemd_docker_base` | variables only, no tasks: `devture_systemd_docker_base_systemd_path`, `_host_command_docker`/`_systemctl`/`_sh`, container stop grace time |
| `systemd_service_manager` | starts, stops and restarts the injected service list in priority order; runs after every service, at 9010 (the finishing steps 9005 and 9020-9040 surround it) |
| `postgres` | the database, `postgres_connection_hostname`/`_port`/`run_path`, and the `postgres_managed_databases_auto` list |
| `paradedb` | Postgres with the ParadeDB full-text and vector extensions, at 220; its own `paradedb_managed_databases_auto` list |
| `exim_relay` | an SMTP relay on port 8025 inside the container network, `exim_relay_identifier`, `exim_relay_sender_address` |
| `traefik` | label-driven reverse proxy, joined through `mash_playbook_reverse_proxyable_services_additional_network` |

A new service component needs no `setup` key at all — it gets priority 1000 for free. Only infrastructure other components depend on needs a lower number: 100–190 for the base chain, 200–230 for the shared services (`container_socket_proxy` 200, `exim_relay` 210, `postgres` and `paradedb` 220, `traefik` 230). Media referenced from a component README goes in that component's `assets/` directory and is linked relatively.

## Tag shape

The role owns its tags; the generated `setup.yml` entry carries none, so an untagged role is skipped by every `just` recipe.

- Install block: `setup-all`, `setup-<svc>`, `install-all`, `install-<svc>`.
- Uninstall block: `setup-all`, `setup-<svc>` only — `install-*` must not be able to uninstall.
- `setup-*` and `install-*` never start services. `just install-all` appends `start` itself.
- A run whose tags include an `install-*` and no `setup-*` restarts only what changed, which is why the role must maintain `<svc>_restart_necessary`.

## Decide by change type

| Intent | Edit |
| --- | --- |
| Default or identity value the playbook sets for a role | `components/<role>/wiring.yml` |
| Integration with Postgres, MariaDB, exim-relay, Traefik, Hubsite | that component's accepted list via `inject`, plus `components/<role>/with/<other>.yml` |
| Where the role runs in `setup.yml` | `components/<role>/component.yml` → `setup` |
| Role version | `components/<role>/requirements.yml` → `version:` |
| How to configure or use the service | `components/<role>/README.md` |
| A new service | that README plus `description` and `docs` in `component.yml`; the supported-services row is generated |
| A removed service, or an upgrade needing manual administrator action | `CHANGELOG.md` |
| Role internals: defaults, tasks, templates, validation | the role repo |

## Never

- Never start, stop, restart or enable a service from `tasks/install.yml`: no `systemctl`, no `docker restart`, no restart handlers. Compute `<svc>_restart_necessary` (including container staleness) and let `systemd_service_manager` (priority 9010) act on it. Stopping and disabling a unit belongs only in `tasks/uninstall.yml` via `ansible.builtin.service` (`state: stopped`, `enabled: false`, `daemon_reload: true`) before removing the unit file.
- Never write a secret as plaintext. Derive per-service secrets by hashing `mash_playbook_generic_secret_key`, which may rotate.
- Never edit `requirements.yml`, `setup.yml` or `group_vars/mash_servers/` at the playbook root, or the generated tables in `docs/supported-services.md` (between their markers); they are regenerated from the components. Change the component's `docs` row instead; the page's prose around the tables is not generated.
- Never set a role's `*_custom`, `*_additional_labels` or `*_additional_variables` variables; a hook rejects it, and they exist for the user.
- Never introduce a playbook variable named after a role. Playbook-owned switches are `mash_playbook_*`, so they are not mistaken for the role's.
- Never hardcode `/etc/systemd/system` or `/usr/bin/docker`; use `devture_systemd_docker_base_systemd_path` and `devture_systemd_docker_base_host_command_docker`.
- Never write implicit truthy conditionals in `when`, `changed_when`, `failed_when` or `until` (ansible-core 2.19+ errors on non-boolean results); cast with `| bool` or compare explicitly (e.g. `| length > 0`).
- Never wrap a role in an Ansible collection for MASH; roles are pinned git repos referenced as `galaxy/<name>` or `mash/<name>`, and MASH roles do not ship `meta/argument_specs.yml`.
- Never hard-wrap prose, and never treat a service page as a release changelog.

## Wrong vs right

| Wrong | Right |
| --- | --- |
| `notify: Restart <svc>` or `ansible.builtin.service: state: started` in `install.yml` | Compute `<svc>_restart_necessary` (including `<svc>_container_stale`) and inject into `systemd_service_manager.services` |
| Omit stopping the unit in `uninstall.yml` | In `uninstall.yml`, stop and disable via `ansible.builtin.service` (`state: stopped`, `enabled: false`, `daemon_reload: true`), then delete the unit |
| `mode: 0640` or omit `mode:` on `file`/`template` | `mode: "0640"` (quoted 4-digit string; satisfies `risky-file-permissions` and `.yamllint` `octal-values`) |
| `when: "{{ foo_enabled }}"` or `when: foo_list` | `when: foo_enabled \| bool` and `when: foo_list \| length > 0` |
| `<svc>_container_additional_networks_custom:` in `wiring.yml` | `<svc>_container_additional_networks_auto:` (keep `*_custom` free for users) |
| Inject `postgres.managed_databases` without `with/postgres.yml` | Ship both in the same change so `<svc>_database_hostname` and friends are defined |
| `docs/configuring-<svc>.md` inside the playbook repo | `components/<role>/README.md` in the playbook; `docs/configuring-<svc>.md` only in the role repo |
| `just install-service <svc> -e <svc>_enabled=true` | Set `<svc>_enabled: true` in `inventory/host_vars/<host>/vars.yml` (or run `just optimize-disable`) |

## Multi-service roles

A role that installs several units (signaling plus Janus plus NATS, or an app plus its worker) still reads as one component:

- Give each unit its own identifier and variable family, e.g. `<svc>_signaling_*`, `<svc>_janus_*`.
- Inject one `systemd_service_manager` entry per unit, each naming `<unit>_identifier.service`.
- Keep one role-wide `<svc>_restart_necessary`, so a single install run restarts the whole set consistently.

## Triage

| Symptom | Likely cause |
| --- | --- |
| The role never runs under any `just` recipe | its tasks lack the `setup-all`/`install-all` tags, or the role calls services itself instead of leaving that to the manager |
| Editing `component.yml` changes nothing | the component is not in use: the inventory sets no variable starting with its `activation_prefix` |
| A wiring value is ignored | the role does not have that variable any more — upstream renamed or removed it, and nothing reports it |
| Two runs disagree about the same file | one variable is defined in both `wiring.yml` and a `with/*.yml`, or a generated file was edited by hand |
| A service restarts on every run | `restart_necessary` never goes back to false, or the unit file changes on every render |
| `Error: … injects into <component>, but <component> accepts <lists>` | the provider's `accepts` list name is wrong; the message lists the valid ones |

## Reviewing a change

- Does the diff stay on one side of the boundary — role repo, component, or playbook-wide docs?
- Does every `with/<other>.yml` name a component that exists, and is every variable it sets one the role actually has?
- Do the role's install and uninstall blocks still carry the four and two tags?
- Does the component README still match the wiring, and does a newly added service carry `description` and `docs` in `component.yml` (and so a regenerated supported-services row) and no changelog entry?
- Does a role-bump PR still set only variables the role has?
- Does a `CHANGELOG.md` entry exist only for a removal, a shared behavior change, or an administrator action the role does not handle? A role bump whose `validate_config.yml` already fails with an actionable error does not need one.

## Verify

Run `just prek-run-on-all` in the playbook. For a component-only change, `bin/optimize.py --components-path=components --check` must print `<n> components are valid`. Components are not ansible-linted (that hook covers `roles/mash/` only), so the four local component hooks — `check-components`, `update-supported-services` (regenerates the supported-services tables), `check-components-jinja`, `check-components-user-variables` — are the whole shape gate for `components/`.

In a role repo, a green Molecule run says nothing about whether the playbook can install the service. Run install or setup tags only against a host the operator has named as disposable, and run `setup-all` only on explicit instruction — it also removes services. The development loop and restart semantics live in [playbook operations](references/playbook-operations.md). The full gates for building a role, bumping a pin, adding a component, auditing a role, and splitting a service live in the workflow skills linked under Task workflows; [playbook operations](references/playbook-operations.md) covers verifying a component without running Ansible.

## Reference files

- [component contract](references/component-contract.md) — every allowed file and `component.yml` key, the wiring bus, the service page, the validator's messages, and migrating a branch from the old layout. Read before touching `components/`.
- [role repo](references/role-repo.md) — repository tree, task decomposition and tagged blocks, variable families, systemd unit, validation, tooling. Read before writing or reviewing a role.
- [playbook operations](references/playbook-operations.md) — tags, `just` recipes, conditional restart, optimization, the role development loop, verifying a component without running Ansible. Read before running anything.
- [Ansible conventions](references/ansible-conventions.md) — YAML, Jinja2, naming, idempotency, docs style, lint gates as they actually exist. Read when writing task or template code.

Companion skills: [mash-build-role-for](../mash-build-role-for/SKILL.md), [mash-bump-role](../mash-bump-role/SKILL.md), [mash-add-component](../mash-add-component/SKILL.md), [audit-mash-ansible-role](../audit-mash-ansible-role/SKILL.md), [split-service-out-of-ansible-role](../split-service-out-of-ansible-role/SKILL.md).