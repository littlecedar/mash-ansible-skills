---
name: mash-build-role-for
description: Scaffold a new standalone MASH-style Ansible role (`ansible-role-mash-<svc>`) for an upstream Dockerized service from a repository or site URL, with a mandatory Molecule scenario and acceptance gates, then offer to wire it into the playbook with mash-add-component. Invocation `/skill:mash-build-role-for <upstream-repo-or-site-url> [role-name] [license]`.
license: AGPL-3.0-or-later
compatibility: ansible-core 2.15.1+ with community.docker; yamllint, ansible-lint, reuse-tool and markdownlint; Docker plus molecule and molecule-plugins[docker] for the runtime scenario; systemd-analyze for the render probe.
metadata:
  repository: https://github.com/mother-of-all-self-hosting/mash-playbook
  sources: mash-playbook@260d4fe8a4ae58cefebec58948e5de55f3b420e4, ansible-role-echoip, ansible-role-readeck
  version: "3.0.0"
---

# Build a MASH role for a service

Scaffold a standalone `ansible-role-mash-<svc>` role for the MASH playbook and its own Molecule scenario. This skill builds the role repository only: it never creates or edits a playbook component. At the end it offers the [mash-add-component](../mash-add-component/SKILL.md) skill to wire the role into the playbook. The role contract lives in [role repo](../mash-ansible-skills/references/role-repo.md), the coding rules in [Ansible conventions](../mash-ansible-skills/references/ansible-conventions.md), and the playbook-side contract in [component contract](../mash-ansible-skills/references/component-contract.md).

## Inputs and research

Trailing arguments are `<upstream-repo-or-site-url> [role-name] [license]`. The URL is mandatory; the role name defaults to `ansible-role-mash-<svc>` from the repository or project name, and the license defaults to `AGPL-3.0-or-later`. When the URL is missing, ask the operator for it and stop. When the URL is unreachable or the project is not a containerizable service, say why and stop.

Collect and cite a source URL and version for every fact:

- The upstream project, its official container image (exact tag or digest), and the latest upstream release tag.
- Auxiliary services the app needs (database engine, cache, SMTP relay, reverse proxy, worker or scheduler), and how it reaches them.
- Listening ports, healthcheck path or command, environment variables, secrets, config files, and persistent data volumes.
- Container user UID/GID (fixed in the image, or mapped from the host), and the upstream license.
- Whether the role consumes the official image or builds its own from a `Dockerfile`; a self-built image needs a build context, smoke test, and publish workflow.

Never guess environment variable names, image names, ports, or paths: read the upstream repo, image config, release notes, and official docs. An incompatible license or an unverifiable contract is a stop: ask the operator before scaffolding.

## Scaffold the role repository

Create `ansible-role-mash-<svc>` with this tree:

```txt
ansible-role-mash-<svc>/
  defaults/main.yml
  meta/main.yml
  tasks/main.yml
  tasks/install.yml
  tasks/uninstall.yml
  tasks/validate_config.yml
  tasks/util/determine_container_staleness.yml
  templates/env.j2
  templates/labels.j2
  templates/systemd/<svc>.service.j2
  docs/configuring-<svc>.md
  README.md
  LICENSE
  LICENSES/
  REUSE.toml
  .gitignore
  .yamllint.yml
  .ansible-lint
  .pre-commit-config.yaml
  mise.toml
  justfile
  .github/renovate.json
  .github/workflows/ci.yml
  .github/workflows/publish.yml
  molecule/verify_tasks.yml
  molecule/default/molecule.yml
  molecule/default/converge.yml
  molecule/default/prepare.yml
  molecule/default/verify.yml
  molecule/default/requirements.yml
```

Role files:

- `defaults/main.yml`: the `# Project source code URL:` comment with the application source repository URL (not the role URL; the playbook's feed generator reads this exact comment), `<svc>_enabled: false`, `<svc>_identifier`, `<svc>_base_path`, `<svc>_uid` and `<svc>_gid` (default `""` so validation fails when unset, except a fixed UID/GID baked into the image), the `<svc>_container_image*` chain ending in `_container_image_registry_prefix_upstream_default`, the `_default`/`_auto`/`_custom` list families, Traefik label variables, cleanup command and timeouts, and `<svc>_restart_necessary: false`. Derive secrets by hashing `mash_playbook_generic_secret_key`; never write a plaintext secret.
- `tasks/main.yml`: two tagged blocks. Install carries `setup-all`, `setup-<svc>`, `install-all`, `install-<svc>` gated on `<svc>_enabled | bool`; uninstall carries `setup-all` and `setup-<svc>` only and never `install-*`.
- `tasks/validate_config.yml`: names every missing or null required variable and the fix; test for null explicitly rather than relying on `lookup('vars', name, default='') | string`.
- `tasks/install.yml`: create base path; create the network with both `ansible-module` and `command` branches driven by `devture_systemd_docker_base_container_network_creation_method`; pull or build the image with both branches driven by `devture_systemd_docker_base_container_image_pull_method`; render the env/labels support file with `mode: "0640"` and `no_log: true` where secrets appear, and the systemd unit with `mode: "0644"`; compute `<svc>_restart_necessary` from support files, image pull/build, network creation, unit changes, and `tasks/util/determine_container_staleness.yml`. Never start, stop, restart, or enable the service from `install.yml`: no `systemctl`, no `docker restart`, no restart handlers. Let `systemd_service_manager` act on the restart fact.
- `tasks/uninstall.yml`: stop and disable the unit through `ansible.builtin.service` (`state: stopped`, `enabled: false`, `daemon_reload: true`) before deleting the unit file; then remove the network and base path behind guard flags (`<svc>_container_network_deletion_enabled` and the role's data flag).
- `templates/env.j2`, `templates/labels.j2`, and `templates/systemd/<svc>.service.j2`: render the exact strings the image compares (`"true"` not `True`, `| bool` on booleans, no raw Jinja truthiness); use `devture_systemd_docker_base_*` variables, not hardcoded paths or binaries; pass `--log-driver=none`; flatten the cleanup command with `trim` and `replace("\n", " ")`; guard additional network connects on `<svc>_container_network != 'host'`; set `Restart=always`, `RestartSec=30`, `SyslogIdentifier`, and `WantedBy=multi-user.target`. Name `Type=oneshot` + `RemainAfterExit=yes` units carefully because Ansible `service_facts` reports them stopped.
- `meta/main.yml`: `galaxy_info` only with `license` and `min_ansible_version: "2.15"`, an explicit `dependencies: []`, and no `meta/argument_specs.yml`.
- `docs/configuring-<svc>.md` and `README.md`: current behavior, prerequisites, variables that matter, upgrade and troubleshooting procedures, the implicit `devture_playbook_help_*` and `devture_systemd_docker_base_*` roles, the `community.docker` collection, and the service-manager start step. Keep release narration out of both.

Tooling and licensing:

- Default original role files to `AGPL-3.0-or-later`; include the license text under `LICENSES/`, configure `REUSE.toml`, and preserve any third-party copyright and license notices verbatim.
- `.yamllint.yml` disables `line-length` and sets `empty-lines: max: 1`; `.ansible-lint` uses `profile: production`, excludes `.*` and `molecule/`, skips `yaml[line-length]`, and sets `offline: true`; `ansible-lint` in the production profile still checks the role (the molecule exclusion does not skip linting).
- `.pre-commit-config.yaml` sets `default_install_hook_types: [pre-commit]` so formatting and lint block commits, and configures pre-commit-hooks, yamllint, ansible-lint, reuse, markdownlint, codespell, and shellcheck as needed. Pin `prek` in `mise.toml`, provide a `justfile` with `prek-run-on-all`, and document hook installation.
- `.github/renovate.json` covers the base image and role pins. `ci.yml` runs lint, the image smoke test (when self-built), and Molecule on pull requests. `publish.yml` runs on pushes to `main` and `workflow_dispatch` only — never on git tags, because role release tags (`v<version>-0`) are separate — and runs the image smoke test and Molecule before pushing tags derived from the Dockerfile ARGs.

## Molecule scenario and tests (mandatory)

Every new role ships a working Molecule scenario and tests; never omit them because Docker is unavailable locally. When the local environment lacks Docker or molecule, ship the scenario and label runtime verification unproven.

- `molecule/default/molecule.yml`: driver `docker`; dependency `galaxy` enabled false with an explicit `ansible-galaxy role install -r molecule/default/requirements.yml` instruction; a privileged systemd platform (`geerlingguy/docker-ubuntu2404-ansible:latest` or equivalent, `pre_build_image: true`, `privileged: true`, `cgroupns_mode: host`, `command: /lib/systemd/systemd`, volume `/sys/fs/cgroup:/sys/fs/cgroup:rw`, plus `/var/lib/docker` for image-building roles, `seccomp=unconfined`, capabilities `SYS_ADMIN`, `NET_ADMIN`, `NET_RAW`, tmpfs `/run` and `/run/lock`); provisioner `ansible` with `interpreter_python: auto_silent` and `allow_broken_conditionals: true`; verifier `ansible`; a test sequence of dependency, destroy, syntax, create, prepare, converge, verify, destroy.
- `molecule/default/requirements.yml`: pin `com.devture.ansible.role.playbook_help`, `com.devture.ansible.role.systemd_docker_base`, `community.docker`, and `ansible.posix`.
- `molecule/default/prepare.yml`: install the container runtime and tools, install the Docker Python binding, set the nested Docker daemon to the `vfs` storage driver, start Docker, wait for the socket and `docker info`, verify the driver, and build or pull the test image.
- `molecule/default/converge.yml`: enable the role, set UID/GID, hostname, and smoke-test secrets, stub the two devture base roles plus the role itself, and start the unit in `post_tasks` through `ansible.builtin.systemd_service`. Starting the unit is Molecule's job, not the role's.
- `molecule/default/verify.yml` and `molecule/verify_tasks.yml`: `verify.yml` loads role defaults through `vars_files: ["{{ lookup('env', 'MOLECULE_PROJECT_DIRECTORY') }}/defaults/main.yml"]` and includes the shared `verify_tasks.yml`. Assertions cover the unit becoming active (with retries), startup readiness or a port/HTTP probe, a real protocol handshake where the service has one, rendered config file modes, no secret leakage in the unit journal or `docker inspect`, and default/template safety. Fail the run when a probe cannot reach the service or is skipped.

## Acceptance gates

Run these before reporting the role ready:

1. `yamllint .`, `ansible-lint`, `reuse lint`, and markdownlint (or `just prek-run-on-all`, never `pre-commit run --all-files` while researching).
2. `ansible-playbook -i localhost, --syntax-check` with a scratch play that lists the role.
3. Render probe: a throwaway play that loads `defaults/main.yml`, stubs every `devture_*` variable and required input, templates all `templates/*.j2` and `templates/systemd/*.j2` into `/tmp`, then `systemd-analyze verify /tmp/.../*.service`. Inspect rendered env and labels for `"false"`, `True`, and empty values.
4. `tasks/validate_config.yml` fails on missing or null required variables and passes with an example `vars.yml`.
5. `molecule test` when Docker and molecule are available (`ANSIBLE_ALLOW_BROKEN_CONDITIONALS=1` when the driver needs it, after installing the role/collection requirements). When unavailable, ship the scenario and list runtime verification as unproven.

## Report and next step

Report the upstream repository, release tag, and image tag with sources; the collected facts; the files created; gate output; Molecule status; and any unknowns. Then offer to wire the role into the playbook with the [mash-add-component](../mash-add-component/SKILL.md) skill, passing the role repository URL or path and a component name, and wait for the operator's confirmation before creating a component. Stop and ask when the URL is unreachable, the request is out of scope (a playbook or component change, not a role), the license conflicts with the role's purpose, or the service contract cannot be verified; when no verification environment exists, still scaffold the role and scenario and list every unproven item.
