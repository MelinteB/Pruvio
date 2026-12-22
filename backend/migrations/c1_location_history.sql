CREATE TABLE IF NOT EXISTS public.pruvs_location_history (
    id varchar(32) PRIMARY KEY,
    case_id integer NOT NULL REFERENCES public.cases(id) ON DELETE CASCADE,
    actor_id integer NOT NULL,
    changed_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    old_latitude double precision NOT NULL,
    old_longitude double precision NOT NULL,
    old_source varchar(8) NOT NULL,
    new_latitude double precision NOT NULL,
    new_longitude double precision NOT NULL
);
CREATE INDEX IF NOT EXISTS pruvs_location_history_case_idx ON public.pruvs_location_history(case_id);
