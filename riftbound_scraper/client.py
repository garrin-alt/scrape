"""Client for the public API behind https://locator.riftbound.uvsgames.com/.

The locator site is a Next.js frontend that reads all event, pairings, and
standings data from a separate JSON API at api.riftbound.uvsgames.com. That
API is unauthenticated for read-only endpoints (event search, event detail,
round pairings, round standings) -- the same data any visitor's browser
fetches to render the site. This client just calls those endpoints directly.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterator

import requests

API_BASE = "https://api.riftbound.uvsgames.com"
DEFAULT_GAME_SLUG = "riftbound"
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (compatible; riftbound-scraper/1.0; "
    "+https://locator.riftbound.uvsgames.com/)"
)


class RiftboundAPIError(RuntimeError):
    pass


@dataclass
class TournamentRound:
    id: int
    round_number: int
    status: str
    pairings_status: str
    standings_status: str
    round_type: str
    final_round_in_event: bool


class RiftboundClient:
    def __init__(self, session: requests.Session | None = None, timeout: float = 20.0):
        self.session = session or requests.Session()
        self.session.headers.setdefault("Accept", "application/json")
        self.session.headers.setdefault("User-Agent", DEFAULT_USER_AGENT)
        self.timeout = timeout

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        resp = self.session.get(f"{API_BASE}{path}", params=params, timeout=self.timeout)
        if not resp.ok:
            raise RiftboundAPIError(
                f"GET {path} failed with {resp.status_code}: {resp.text[:300]}"
            )
        return resp.json()

    # ---- Event search -----------------------------------------------

    def search_events(
        self,
        latitude: float,
        longitude: float,
        num_miles: float = 50,
        game_slug: str = DEFAULT_GAME_SLUG,
        page_size: int = 25,
        max_pages: int | None = None,
        extra_params: dict[str, Any] | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Yield events near a coordinate, paging through all results.

        num_miles is a real filter on the API (unlike a free-text "search"
        parameter, which the backend silently ignores).
        """
        params = {
            "game_slug": game_slug,
            "latitude": latitude,
            "longitude": longitude,
            "num_miles": num_miles,
            "page_size": page_size,
            "page": 1,
        }
        if extra_params:
            params.update(extra_params)

        page = 1
        while True:
            params["page"] = page
            data = self._get("/api/v2/events/", params=params)
            yield from data.get("results", [])
            if max_pages is not None and page >= max_pages:
                return
            if not data.get("next_page_number"):
                return
            page = data["next_page_number"]

    # ---- Event detail -------------------------------------------------

    def get_event(self, event_id: int) -> dict[str, Any]:
        return self._get(f"/api/v2/events/{event_id}/")

    def get_rounds(self, event_id: int) -> list[TournamentRound]:
        event = self.get_event(event_id)
        rounds: list[TournamentRound] = []
        for phase in event.get("tournament_phases", []):
            for r in phase.get("rounds", []):
                rounds.append(
                    TournamentRound(
                        id=r["id"],
                        round_number=r["round_number"],
                        status=r["status"],
                        pairings_status=r["pairings_status"],
                        standings_status=r["standings_status"],
                        round_type=r["round_type"],
                        final_round_in_event=r["final_round_in_event"],
                    )
                )
        return rounds

    def get_latest_completed_round(self, event_id: int) -> TournamentRound | None:
        completed = [
            r
            for r in self.get_rounds(event_id)
            if r.pairings_status == "GENERATED" and r.standings_status == "GENERATED"
        ]
        if not completed:
            return None
        return max(completed, key=lambda r: r.round_number)

    # ---- Pairings / standings for a round ------------------------------

    def get_round_pairings(self, round_id: int, page_size: int = 100) -> list[dict[str, Any]]:
        matches: list[dict[str, Any]] = []
        page = 1
        while True:
            data = self._get(
                f"/api/v2/tournament-rounds/{round_id}/matches/paginated/",
                params={"page_size": page_size, "page": page},
            )
            matches.extend(data.get("results", []))
            if not data.get("next_page_number"):
                break
            page = data["next_page_number"]
        return matches

    def get_round_standings(self, round_id: int) -> dict[str, Any]:
        return self._get(f"/api/v2/tournament-rounds/{round_id}/standings/")

    # ---- Convenience ----------------------------------------------------

    def get_event_report(self, event_id: int, round_number: int | None = None) -> dict[str, Any]:
        """Return {event, round, pairings, standings} for one round of an event.

        Defaults to the latest completed round when round_number is omitted.
        """
        event = self.get_event(event_id)
        rounds = self.get_rounds(event_id)
        if round_number is not None:
            matches = [r for r in rounds if r.round_number == round_number]
            if not matches:
                raise RiftboundAPIError(
                    f"Event {event_id} has no round {round_number}. "
                    f"Available rounds: {[r.round_number for r in rounds]}"
                )
            target = matches[0]
        else:
            target = self.get_latest_completed_round(event_id)
            if target is None:
                raise RiftboundAPIError(f"Event {event_id} has no completed rounds yet.")

        pairings = self.get_round_pairings(target.id)
        standings = self.get_round_standings(target.id)
        return {
            "event": event,
            "round": target,
            "pairings": pairings,
            "standings": standings,
        }


def format_pairing(match: dict[str, Any]) -> str:
    rels = sorted(match["player_match_relationships"], key=lambda r: r["player_order"])
    names = [r["player"]["best_identifier"] or "BYE" for r in rels]
    table = match.get("table_number")
    status = match.get("status")
    if match.get("match_is_bye"):
        return f"Table {table}: {names[0]} — BYE"
    if len(names) < 2:
        return f"Table {table}: {names[0]} — (unmatched)"
    winner_id = match.get("winning_player")
    left, right = rels[0], rels[1]
    left_score = match.get("games_won_by_winner") if left["player"]["id"] == winner_id else match.get("games_won_by_loser")
    right_score = match.get("games_won_by_winner") if right["player"]["id"] == winner_id else match.get("games_won_by_loser")
    score = f"{left_score}-{right_score}" if status == "COMPLETE" else status
    return f"Table {table}: {names[0]} vs {names[1]}  [{score}]"


def format_standing(row: dict[str, Any]) -> str:
    name = row["player"]["best_identifier"]
    return (
        f"#{row['rank']:>3}  {name:<30} {row['record']:<10} "
        f"pts={row['match_points']:<3} OMW%={row['opponent_match_win_percentage']:.2f} "
        f"GW%={row['game_win_percentage']:.2f}"
    )
