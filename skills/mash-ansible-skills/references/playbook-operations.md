# Playbook operations

How to run the playbook, what each tag and recipe actually does, and how restart decisions are made. Read this before running anything against a host, and when a change appears to have no effect. Back to [the skill](../SKILL.md).

## Tags

Tags are declared by the roles, not by the generated `setup.yml` entries, so a role that tags nothing is invisible to every recipe.

| Tag | Effect |
| --- | --- |
| `setup-all` | all setup tasks, installation and uninstallation, for all components; never starts or restarts services |
| `install-all` | like `setup-all`, but skips uninstallation |
| `setup-<svc>` | the same for one role only; no start |
| `install-<svc>` | like `setup-<svc>`, but skips uninstallation |
| `start` | starts all managed services and enables them for the future |
| `stop` | stops all managed services |
| `start-all`, `stop-all` | the recipe-level spelling of `start` / `stop` |
| `start-group`, `stop-group` | act on one service group, passed as `--extra-vars=group=<name>` |

`start` and `stop` are equivalent to `start-all` and `stop-all`. Group tags are what make `just install-service <svc>` touch only that service's units; the group names come from the `groups:` list of each service's `systemd_service_manager` entry.

`setup-*` and `install-*` never start anything, which is why the standard recipes append `start` themselves, and why a database import can run before services come up. Running a single component's setup tasks is documented as not recommended: components depend on each other, and `setup-miniflux` alone does not create its database.

## just recipes

| Recipe | Expands to | Used for |
| --- | --- | --- |
| `just roles` | `_prepare-files`, then `_install-roles` | regenerate artifacts and install role pins |
| `just roles --force` | same, replacing locally modified roles | reset a role that was edited in `roles/galaxy/` |
| `just install-all` | `--tags=install-all,start` | normal install and update |
| `just setup-all` | `--tags=setup-all,start` | full reconcile, including removals |
| `just install-service <svc>` | `--tags=install-<svc>,start-group --extra-vars=group=<svc>` | one service, conditional restart |
| `just setup-service <svc>` | `--tags=setup-<svc>,start-group --extra-vars=group=<svc>` | one service, unconditional restart |
| `just list-services-all` | `_optimize-files --all-components --list-services` | every service name and description |
| `just list-services-own` | `_optimize-files --list-services` | the services in use by the inventory |
| `just list-tags` | `_prepare-files`, `_install-roles`, then `ansible-playbook --list-tags` over `setup.yml` | the tags of the services in use |
| `just run <args>` | `_prepare-files`, `_install-roles`, then `ansible-playbook -i <inventory> setup.yml <args>` | low-level playbook invocation (also integrates `etkepass` when installed) |
| `just run-tags <tags>` | `--tags=<tags>` plus any extra arguments | raw tag runs; adds no `start` |
| `just start-all`, `just stop-all` | `--tags=start-all` / `stop-all` | all services |
| `just start-group <group>`, `just stop-group <group>` | `--tags=start-group` with `group=<group>` | one service group |
| `just optimize-enable`, `just optimize-disable` | toggles `run/optimization-disabled` | include only components in use, or all of them |
| `just prek <args>` | `mise exec -- prek <args>` | pass arbitrary arguments to prek |
| `just prek-run-on-staged`, `just prek-run-on-all` | `mise exec -- prek run [--all-files]` | the lint and validation gates |
| `just prek-install-git-pre-commit-hook` | `prek install`, then points the generated hook at mise's shim | install the git hook once per clone |
| `just mise <args>` | mise with the project-local data directory | inspect or install tool versions |
| `just versions`, `just opml` | regenerate `VERSIONS.md`, `releases.opml` | release housekeeping |
| `just add-inventory-host <host> <address>` | `bin/add-inventory-host.sh` | create or extend the inventory |
| `just update` | `git pull --ff-only`, roles, versions; `-u` also re-pins | update the playbook |
| `just update-playbook-only` | `git pull --ff-only` | move the checkout without touching roles |

The name `just list-services-all` prints is both the `install-<svc>` tag suffix and the group `just install-service` passes.

Two traps:

- Recipe `install-all` is not tag `install-all`. The recipe appends `start`; the tag does not.
- `just run-tags` does not add `start`. A run of `just run-tags install-miniflux` installs and stops there.

`just run` and every recipe that reaches it regenerate the artifacts and install roles first, so editing `vars.yml` and running a recipe is enough; `just roles` beforehand is optional.

## Conditional restart

| Command | Tags added | Restart behaviour |
| --- | --- | --- |
| `just install-all` | `install-all,start` | conditional |
| `just install-service <svc>` | `install-<svc>,start-group` | conditional, within the service's group |
| `just setup-all` | `setup-all,start` | unconditional: every targeted service restarts |
| `just setup-service <svc>` | `setup-<svc>,start-group` | unconditional, within the group |
| `just start-all` | `start-all` | unconditional |
| `just start-group <group>` | `start-group` | unconditional, within the group |

For raw `ansible-playbook` or `just run-tags` runs, conditional restart applies only when the tags include an `install-*` tag and no `setup-*` tag. Anything else that starts or restarts does it unconditionally.

Conditional restart reads each service's `restart_necessary` flag, which the role computes during install. The behaviour is controlled by `devture_systemd_service_manager_conditional_restart_enabled`, which can be overridden per run, e.g. `just install-all --extra-vars='devture_systemd_service_manager_conditional_restart_enabled=false'`.

## Optimization

The playbook runs only the components in use, which is decided per component by whether the inventory sets a variable whose name starts with its `activation_prefix`.

- Only variables in `host_vars/` and `group_vars/` count. Variables set inline in the hosts file or passed with `--extra-vars` do not activate a component, even though `--extra-vars` has the highest Ansible runtime precedence.
- Precedence order from lowest to highest: role `defaults/main.yml` (`<svc>_enabled: true`) → playbook generated `group_vars/mash_servers/` (`<svc>_enabled: false` + wiring) → inventory `host_vars/` / `group_vars/` (operator overrides + activation) → `--extra-vars`.
- The inventory is `inventory/hosts` unless `ANSIBLE_INVENTORY` points elsewhere. Before any inventory with variable files exists, all components are included.
- `just optimize-disable` includes everything, which is the way to see a component whose activation is unclear; `just optimize-enable` returns to the inventory-driven selection.

## Ansible environment and SSH

- Minimum `ansible-core` is `2.15.1` (required by the Docker role); `2.19+` is recommended so disabled `inject` entries are not eagerly evaluated and broken non-boolean conditionals fail loudly.
- On `ansible-core` 2.21+, forked workers call `setsid()` and lose `/dev/tty`, so SSH cannot prompt for unknown host keys or key passphrases (`Host key verification failed` or `Data could not be sent to remote host`). Confirm the host key once with plain `ssh` into `known_hosts`, and load passphrase-protected keys into `ssh-agent` (`ssh-add`) before running the playbook.
- When running Ansible via the official `ghcr.io/devture/ansible` Docker image on the server itself, pass `--connection=community.docker.nsenter` (or set `ansible_connection=community.docker.nsenter` in `inventory/hosts`) and run `git config --global --add safe.directory /work` inside the container to avoid ownership errors.

## Developing a role against the playbook

1. Clone the role repository somewhere durable.
2. Symlink it into the playbook: `ln -s /path/to/ansible-role-<svc> roles/galaxy/<svc>`.
3. Add or keep the component that pins it, then run the tags for that service.

The playbook never replaces, updates or deletes a role that is a symlink or contains a `.git` directory, so the symlink survives every run. A role edited in place under `roles/galaxy/` is kept as well, with a warning.

`run/` holds state the playbook needs between runs (optimization flag, checksums of installed roles). `var/` holds disposable tool data (mise, prek, test scratch). Deleting `var/` is safe; deleting `run/` changes behaviour.

## Verifying a component without running Ansible

`bin/optimize.py` validates and renders a component from a scratch inventory with no host contact. Use a pinned checkout and an interpreter that has PyYAML (`uv run --no-project --with pyyaml` or any venv with `ansible-core`); the system `python3` often lacks PyYAML.

1. Check out the pinned playbook commit and create a scratch inventory (`host_vars/<host>/vars.yml`) holding `mash_playbook_generic_secret_key`, the parent components enabled (`postgres_enabled: true`, `mash_playbook_reverse_proxy_type: traefik`), and `<name>_enabled: true`. Activate parent components through real playbook variables (`mash_playbook_reverse_proxy_type`, `nextcloud_hostname`, ...).
2. Validate: `bin/optimize.py --components-path=components --inventory-path <scratch> --check` prints `<n> components are valid` and exits 0. Missing `description`, an unknown key, or an unknown file fails here.
3. Generate: `bin/optimize.py --components-path=components --inventory-path <scratch> --playbook-path <playbook> --dst-requirements-yml-path <out>/requirements.yml --dst-setup-yml-path <out>/setup.yml --dst-group-vars-path <out>/group_vars/mash_servers`.
4. Assert the outputs: root `requirements.yml` carries the single pin's `src`, `version`, and `name` (the role name matches the component directory); `setup.yml` runs `galaxy/<name>` at its priority (name-sorted among peers at 1000); `group_vars/mash_servers/<name>/wiring.yml` and each applicable `with/<dep>.yml` exist with the expected content; the provider's `group_vars/mash_servers/<provider>/injected.yml` holds the injected entries plus the filtered `<into>` variable. The generator writes `injected.yml` for every component that declares `accepts` — the raw list under `mash_playbook_injected_<into>` (each `when` defaulted to `True`) and `<into>` as that list filtered by `selectattr('when')` with `when` stripped.
5. Component file details: `requirements.yml` holds `src`, `version`, `name`; `component.yml` carries `activation_prefix` (`<name>_` for a service, `''` for always in use), and `requirements.yml` never carries `activation_prefix`. Comments in `wiring.yml` and `with/*.yml` survive into the generated files because they are copied verbatim, and a leading `---` is optional.
6. Prove activation negatively: remove only the `<prefix>*` variables from the scratch inventory (keep parent-component variables), regenerate into a second output directory, and assert `<name>` appears in none of the generated files (`requirements.yml`, `setup.yml`, `group_vars/mash_servers/`). This proves `activation_prefix` works without disabling the parent components.
7. Render optional-dependency expressions with `jinja2.StrictUndefined` for all dependencies shared, an external database, and a dedicated cache; Jinja `and` short-circuits, so disabled-component variables must stay defined or defaulted. A shared Postgres still contributes its network — the empty-network case applies only to an external database.
8. Note the inventory caveats: a component under `inventory/components/<name>/` uses the same closed set and schema, must not collide with any playbook component name, and never appears in `docs/supported-services.md`; only playbook-owned components are listed there. Treat `activation_prefix` mentions in docs as legitimate and prove acceptance by running `bin/optimize.py`. The verifier proves schema acceptance and rendering only; it does not run Ansible. The wiring procedure is the [mash-add-component](../../mash-add-component/SKILL.md) skill.

## Playbook-level tests

`tests/optimize/` copies the real `justfile`, `bin/optimize.py` and the real components into a scratch tree and exercises `bin/optimize.py` through the actual recipes — including negative fixtures that must fail — so it doubles as a check that every shipped component is valid. `tests/install_roles/` covers `bin/install-roles.py`, and `tests/ansible_python/` covers `bin/ansible-python.sh`.

They are `unittest` scripts executed directly, not pytest suites, and they need `just` on `PATH`. Each runs from its own hook, and only when the matching paths change.

## Migration and removals

- `CHANGELOG.md` carries removals, shared playbook behaviour changes, and anything an administrator must do by hand. Routine service additions and role bumps do not belong there.
- A role that renames or removes configuration can add its own migration error in `tasks/validate_config.yml`; that is the preferred path, because the error reaches the user who is affected.
- When documentation moves, links move with it. The refactor that put service pages into the components also updated `CHANGELOG.md`, `docs/**`, and the migration messages in `roles/mash/playbook_migration/tasks/validate_config.yml`.
- A migrated service's playbook-side messages live in `roles/mash/playbook_migration/`, not in the component.

## Running alongside MDAD

MASH is designed to run beside `matrix-docker-ansible-deploy` on the same host, not to be merged into it. The documented path is to retrieve the MASH playbook separately, point it at the same server, and share the existing reverse proxy through `mash_playbook_reverse_proxyable_services_additional_network`. Variables tailored to that setup live in `examples/mash-for-matrix-docker-ansible-deploy-users/`.

Both playbooks use the same base roles, so Docker and Traefik should be installed by only one of them. Merging MASH roles into MDAD is technically possible and explicitly not recommended.