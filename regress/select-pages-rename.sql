-- Rename scripts after select-pages → select-range takeover.
-- The MULTI ladder was select-pages; an older contiguous-64 contrast
-- already used the name select-range (ARM/readahead sets). Move that
-- history to select-contig first, then promote select-pages.
-- Safe to re-run.

UPDATE tests
SET script = 'select-contig'
WHERE script = 'select-range';

UPDATE tests
SET script = 'select-range'
WHERE script = 'select-pages';
