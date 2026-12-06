-- Locale microbench: same DISTINCT as collate-distinct, forced bytewise "C".
-- Compare wall time / TPS against SCRIPT=collate-distinct on stock Darwin locales.
SELECT COUNT(DISTINCT phrase COLLATE "C") FROM collate_phrases;
