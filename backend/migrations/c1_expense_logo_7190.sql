-- Optional field. Original reports keep their own frozen company snapshots.
ALTER TABLE IF EXISTS public.pruvs_expense_companies ADD COLUMN IF NOT EXISTS logo_data TEXT;
