-- 0003_snapshot_contacts: what readiness signals need from a downloaded website (ADR-0016): the
-- home page's links to shop pages, and the email addresses and phone numbers on the pages, with
-- the page each was found on. JSON text; NULL for snapshots stored before this migration or
-- without downloaded pages. Not part of the model input or the content hash.
ALTER TABLE page_snapshots ADD COLUMN contacts TEXT;
