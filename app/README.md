# Streamlit Template for Snowflake Apps

A Streamlit app that deploys to Snowflake as an application service. Use it for
data UIs: tables, charts and filters.

> **Streamlit runs only on serverless compute.** The template's `app.yml`
> already selects it (`version: 2`, `compute_resource: SERVERLESS`). See
> [Deploying](#deploying).

## What's included

| File                     | What it provides                                                                                                                                                                                                                 |
| ------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `launch.py`              | The only entry point, deployed and locally: `uv run python launch.py run streamlit_app.py` (deployed, `.venv/bin/python launch.py …`). Handles integration with Snowflake infrastructure, then hands off to the `streamlit` CLI. |
| `sar_streamlit/`         | Integration with Snowflake infrastructure, used by `launch.py`: server settings and both Snowflake connections.                                                                                                                  |
| `streamlit_app.py`       | The app: a demo of both access modes and a cached, bound-parameter query. Replace the demo, keep the two `st.connection` lines.                                                                                                  |
| `.streamlit/config.toml` | The default Snowflake theme. Edit freely.                                                                                                                                                                                        |
| `app.yml`                | The deployment manifest (`version: 2`): serverless compute, label, description, icon, install phase, run and preview (`dev`) commands, upload `ignore` list, and where it deploys.                                               |
| `pyproject.toml`         | The dependencies: `streamlit[snowflake]`, which brings the Snowflake connector and Snowpark, with a major-version upper bound.                                                                                                   |
| `icon.svg`               | Placeholder icon (the Streamlit logo), used by `page_icon` and `app.yml`'s `icon:`. **Replace it.**                                                                                                                              |
| `check_local.py`         | Checks a running app, including a blank page that a 200 on `/` doesn't reveal.                                                                                                                                                   |

**Keep `launch.py` and `sar_streamlit/` as-is**, and never start the app with
bare `streamlit run` or `python -m streamlit`: that skips the Snowflake integration.

## Implementing your app

Query Snowflake with stock Streamlit connections:

```python
from sar_streamlit import is_deployed

owners = st.connection("snowflake")  # owner's rights
callers = st.connection(  # caller's rights
    "snowflake-restricted-callers-rights" if is_deployed() else "snowflake"
)

df = owners.query("SELECT * FROM DB.SCHEMA.ORDERS WHERE REGION = ? LIMIT 1000", params=[region], ttl=300)
```

`.query()` returns a pandas DataFrame, binds `?` placeholders through `params=`
(never format values into SQL), and caches the result. **Always pass `ttl=`**:
without it results are cached until restart. `ttl=0` disables caching.

Replace `icon.svg` with an app-specific SVG and point both
`st.set_page_config(page_icon=...)` and `app.yml`'s `icon:` at it. The file must
start with `<svg` or `<?xml` (no leading comment), or Streamlit won't use it.
Set `label` and `description` in `app.yml` to the app's name and purpose.

`launch.py` runs the app from the project directory, so relative paths in the
app (the script, `page_icon`, `.streamlit/config.toml`, data files) resolve
against the project. `uv run` finds the project's `.venv` from your current
directory, so run the commands here from the project directory; from anywhere
else, name the project:
`uv run --project <project-dir> python <project-dir>/launch.py run streamlit_app.py`.

## Owner's rights vs caller's rights

| Connection                                             | Runs as                                                | Use for                                           |
| ------------------------------------------------------ | ------------------------------------------------------ | ------------------------------------------------- |
| `st.connection("snowflake")`                           | The service identity, the same for every visitor       | Reference data and aggregates. The default.       |
| `st.connection("snowflake-restricted-callers-rights")` | The signed-in user, one connection per browser session | Anything under a **row access or masking policy** |

Under owner's rights, policies evaluate against the service, so every visitor
sees the service's view of the data.

- **Create the caller's-rights connection at the top of the script.** It uses a
  token captured when the page opens, which expires within minutes; one created
  later (behind a button or tab) fails to authenticate. Reloading the page gets a
  fresh token.
- **Never catch its errors and fall back to owner's rights.** Deployed, a missing
  caller token raises on purpose: falling back would run the query as the service
  and evaluate policies against the wrong identity.
- **It raises locally**, where there is no caller token. Pick the connection with
  `is_deployed()` as above; locally both names use your default Snowflake
  connection. `is_deployed()` is true only in a deployed service: the service
  token file plus `SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_HOST`, `SNOWFLAKE_DATABASE`
  and `SNOWFLAKE_SCHEMA`. A sandbox with only some of them, such as the
  Snowsight Workspaces preview, is not deployed: both names use the app owner's
  connection. That is the sandbox's own `connections.toml` if it has one, and
  otherwise one built from `SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_HOST` and the
  session token.
- **Don't show raw query errors to visitors.** Connector errors can include SQL
  and object names. `show_query()` in `streamlit_app.py` logs a failed query and,
  deployed, shows a generic message; use it or do the same. Only errors handled
  this way are hidden: any other uncaught error, such as one creating a
  connection, is shown as Streamlit displays it.

`sar_streamlit/connections.py` subclasses Streamlit's `snowflake-callers-rights`
connection and changes one thing: the token is the `sf-context-current-user-token`
header alone, which is what serverless compute needs.

## The Snowflake theme

`.streamlit/config.toml` holds the default theme, as plain Streamlit config. Edit
it, or replace it with your own `config.toml`. Fonts fall back to system fonts
(Inter and Fira Mono aren't bundled). Keep `[server]` settings out of it: the
launcher's environment variables override them.

## Deploying

`app.yml` is a complete `version: 2` manifest, including where the app deploys:
`name`, `database`, `schema`, `query_warehouse` and any `build_eai`.

In a project Snowsight Workspaces created, Workspaces filled these in from your
account's defaults. Deploy with the **Deploy** button in Workspaces, or with
`snow app deploy` from a checkout of the project.

Created from this template anywhere else, the four fields are commented out.
Before the first deploy, look up your account's values:

```bash
snow app deploy --help                           # must list --target; else upgrade the CLI
snow app setup --app-name=<app_name> --dry-run   # prints database, schema, warehouse and any build_eai
```

The dry run writes nothing; without `--dry-run`, setup also writes nothing here,
because it never overwrites an existing `app.yml`. Uncomment the four fields in
`app.yml` and set them: `name` is the app name in upper case (`SALES_DASHBOARD`),
and `query_warehouse` is the `warehouse` value. If the dry run printed a
`build_eai`, add `build_eai: <name>` too. Keep the other keys, then deploy:

```bash
snow app deploy
```

Until the four fields are set, the deploy fails with `Missing required field(s)
in the app.yml baseline`. `compute_resource` is fixed when the service is first
created.

Dependencies are the `[project] dependencies` in `pyproject.toml` (add them
with `uv add <package>`). The build runs `uv sync --no-dev`, which resolves them
and installs them into `.venv`. A local `uv.lock` is not uploaded: each build
resolves fresh within the bounds in `pyproject.toml`, so give each dependency
the bounds you need. The deployed environment can't compile
packages from source, so every dependency needs a Linux wheel for the runtime's
Python; prefer binary variants such as `psycopg2-binary`.

## Local development

From the project directory:

```bash
uv sync
uv run python launch.py run streamlit_app.py --server.port 8000
```

Install [`uv`](https://docs.astral.sh/uv/) first. `uv sync` creates `.venv` with
the dependencies, and `uv run` starts the launcher with it. If uv picks a Python
too new to have wheels for a dependency, pin one with `uv python pin 3.13`.
Locally there is no service token, so
`"snowflake"` uses your default Snowflake connection (the `snow` CLI's
`~/.snowflake/connections.toml`); set
`SNOWFLAKE_DEFAULT_CONNECTION_NAME` to pick another. Locally the app listens on
`127.0.0.1` only. Pass `--server.address 0.0.0.0` only if you must reach it from
a container or another machine: the app queries Snowflake as you.

### Check the app locally

With the app running:

```bash
python check_local.py --port 8000
```

It verifies that `/` returns 200, `/_stcore/health` returns `ok`, and the
frontend bundle is served as JavaScript (`text/html` means a blank page). Then
open the page and check the server output for a `Traceback`: connection and
query errors only appear once the script runs.
