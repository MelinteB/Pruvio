CREATE TABLE IF NOT EXISTS public.pruvs_pdf_jobs (
 id varchar(32) PRIMARY KEY,
 user_id integer NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
 report_id integer NOT NULL REFERENCES public.pruvs_expense_reports(id) ON DELETE CASCADE,
 revision integer NOT NULL, lang varchar(2) NOT NULL, scans boolean NOT NULL,
 state varchar(12) NOT NULL, attempts integer NOT NULL, created timestamp NOT NULL,
 deadline timestamp NOT NULL, bytes integer NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_pdf_active ON public.pruvs_pdf_jobs(user_id)
 WHERE state IN ('queued','running');
CREATE INDEX IF NOT EXISTS ix_pdf_pick ON public.pruvs_pdf_jobs(state,created);
CREATE INDEX IF NOT EXISTS ix_pdf_user ON public.pruvs_pdf_jobs(user_id,created);
CREATE TABLE IF NOT EXISTS public.pruvs_pdf_parts (
 job_id varchar(32) NOT NULL REFERENCES public.pruvs_pdf_jobs(id) ON DELETE CASCADE,
 seq integer NOT NULL, data bytea NOT NULL, PRIMARY KEY(job_id,seq)
);
