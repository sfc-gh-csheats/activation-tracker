"""Stored results of live SALES.RAVEN / SNOW_CERTIFIED reads (AT_LIVE_CACHE).

The app checks here before running a live read and saves non-empty results, so a page that ran once today
loads from one batched tracker read for every viewer and browser tab. The v2 skill's morning refresh
(scripts/live_cache.py) re-runs each saved query server-side so the cache is warm before anyone opens the app.

Stored value: {"c": [columns in order], "t": {column: "date" | "ts"}, "r": [row objects]}.
Empty results are stored too, so "no usage" doesn't re-query on every load, but an empty read from the app never
replaces stored rows (a viewer who can't see an account must not blank it for others). The owner's morning refresh
re-runs every stored query with the owner's own access and may store a genuine empty result.
"""
import datetime as _dt
import decimal
import hashlib
import json
import math
import threading

import pandas as pd

TABLE = None          # set by the app: TEMP.CSHEATS_SALES_MONITORING.AT_LIVE_CACHE
WRITE_SESSION = None  # set by the app: the tracker Snowpark session (service role)
MAX_AGE_HOURS = 20    # older rows are ignored and re-read live (the refresh warms weekday mornings)
HOME = "_HOME"


def key_for(sql, params):
    return hashlib.sha256((sql + "\x1f" + json.dumps(list(params or []), default=str)).encode()).hexdigest()


def _plain(v):
    if v is None:
        return None
    if isinstance(v, float) and math.isnan(v):
        return None
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, pd.Timestamp):
        return None if pd.isna(v) else v.isoformat()
    if isinstance(v, (_dt.datetime, _dt.date)):
        return v.isoformat()
    if hasattr(v, "item"):  # numpy scalar
        try:
            return _plain(v.item())
        except (ValueError, TypeError):
            pass
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return v


def encode(df):
    """DataFrame -> stored JSON, remembering which columns held dates / timestamps."""
    types = {}
    for c in df.columns:
        s = df[c]
        if pd.api.types.is_datetime64_any_dtype(s):
            types[c] = "ts"
            continue
        if pd.api.types.is_float_dtype(s):
            types[c] = "num"
            continue
        first = next((x for x in s if x is not None and not (isinstance(x, float) and math.isnan(x))), None)
        if isinstance(first, (_dt.datetime, pd.Timestamp)):
            types[c] = "ts"
        elif isinstance(first, _dt.date):
            types[c] = "date"
        elif isinstance(first, decimal.Decimal):
            types[c] = "num"
    rows = [{c: _plain(v) for c, v in zip(df.columns, r)} for r in df.itertuples(index=False, name=None)]
    return json.dumps({"c": list(df.columns), "t": types, "r": rows}, default=str)


def decode(payload):
    obj = json.loads(payload) if isinstance(payload, str) else payload
    cols, types = obj.get("c") or [], obj.get("t") or {}
    rows = obj.get("r") or []
    df = pd.DataFrame.from_records(rows, columns=cols or None) if rows else pd.DataFrame(columns=cols)
    for c, t in types.items():
        if c not in df.columns:
            continue
        if t == "num":
            df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
            continue
        conv = pd.to_datetime(df[c], errors="coerce", utc=False, format="mixed")
        if t == "date":
            df[c] = [None if pd.isna(x) else x.date() for x in conv]
        else:
            df[c] = conv.map(lambda x: None if pd.isna(x) else x.tz_localize(None) if x.tzinfo else x)
    return df


class Cache:
    """Per-run view of one tracker's stored results. `index_fn(owner)` returns the batched rows (cached by the app)."""

    def __init__(self, st, index_fn, frame_fn):
        self.st, self.index_fn, self.frame_fn = st, index_fn, frame_fn

    def owner(self):
        try:
            return self.st.session_state.get("owner") or HOME
        except Exception:
            return HOME

    def get(self, sql, params):
        owner, key = self.owner(), key_for(sql, params)
        fresh = self.st.session_state.setdefault("_lc_new", {})
        if key in fresh and pd.Timestamp.now() - fresh[key][1] < pd.Timedelta(hours=MAX_AGE_HOURS):
            return fresh[key][0].copy()
        idx = self.index_fn(owner)
        row = idx.get(key)
        if row is None:
            return None
        refreshed_at, payload = row
        self._note_asof(owner, refreshed_at)
        self._touch(owner, key)
        return self.frame_fn(key, str(refreshed_at), payload).copy()

    def put(self, sql, params, df):
        if TABLE is None or WRITE_SESSION is None or df is None:
            return  # empty results are stored too (the owner's morning refresh re-runs them with their own access)
        owner, key = self.owner(), key_for(sql, params)
        self.st.session_state.setdefault("_lc_new", {})[key] = (df.copy(), pd.Timestamp.now())
        payload = encode(df)
        threading.Thread(target=_write, args=(owner, key, sql, list(params or []), payload, len(df)), daemon=True).start()

    def _note_asof(self, owner, refreshed_at):
        asof = self.st.session_state.setdefault("_lc_asof", {})
        t = pd.to_datetime(refreshed_at, errors="coerce")
        if pd.notna(t) and (owner not in asof or t < asof[owner]):
            asof[owner] = t

    def _touch(self, owner, key):
        seen = self.st.session_state.setdefault("_lc_touched", set())
        if (owner, key) not in seen:
            seen.add((owner, key))
            self.st.session_state.setdefault("_lc_pending", set()).add((owner, key))

    def flush(self):
        """One UPDATE per run for every stored result first used in this session (keeps them in the morning warm)."""
        pending = self.st.session_state.pop("_lc_pending", None)
        if not pending or TABLE is None or WRITE_SESSION is None:
            return
        by_owner = {}
        for o, k in pending:
            by_owner.setdefault(o, []).append(k)
        for o, keys in by_owner.items():
            threading.Thread(target=_safe, args=(
                f"UPDATE {TABLE} SET last_used_at = CURRENT_TIMESTAMP() WHERE tracker_owner = ? "
                f"AND cache_key IN ({','.join('?' * len(keys))})", [o] + keys), daemon=True).start()


def _safe(sql, params):
    try:
        WRITE_SESSION.sql(sql, params=params).collect()
    except Exception:
        pass  # caching is best effort; the live read already answered the page


def _write(owner, key, sql, params, payload, n):
    _safe(f"""MERGE INTO {TABLE} t
        USING (SELECT ? AS tracker_owner, ? AS cache_key, ? AS sql_text, PARSE_JSON(?) AS params,
                      PARSE_JSON(?) AS result, ? AS row_count, ? AS result_bytes) s
        ON t.tracker_owner = s.tracker_owner AND t.cache_key = s.cache_key
        WHEN MATCHED AND (s.row_count > 0 OR COALESCE(t.row_count, 0) = 0) THEN UPDATE SET result = s.result, row_count = s.row_count, result_bytes = s.result_bytes,
             params = s.params, sql_text = s.sql_text, refreshed_at = CURRENT_TIMESTAMP(), refreshed_by = 'app',
             last_used_at = CURRENT_TIMESTAMP()
        WHEN NOT MATCHED THEN INSERT (tracker_owner, cache_key, sql_text, params, result, row_count, result_bytes,
             refreshed_at, refreshed_by, last_used_at)
             VALUES (s.tracker_owner, s.cache_key, s.sql_text, s.params, s.result, s.row_count, s.result_bytes,
                     CURRENT_TIMESTAMP(), 'app', CURRENT_TIMESTAMP())""",
          [owner, key, sql, json.dumps(params, default=str), payload, n, len(payload)])


def clear(owner):
    """Drop one tracker's stored results so the next page load reads live (the 'Refresh live data' button)."""
    if TABLE is not None and WRITE_SESSION is not None:
        WRITE_SESSION.sql(f"DELETE FROM {TABLE} WHERE tracker_owner = ?", params=[owner]).collect()
