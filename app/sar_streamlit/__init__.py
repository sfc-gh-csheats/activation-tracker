"""Platform glue for Streamlit on the Snowflake App Runtime. Keep as-is.

launch.py applies it before Streamlit starts. Don't import Streamlit here:
this package loads before Streamlit's settings are applied.
"""

from sar_streamlit.environment import is_deployed

__all__ = ["is_deployed"]
