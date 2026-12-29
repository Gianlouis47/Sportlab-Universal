# SportLab Universal — working contract

Use AGENTS.md as the primary operating specification.

This repository is no longer an MLB-only StrikeoutLab project. It is the shared SportLab Universal engine for multiple sports.

- Reuse existing modules instead of recreating formulas.
- Supabase SportLab (`xuebtkafypivqygyqgcv`) is the only active dynamic database. Neon is a read-only archive: never write to it and never delete it without the owner's approval.
- GitHub stores versioned code, methodology, tests, mappings, small reference data and legacy material.
- A screenshot never limits analysis to the displayed pick.
- Preserve temporal cutoffs and distinguish CONFIRMED / PROJECTED / UNAVAILABLE.
- Run the real Monte Carlo engine when describing results as simulation.
- Contradict the first hypothesis before recommending anything.
- Never write secrets to the repository.
