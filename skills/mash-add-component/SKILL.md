---
name: mash-add-component
description: Wire an existing MASH Ansible role into the playbook as a closed-set `components/<svc>/` directory (component.yml, requirements.yml, wiring.yml, with/*.yml, README.md), regenerate the supported-services table, and verify generation, activation, and Jinja safety against bin/optimize.py. Invocation `/skill:mash-add-component <role-repo-url-or-path> [component-name] [playbook-path]`.
license: AGPL-3.0-or-later
compatibility: ansible-core 2.15.1+; Python with PyYAML and jinja2 (uv run --no-project works); just, mise, prek for the playbook hooks; git to resolve the role pin.
metadata:
  repository: https://github.com/mother-of-all-self-hosting/mash-playbook
  sources: mash-playbook@260d4fe8a4ae58cefebec58948e5de55f3b420e4 (bin/optimize.py, components/, docs/developer-documentation.md), ansible-role-echoip, ansible-role-miniflux
  version: "3.0.0"
---

# Add a MASH playbook component

Wire an existing Ansible role into a MASH playbook checkout and prove upstream accepts and renders it. Trailing arguments are `<role-repo-url-or-path> [component-name] [playbook-path]`; the component name defaults to `<svc>` from `ansible-role-mash-<svc>` (or the repository basename), and the playbook path defaults to the current checkout. A missing playbook path or a component name that collides with an existing component is a stop: ask the operator. The contract is in [component contract](../mash-ansible-skills/references/component-contract.md), the role side in [role repo](../mash-ansible-skills/references/role-repo.md), and generation/validation in [playbook operations](../mash-ansible-skills/references/playbook-operations.md). Scaffolding the role first is [mash-build-role-for](../mash-build-role-for/SKILL.md); bumping a pin later is [mash-bump-role](../mash-bump-role/SKILL.md).

## Inputs and role reading

1. Read the role's `defaults/main.yml` and `tasks/validate_config.yml` first; never guess variable names because unknown variables are silently ignored. Map `<svc>_enabled`, `<svc>_identifier`, `<svc>_base_path`, `<svc>_uid`/`<svc>_gid`, `<svc>_restart_necessary`, the systemd list families, the network and Traefik label families, the image chain, and any `<svc>_database_*` family. Note the systemd unit suffix the role renders (`<svc>_identifier.service`, which can differ from the directory name) and whether the role creates one unit or several.
2. Resolve the exact upstream release tag to pin (`git ls-remote --tags <repo>` or the checkout's tag). Never guess a tag.

## Create the closed set `components/<svc>/`

The component directory holds only `component.yml`, `README.md`, `requirements.yml`, `wiring.yml`, and optionally `assets/`, `with/`, and `roles/`; anything else fails the playbook check. Add an SPDX header (copyright plus `AGPL-3.0-or-later`) to every new file except `requirements.yml`, which `REUSE.toml` exempts.

`component.yml` has exactly six allowed top-level keys: required `description`, `docs: {name, url, section: foss|system|non-free}`, required `activation_prefix` (for example `<svc>_`), and optional `setup`, `accepts`, `inject`:

- `inject.systemd_service_manager.services[]` entry for an ordinary service: `groups: [mash, <svc>]`, `name: "{{ <svc>_identifier }}.service"`, `priority: 2000`, `restart_necessary: "{{ <svc>_restart_necessary | bool }}"`, `when: "{{ <svc>_enabled }}"`. Multi-unit roles inject one entry per unit. Without a `setup` key the component runs `galaxy/<svc>` at priority 1000; shared infrastructure services use lower priorities as component contract lists.
- A database injection (`postgres.managed_databases`, `mariadb.managed_databases`, and the rare engines) carries `name`, `username`, `password` and a `when` reading the role's database variables. Ship the matching `with/<engine>.yml` in the same change: no component injects a database entry without the overlay that defines `<svc>_database_hostname` and friends.
- Optional `hubsite.services` only for browsable web apps, with `mash_playbook_hubsite_service_<svc>_*` variables in `with/hubsite.yml`.

`requirements.yml`: a YAML list with exactly one role, `src`, `version` (the exact tag), and `name: <svc>` matching the directory; no SPDX header, no `activation_prefix`.

`wiring.yml` baseline block (`_enabled: false`, identifiers, `mash_playbook_*` base path and UID/GID mappings, Traefik labels and network via `_auto` variables) and Traefik/service-manager wiring:

- Use `*_auto` variables; never set `*_custom`, `*_additional_labels`, or `*_additional_variables` from `wiring.yml` or `with/*.yml` — the user-variable hook rejects it.
- A variable may be defined in exactly one file across `wiring.yml` and all `with/*.yml`.
- Reference another component's variables with `| default(false)` so a disabled parent cannot break evaluation.
- Attach the reverse-proxy network and Traefik labels when `mash_playbook_reverse_proxyable_services_additional_network` / `mash_playbook_traefik_labels_enabled` are set, matching the contract snippets.
- Derive secrets by hashing `mash_playbook_generic_secret_key`, never by writing a plaintext secret.

`with/<dep>.yml` only for real dependencies: `traefik` (entrypoint and TLS resolver only), `postgres`, `mariadb`, `exim_relay`, and optional `hubsite`. There is no `with/valkey.yml` or `with/redis.yml` overlay: Valkey and Redis are ordinary components, and the service page documents dedicated and shared instances with user-owned `_custom` variables.

`README.md` is the service page: an SPDX HTML comment, the `# <Service>` heading, a short description and link to the upstream project and the role's `docs/configuring-<svc>.md`, then `## Dependencies`, `## Configuration` (the `vars.yml` block inside the standard banner), `## Usage`, `## Troubleshooting`, and `## Related services`. Keep it about current configuration and lasting procedures; release history is not a service-page changelog.

Regenerate the supported-services tables only with `bin/optimize.py --update-supported-services=docs/supported-services.md` or the `update-supported-services` hook; never hand-edit the tables. A routine service addition needs no `CHANGELOG.md` entry.

## Acceptance (validation, generation, activation)

1. `bin/optimize.py --components-path=components --check` prints `<n> components are valid` and exits 0. A missing `description`, unknown key, unknown file, duplicate variable, wrong `with/` target, or malformed injection fails here.
2. `just prek-run-on-all`, or the four component hooks individually: `check-components` (`--check`), `update-supported-services`, `check-components-jinja`, and `check-components-user-variables`. `components/` is not ansible-linted; these hooks are the shape gate.
3. Scratch generation with a pinned checkout and a PyYAML interpreter (`uv run --no-project --with pyyaml`): create a scratch inventory with `mash_playbook_generic_secret_key`, the parent components enabled (for example `postgres_enabled: true`, `mash_playbook_reverse_proxy_type: traefik`), and `<svc>_enabled: true`; run `bin/optimize.py` with `--components-path`, `--inventory-path`, `--playbook-path`, and `--dst-requirements-yml-path` / `--dst-setup-yml-path` / `--dst-group-vars-path`. Assert `requirements.yml` carries the pin, `setup.yml` runs `galaxy/<svc>` at its priority, `group_vars/mash_servers/<svc>/wiring.yml` and each applicable `with/<dep>.yml` exist, and the provider's `group_vars/mash_servers/<provider>/injected.yml` holds the raw list under `mash_playbook_injected_<into>` plus `<into>` filtered by `when` (stripped).
4. Negative activation: remove only the `<prefix>*` variables from the scratch inventory (keep parent-component variables), regenerate into a second output directory, and assert `<svc>` appears in none of `requirements.yml`, `setup.yml`, or `group_vars/mash_servers/`.
5. Render optional-dependency expressions with `jinja2.StrictUndefined` for shared dependencies, an external database, and a dedicated cache. Jinja `and` short-circuits, so disabled-component variables must stay defined or defaulted.

## Report and stop

Report the component files created, the exact check and hook output, the generation and negative-activation evidence, and any unproven runtime (this verifier proves schema acceptance and rendering, not an Ansible run). Stop and ask when the role lacks variables the component contract requires, when `bin/optimize.py` rejects the schema, when a hook fails for reasons the component cannot fix, or when the component name collides.
