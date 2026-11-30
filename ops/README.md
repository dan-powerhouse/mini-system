> [!IMPORTANT]
> **Congelado.** Os scripts de deploy daqui não devem mais ser executados contra produção. Os scripts atuais do mini-ID estão no repo mini-iD. A versão atual mora em **[dan-powerhouse/mini-iD](https://github.com/dan-powerhouse/mini-iD)**. Não faça deploy daqui: veja o aviso no [README da raiz](/README.md).

# ops: development and integration automation

Everything that builds, checks, deploys and maintains the mini system lives here, next to the GitHub workflows in [`.github/workflows`](../.github/workflows). None of it is Registry data: these scripts manage the platform's own infrastructure, so they are never registered as Process Kinds or exposed as MCP tools. The company's own capabilities and procedures, including the platform-maintained ones, are Registry Process Kinds; see [`registry/`](../registry/README.md).

| Folder | Contents | Run by |
|---|---|---|
| [`ci/`](ci/) | Local provisioning, migration history check, Edge checks, application acceptance runner | `db.yml`, `edge.yml`, developers |
| [`deploy/`](deploy/) | `deploy.sh` (the one deploy script, local and CI), `go-live.sh` (one-time setup), `bootstrap_access.py` (owner workspace, platform procedures and MCP access), and the Python helpers they call | `deploy.yml`, the owner |
| [`deploy/config/`](deploy/config/) | Public production settings and the OAuth app list, read as data | `deploy.sh` |
| [`deploy/lib/`](deploy/lib/) | Tool checks and installation for a new computer | `deploy.sh`, `go-live.sh` |
| [`maintenance/`](maintenance/) | Application maintenance mode | operators, see [Recovery](../docs/RECOVERY.md) |
| [`tests/`](tests/) | Unit tests of the scripts above | `db.yml` (`python3 -m unittest discover -s ops/tests`) |

Rules:

- Secrets are never committed, printed or passed on a command line; see [Deploy](../docs/DEPLOY.md#settings-and-secrets).
- Scripts run from the repository root and resolve paths from their own location, so they work from any directory.
- Nothing here resets, seeds or otherwise destroys a hosted database.
