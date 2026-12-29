# Legacy StrikeoutLab material

The original MLB-only StrikeoutLab assets are archived under `legacy/strikeoutlab/`.

Preserved material includes:

- the tested TypeScript strikeout, calibration, backtest and decision logic;
- historical Supabase Edge Functions;
- historical Supabase migrations and schema evolution.

Rules:

- do not add new universal features there;
- migrate useful logic into `sportlab/` with parity tests;
- Supabase SportLab is the only active dynamic database; its `public` tables come from StrikeoutLab;
- Neon is a read-only archive;
- do not re-run the old migrations;
- do not remove legacy assets until their useful behavior has been migrated and validated.
