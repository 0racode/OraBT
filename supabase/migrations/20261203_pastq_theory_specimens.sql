-- Practical papers give the school a list of specimens (A, B, C ...) that the teacher sets out for the candidates. Showing that list
-- with the question is how WAEC presents the paper, so it is stored here (one text block per question, shared by the paper).
-- answer_image: figures that belong to the marking scheme; the app shows them only after the student taps "Show answer".
alter table public.pastq_theory add column if not exists specimens text not null default '';
alter table public.pastq_theory add column if not exists answer_image text not null default '';
