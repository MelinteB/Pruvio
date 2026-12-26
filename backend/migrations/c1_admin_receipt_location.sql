-- Only the admin route can set this source. Scan uploads retain their two original choices.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid='public.pruvs_receipt_location'::regclass
               AND conname='pruvs_receipt_location_source_check') THEN
        ALTER TABLE public.pruvs_receipt_location
            DROP CONSTRAINT pruvs_receipt_location_source_check,
            ADD CONSTRAINT receipt_location_source_v2 CHECK (source IN ('device','manual','admin'));
    END IF;
END $$;
