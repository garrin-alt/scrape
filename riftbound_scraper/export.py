"""Bulk CSV export of pairings and standings for every round of every event
matching a location search (e.g. all Abu Dhabi store events)."""

from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Any, Iterable

from .client import RiftboundClient

PAIRINGS_FIELDS = [
    "event_id",
    "event_name",
    "event_address",
    "event_start_datetime",
    "round_id",
    "round_number",
    "table_number",
    "match_id",
    "match_status",
    "is_bye",
    "player1_id",
    "player1_name",
    "player1_games_won",
    "player2_id",
    "player2_name",
    "player2_games_won",
    "winner_name",
]

STANDINGS_FIELDS = [
    "event_id",
    "event_name",
    "event_address",
    "event_start_datetime",
    "round_id",
    "round_number",
    "rank",
    "player_id",
    "player_name",
    "record",
    "match_points",
    "opponent_match_win_percentage",
    "game_win_percentage",
    "opponent_game_win_percentage",
]


def _pairing_rows(event: dict[str, Any], round_id: int, round_number: int, matches: list[dict[str, Any]]) -> Iterable[dict[str, Any]]:
    base = {
        "event_id": event["id"],
        "event_name": event["name"],
        "event_address": event.get("full_address"),
        "event_start_datetime": event.get("start_datetime"),
        "round_id": round_id,
        "round_number": round_number,
    }
    for m in matches:
        rels = sorted(m["player_match_relationships"], key=lambda r: r["player_order"])
        p1 = rels[0]["player"] if len(rels) > 0 else None
        p2 = rels[1]["player"] if len(rels) > 1 else None
        winner_id = m.get("winning_player")
        winner_name = None
        if winner_id is not None:
            for r in rels:
                if r["player"]["id"] == winner_id:
                    winner_name = r["player"]["best_identifier"]
        p1_score = p2_score = None
        if winner_id is not None and m.get("status") == "COMPLETE":
            for r in rels:
                score = m.get("games_won_by_winner") if r["player"]["id"] == winner_id else m.get("games_won_by_loser")
                if r is rels[0]:
                    p1_score = score
                elif r is rels[1]:
                    p2_score = score
        yield {
            **base,
            "table_number": m.get("table_number"),
            "match_id": m.get("id"),
            "match_status": m.get("status"),
            "is_bye": m.get("match_is_bye", False),
            "player1_id": p1["id"] if p1 else None,
            "player1_name": p1["best_identifier"] if p1 else None,
            "player1_games_won": p1_score,
            "player2_id": p2["id"] if p2 else None,
            "player2_name": p2["best_identifier"] if p2 else None,
            "player2_games_won": p2_score,
            "winner_name": winner_name,
        }


def _standing_rows(event: dict[str, Any], round_id: int, round_number: int, standings: list[dict[str, Any]]) -> Iterable[dict[str, Any]]:
    base = {
        "event_id": event["id"],
        "event_name": event["name"],
        "event_address": event.get("full_address"),
        "event_start_datetime": event.get("start_datetime"),
        "round_id": round_id,
        "round_number": round_number,
    }
    for row in standings:
        yield {
            **base,
            "rank": row.get("rank"),
            "player_id": row["player"]["id"],
            "player_name": row["player"]["best_identifier"],
            "record": row.get("record"),
            "match_points": row.get("match_points"),
            "opponent_match_win_percentage": row.get("opponent_match_win_percentage"),
            "game_win_percentage": row.get("game_win_percentage"),
            "opponent_game_win_percentage": row.get("opponent_game_win_percentage"),
        }


def export_events(
    client: RiftboundClient,
    events: list[dict[str, Any]],
    pairings_path: Path,
    standings_path: Path,
    log=lambda msg: print(msg, file=sys.stderr),
) -> tuple[int, int]:
    """Fetch pairings/standings for every completed round of every event and
    write them to two CSV files. Returns (pairings_row_count, standings_row_count).
    """
    pairings_path.parent.mkdir(parents=True, exist_ok=True)
    standings_path.parent.mkdir(parents=True, exist_ok=True)

    pairings_count = 0
    standings_count = 0

    with pairings_path.open("w", newline="") as pf, standings_path.open("w", newline="") as sf:
        pairings_writer = csv.DictWriter(pf, fieldnames=PAIRINGS_FIELDS)
        pairings_writer.writeheader()
        standings_writer = csv.DictWriter(sf, fieldnames=STANDINGS_FIELDS)
        standings_writer.writeheader()

        for event in events:
            event_id = event["id"]
            try:
                rounds = client.get_rounds(event_id)
            except Exception as exc:  # noqa: BLE001 - keep exporting other events
                log(f"  ! event {event_id} ({event.get('name')}): failed to load rounds: {exc}")
                continue

            log(f"[{event_id}] {event['name']}: {len(rounds)} round(s)")

            for r in rounds:
                if r.pairings_status == "GENERATED":
                    try:
                        matches = client.get_round_pairings(r.id)
                    except Exception as exc:  # noqa: BLE001
                        log(f"    ! round {r.round_number} pairings failed: {exc}")
                    else:
                        for row in _pairing_rows(event, r.id, r.round_number, matches):
                            pairings_writer.writerow(row)
                            pairings_count += 1

                if r.standings_status == "GENERATED":
                    try:
                        standings_data = client.get_round_standings(r.id)
                    except Exception as exc:  # noqa: BLE001
                        log(f"    ! round {r.round_number} standings failed: {exc}")
                    else:
                        for row in _standing_rows(event, r.id, r.round_number, standings_data.get("standings", [])):
                            standings_writer.writerow(row)
                            standings_count += 1

    return pairings_count, standings_count
