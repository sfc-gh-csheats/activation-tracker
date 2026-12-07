"""st.connection("snowflake-restricted-callers-rights"): run as the signed-in user.

Streamlit's "snowflake-callers-rights" sends "<service token>.<header token>",
which fails to connect on serverless compute, where the
sf-context-current-user-token header is already a complete token. This
subclass changes exactly one thing: the token is the header value alone.
Everything else is Streamlit's, including raising when the header is missing
(it never falls back to owner's rights). Locally there is no header, so use
st.connection("snowflake") there (see streamlit_app.py).
"""

from __future__ import annotations

from typing import Any

CALLERS_RIGHTS_CONNECTION_NAME = "snowflake-restricted-callers-rights"

# Before 1.55.0, .query() results were cached across connections, so one user's
# caller's-rights rows could be served to another. Do not lower this.
MINIMUM_STREAMLIT_VERSION = "1.55.0"


def _require_supported_streamlit() -> type[Any]:
    """Return Streamlit's caller's-rights class, or exit naming the fix."""
    from importlib.metadata import version

    from packaging.version import Version

    installed = version("streamlit")
    if Version(installed) < Version(MINIMUM_STREAMLIT_VERSION):
        raise SystemExit(
            f"streamlit {installed} is installed; this template needs "
            f"streamlit>={MINIMUM_STREAMLIT_VERSION}. Below that, .query() results "
            "on a caller's-rights connection are shared between users. Reinstall "
            "from pyproject.toml."
        )
    # Streamlit internals we build on; fail at launch rather than at a user's first connect.
    try:
        from streamlit.connections.snowflake_connection import (
            SNOWPARK_USER_TOKEN_HEADER_NAME,  # noqa: F401
            SnowflakeCallersRightsConnection,
        )
    except ImportError as exc:
        raise SystemExit(
            f"streamlit {installed} lacks SnowflakeCallersRightsConnection or its header "
            f"constant; this template is verified against streamlit>={MINIMUM_STREAMLIT_VERSION}."
        ) from exc
    if not callable(getattr(SnowflakeCallersRightsConnection, "_get_connection_params", None)):
        raise SystemExit(
            f"streamlit {installed}: SnowflakeCallersRightsConnection no longer has "
            "_get_connection_params, so the caller's token cannot be replaced; this "
            f"template is verified against streamlit>={MINIMUM_STREAMLIT_VERSION}."
        )
    return SnowflakeCallersRightsConnection


_Base = _require_supported_streamlit()


class SnowflakeRestrictedCallersRightsConnection(_Base):  # type: ignore[misc, valid-type]
    """Streamlit's caller's-rights connection, authenticating with the header alone."""

    @classmethod
    def _get_connection_params(cls) -> dict[str, str | bool]:
        # The parent validates everything and raises when anything (including
        # the header) is missing; only the compounded token is replaced.
        from streamlit import context
        from streamlit.connections.snowflake_connection import SNOWPARK_USER_TOKEN_HEADER_NAME

        params = super()._get_connection_params()
        params["token"] = context.headers[SNOWPARK_USER_TOKEN_HEADER_NAME]
        return params


def register() -> None:
    """Make st.connection("snowflake-restricted-callers-rights") resolve to this class."""
    from streamlit.runtime import connection_factory

    registry = getattr(connection_factory, "_FIRST_PARTY_CONNECTIONS", None)
    if not isinstance(registry, dict):
        raise SystemExit(
            "streamlit.runtime.connection_factory._FIRST_PARTY_CONNECTIONS is missing, so "
            f"st.connection({CALLERS_RIGHTS_CONNECTION_NAME!r}) cannot be registered. "
            f"This template is verified against streamlit>={MINIMUM_STREAMLIT_VERSION}."
        )
    registry[CALLERS_RIGHTS_CONNECTION_NAME] = SnowflakeRestrictedCallersRightsConnection
