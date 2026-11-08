-- Grant the admin panel to one phone number, and let that number in.
--
--   psql "$DATABASE_URL" -v admin_phone='+380671234567' -f scripts/make-admin.sql
--
-- Two notes that cost time when missed:
--   * psql wants the libpq URL — postgresql://…, not postgresql+asyncpg://…
--   * the number must be exactly as stored: E.164, no spaces, no brackets.
--     "+380 67 123 45 67" matches nothing and the update reports zero rows.
--
-- No migration does this. Which account runs the company is not something a
-- migration is entitled to guess, so somebody says it out loud, once.

\set ON_ERROR_STOP on

-- Adding to the allow-list first: an admin who cannot sign in is not an admin.
-- Harmless when the number is already listed, which it is for anyone who had an
-- account before the gate landed — migration 0024 seeded them all.
INSERT INTO allowed_phones (phone, note)
VALUES (:'admin_phone', 'administrator')
ON CONFLICT (phone) DO NOTHING;

UPDATE users SET is_admin = true WHERE phone = :'admin_phone';

-- The proof, in words rather than a row count. "UPDATE 0" scrolls past; a line
-- that says what to do next does not.
SELECT
  :'admin_phone' AS phone,
  EXISTS (SELECT 1 FROM allowed_phones WHERE phone = :'admin_phone') AS on_the_allow_list,
  COALESCE((SELECT is_admin FROM users WHERE phone = :'admin_phone'), false) AS is_admin,
  CASE
    WHEN NOT EXISTS (SELECT 1 FROM users WHERE phone = :'admin_phone')
      THEN 'no account yet: this number may now sign in — do that, then run this again to grant admin'
    WHEN (SELECT is_admin FROM users WHERE phone = :'admin_phone')
      THEN 'done'
    ELSE 'the update did not take — is the number stored exactly like this?'
  END AS status;
