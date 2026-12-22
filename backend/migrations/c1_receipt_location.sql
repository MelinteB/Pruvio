CREATE TABLE IF NOT EXISTS public.pruvs_receipt_location (
    case_id integer PRIMARY KEY REFERENCES public.cases(id) ON DELETE CASCADE,
    latitude double precision NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude double precision NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    source varchar(8) NOT NULL CHECK (source IN ('device','manual'))
);
