"""Entry point, deployed and locally. Don't edit.

    uv run python launch.py run streamlit_app.py [streamlit options]

Run it with the project's .venv Python: `uv run python` from the project
directory (elsewhere, add `--project <project-dir>`), or `.venv/bin/python` as
app.yml does. Arguments are the `streamlit` CLI's own. Sets the server
defaults and the Snowflake connections, then runs Streamlit from the project
directory.
"""

from __future__ import annotations

import os
import re
import sys


def normalize_sys_path() -> None:
    """Collapse leading `//` in sys.path entries.

    Deployed, `.venv/bin/python` starts with cwd `/`, so site-packages is
    `//.venv/...`. Streamlit's static files then live under a `//` path, which
    Starlette's StaticFiles rejects, so every asset is answered with index.html.
    """
    sys.path[:] = [re.sub(r"^/{2,}", "/", p) for p in sys.path]


normalize_sys_path()  # before importing sar_streamlit or streamlit

from sar_streamlit import environment  # noqa: E402


def main() -> None:
    environment.configure()
    try:
        import streamlit  # noqa: F401 - after configure(), which sets its environment
    except ImportError:
        sys.exit(
            "streamlit is not installed in this Python. Install the dependencies and run with the project's .venv:\n"
            "  uv sync\n"
            "  uv run python launch.py run streamlit_app.py"
        )

    from sar_streamlit import connections

    connections.register()

    # Relative paths (the script, page_icon, .streamlit/config.toml, data files)
    # then resolve against the project, whatever directory this was started from.
    os.chdir(environment.PROJECT_ROOT)

    from streamlit.web import cli

    cli.main(prog_name="streamlit")


if __name__ == "__main__":
    main()
