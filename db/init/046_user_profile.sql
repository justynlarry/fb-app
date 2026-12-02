-- Each user's name and email.  NULL = not given (the header and home page then show the username).
-- Eamil is private (the user's own account page and admins only); nothing sends emails yet.
ALTER TABLE users
    ADD COLUMN first_name   TEXT,
    ADD COLUMN last_name    TEXT,
    ADD COLUMN email        TEXT;

-- One account per email address, whatever the capitals. NULLs don't count, so any number of accounts can leave it blank.
CREATE UNIQUE INDEX users_email_unique ON users (lower(email));
