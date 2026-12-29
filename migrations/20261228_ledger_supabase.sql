-- El libro de picks pasa a Supabase, donde las tablas pueden quedar expuestas por API.
-- Va despues de 20261227_ledger.sql y 20261227_closing_line.sql.

ALTER TABLE ledger.picks ENABLE ROW LEVEL SECURITY;

ALTER VIEW ledger.performance        SET (security_invoker = true);
ALTER VIEW ledger.calibration        SET (security_invoker = true);
ALTER VIEW ledger.closing_line_value SET (security_invoker = true);
