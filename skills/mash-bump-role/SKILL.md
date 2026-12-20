---
name: mash-bump-role
description: Bump a MASH playbook pinned role (or image-building role) to a target version or tag, with an upstream defaults/validate_config variable-drift check, wiring updates, changelog and migration notes, and the playbook gates. Invocation `/skill:mash-bump-role <role-or-component> <target-tag>`.
license: AGPL-3.0-or-later
compatibility: ansible-core 2.15.1+; git and gh for tag verification; yamllint, ansible-lint, reuse-tool, molecule for role checks; just, mise, prek and Python with PyYAML and jinja2 for the playbook gates.
metadata:
  repository: https://github.com/mother-of-all-self-hosting/mash-playbook
  sources: mash-playbook@260d4fe8a4ae58cefebec58948e5de55f3b420e4 (components/, bin/optimize.py, docs/developer-documentation.md), ansible-role-echoip, ansible-role-readeck
  version: "3.0.0"
---

# Bump a MASH role version

Bump one pinned role or image-building role to a target tag and prove the playbook still wires variables the new role actually defines. Trailing arguments are `<role-or-component> <target-tag>`: the playbook component directory name (or standalone role repo) and the upstream release tag. A missing argument is a stop: ask the operator. An unresolvable upstream tag is a stop: report the available tags and stop. Playbook-side facts live in [component contract](../mash-ansible-skills/references/component-contract.md), [role repo](../mash-ansible-skills/references/role-repo.md), and [playbook operations](../mash-ansible-skills/references/playbook-operations.md). Creating a component is [mash-add-component](../mash-add-component/SKILL.md); building a role is [mash-build-role-for](../mash-build-role-for/SKILL.md).

## Procedure

1. Read the current pin: `components/<role>/requirements.yml` `version:` in the playbook checkout (or the role repo's latest release tag for a standalone role). Record the old and new tags.
2. Resolve the target tag upstream with `git ls-remote --tags <src>` or `gh release view <tag>`; never invent or abbreviate a tag.
3. For an image-building role (a role with a `Dockerfile` that publishes its own image), update the coupled pins together: `ARG <SVC>_VERSION`/`ARG <SVC>_COMMIT` in the `Dockerfile`, `<svc>_container_image_tag` in `defaults/main.yml`, and the version tables and references in `README.md` and `docs/configuring-<svc>.md`. The publish workflow derives its image tags from the Dockerfile ARGs, so a partial bump publishes an image the role does not consume. The Renovate pattern in `.github/renovate.json` covers this coupling.
4. Fetch both tags of the role and diff the role contract: `git diff <old>..<new> -- defaults/main.yml tasks/validate_config.yml` plus the role's release notes. List every renamed, removed, newly required, or default-changed variable and every new validation failure the role raises.
5. Verify every variable the playbook sets exists in the new role's `defaults/main.yml`: scan `components/<role>/wiring.yml`, every `components/<role>/with/*.yml`, and `components/<role>/component.yml` (`inject` expressions and their referenced variables). Rewrite wiring to the new role variable names; drop variables the role no longer has; add or change `with/<dep>.yml` and database injection only when the real dependency changed. A variable the playbook sets that the role dropped is silently ignored, which is the main reason a bump needs this check.
6. Update `version:` in `components/<role>/requirements.yml`. Update `wiring.yml`, `with/*.yml`, `component.yml`, and `README.md` only for real changes. Regenerate `docs/supported-services.md` through `bin/optimize.py --update-supported-services=docs/supported-services.md` or the hook if `docs` changed; never hand-edit the generated table.
7. Changelog and migration notes: add a `CHANGELOG.md` entry only when an administrator must take manual action (a data migration, a backup, an unhandled inventory change). Skip the entry when the role's `tasks/validate_config.yml` already fails with an actionable error, and never add a routine entry for a harmless bump. When manual action is needed, write the exact sequence (stop/disable commands, files to back up or remove, inventory renames) in the changelog entry and the service page.
8. Run the gates: in the role repo, `yamllint .`, `ansible-lint`, `reuse lint`, and `molecule test` when Docker and molecule are available; in the playbook, `bin/optimize.py --components-path=components --check` (must print `<n> components are valid`), the four component hooks (`check-components`, `update-supported-services`, `check-components-jinja`, `check-components-user-variables`) or `just prek-run-on-all`, and confirm the component count is unchanged.

## Report and stop

Report the old and new version, the upstream diff findings (variable drift), the files changed, each gate's result, and the unproven runtime (role-level rendering is unproven until `just run-tags install-<role>,start` runs on a disposable host). Do not push, tag, or open a pull request unless the operator asks.

Stop and ask on a missing or unresolvable tag, variable drift that cannot be expressed in wiring (the role renamed a playbook-owned interface), an ambiguous migration that the role does not validate, or a failed gate that the bump itself cannot fix.
