-- Pages in Hindi (ADR-0017): two models read them, because OCR cannot. A value is stored in English,
-- which is what the rules work on, and beside it stand the words as they are on the page.

alter table pages add column hindi_lines jsonb;    -- the page line by line with its English; else null
alter table line_items add column written text;    -- the charge as it stands there, when not English

alter table extracted_fields drop constraint extracted_fields_method_check;
alter table extracted_fields add constraint extracted_fields_method_check
    check (method in ('ocr', 'llm', 'llm+ocr', 'llm+llm'));
alter table line_items drop constraint line_items_method_check;
alter table line_items add constraint line_items_method_check
    check (method in ('ocr', 'llm', 'llm+ocr', 'llm+llm'));
