"""Process settings the launcher applies before Streamlit is imported.

Standard library only: this runs before Streamlit is imported.
"""

from __future__ import annotations

import logging
import os
from collections.abc import MutableMapping
from pathlib import Path

log = logging.getLogger(__name__)

# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------

# Resolved from this file, not the working directory, which is "/" when deployed.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Present in a deployed service, and in sandboxes such as the Workspaces preview
# that lack some of the service variables below, so it alone doesn't mean deployed.
SERVICE_TOKEN_PATH = Path("/snowflake/session/token")

# --------------------------------------------------------------------------
# Streamlit server settings
# --------------------------------------------------------------------------

# Deployed, the platform injects the port to bind as $PORT; Streamlit does not
# read it itself. Locally $PORT is ignored (it is often left over from other
# tools), so Streamlit's default 8501 applies unless --server.port is passed.
PORT_ENV = "PORT"
STREAMLIT_SERVER_PORT_ENV = "STREAMLIT_SERVER_PORT"
# Used only when deployed without $PORT.
DEPLOYED_DEFAULT_PORT = "8080"

# Applied locally and deployed.
STREAMLIT_DEFAULTS: dict[str, str] = {
    # Off even when Streamlit is not installed in site-packages: in development
    # mode it refuses --server.port.
    "STREAMLIT_GLOBAL_DEVELOPMENT_MODE": "false",
    # Otherwise Streamlit can block on a first-run email prompt.
    "STREAMLIT_SERVER_HEADLESS": "true",
    "STREAMLIT_BROWSER_GATHER_USAGE_STATS": "false",
    # The same log lines as the Streamlit-in-Snowflake runtime, timestamped and
    # without the welcome banner.
    "STREAMLIT_LOGGER_HIDE_WELCOME_MESSAGE": "true",
    "STREAMLIT_LOGGER_MESSAGE_FORMAT": "%(asctime)s %(levelname) -7s %(message)s",
}

# Applied only locally. The demo queries Snowflake as you, so listen on this
# machine only; pass --server.address 0.0.0.0 to reach it from a container or
# another machine.
STREAMLIT_LOCAL_DEFAULTS: dict[str, str] = {
    "STREAMLIT_SERVER_ADDRESS": "127.0.0.1",
}

# Applied only when deployed.
STREAMLIT_DEPLOYED_DEFAULTS: dict[str, str] = {
    # Serverless rewrites the Host header, so Streamlit's same-origin check
    # would reject its own websocket and the UI would never render.
    "STREAMLIT_SERVER_ENABLE_CORS": "false",
    "STREAMLIT_SERVER_ADDRESS": "0.0.0.0",
}

# --------------------------------------------------------------------------
# Owner's-rights connection
# --------------------------------------------------------------------------

# The connector reads its default connection from these when they are set.
SNOWFLAKE_CONNECTIONS_ENV = "SNOWFLAKE_CONNECTIONS"
SNOWFLAKE_DEFAULT_CONNECTION_NAME_ENV = "SNOWFLAKE_DEFAULT_CONNECTION_NAME"
# st.connection("snowflake") connects with the connector's default connection.
OWNERS_RIGHTS_CONNECTION_NAME = "snowflake"

# Otherwise it reads connections.toml from here. A container that provides one
# keeps it as its default connection.
SNOWFLAKE_HOME_ENV = "SNOWFLAKE_HOME"
DEFAULT_SNOWFLAKE_HOME = "~/.snowflake"
CONNECTIONS_FILE_NAME = "connections.toml"

# The same parameters Streamlit's caller's-rights connection uses, so both
# connections differ only in the token.
SERVICE_CONNECTION_FIXED_PARAMS: dict[str, str | bool] = {
    "authenticator": "oauth",
    # OCSP checks do not work in Snowflake containers.
    "ocsp_fail_open": True,
    "client_session_keep_alive": True,
}
# Connection key -> platform-injected variable, used when set. Containers that
# route the connector through a local proxy set protocol and port (for example,
# http and 8082); otherwise the connector uses https on port 443.
SERVICE_CONNECTION_ENV: dict[str, str] = {
    "account": "SNOWFLAKE_ACCOUNT",
    "host": "SNOWFLAKE_HOST",
    "database": "SNOWFLAKE_DATABASE",
    "schema": "SNOWFLAKE_SCHEMA",
    "protocol": "SNOWFLAKE_PROTOCOL",
    "port": "SNOWFLAKE_PORT",
}
# The service connection needs these.
REQUIRED_CONNECTION_ENV: tuple[str, ...] = ("SNOWFLAKE_ACCOUNT", "SNOWFLAKE_HOST")
# A deployed service also sets its database and schema; the Workspaces preview does not.
DEPLOYED_ENV: tuple[str, ...] = (*REQUIRED_CONNECTION_ENV, "SNOWFLAKE_DATABASE", "SNOWFLAKE_SCHEMA")
# The connector re-reads the token file on every connect, so rotation is picked up.
TOKEN_FILE_PATH_PARAM = "token_file_path"

# The connector is chatty at INFO.
CONNECTOR_LOGGER = "snowflake.connector"
CONNECTOR_LOG_LEVEL = logging.WARNING


def has_service_token() -> bool:
    """Whether this process runs in a Snowflake container: a deployed service or a sandbox."""
    return SERVICE_TOKEN_PATH.is_file()


def is_deployed(environ: MutableMapping[str, str] = os.environ) -> bool:
    """Whether this process is running in a deployed service.

    Deployed means the service token file and every variable in DEPLOYED_ENV. A
    sandbox with the token file but not all of them, such as the Workspaces
    preview, is not deployed: it has no signed-in viewer, so both connections use
    the owner's-rights one.
    """
    return has_service_token() and all(environ.get(name) for name in DEPLOYED_ENV)


def apply_streamlit_defaults(environ: MutableMapping[str, str] = os.environ, *, deployed: bool) -> None:
    """Default Streamlit's server settings; anything already set wins.

    Environment variables outrank config.toml, so override with a STREAMLIT_*
    variable or a --flag, not in .streamlit/config.toml. *deployed* selects the
    container settings, which a sandbox's preview needs too.
    """
    for name, value in STREAMLIT_DEFAULTS.items():
        environ.setdefault(name, value)
    if deployed:
        for name, value in STREAMLIT_DEPLOYED_DEFAULTS.items():
            environ.setdefault(name, value)
        environ.setdefault(STREAMLIT_SERVER_PORT_ENV, environ.get(PORT_ENV) or DEPLOYED_DEFAULT_PORT)
    else:
        for name, value in STREAMLIT_LOCAL_DEFAULTS.items():
            environ.setdefault(name, value)


def has_connections_file(environ: MutableMapping[str, str]) -> bool:
    """Whether connections.toml exists where the connector reads it."""
    home = Path(environ.get(SNOWFLAKE_HOME_ENV) or DEFAULT_SNOWFLAKE_HOME).expanduser()
    return (home / CONNECTIONS_FILE_NAME).is_file()


def service_connection_params(environ: MutableMapping[str, str]) -> dict[str, str | bool]:
    """The owner's-rights connection: the shared parameters, each platform variable
    that is set, and the session token file."""
    params: dict[str, str | bool] = dict(SERVICE_CONNECTION_FIXED_PARAMS)
    params.update({key: environ[name] for key, name in SERVICE_CONNECTION_ENV.items() if environ.get(name)})
    params[TOKEN_FILE_PATH_PARAM] = str(SERVICE_TOKEN_PATH)
    return params


def inject_owners_rights_connection(environ: MutableMapping[str, str] = os.environ) -> None:
    """Make the service identity the connector's default connection in a Snowflake container.

    Does nothing locally (your own `snow` connection is used), when
    SNOWFLAKE_CONNECTIONS is already set, or when the container has its own
    connections.toml.
    """
    if not has_service_token() or SNOWFLAKE_CONNECTIONS_ENV in environ or has_connections_file(environ):
        return

    missing = [name for name in REQUIRED_CONNECTION_ENV if not environ.get(name)]
    if missing:
        log.warning(
            "%s not set, so st.connection(%r) uses the default Snowflake connection, not the service's.",
            ", ".join(missing),
            OWNERS_RIGHTS_CONNECTION_NAME,
        )
        return

    try:
        import tomlkit  # installed with streamlit[snowflake]
    except ImportError:
        log.warning(
            "snowflake-connector-python is not installed, so st.connection(%r) is not configured. "
            "Depend on streamlit[snowflake] in pyproject.toml to query Snowflake.",
            OWNERS_RIGHTS_CONNECTION_NAME,
        )
        return

    connection_name = environ.get(SNOWFLAKE_DEFAULT_CONNECTION_NAME_ENV, OWNERS_RIGHTS_CONNECTION_NAME)
    environ[SNOWFLAKE_CONNECTIONS_ENV] = tomlkit.dumps({connection_name: service_connection_params(environ)})
    environ[SNOWFLAKE_DEFAULT_CONNECTION_NAME_ENV] = connection_name


def configure(environ: MutableMapping[str, str] = os.environ) -> None:
    """Apply every process-level setting. Call before importing Streamlit."""
    # Listen on all addresses in any container: a sandbox's preview needs it too.
    apply_streamlit_defaults(environ, deployed=has_service_token())
    inject_owners_rights_connection(environ)
    logging.getLogger(CONNECTOR_LOGGER).setLevel(CONNECTOR_LOG_LEVEL)
