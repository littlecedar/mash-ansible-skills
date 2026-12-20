# Role repo

A MASH role is a standalone Ansible role in its own git repository, pinned by one component. This file covers the role-side contract: what the repository contains, how tasks are organised and tagged, which variables the playbook expects, how the container becomes a systemd unit, and where validation and documentation belong. Back to [the skill](../SKILL.md).

Reference implementations, in increasing complexity: upstream `mother-of-all-self-hosting/ansible-role-echoip` (single service) and `ansible-role-zammad` (several units), plus the local `littlecedar/ansible-role-mash-nextcloud-talk-hpb` (several units plus self-built images). `docs/developer-documentation.md` in the playbook documents the same tree for contributors.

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

Documented by the playbook's developer guide (`docs/developer-documentation.md:62-99`) as the role convention; a new role should start with them, but recent roles vary:

```txt
docs/configuring-<service>.md
tasks/util/determine_container_staleness.yml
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

Observed variance in the local roles: `ansible-role-mash-nextcloud-talk-hpb` and `ansible-role-mash-nats` have no `justfile`, `mise.toml`, `autotag.yml` or `pre-commit.yml`; `ansible-role-mash-zammad` has no `.github/` directory at all, and keeps an extra `tasks/remove_service.yml`. All three set `default_install_hook_types: [pre-push]` in `.pre-commit-config.yaml` and have no `tasks/util/determine_container_staleness.yml`.

Optional, role-specific: `molecule/` (with `molecule/shared/` for reused converge playbooks), `filter_plugins/`, image-build fixtures (`Dockerfile`, `conf.d/`, `scripts/`), extra task files for multi-unit roles.

Two things that do not belong: `meta/argument_specs.yml` (no MASH role has one) and role-side `requirements.yml` (the base roles are pulled in by the playbook, not by the role).

## License and REUSE

For new original role code, default to the SPDX identifier `AGPL-3.0-or-later` (AGPLv3-or-later) unless the project owner specifies another license. Follow the Free Software Foundation Europe's (FSFE's) REUSE Specification: add accurate `SPDX-FileCopyrightText` and `SPDX-License-Identifier` headers to copyrightable files, include the corresponding license text under `LICENSES/` (for example, `LICENSES/AGPL-3.0-or-later.txt`), and add `REUSE.toml` annotations for files that cannot carry headers or are generated. Set `meta/main.yml`'s `galaxy_info.license` to the same SPDX identifier. Run the configured `reuse` hook or `reuse lint` before publishing.

Do not overwrite existing copyright/license notices or relicense copied third-party files as AGPL by default. Preserve their applicable notices and record each file's actual license in its SPDX metadata or `REUSE.toml` annotations; check compatibility before including it in the role.

## Git hooks and linting

Upstream convention is to pin `prek` in the role's `mise.toml` and define the formatting, license, and lint checks in `.pre-commit-config.yaml`. Configure `default_install_hook_types: [pre-commit]` (additional hook types are optional), and ensure the checks intended to protect commits are eligible for the `pre-commit` stage. `default_install_hook_types` controls which Git shims are installed; it does not change a hook's `stages`. A pre-push shim or hook stage does not protect commits.

Use the role's mise-backed install recipe (the playbook and upstream roles call it `just prek-install-git-pre-commit-hook`) so Git invokes the pinned `prek` through mise. Before submitting, run `just prek-run-on-all` and resolve every failure; this checks all files and catches problems that the staged-file hook may not see. `.pre-commit-config.yaml` is the source of truth for the hooks actually run; include REUSE and `ansible-lint` with `profile: production`, plus the role's configured formatting and documentation checks. A successful role hook run is required even if a playbook-level check also passes.

Observed variance: the local `ansible-role-mash-nextcloud-talk-hpb`, `ansible-role-mash-nats`, and `ansible-role-mash-zammad` roles set `default_install_hook_types: [pre-push]` (checks block pushes, not commits) and have no `justfile` or `mise.toml`; they run the hook tools directly or in CI. Match the repository's existing tooling when editing one of these; for a new role, prefer the pre-commit convention above and install the mise-backed hook.

## tasks/

| File | Responsibility |
| --- | --- |
| `main.yml` | the enable/disable switch and the tags; includes validation plus install, or uninstall. Does no work itself |
| `validate_config.yml` | fails fast on missing or invalid user configuration, before anything touches the host; also reports renamed variables |
| `install.yml` | directories, support files (`env`, labels), dual-method image pull or self-build, dual-method container network, systemd unit, staleness check, then the `<svc>_restart_necessary` fact |
| `util/determine_container_staleness.yml` | inspects the running container (`no_log: true`, `check_mode: false`) and sets `<svc>_container_stale` when the running image ID differs or `env`/`labels`/`.service` `mtime` is newer than the container creation timestamp |
| `uninstall.yml` | stops and disables units via `ansible.builtin.service`, removes them, optionally deletes the network and the base path |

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

### `tasks/install.yml` skeleton

Every step that can change container inputs registers its result so `<svc>_restart_necessary` catches it. Both the `ansible-module` and `command` branches are required for image pull and network creation:

```yaml
- name: Ensure <svc> paths exist
  ansible.builtin.file:
    path: "{{ item }}"
    state: directory
    mode: "0750"
    owner: "{{ <svc>_uid }}"
    group: "{{ <svc>_gid }}"
  loop:
    - "{{ <svc>_base_path }}"
    - "{{ <svc>_data_path }}"

- name: Ensure <svc> support files installed
  ansible.builtin.template:
    src: "{{ role_path }}/templates/{{ item }}.j2"
    dest: "{{ <svc>_base_path }}/{{ item }}"
    mode: "0640"
    owner: "{{ <svc>_uid }}"
    group: "{{ <svc>_gid }}"
  loop:
    - env
    - labels
  register: <svc>_support_files_result

- name: Run if self-building of <svc> container image is not enabled
  when: not <svc>_container_image_self_build | bool
  block:
    - name: Ensure <svc> container image is pulled via community.docker.docker_image_pull
      when: devture_systemd_docker_base_container_image_pull_method == 'ansible-module'
      community.docker.docker_image_pull:
        name: "{{ <svc>_container_image }}"
        pull: always
      register: <svc>_container_image_pull_result_ansible_module
      retries: "{{ devture_playbook_help_container_retries_count }}"
      delay: "{{ devture_playbook_help_container_retries_delay }}"
      until: <svc>_container_image_pull_result_ansible_module is not failed

    - name: Ensure <svc> container image is pulled via ansible.builtin.command
      when: devture_systemd_docker_base_container_image_pull_method == 'command'
      ansible.builtin.command:
        cmd: "{{ devture_systemd_docker_base_host_command_docker }} pull {{ <svc>_container_image }}"
      register: <svc>_container_image_pull_result_command
      retries: "{{ devture_playbook_help_container_retries_count }}"
      delay: "{{ devture_playbook_help_container_retries_delay }}"
      until: <svc>_container_image_pull_result_command is not failed
      changed_when: "'Downloaded newer image' in <svc>_container_image_pull_result_command.stdout"

- name: Run if 'host' network is not specified to be used
  when: <svc>_container_network != 'host'
  block:
    - name: Ensure <svc> container network is created via community.docker.docker_network
      when: devture_systemd_docker_base_container_network_creation_method == 'ansible-module'
      community.docker.docker_network:
        enable_ipv6: "{{ devture_systemd_docker_base_ipv6_enabled }}"
        name: "{{ <svc>_container_network }}"
        driver: bridge
        driver_options: "{{ devture_systemd_docker_base_container_networks_driver_options }}"
      register: <svc>_network_creation_result_ansible_module

    - name: Ensure <svc> container network is created via ansible.builtin.command
      when: devture_systemd_docker_base_container_network_creation_method == 'command'
      ansible.builtin.command:
        cmd: >-
          {{ devture_systemd_docker_base_host_command_docker }} network create
          {% if devture_systemd_docker_base_ipv6_enabled %}--ipv6{% endif %}
          {{ devture_systemd_docker_base_container_networks_driver_options_string }}
          {{ <svc>_container_network }}
      register: <svc>_network_creation_result_command
      changed_when: <svc>_network_creation_result_command.rc == 0
      failed_when: <svc>_network_creation_result_command.rc != 0 and 'already exists' not in <svc>_network_creation_result_command.stderr

- name: Ensure <svc> systemd service is present
  ansible.builtin.template:
    src: "{{ role_path }}/templates/systemd/<svc>.service.j2"
    dest: "{{ devture_systemd_docker_base_systemd_path }}/{{ <svc>_identifier }}.service"
    mode: "0644"
  register: <svc>_systemd_service_result

- name: Determine whether <svc> container is stale
  ansible.builtin.include_tasks: "{{ role_path }}/tasks/util/determine_container_staleness.yml"

- name: Determine whether <svc> needs a restart
  ansible.builtin.set_fact:
    <svc>_restart_necessary: >-
      {{
        <svc>_support_files_result.changed | default(false)
        or <svc>_container_image_pull_result_ansible_module.changed | default(false)
        or <svc>_container_image_pull_result_command.changed | default(false)
        or <svc>_container_image_build_result.changed | default(false)
        or <svc>_network_creation_result_ansible_module.changed | default(false)
        or <svc>_network_creation_result_command.changed | default(false)
        or <svc>_systemd_service_result.changed | default(false)
        or <svc>_container_stale | bool
      }}
```

When a role supports self-building (`<svc>_container_image_self_build`), normalize checkout ownership with `ansible.builtin.file` (`recurse: true`, tagged `molecule-idempotence-notest`), pass `GIT_CONFIG_COUNT: "1"`, `GIT_CONFIG_KEY_0: safe.directory`, `GIT_CONFIG_VALUE_0: "{{ <svc>_container_image_self_build_src_files_path }}"` to `ansible.builtin.git`, and build with `community.docker.docker_image_build` registered as `<svc>_container_image_build_result`.

### `tasks/uninstall.yml` skeleton

Unlike `install.yml`, `uninstall.yml` MUST stop and disable the service directly via `ansible.builtin.service` before removing the unit file, because `systemd_service_manager` skips disabled components (`when: "{{ <svc>_enabled }}"` is false):

```yaml
- name: Check existence of <svc> systemd service
  ansible.builtin.stat:
    path: "{{ devture_systemd_docker_base_systemd_path }}/{{ <svc>_identifier }}.service"
  register: <svc>_service_stat

- name: Uninstall <svc> systemd services and files
  when: <svc>_service_stat.stat.exists | bool
  block:
    - name: Ensure <svc> systemd service is stopped
      ansible.builtin.service:
        name: "{{ <svc>_identifier }}"
        state: stopped
        enabled: false
        daemon_reload: true

    - name: Ensure <svc> systemd service does not exist
      ansible.builtin.file:
        path: "{{ devture_systemd_docker_base_systemd_path }}/{{ <svc>_identifier }}.service"
        state: absent

    - name: Ensure <svc> container network does not exist
      when: <svc>_container_network_deletion_enabled | bool and <svc>_container_network != 'host'
      block:
        - name: Ensure <svc> container network does not exist via community.docker.docker_network
          when: devture_systemd_docker_base_container_network_creation_method == 'ansible-module'
          community.docker.docker_network:
            name: "{{ <svc>_container_network }}"
            state: absent

        - name: Ensure <svc> container network does not exist via ansible.builtin.command
          when: devture_systemd_docker_base_container_network_creation_method == 'command'
          ansible.builtin.command:
            cmd: "{{ devture_systemd_docker_base_host_command_docker }} network rm {{ <svc>_container_network }}"
          register: <svc>_network_deletion_result_command
          changed_when: <svc>_container_network in <svc>_network_deletion_result_command.stdout
          failed_when: <svc>_network_deletion_result_command.rc != 0 and 'not found' not in <svc>_network_deletion_result_command.stderr

    - name: Ensure <svc> path does not exist
      ansible.builtin.file:
        path: "{{ <svc>_base_path }}"
        state: absent
```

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

The comment must contain the literal `# Project source code URL:` followed by the real upstream application's source repository URL, not the `ansible-role-<svc>` repository URL or a project homepage. The playbook's `bin/feeds.py` reads this comment from `defaults/main.yml` to construct a release feed; it recognizes GitHub (`/releases.atom`), GitLab and selected GitLab-like hosts (`/-/tags?format=atom`), cgit (`/atom/`), and several known Gitea/Forgejo hosts. Unsupported forge URLs are reported as unrecognized and do not produce a feed. After wiring the role into a playbook checkout, verify the feed lookup with `python3 bin/feeds.py roles/galaxy check`.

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
- Image chain: `<svc>_container_image` built from `<svc>_container_image_tag`, `<svc>_container_image_registry_prefix`, `<svc>_container_image_registry_prefix_upstream` and `<svc>_container_image_registry_prefix_upstream_default: docker.io/`, plus the `<svc>_container_image_self_build*` family where the role builds the image. Pin the version with a `# renovate:` comment when upstream publishes versioned tags (`# renovate: datasource=docker depName=docker.io/<org>/<img> versioning=semver` above `<svc>_version: 1.2.3`); omit `# renovate:` only when `latest` is the sole upstream tag.
- Traefik labels: `<svc>_container_labels_traefik_enabled`, `_docker_network`, `_hostname`, `_path_prefix`, `_rule`, `_priority`, `_entrypoints`, `_tls`, `_tls_certResolver` (carries `# noqa var-naming` because Traefik expects camelCase), `_middleware_basic_auth_enabled`, `_additional_request_headers_*`, `_additional_response_headers_*`, and `<svc>_container_labels_additional_labels` (`_auto`/`_custom`).
- Runtime: `<svc>_container_stop_grace_time_seconds`, `<svc>_container_cleanup_timeout_seconds`, `<svc>_container_cleanup_retry_delay_seconds`, `<svc>_container_cleanup_command`, `<svc>_container_health_interval`.
- Environment: `<svc>_environment_variables_tz`, `<svc>_environment_variables_additional_variables`.
- Database (when the service uses Postgres or MariaDB): the role defines defaults for the full family so `with/<engine>.yml` overrides the connection half cleanly:

```yaml
<svc>_database_hostname: ""              # supplied by with/<engine>.yml
<svc>_database_port: 5432                # supplied by with/<engine>.yml (3306 for MariaDB)
<svc>_database_username: <svc>           # owned by the role
<svc>_database_password: ""              # supplied by with/<engine>.yml
<svc>_database_sslmode: disable          # supplied by with/postgres.yml
<svc>_database_name: <svc>               # owned by the role
<svc>_database_socket_enabled: true      # owned by the role (when Unix sockets are supported)
<svc>_database_socket_path_container: /run-postgres
<svc>_database_socket_path_host: ""      # supplied by with/<engine>.yml
```

- Restart flag: `<svc>_restart_necessary: false`, replaced by `set_fact` at the end of `install.yml`.

Two rules keep this honest. Every default is prefixed with the role name, and role-internal defaults use a `__` prefix. A role never invents `mash_*` variables: if it needs a value the playbook has not set, give the role default a Jinja `default()` instead of a playbook-flavoured twin.

`<svc>_restart_necessary` is the whole restart contract. Set it to `true` whenever support files (`env`, `labels`), the image pull or build, the container network, or the systemd unit changed during this run, OR when `tasks/util/determine_container_staleness.yml` reports `<svc>_container_stale` (the running container's image ID differs from the current image, or the `mtime` of `env`, `labels`, or the `.service` unit is newer than the container's `Created` timestamp — catching failed prior runs that wrote new files without restarting). Carry `| default(false)` on every registered result because skipped tasks leave their register unset or without `.changed`. A role with several units registers the rendered template loop and ORs that flag into one role-wide `<svc>_restart_necessary`.

The component passes `<svc>_restart_necessary` as `restart_necessary` to the service manager, which restarts only what changed on `install-*` runs and everything targeted on `setup-*` runs. A role that starts, enables, or restarts services itself in `install.yml` defeats both and races the manager.

## systemd unit template

`templates/systemd/<service>.service.j2` is rendered to `{{ devture_systemd_docker_base_systemd_path }}/{{ <svc>_identifier }}.service` with mode `0644`. That path is `/etc/systemd/system` by default, and `<svc>_identifier` carries the playbook prefix, so the unit is `mash-<svc>.service` in a default install.

The directives that matter:

```ini
{#
SPDX-FileCopyrightText: <year> <author>

SPDX-License-Identifier: AGPL-3.0-or-later
#}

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
ExecStartPre={{ devture_systemd_docker_base_host_command_sh }} -c '{{ <svc>_container_cleanup_command | trim | replace("\n", " ") }}'

ExecStartPre={{ devture_systemd_docker_base_host_command_docker }} create \
      --rm \
      --name={{ <svc>_identifier }} \
      --log-driver=none \
      --user={{ <svc>_uid }}:{{ <svc>_gid }} \
      --cap-drop=ALL \
      --read-only \
      --network={{ <svc>_container_network }} \
      {% if <svc>_container_http_host_bind_port %}
      -p {{ <svc>_container_http_host_bind_port }}:{{ <svc>_container_http_port }} \
      {% endif %}
      --env-file={{ <svc>_base_path }}/env \
      --label-file={{ <svc>_base_path }}/labels \
      --mount type=bind,src={{ <svc>_data_path }},dst=/app/data \
      {% for arg in <svc>_container_extra_arguments %}
      {{ arg }} \
      {% endfor %}
      {{ <svc>_container_image_self_build_name if <svc>_container_image_self_build else <svc>_container_image }} \
      {% for arg in <svc>_process_extra_arguments %}
      {{ arg }} \
      {% endfor %}

{% if <svc>_container_network != 'host' %}
{% for network in <svc>_container_additional_networks %}
ExecStartPre={{ devture_systemd_docker_base_host_command_docker }} network connect {{ network }} {{ <svc>_identifier }}
{% endfor %}
{% endif %}

ExecStart={{ devture_systemd_docker_base_host_command_docker }} start --attach {{ <svc>_identifier }}

ExecStop=-{{ devture_systemd_docker_base_host_command_sh }} -c '{{ devture_systemd_docker_base_host_command_docker }} stop -t {{ devture_systemd_docker_base_container_stop_grace_time_seconds }} {{ <svc>_identifier }} 2>/dev/null || true'
ExecStop=-{{ devture_systemd_docker_base_host_command_sh }} -c '{{ devture_systemd_docker_base_host_command_docker }} rm {{ <svc>_identifier }} 2>/dev/null || true'

Restart=always
RestartSec=30
SyslogIdentifier={{ <svc>_identifier }}

[Install]
WantedBy=multi-user.target
```

- Go through `devture_systemd_docker_base_host_command_docker`, `_host_command_systemctl` and `_host_command_sh`; never hardcode `/usr/bin/docker` or `/etc/systemd/system`.
- Always flatten `<svc>_container_cleanup_command` with `| trim | replace("\n", " ")`; an embedded newline breaks systemd's `ExecStartPre=` line.
- Always pass `--log-driver=none`: stdout and stderr go to journald via `docker start --attach` and `SyslogIdentifier={{ <svc>_identifier }}`, avoiding duplicate Docker log files.
- `Requires`/`After` come from the required list (hard ordering), `Wants` from the wanted list (soft). Both lists exist so the playbook can order the unit after Docker, a database or a mailer without touching the role.
- Guard `docker network connect` with `{% if <svc>_container_network != 'host' %}` so host-networked containers do not fail `ExecStartPre`.
- Harden where the image allows it: `--cap-drop=ALL`, `--read-only`, `--tmpfs`, `--security-opt=no-new-privileges`, and `Restart=always` on top of container-level flags.

## Support file templates (`env.j2` and `labels.j2`)

`templates/env.j2` renders environment variables and appends `<svc>_environment_variables_additional_variables` verbatim at the end:

```jinja
{#
SPDX-FileCopyrightText: <year> <author>

SPDX-License-Identifier: AGPL-3.0-or-later
#}

TZ={{ <svc>_environment_variables_tz }}

{{ <svc>_environment_variables_additional_variables }}
```

`templates/labels.j2` emits Traefik labels when `<svc>_container_labels_traefik_enabled` is true, builds a `middlewares` list (basic auth, slashless redirect, strip-prefix, request/response headers, optional compression), sets `tls={{ <svc>_container_labels_traefik_tls | to_json }}`, and appends `<svc>_container_labels_additional_labels` at the end:

```jinja
{% if <svc>_container_labels_traefik_enabled %}
traefik.enable=true
{% if <svc>_container_labels_traefik_docker_network %}
traefik.docker.network={{ <svc>_container_labels_traefik_docker_network }}
{% endif %}
{% set middlewares = [] %}
{# append middleware names to `middlewares` and define each middleware here #}
traefik.http.routers.{{ <svc>_identifier }}.rule={{ <svc>_container_labels_traefik_rule }}
{% if <svc>_container_labels_traefik_priority | int > 0 %}
traefik.http.routers.{{ <svc>_identifier }}.priority={{ <svc>_container_labels_traefik_priority }}
{% endif %}
traefik.http.routers.{{ <svc>_identifier }}.service={{ <svc>_identifier }}
{% if middlewares | length > 0 %}
traefik.http.routers.{{ <svc>_identifier }}.middlewares={{ middlewares | join(',') }}
{% endif %}
traefik.http.routers.{{ <svc>_identifier }}.entrypoints={{ <svc>_container_labels_traefik_entrypoints }}
traefik.http.routers.{{ <svc>_identifier }}.tls={{ <svc>_container_labels_traefik_tls | to_json }}
{% if <svc>_container_labels_traefik_tls %}
traefik.http.routers.{{ <svc>_identifier }}.tls.certResolver={{ <svc>_container_labels_traefik_tls_certResolver }}
{% endif %}
traefik.http.services.{{ <svc>_identifier }}.loadbalancer.server.port={{ <svc>_container_http_port }}
{% endif %}

{% for arg in <svc>_container_labels_additional_labels %}
{{ arg }}
{% endfor %}
```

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

`galaxy_info` only — no `dependencies`, no `collections` (satisfies `ansible-lint`'s `meta-no-dependencies` rule in the `production` profile). A license is mandatory or `ansible-galaxy` refuses the role:

```yaml
---
galaxy_info:
  author: <author>
  role_name: <svc>
  namespace: mash
  description: <brief description>
  platforms:
    - name: Debian
      versions: [all]
    - name: Ubuntu
      versions: [all]
    - name: ArchLinux
      versions: [all]
    - name: EL
      versions: [all]
  license: AGPL-3.0-or-later
  min_ansible_version: "2.1"
```

The base roles are implicit dependencies of the playbook, documented in the role's `README.md`:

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
- Upstream convention: `prek` pinned in `mise.toml` and driven by a `justfile` that mirrors the playbook's (`just prek-run-on-all`, `just prek-run-on-staged`); hook set: the standard pre-commit-hooks, `markdownlint`, `codespell`, `reuse`, `ansible-lint`, and `renovate-config-validator` where the repo carries `.github/renovate.json`. Local variance: `ansible-role-mash-nextcloud-talk-hpb` and `ansible-role-mash-nats` run the checks from `pre-push` hooks and GitHub workflows (plus shellcheck) without `justfile`/`mise.toml`; `ansible-role-mash-zammad` has no `mise.toml` or workflows.
- `.ansible-lint`: `profile: production`, `skip_list: [yaml[line-length]]`, `offline: true`.
- `.yamllint.yml`: `line-length: disable`, `empty-lines: {max: 1}`.
- REUSE: an SPDX header on every file, including templates (`{# ... #}` for Jinja) and shell scripts; `REUSE.toml` covers generated or non-copyrightable files.
- Python plugins: only where the role ships `filter_plugins/` or `module_utils/`, and then typed and documented. There is no ruff, mypy or pydoclint gate in the MASH roles, so do not add or claim one.

## Audit pitfalls

These are the recurring defects in MASH-style roles; check for each during review:

- `lookup('vars', name, default='') | string` turns YAML null into the four-character string `"None"` (length 4), so a `length == 0` required-variable check passes; test for null explicitly.
- Raw Jinja truthiness (`{% if var %}`, `{{ var | to_json }}`) treats the string `"false"` (for example from `-e flag=false`) as true and can render `True` where the image compares an exact string; cast with `| bool` or compare exact values, and probe with string extra-vars as well as YAML booleans.
- `community.docker.docker_image_pull` ignores `devture_systemd_docker_base_container_image_pull_method`; implement both the `ansible-module` and `command` branches described under `tasks/install.yml`.
- Disabling a service by deleting its unit file leaves the running service and its enabled symlinks behind, and uninstall then sees no unit file to stop. Stop and disable with `ansible.builtin.service` (`state: stopped`, `enabled: false`, `daemon_reload: true`) before removing the unit; an uninstall stop that omits `enabled: false` leaves dangling wants symlinks.
- A `Type=oneshot` + `RemainAfterExit=yes` unit is `active (exited)`; Ansible `service_facts` only reports `running` when the SUB state is `running`, so MASH's up-verification treats a oneshot init as stopped.
- Render environment values as the exact strings the image compares: `POSTGRESQL_DB_CREATE` is compared to the literal `"true"`, so a YAML boolean rendered as `True` is ineffective (`zammad_database_db_create` is left empty by default in `ansible-role-mash-zammad/defaults/main.yml:106-109` and conditionally emitted at `templates/env.j2:15-16`); Zammad's HTTP scheme variable is `ZAMMAD_HTTP_TYPE=https` (`templates/env.j2:38`, `defaults/main.yml:77-79`), not `NGINX_SERVER_SCHEME`.
- Secret-bearing environment templates need `no_log: true` on tasks that could print them, or a separate secret file.
- Standalone role docs must name the implicit `devture_playbook_help_*` and `devture_systemd_docker_base_*` variables, the `community.docker` collection, and the service-manager start step.

## Definition of done

A role is wireable when every item below exists; each is consumed by a named playbook file.

1. `<svc>_enabled` — `wiring.yml` sets it to `false`, `tasks/main.yml` gates on it, `component.yml`'s `when` reads it.
2. `<svc>_identifier` — `component.yml` builds `name: "{{ <svc>_identifier }}.service"`.
3. `<svc>_base_path`, `<svc>_data_path` — `wiring.yml` derives them from `mash_playbook_base_path`.
4. `<svc>_uid`, `<svc>_gid`, defaulting to `""` — `wiring.yml` maps `mash_playbook_uid`/`_gid`; validation catches an empty value. Exception: when the image bakes in a non-root user, keep the fixed ids as role defaults and do not wire `mash_playbook_uid`/`_gid`; Zammad sets `zammad_uid: 1000` and `zammad_gid: 1000` (`ansible-role-mash-zammad/defaults/main.yml:19-23`) because the upstream image cannot run as another UID without a rebuild.
5. `<svc>_restart_necessary`, set by `set_fact` from support files, image pull/build, network creation, systemd unit changes, and `tasks/util/determine_container_staleness.yml` (`<svc>_container_stale`) — `component.yml` passes it to the service manager.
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