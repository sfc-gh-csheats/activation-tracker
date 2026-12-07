# Snowflake App (Streamlit): rules for this project

Rules that are easy to break when editing this project.

- **Streamlit UI work** (charts, layout, widgets, theming, caching, fragments,
  components): before you write or change any Streamlit code, even a small
  edit, load the `developing-with-streamlit-in-snowflake` skill if your agent
  has it (Cortex Code includes it) and follow its general Streamlit guidance in
  `developing-with-streamlit/SKILL.md`. Don't apply its Streamlit in
  Snowflake runtime and deploy rules (warehouse runtime, `snow streamlit deploy`,
  `snowflake.yml`): this app runs on Snowflake App Runtime, and its scaffold,
  manifest, local run and deploy follow this file, `README.md` and the
  `snowflake-apps` skill. The rules below win where they conflict.
- **`launch.py` is the only entry point**: `uv run python launch.py run streamlit_app.py`
  locally, from the project directory (elsewhere, add `--project <project-dir>` and
  give `launch.py`'s full path), and `.venv/bin/python launch.py run streamlit_app.py`
  deployed and in the Workspaces preview (`app.yml` `run` and `dev`).
  Never replace it with `streamlit run` or `python -m streamlit`. Keep `launch.py`
  and the `sar_streamlit/` package as they are.
- **Serverless only**: Streamlit runs only on serverless compute. `app.yml` is the
  deployment manifest (`version: 2`, `compute_resource: SERVERLESS`); keep both,
  and keep its `install`, `run` and `ignore` entries. Never add a `snowflake.yml`:
  it cannot select serverless. `name`, `database`, `schema` and `query_warehouse`
  in `app.yml` say where it deploys. A project Snowsight Workspaces created has
  them set already: keep them. Otherwise set them before the first deploy from
  `snow app setup --app-name=<app_name> --dry-run` (see "Deploying" in `README.md`).
- **Connections**: use `st.connection("snowflake")` (the service's rights) or
  `st.connection("snowflake-restricted-callers-rights")` (the signed-in user's
  rights; required for row access and masking policies). Create the caller's-rights
  connection at the top of the script, because its token expires within minutes.
  Locally it raises (no caller token): choose with `sar_streamlit.is_deployed()` as
  `streamlit_app.py` does, and never catch the error to fall back to `"snowflake"`.
- **No `st.secrets` when deployed**: `secrets.toml` is in `app.yml`'s `ignore`
  list, so it is never uploaded; keep it there. `ignore` entries match a single
  file or directory name, so never write one with a `/`. Use a Snowflake SECRET
  declared under `secrets:` in `app.yml` and read `/secrets/<name>/<field>`.
- **No free-form SQL**: bind values with `?` and `params=`; never format them into
  SQL or add a SQL text box.
- **Query errors**: connector errors can include SQL and object names. Run queries
  through `show_query()` in `streamlit_app.py`, or log and show a generic message
  the same way. Only errors handled like this are hidden from deployed visitors;
  any other uncaught error, such as one creating a connection, is shown as
  Streamlit displays it.
- **Cache queries**: pass `ttl=` to every `.query()`; without it, results are
  cached until restart. `st.cache_data` is shared by every visitor, so use it only
  for owner's-rights data, never for caller's-rights results: cache those with
  `.query(ttl=...)` on the caller's-rights connection.
- **Dependencies** go in `pyproject.toml`'s `[project] dependencies` (no
  `requirements.txt`), added with `uv add`. The build resolves them fresh with
  `uv sync`; `uv.lock` is not uploaded, so set the bounds you need in
  `pyproject.toml`. Each needs a Linux wheel for the
  runtime's Python: the deployed environment can't compile packages from source.
- **Server settings** come from the launcher's environment defaults, which outrank
  `config.toml`. Keep `[server]` settings out of `.streamlit/config.toml`.
