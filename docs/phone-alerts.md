# Phone alerts (ntfy)

Set up 2026-12-02. The worker (`cfb/alerts.py`) and the app (signup requests) push to a private topic on the
public ntfy.sh server. `NTFY_URL` in `.env` is the full topic URL: `https://ntfy.sh/<topic>`.

**The topic name works like a password:** anyone who knows it can read the messages. Keep it out of chat,
screenshots and git. Messages hold only job names, counts and short error texts; `alerts.redact()` strips anything
that looks like a key before sending.

## What you get

- **Job failures:** sent right away. Jobs that have a retry later in the morning (`alerts.RETRIED_JOBS`) push their
  first failure at normal priority, without an alarm.
- **Daily digest at 7:45 AM Mountain** (job `alert_digest`): failures and stuck jobs in the last 24 h, API calls
  left, the newest backup's age and size, picks made from stale predictions. "all OK" when there's nothing to report.
- **New signup requests** waiting for approval on /admin.

## Subscribing a phone

The app wants the server and the topic in **two separate fields**. `NTFY_URL` has both joined together, so
pasting the whole URL into either field fails:

- **Whole URL as the Default server:** the app adds the topic a second time (`…/<topic>/<topic>`) → **404 on Subscribe**.
- **One wrong character in the topic:** ntfy.sh accepts **any** topic name, so the subscription works but listens
  to an empty channel. No error; alerts just never arrive.

Steps:

1. Install **ntfy** (Play Store / App Store; by Philipp Heckel).
2. App **Settings → Default server:** `https://ntfy.sh` (just the server), or leave it blank.
3. In an SSH window on devGray (not in a Claude chat), show the URL as a QR code and scan it with the phone camera:
   ```
   grep -oP '(?<=^NTFY_URL=).*' ~/fb-app/.env | qrencode -t ansiutf8
   ```
   The browser opens ntfy.sh's page for the topic, which **lists recent messages** (kept about 12 h). Seeing them
   there proves the address is right.
4. Copy the topic from the browser's address bar: only the part after `ntfy.sh/` (it starts with `sports-`).
5. In the app: **+** → paste it as **Topic name**, **Use another server** off → **Subscribe**.
6. Android: turn on **Instant delivery** for the topic, and set Settings → Apps → ntfy → Battery → **Unrestricted**.
   iPhone: allow notifications; if you use Focus modes, allow ntfy.

## Testing

Send a test push through the same code the jobs use:
```
docker compose exec -T worker python -c "from cfb import alerts; print(alerts.send('Test', 'Phone alerts work.'))"
```
`True` = ntfy.sh accepted it. If the phone doesn't show it, compare the app's topic with the browser page from step
3. A test that's listed on the page but missing in the app means the app's topic doesn't match.

## Changing the topic

If the topic ever leaks: make a new one (`.env.example` has the command), replace `NTFY_URL` in `.env`, then
`docker compose up -d worker app` so both pick it up, and resubscribe each phone with the steps above.
