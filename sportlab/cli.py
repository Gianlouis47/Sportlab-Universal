from __future__ import annotations
import argparse, json
from datetime import date
from sportlab.io import load_mlb_game
from sportlab.pipelines.mlb_pregame import analyze_mlb_game
from sportlab.models.threshold_frequency import EventFrequency, estimate_threshold
from sportlab.data.supabase_history import pitcher_strikeout_frequency

def main() -> None:
    parser = argparse.ArgumentParser(prog="sportlab")
    sub = parser.add_subparsers(dest="command", required=True)
    mlb = sub.add_parser("mlb")
    mlb.add_argument("--input", required=True)
    mlb.add_argument("--sims", type=int, default=10_000)
    mlb.add_argument("--seed", type=int, default=20260930)
    api = sub.add_parser("mlb-api", help="2026 postseason MLB Stats API snapshot and exploratory model")
    api.add_argument("--date", help="MLB schedule date, e.g. 2026-10-03")
    api.add_argument("--snapshot", help="load saved snapshot JSON without network calls")
    api.add_argument("--save", help="save a dated input snapshot JSON")
    api.add_argument("--game-id", required=True, type=int)
    api.add_argument("--total-lines", type=float, nargs="+", default=[6.5, 7.0, 8.5])
    api.add_argument("--away-k-lines", type=float, nargs="+", default=[4.5, 5.5, 6.5])
    api.add_argument("--home-k-lines", type=float, nargs="+", default=[4.5, 5.5, 6.5])
    api.add_argument("--away-hit-lines", type=float, nargs="+", default=[])
    api.add_argument("--home-hit-lines", type=float, nargs="+", default=[])
    api.add_argument("--away-pitcher-hits-allowed-lines", type=float, nargs="+", default=[])
    api.add_argument("--home-pitcher-hits-allowed-lines", type=float, nargs="+", default=[])
    api.add_argument("--sims", type=int, default=10_000)
    api.add_argument("--seed", type=int, default=20261002)
    parlay = sub.add_parser("mlb-parlay", help="simulate exact selections from one saved MLB snapshot")
    parlay.add_argument("--snapshot", required=True)
    parlay.add_argument("--ticket", required=True, help="JSON with a selections list")
    parlay.add_argument("--sims", type=int, default=10_000)
    parlay.add_argument("--seed", type=int, default=20261002)
    threshold = sub.add_parser("threshold", help="Exploratory frequency for one precisely defined market")
    threshold.add_argument("--event", required=True, help="Canonical settlement event, period and market")
    threshold.add_argument("--opponent-event", required=True,
                           help="Canonical event opponent allows; must match --event exactly")
    threshold.add_argument("--subject-hits", type=int, required=True)
    threshold.add_argument("--subject-games", type=int, required=True)
    threshold.add_argument("--opponent-allowed-hits", type=int, required=True)
    threshold.add_argument("--opponent-games", type=int, required=True)
    threshold.add_argument("--league-rate", type=float, required=True)
    threshold.add_argument("--prior-games", type=float, default=20.0)
    threshold.add_argument("--sims", type=int, default=10_000)
    threshold.add_argument("--seed", type=int, default=20261008)
    history = sub.add_parser("mlb-k-frequency", help="Read historical MLB pitcher K logs from Supabase")
    history.add_argument("--pitcher", required=True)
    history.add_argument("--opponent", required=True, help="Canonical opponent team code")
    history.add_argument("--as-of", required=True, help="Pregame exclusive cutoff YYYY-MM-DD")
    history.add_argument("--season", required=True, type=int)
    history.add_argument("--line", required=True, type=float, help="Half-integer strikeout line")
    history.add_argument("--prior-games", type=float, default=20.0)
    history.add_argument("--sims", type=int, default=10_000)
    history.add_argument("--seed", type=int, default=20261008)
    args = parser.parse_args()
    if args.command == "mlb":
        game = load_mlb_game(args.input)
        result = analyze_mlb_game(game, simulations=args.sims, seed=args.seed)
        print(json.dumps(result.to_dict(), indent=2, sort_keys=True))
    elif args.command == "mlb-api":
        from pathlib import Path
        from sportlab.data.mlb_stats_api import fetch_snapshot, game_input_from_snapshot
        if not args.snapshot and not args.date:
            parser.error("mlb-api requires --date or --snapshot")
        snapshot = json.loads(Path(args.snapshot).read_text()) if args.snapshot else fetch_snapshot(args.date)
        if args.save:
            Path(args.save).write_text(json.dumps(snapshot, indent=2))
        game = game_input_from_snapshot(snapshot, args.game_id, total_lines=args.total_lines,
                                        away_pitcher_k_lines=args.away_k_lines,
                                        home_pitcher_k_lines=args.home_k_lines,
                                        away_team_hit_lines=args.away_hit_lines,
                                        home_team_hit_lines=args.home_hit_lines,
                                        away_pitcher_hits_allowed_lines=args.away_pitcher_hits_allowed_lines,
                                        home_pitcher_hits_allowed_lines=args.home_pitcher_hits_allowed_lines)
        result = analyze_mlb_game(game, simulations=args.sims, seed=args.seed)
        print(json.dumps({"metadata": game.metadata, "status": "EXPLORATORY_UNCALIBRATED",
                          "result": result.to_dict()}, indent=2, sort_keys=True))
    elif args.command == "mlb-parlay":
        from pathlib import Path
        from sportlab.data.mlb_stats_api import game_input_from_snapshot
        from sportlab.pipelines.mlb_parlay import simulate_mlb_parlay
        snapshot = json.loads(Path(args.snapshot).read_text())
        ticket = json.loads(Path(args.ticket).read_text())
        selections = ticket["selections"]
        event_ids = sorted({x["event_id"] for x in selections})
        games = [game_input_from_snapshot(snapshot, eid) for eid in event_ids]
        print(json.dumps(simulate_mlb_parlay(games, selections, args.sims, args.seed), indent=2, sort_keys=True))
    elif args.command == "threshold":
        result = estimate_threshold(
            EventFrequency(args.subject_hits, args.subject_games, args.event),
            EventFrequency(args.opponent_allowed_hits, args.opponent_games, args.opponent_event),
            args.league_rate, prior_games=args.prior_games, simulations=args.sims, seed=args.seed,
        )
        print(json.dumps(result, indent=2, sort_keys=True))
    elif args.command == "mlb-k-frequency":
        result = pitcher_strikeout_frequency(
            args.pitcher, args.opponent, date.fromisoformat(args.as_of), args.season, args.line,
            prior_games=args.prior_games, simulations=args.sims, seed=args.seed,
        )
        print(json.dumps(result, indent=2, sort_keys=True))

if __name__ == "__main__":
    main()
