-- The perceptual page hash was stored for duplicate detection and never used. On the claims pack it
-- cannot tell bills apart: hospitals share templates, so 14% of unrelated bills look as alike as
-- the two real copies do, some identical. Duplicates are found by what the bill says (0004).

alter table pages drop column dhash;
