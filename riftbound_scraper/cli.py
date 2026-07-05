import argparse
import json
import sys
from pathlib import Path

from .cities import resolve_city
from .client import RiftboundClient, format_pairing, format_standing
from .export import export_events


def cmd_search(client: RiftboundClient, args: argparse.Namespace) -> None:
    if args.city:
        lat, lon = resolve_city(args.city)
    else:
        lat, lon = args.lat, args.lon
    if lat is None or lon is None:
        print("error: pass --city NAME or both --lat and --lon", file=sys.stderr)
        sys.exit(2)

    events = list(
        client.search_events(latitude=lat, longitude=lon, num_miles=args.radius)
    )
    if args.json:
        print(json.dumps(events, indent=2))
        return

    print(f"Found {len(events)} Riftbound event(s) within {args.radius} miles of ({lat}, {lon}):\n")
    for e in events:
        print(
            f"[{e['id']}] {e['name']}\n"
            f"    when: {e['start_datetime']}  status: {e['event_status']}\n"
            f"    where: {e['full_address']}\n"
        )


def cmd_event(client: RiftboundClient, args: argparse.Namespace) -> None:
    event = client.get_event(args.event_id)
    rounds = client.get_rounds(args.event_id)
    if args.json:
        print(json.dumps({"event": event, "rounds": [r.__dict__ for r in rounds]}, indent=2))
        return
    print(f"{event['name']} ({event['full_address']})")
    print(f"status: {event['event_status']}  registered: {event['registered_user_count']}")
    for r in rounds:
        print(
            f"  round {r.round_number}: {r.status} "
            f"(pairings={r.pairings_status}, standings={r.standings_status}, id={r.id})"
        )


def cmd_pairings(client: RiftboundClient, args: argparse.Namespace) -> None:
    matches = client.get_round_pairings(args.round_id)
    if args.json:
        print(json.dumps(matches, indent=2))
        return
    print(f"Pairings for round {args.round_id} ({len(matches)} matches):\n")
    for m in sorted(matches, key=lambda m: m.get("table_number") or 0):
        print(format_pairing(m))


def cmd_standings(client: RiftboundClient, args: argparse.Namespace) -> None:
    data = client.get_round_standings(args.round_id)
    if args.json:
        print(json.dumps(data, indent=2))
        return
    print(f"Standings after round {data.get('round_number')}:\n")
    for row in data["standings"]:
        print(format_standing(row))


def cmd_report(client: RiftboundClient, args: argparse.Namespace) -> None:
    report = client.get_event_report(args.event_id, round_number=args.round)
    if args.json:
        out = dict(report)
        out["round"] = report["round"].__dict__
        print(json.dumps(out, indent=2))
        return

    event = report["event"]
    round_ = report["round"]
    print(f"{event['name']} ({event['full_address']})")
    print(f"Round {round_.round_number} of event {args.event_id}\n")

    print(f"--- Pairings ({len(report['pairings'])} matches) ---")
    for m in sorted(report["pairings"], key=lambda m: m.get("table_number") or 0):
        print(format_pairing(m))

    print(f"\n--- Standings (after round {report['standings'].get('round_number')}) ---")
    for row in report["standings"]["standings"]:
        print(format_standing(row))


def cmd_export_csv(client: RiftboundClient, args: argparse.Namespace) -> None:
    if args.city:
        lat, lon = resolve_city(args.city)
    else:
        lat, lon = args.lat, args.lon
    if lat is None or lon is None:
        print("error: pass --city NAME or both --lat and --lon", file=sys.stderr)
        sys.exit(2)

    print(f"Searching for events within {args.radius} miles of ({lat}, {lon})...", file=sys.stderr)
    events = list(client.search_events(latitude=lat, longitude=lon, num_miles=args.radius))
    print(f"Found {len(events)} event(s). Fetching pairings and standings...", file=sys.stderr)

    out_dir = Path(args.out_dir)
    pairings_path = out_dir / args.pairings_file
    standings_path = out_dir / args.standings_file
    pairings_count, standings_count = export_events(client, events, pairings_path, standings_path)

    print(
        f"\nWrote {pairings_count} pairing row(s) to {pairings_path}\n"
        f"Wrote {standings_count} standing row(s) to {standings_path}",
        file=sys.stderr,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="riftbound-scraper",
        description="Scrape event, pairings, and standings data from the Riftbound event locator.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_search = sub.add_parser("search", help="Find Riftbound events near a location")
    loc = p_search.add_mutually_exclusive_group(required=True)
    loc.add_argument("--city", help="Known city name, e.g. 'Abu Dhabi' (see cities.py)")
    loc.add_argument("--lat", type=float, help="Latitude (use with --lon)")
    p_search.add_argument("--lon", type=float, help="Longitude (use with --lat)")
    p_search.add_argument("--radius", type=float, default=50, help="Search radius in miles (default 50)")
    p_search.add_argument("--json", action="store_true", help="Print raw JSON")
    p_search.set_defaults(func=cmd_search)

    p_event = sub.add_parser("event", help="Show event detail and its rounds")
    p_event.add_argument("event_id", type=int)
    p_event.add_argument("--json", action="store_true")
    p_event.set_defaults(func=cmd_event)

    p_pairings = sub.add_parser("pairings", help="Show pairings for a specific round")
    p_pairings.add_argument("round_id", type=int, help="Round id (see `event` output)")
    p_pairings.add_argument("--json", action="store_true")
    p_pairings.set_defaults(func=cmd_pairings)

    p_standings = sub.add_parser("standings", help="Show standings for a specific round")
    p_standings.add_argument("round_id", type=int, help="Round id (see `event` output)")
    p_standings.add_argument("--json", action="store_true")
    p_standings.set_defaults(func=cmd_standings)

    p_report = sub.add_parser("report", help="Show pairings + standings for an event in one shot")
    p_report.add_argument("event_id", type=int)
    p_report.add_argument("--round", type=int, default=None, help="Round number (default: latest completed)")
    p_report.add_argument("--json", action="store_true")
    p_report.set_defaults(func=cmd_report)

    p_export = sub.add_parser(
        "export-csv", help="Export pairings + standings for every event near a location to CSV"
    )
    eloc = p_export.add_mutually_exclusive_group(required=True)
    eloc.add_argument("--city", help="Known city name, e.g. 'Abu Dhabi' (see cities.py)")
    eloc.add_argument("--lat", type=float, help="Latitude (use with --lon)")
    p_export.add_argument("--lon", type=float, help="Longitude (use with --lat)")
    p_export.add_argument("--radius", type=float, default=50, help="Search radius in miles (default 50)")
    p_export.add_argument("--out-dir", default=".", help="Directory to write CSV files into (default: current dir)")
    p_export.add_argument("--pairings-file", default="pairings.csv", help="Pairings CSV filename")
    p_export.add_argument("--standings-file", default="standings.csv", help="Standings CSV filename")
    p_export.set_defaults(func=cmd_export_csv)

    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    client = RiftboundClient()
    args.func(client, args)


if __name__ == "__main__":
    main()
