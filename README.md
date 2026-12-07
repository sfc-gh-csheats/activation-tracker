# Activation Tracker v2

- `app/` - the Streamlit app (Snowflake App Runtime), reads/writes the shared `AT_` tables.
- `skill/` - the CoCo skill that refreshes the tracker (`SKILL.md` is the entry point, scripts alongside). A copy of `SKILL.md` is at the repo root.

Not an official Snowflake product. Contains no credentials; connections come from the active Snowflake session/connection.
