-- Rename scripts after select-pages → select-range takeover.
-- The MULTI ladder was select-pages; an older fixed contiguous-64 contrast
-- (readahead ladder sets) already used the name select-range. Move that
-- history to select-contig first, then promote select-pages.
-- select-contig.sql was removed later (redundant with select-range); rows
-- may still be labeled select-contig in results DBs.
-- Safe to re-run.

UPDATE tests
SET script = 'select-contig'
WHERE script = 'select-range';

UPDATE tests
SET script = 'select-range'
WHERE script = 'select-pages';
