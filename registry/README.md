# registry: platform-maintained Registry content

The company's capabilities and procedures are Registry **Process Kinds**: reusable, versioned standards for work, analogous to skill packages. They are definitions, never executions ([Ontology](../docs/ONTOLOGY.md), [Contracts §14](../docs/CONTRACTS.md#14-process-kind-publication-and-operational-execution)). Two Process Kind types cover them:

| Type | Meaning | Examples |
|---|---|---|
| `capability` | What the company knows how to do | code review, research |
| `procedure` | How the company runs itself | onboarding a person, an agent or an app |

Most Process Kinds are created by the company in its workspace. The platform also maintains a few **system procedures**: the ones its own code carries out. They live here as packages and are installed into a workspace by [*Set up a workspace*](process-kinds/workspace-setup/SKILL.md) (`ops/deploy/bootstrap_access.py`), through the same Registry API the apps use. Nothing is seeded by a migration.

Development and integration automation (CI, deploy, maintenance) is not Registry content; it lives in [`ops/`](../ops/README.md).

## Layout

```
process-kinds/
  templates.json        type templates for capability and procedure
  <key>/SKILL.md        one package per Process Kind
```

## Package format

`SKILL.md` starts with a front matter block of `field: value` lines, followed by the Markdown body:

| Field | Becomes | Rule |
|---|---|---|
| `name` | attribute `key` | stable, lowercase words joined by hyphens, equal to the folder name |
| `title` | entity title | 1–300 characters |
| `type` | entity type | `capability` or `procedure` |
| `version` | attribute `package_version` | `MAJOR.MINOR.PATCH`; raise it on every change |
| `executor` | attribute `executor` (procedures) | what carries the procedure out |
| `description` | first sentence of the notes | one sentence; the body starts with it |

The body becomes the entity's Markdown notes. `python3 ops/deploy/platform_procedures.py check` validates every package. Installed packages get `maintainer: platform` and the tag `system`.

## Ownership

- `maintainer: platform`: the platform updates the entity when the package version changes.
- `maintainer: workspace`: the company has taken the procedure over; the platform never changes it again. Archived entities are also left alone.

Publishing immutable package versions (`process_kind_publish`) and running Processes remain disabled until their activation is approved; installed procedures are current definitions.
