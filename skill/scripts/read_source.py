"""Read one Gong source body for enrichment without the SQL tool's ~4 KB cell truncation.

Prints to stdout only; never writes the body to disk or to any table.

  python3 read_source.py -c <conn> --account <sfdc_id> --activity <id> --map
      Lists message boundaries (start offset, author line, date line) for an email thread, plus
      LENGTH and SHA2. Use it to find where the messages already applied in a previous version end.
  python3 read_source.py -c <conn> --account <sfdc_id> --activity <id> [--start N] [--end M]
      Prints characters N..M (1-based, inclusive; default whole body) with a coverage footer.
"""
import argparse
import re

from at_common import q, run_sql

BOUNDARY = re.compile(r"(From: [^\n]{0,200}|On [^\n]{5,200} wrote:|-----Original Message-----)")


def fetch(connection, account, activity):
    rows = run_sql(connection, [f"""SELECT RAW_CONTENT, LENGTH(RAW_CONTENT) len, SHA2(RAW_CONTENT,256) fp, ACTIVITY_DATE::STRING d, SUBJECT
FROM SALES.RAVEN.ALL_ENGAGEMENTS_PREPED_VIEW
WHERE ACTIVITY_ID={q(activity)} AND SALESFORCE_ACCOUNT_ID={q(account)}
  AND SALESFORCE_ACCOUNT_ID IN (SELECT account_id FROM TEMP.CSHEATS_SALES_MONITORING.AT_ACCOUNT WHERE tracker_owner=CURRENT_USER())
  AND RAW_CONTENT IS NOT NULL
QUALIFY ROW_NUMBER() OVER (ORDER BY LENGTH(RAW_CONTENT) DESC)=1"""])[0]
    if not rows:
        raise SystemExit("Source not found for an account owned by CURRENT_USER()")
    return rows[0]


def boundaries(body):
    out = []
    for match in BOUNDARY.finditer(body):
        start = match.start() + 1  # 1-based like SUBSTR
        snippet = body[match.start():match.start() + 240].replace("\n", " ")
        date = re.search(r"(Sent|Date):[^\n]{0,60}|\b\w{3}, \d{1,2} \w{3} \d{4}[^\n]{0,20}|\d{1,2} \w{3} \d{4}", snippet)
        out.append({"start": start, "marker": snippet[:120], "date_hint": date.group(0) if date else None})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-c", "--connection", required=True)
    ap.add_argument("--account", required=True)
    ap.add_argument("--activity", required=True)
    ap.add_argument("--map", action="store_true")
    ap.add_argument("--start", type=int, default=1)
    ap.add_argument("--end", type=int)
    a = ap.parse_args()
    row = fetch(a.connection, a.account, a.activity)
    body, length = row["RAW_CONTENT"], int(row["LEN"])
    if len(body) != length:
        raise SystemExit(f"Body length mismatch: got {len(body)} of {length}; do not apply")
    print(f"# activity={a.activity} date={row['D']} length={length} sha2={row['FP']}")
    if a.map:
        for item in boundaries(body):
            print(f"{item['start']:>7}  {item['date_hint'] or '-':<40}  {item['marker']}")
        return
    end = min(a.end if a.end is not None else length, length)
    if a.start < 1 or a.start > end:
        raise SystemExit("Invalid range")
    print(body[a.start - 1:end])
    print(f"\n# chunk start={a.start} length={end - a.start + 1} (covers {a.start}..{end} of {length})")


if __name__ == "__main__":
    main()
