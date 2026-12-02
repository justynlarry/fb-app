"""Invite links and signup requests (db/init/047_signups.sql).

An admin makes a single-use invite link (7 days); the friend fills in /signup; the request waits until an admin
approves it (the account is created then, with the password they chose) or rejects it (kept on record).
"""

import re
import secrets
from datetime import timedelta

from psycopg.errors import UniqueViolation

from cfb.auth import MIN_PASSWORD_LENGTH, hash_password, hash_token

INVITE_DAYS = 7
USERNAME_PATTERN = r"[A-Za-z0-9._-]{2,40}"      # same rule as cfb/users.py add_user


class SignupError(Exception):
    """A problem the person can fix; the message is shown to them."""


def create_invite(conn, created_by, note):
    """Make a single-use invite.  Returns the token for the link (only its hash is stored)."""
    token = secrets.token_urlsafe(32)
    conn.execute(
        """
        INSERT INTO signup_invites (token_hash, note, created_by, expires_at)
        VALUES (%s, %s, %s, now() + %s)
        """,
        (hash_token(token), note, created_by, timedelta(days=INVITE_DAYS)),
    )
    return token


def open_invite(conn, token):
    """The invite's id if the token is unused and not expired, else None."""
    if not token:
        return None
    row = conn.execute(
        """
        SELECT id FROM signup_invites
        WHERE token_hash = %s AND used_at IS NULL AND expires_at > now()
        """,
        (hash_token(token),),
    ).fetchone()
    return row[0] if row else None


def submit(conn, token, username, password, first_name, last_name, email, ip):
    """Turn a valid invite into a pending request and use up the invite.  Raises SignupError."""
    invite_id = open_invite(conn, token)
    if invite_id is None:
        raise SignupError("This invite link has expired or was already used.  Ask for a new one.")
    username = username.strip()
    if not re.fullmatch(USERNAME_PATTERN, username):
        raise SignupError("Usernames are 2-40 characters:  letters, digits, dot, dash, underscore.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise SignupError(f"Passwords need at least {MIN_PASSWORD_LENGTH} characters.")
    if conn.execute("SELECT 1 FROM users WHERE lower(username) = lower(%s)", (username,)).fetchone():
        raise SignupError("That username is taken.  Pick another.")
    if conn.execute("SELECT 1 FROM users WHERE lower(email) = lower(%s)", (email,)).fetchone():
        raise SignupError("An account already uses that email.")
    try:
        conn.execute(
            """
            INSERT INTO signup_requests (invite_id, username, password_hash, first_name, last_name, email, ip)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (invite_id, username, hash_password(password), first_name, last_name, email, ip),
        )
    except UniqueViolation:
        raise SignupError("That username is already waiting for approval.  Pick another.") from None
    conn.execute("UPDATE signup_invites SET used_at = now() WHERE id = %s", (invite_id,))


def approve(conn, request_id, admin_id):
    """Create the account from a pending request.  Returns the new username.  Raises SignupError."""
    row = conn.execute(
        """
        SELECT username, password_hash, first_name, last_name, email
        FROM signup_requests
        WHERE id = %s AND status = 'pending'
        FOR UPDATE
        """,
        (request_id,),
    ).fetchone()
    if row is None:
        raise SignupError("No pending request with that id (already decided?).")
    try:
        user_id = conn.execute(
            """
            INSERT INTO users (username, password_hash, first_name, last_name, email, must_change_password)
            VALUES (%s, %s, %s, %s, %s, false)      -- they chose this password (the default, true, is for temporary ones)
            RETURNING id
            """,
            row,
        ).fetchone()[0]
    except UniqueViolation:
        raise SignupError(f"{row[0]} or that email now belongs to another account; reject this request.") from None
    conn.execute(
        """
        UPDATE signup_requests
        SET status = 'approved', decided_by = %s, decided_at = now(), user_id = %s
        WHERE id = %s
        """,
        (admin_id, user_id, request_id),
    )
    return row[0]


def reject(conn, request_id, admin_id):
    """Turn a pending request down (the row stays on record). Raises SignupError."""
    changed = conn.execute(
        """
        UPDATE signup_requests
        SET status = 'rejected', decided_by = %s, decided_at = now()
        WHERE id = %s AND status = 'pending'
        """,
        (admin_id, request_id),
    ).rowcount
    if not changed:
        raise SignupError("No pending request with that id (already decided?).")
