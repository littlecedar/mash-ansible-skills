# Role repo

A MASH role is a standalone Ansible role in its own git repository, pinned by one component. This file covers the role-side contract: what the repository contains, how tasks are organised and tagged, which variables the playbook expects, how the container becomes a systemd unit, and where validation and documentation belong. Back to [the skill](../SKILL.md).

Reference implementations, in increasing complexity: upstream `mother-of-all-self-hosting/ansible-role-echoip` (single service), `ansible-role-zammad` (several units), `ansible-role-nextcloud-talk-hpb` (several units plus a self-built image). `docs/developer-documentation.md` in the playbook documents the same tree for contributors.

## Repository tree

Always present:

```txt
defaults/main.yml
meta/main.yml
tasks/main.yml
tasks/install.yml
tasks/uninstall.yml
tasks/validate_config.yml
templates/systemd/<service>.service.j2
README.md
LICENSE
LICENSES/
REUSE.toml
```

Expected by convention — what every recent MASH role has, and what a new one should start with:

```txt
docs/configuring-<service>.md
templates/env.j2
templates/labels.j2
.ansible-lint
.yamllint.yml
.pre-commit-config.yaml
justfile
mise.toml
.github/renovate.json
.github/workflows/autotag.yml
.github/workflows/pre-commit.yml
```

Optional, role-specific: `molecule/` (with `molecule/shared/` for reused converge playbooks), `filter_plugins/`, image-build fixtures (`Dockerfile`, `conf.d/`, `scripts/`), extra task files for multi-unit roles.

Two things that do not belong: `meta/argument_specs.yml` (no MASH role has one) and role-side `requirements.yml` (the base roles are pulled in by the playbook, not by the role).

## tasks/

| File | Responsibility |
| --- | --- |
| `main.yml` | the enable/disable switch and the tags; includes validation plus install, or uninstall. Does no work itself |
| `validate_config.yml` | fails fast on missing or invalid user configuration, before anything touches the host; also reports renamed variables |
| `install.yml` | directories, support files (`env`, labels), image pull or build, container network, systemd unit, then the `<svc>_restart_necessary` fact |
| `uninstall.yml` | stops and disables units, removes them, optionally deletes the network and the base path, and prints a runtime message |

`main.yml` is two tagged blocks, and the tags are what make every `just` recipe reach the role:

```yaml
- name: Perform <svc> installation tasks
  when: <svc>_enabled | bool
  tags: [setup-all, setup-<svc>, install-all, install-<svc>]
  block:
    - name: Validate <svc> configuration
      ansible.builtin.include_tasks: "{{ role_path }}/tasks/validate_config.yml"
    - name: Install <svc>
      ansible.builtin.include_tasks: "{{ role_path }}/tasks/install.yml"

- name: Perform <svc> uninstallation tasks
  when: not <svc>_enabled | bool
  tags: [setup-all, setup-<svc>]
  block:
    - name: Uninstall <svc>
      ansible.builtin.include_tasks: "{{ role_path }}/tasks/uninstall.yml"
```

The uninstall block deliberately omits `install-all` and `install-<svc>`: an install run must never uninstall. A role whose tags are named anything else (`mash-<svc>-install`, a bare `include_tasks`) is skipped by `just install-all` and by `just install-service <svc>`, with no error.

A multi-unit role keeps the same two blocks and loops inside `install.yml` and `uninstall.yml`, with per-unit variable families and one unit template each.

## Variables

The playbook can only wire variables the role already defines, under the names it expects. A single-service role needs at least:

```yaml
# Project source code URL: <upstream project URL>   # read by bin/feeds.py to find release feeds

<svc>_enabled: true                    # the playbook sets false and enables it per inventory
<svc>_identifier: <svc>                # bare service name; the playbook prefixes it
<svc>_base_path: "/{{ <svc>_identifier }}"
<svc>_data_path: "{{ <svc>_base_path }}/data"
<svc>_uid: ""                          # empty on purpose: validate_config fails when unset
<svc>_gid: ""
<svc>_hostname: ""
<svc>_path_prefix: /
```

The list pattern is `_default` + `_auto` + `_custom`, so the playbook and the user never write the same variable:

```yaml
<svc>_systemd_required_services_list: "{{ <svc>_systemd_required_services_list_default + <svc>_systemd_required_services_list_auto + <svc>_systemd_required_services_list_custom }}"
<svc>_systemd_required_services_list_default: "{{ [devture_systemd_docker_base_docker_service_name] if devture_systemd_docker_base_docker_service_name else [] }}"
<svc>_systemd_required_services_list_auto: []
<svc>_systemd_required_services_list_custom: []

<svc>_systemd_wanted_services_list: "{{ <svc>_systemd_wanted_services_list_default + <svc>_systemd_wanted_services_list_auto + <svc>_systemd_wanted_services_list_custom }}"

<svc>_container_additional_networks: "{{ <svc>_container_additional_networks_auto + <svc>_container_additional_networks_custom }}"
<svc>_container_additional_networks_auto: []
<svc>_container_additional_networks_custom: []
```

The rest of the surface follows the same shape:

- Container: `<svc>_container_network`, `<svc>_container_network_deletion_enabled`, `<svc>_container_http_port`, `<svc>_container_http_host_bind_port`, `<svc>_container_extra_arguments` (`_auto`/`_custom`), `<svc>_process_extra_arguments`.
- Image chain: `<svc>_container_image` built from `<svc>_container_image_tag`, `<svc>_container_image_registry_prefix`, `<svc>_container_image_registry_prefix_upstream` and `<svc>_container_image_registry_prefix_upstream_default: docker.io/`, plus the `<svc>_container_image_self_build*` family where the role builds the image. The version itself lives in `<svc>_version: latest` or in the image tag, with a `# renovate:` annotation where the tag is pinned in the role; Renovate and the autotag workflow bump it.
- Traefik labels: `<svc>_container_labels_traefik_enabled`, `_docker_network`, `_hostname`, `_path_prefix`, `_rule`, `_priority`, `_entrypoints`, `_tls`, `_tls_certResolver`, `_middleware_basic_auth_enabled`, `_additional_request_headers_*`, `_additional_response_headers_*`, and `<svc>_container_labels_additional_labels` (`_auto`/`_custom`).
- Runtime: `<svc>_container_stop_grace_time_seconds`, `<svc>_container_cleanup_timeout_seconds`, `<svc>_container_cleanup_retry_delay_seconds`, `<svc>_container_cleanup_command`, `<svc>_container_health_interval`.
- Environment: `<svc>_environment_variables_tz`, `<svc>_environment_variables_additional_variables`.
- Restart flag: `<svc>_restart_necessary: false`, replaced by `set_fact` at the end of `install.yml`.

Two rules keep this honest. Every default is prefixed with the role name, and role-internal defaults use a `__` prefix. A role never invents `mash_*` variables: if it needs a value the playbook has not set, give the role default a Jinja `default()` instead of a playbook-flavoured twin.

`<svc>_restart_necessary` is the whole restart contract. Set it to `true` when the image, the rendered config or the unit changed during this run, and `false` when nothing did:

```yaml
- name: Determine whether <svc> needs a restart
  ansible.builtin.set_fact:
    <svc>_restart_necessary: >-
      {{
        <svc>_support_files_result.changed | default(false)
        or <svc>_systemd_service_result.changed | default(false)
      }}
```

The two flags are the `register:` results of the support-file render (`env`, labels) and the systemd-unit render, and each carries `| default(false)` because either task may have been skipped. A role with several units registers the rendered template loop as `<svc>_systemd_unit_result` and ORs that flag instead. A role that builds or pulls its own image ORs `<svc>_container_image_build_result.changed` as well, so an image change alone still triggers the restart.

The component passes it as `restart_necessary` to the service manager, which restarts only what changed on `install-*` runs and everything targeted on `setup-*` runs. A role that starts, enables or restarts services itself defeats both, and races the manager.

## systemd unit template

`templates/systemd/<service>.service.j2` is rendered to `{{ devture_systemd_docker_base_systemd_path }}/{{ <svc>_identifier }}.service` with mode `0644`. That path is `/etc/systemd/system` by default, and `<svc>_identifier` carries the playbook prefix, so the unit is `mash-<svc>.service` in a default install.

The directives that matter:

```ini
[Unit]
Description=<svc> ({{ <svc>_identifier }})
{% for service in <svc>_systemd_required_services_list %}
Requires={{ service }}
After={{ service }}
{% endfor %}
{% for service in <svc>_systemd_wanted_services_list %}
Wants={{ service }}
{% endfor %}
DefaultDependencies=no

[Service]
Type=simple
Environment="HOME={{ devture_systemd_docker_base_systemd_unit_home_path }}"
ExecStartPre={{ devture_systemd_docker_base_host_command_sh }} -c '{{ <svc>_container_cleanup_command }}'
ExecStartPre={{ devture_systemd_docker_base_host_command_docker }} create --rm --name={{ <svc>_identifier }} ...
ExecStart={{ devture_systemd_docker_base_host_command_docker }} start --attach {{ <svc>_identifier }}
ExecStop=-{{ devture_systemd_docker_base_host_command_docker }} stop -t {{ devture_systemd_docker_base_container_stop_grace_time_seconds }} {{ <svc>_identifier }}
ExecStop=-{{ devture_systemd_docker_base_host_command_docker }} rm {{ <svc>_identifier }}
Restart=always
RestartSec=30
SyslogIdentifier={{ <svc>_identifier }}

[Install]
WantedBy=multi-user.target
```

- Go through `devture_systemd_docker_base_host_command_docker`, `_host_command_systemctl` and `_host_command_sh`; never hardcode `/usr/bin/docker` or `/etc/systemd/system`.
- `Requires`/`After` come from the required list (hard ordering), `Wants` from the wanted list (soft). Both lists exist so the playbook can order the unit after Docker, a database or a mailer without touching the role.
- The `ExecStartPre` stale-container cleanup is what makes a killed container recoverable; keep the `cleanup_command` family.
- Extra networks are connected with an `ExecStartPre=docker network connect ...` loop, one line per entry in `<svc>_container_additional_networks`.
- Harden where the image allows it: `--cap-drop=ALL`, `--read-only`, `--tmpfs`, `--security-opt=no-new-privileges`, and `Restart=always` on top of container-level flags.

## validate_config.yml

Two styles are in use; both are accepted, and both must name the variable and the fix.

```yaml
- name: Fail if required <svc> settings are not defined
  ansible.builtin.fail:
    msg: >-
      A required configuration setting is missing (`{{ item }}`).
      Set it in `vars.yml`; see the role documentation for the expected value.
  when: "lookup('vars', item, default='') | string | length == 0"
  loop:
    - <svc>_uid
    - <svc>_gid
    - <svc>_hostname
```

```yaml
- name: Validate that all required <svc> variables are set
  ansible.builtin.assert:
    that:
      - <svc>_identifier | string | length > 0
    fail_msg: >-
      <svc> is enabled, but a required variable is empty.
      See the role documentation for the list of required variables.
```

- Report renamed variables through the deprecation loop, using `lookup('ansible.builtin.varnames', ...)` for the old name and naming the new one in the message.
- Validate derived or conditional settings with a list of `{ name, when }` entries rather than an inline `when:` per check.
- Check host-side preconditions too: an external Docker network that must already exist, a port shape, an unusable `path_prefix`.
- Wrap tasks that could print a secret in `no_log: true`, and validate that a secret is non-empty without emitting it.
- This file is why a role bump can ship without a playbook changelog entry: an actionable validation error is the migration path.

## meta/main.yml

`galaxy_info` only — no `dependencies`, no `collections`. The base roles are implicit dependencies of the playbook, documented in the role's `README.md`:

```markdown
This role *implicitly* depends on:

- `com.devture.ansible.role.playbook_help`
- `com.devture.ansible.role.systemd_docker_base`
```

Declaring those as `dependencies:` is a hazard: the playbook installs them under their short names (`roles/galaxy/systemd_docker_base`), while a dependency written as the full repository name is only resolvable where Molecule installed it under that name. Treat this as a caution to confirm with `ansible-playbook --syntax-check` against a wired component before shipping a role that declares dependencies.

## Docs in the role

- `docs/configuring-<service>.md` is the operator page: prerequisites, the variables that matter, upgrade notes, troubleshooting. The component's `README.md` links to it rather than copying it.
- `README.md` says what the role is, its implicit dependencies, how to run it, and how to develop it.
- Keep both about current behavior. Release narration belongs in the repository's releases, and playbook-wide consequences in the playbook `CHANGELOG.md`.

## Tooling

- Molecule: docker driver, `geerlingguy/docker-*` images, `molecule/shared/` for converge playbooks reused across scenarios, `MOLECULE_DISTRO` to pick the image. Upstream is explicit that a green Molecule run proves the role works, not that the playbook can install the service — that needs a real run against a wired component. Do not invent tests that cannot be run.
- prek, pinned in `mise.toml` and driven by a `justfile` that mirrors the playbook's (`just prek-run-on-all`, `just prek-run-on-staged`). Hook set: the standard pre-commit-hooks, `markdownlint`, `codespell`, `reuse`, `ansible-lint`, `renovate-config-validator`.
- `.ansible-lint`: `profile: production`, `skip_list: [yaml[line-length]]`, `offline: true`.
- `.yamllint.yml`: `line-length: disable`, `empty-lines: {max: 1}`.
- REUSE: an SPDX header on every file, including templates (`{# ... #}` for Jinja) and shell scripts; `REUSE.toml` covers generated or non-copyrightable files.
- Python plugins: only where the role ships `filter_plugins/` or `module_utils/`, and then typed and documented. There is no ruff, mypy or pydoclint gate in the MASH roles, so do not add or claim one.

## Definition of done

A role is wireable when every item below exists; each is consumed by a named playbook file.

1. `<svc>_enabled` — `wiring.yml` sets it to `false`, `tasks/main.yml` gates on it, `component.yml`'s `when` reads it.
2. `<svc>_identifier` — `component.yml` builds `name: "{{ <svc>_identifier }}.service"`.
3. `<svc>_base_path`, `<svc>_data_path` — `wiring.yml` derives them from `mash_playbook_base_path`.
4. `<svc>_uid`, `<svc>_gid`, defaulting to `""` — `wiring.yml` maps `mash_playbook_uid`/`_gid`; validation catches an empty value.
5. `<svc>_restart_necessary`, set by `set_fact` — `component.yml` passes it to the service manager.
6. `<svc>_systemd_required_services_list` with `_default`/`_auto`/`_custom` — `wiring.yml` writes `_auto`; use this list when the service cannot start without the peer (Docker, a mandatory database), and `<svc>_systemd_wanted_services_list` when the ordering is only desirable (an optional cache or mailer).
7. `<svc>_systemd_wanted_services_list` with `_default`/`_auto`/`_custom` — `wiring.yml` writes `_auto` for the mailer.
8. `<svc>_container_additional_networks` with `_auto`/`_custom` — `wiring.yml` writes `_auto` for the reverse proxy and database networks.
9. `<svc>_container_network` and `<svc>_container_network_deletion_enabled` — `wiring.yml` compares the network against the database's; `uninstall.yml` guards on the deletion flag.
10. The `<svc>_container_labels_traefik_*` family — `wiring.yml` maps `mash_playbook_traefik_labels_enabled`, the proxy network, the rule, hostname and path prefix; `with/traefik.yml` supplies only the entrypoint and the TLS resolver, two lines:

    ```yaml
    <svc>_container_labels_traefik_entrypoints: "{{ traefik_entrypoint_primary }}"
    <svc>_container_labels_traefik_tls_certResolver: "{{ traefik_certResolver_primary }}"
    ```
11. `<svc>_hostname` and `<svc>_path_prefix` — validation and the Traefik rule.
12. The `<svc>_container_image*` chain including `_registry_prefix_upstream_default` — Renovate and registry mirrors.
13. `<svc>_environment_variables_tz` and `<svc>_environment_variables_additional_variables` — the user's escape hatch; the `_additional_variables` half stays user-owned.
14. The four install tags and the two uninstall tags — every `just` recipe.
15. `tasks/validate_config.yml` with actionable messages — the reason a bump needs no changelog entry.
16. `meta/main.yml` with `galaxy_info` only — the playbook's role resolution.
17. A `# Project source code URL:` line in `defaults/main.yml` — `bin/feeds.py` and the release feed.
18. If the service uses a database, both halves of the `<svc>_database_*` family. The role owns `<svc>_database_name`, `<svc>_database_username` and `<svc>_database_socket_enabled` (read by the `postgres`/`mariadb` inject entry and its `when`); the playbook sets `<svc>_database_hostname`, `<svc>_database_port`, `<svc>_database_password`, `<svc>_database_sslmode` and `<svc>_database_socket_path_host` in `with/<engine>.yml`. A role that names these differently cannot be wired to a database without editing the component. Note the circularity: `<svc>_database_hostname` is defined by the overlay, so a component that injects a database entry must ship that overlay in the same change — a role default for it is a second belt, not a substitute.

A component's `systemd_service_manager` entries also carry a `groups` list. One of those groups is the argument the operator types into `just install-service <group>` / `just start-group <group>`; most entries use the component directory name, some use the dashed service name (`adguard_home` → `adguard-home`), and a few roles belong to several groups (`backup_borg` → `mash`, `backup`, `borg`). Whichever form is chosen, it must be the name the documentation and the service page tell the operator to use.