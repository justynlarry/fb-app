import os
import time

import httpx
from psycopg.types.json import Jsonb

from cfb.db import connect
from cfb.status import record_quota

BASE_URL = "https://api.collegefootballdata.com"
RETRY_STATUS = {502, 503, 504}


def get(endpoint, params, refresh=False):
    """Return CFBD data for endpoint + params.

    Uses the saved copy in api_responses if we have one.  Only calls the API
    (spending 1 of our monthly calls) when it's missing or refresh=True.
    """
    with connect() as conn:
        if not refresh:
            row = conn.execute(
                """
                SELECT body FROM api_responses
                WHERE source = 'cfbd' AND endpoint = %s AND params = %s
                """,
                (endpoint, Jsonb(params)),
            ).fetchone()
            if row is not None:
                return row[0]
        headers = {"Authorization": f"Bearer {os.environ['CFBD_API']}"}
        # Timeouts and CFBD's own server errors (502/503/504: seen at 5 AM on 2026-11-28 and -29) are retried after
        # 30 s and 2 min, so one bad gateway doesn't fail the whole morning update.  4xx errors are never retried.
        waits = (30, 120)
        for attempt in range(len(waits) + 1):
            try:
                resp = httpx.get(BASE_URL + endpoint, params=params, headers=headers, timeout=180)
                if resp.status_code not in RETRY_STATUS or attempt == len(waits):
                    break
                problem = f"HTTP {resp.status_code}"
            except httpx.TimeoutException:
                if attempt == len(waits):
                    raise
                problem = "timeout"
            print(f"CFBD {problem} on {endpoint}, retrying in {waits[attempt]} s")
            time.sleep(waits[attempt])
        resp.raise_for_status()
        body = resp.json()

        conn.execute(
            """
            INSERT INTO api_responses (source, endpoint, params, status, body)
            VALUES ('cfbd', %s, %s, %s, %s)
            ON CONFLICT (source, endpoint, params)
            DO UPDATE SET status = EXCLUDED.status,
                          body = EXCLUDED.body,
                          fetched_at = now()
            """,
            (endpoint, Jsonb(params), resp.status_code, Jsonb(body)),
        )
        print(f"CFBD call used: {endpoint} {params} ({resp.headers.get('x-calllimit-remaining', '?')} left)")
        record_quota("cfbd", resp.headers.get("x-calllimit-remaining"))
        return body
