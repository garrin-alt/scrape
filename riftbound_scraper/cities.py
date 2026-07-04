# Small built-in lookup for convenience so common cities can be searched by
# name without depending on an external geocoding service (the locator site's
# own Google Places proxy requires a browser session and isn't reliable to
# call directly). Pass --lat/--lon directly for any location not listed here.
KNOWN_CITIES = {
    "abu dhabi": (24.4539, 54.3773),
    "dubai": (25.2048, 55.2708),
    "sharjah": (25.3463, 55.4209),
    "new york": (40.7128, -74.0060),
    "los angeles": (34.0522, -118.2437),
    "chicago": (41.8781, -87.6298),
    "london": (51.5072, -0.1276),
    "paris": (48.8566, 2.3522),
    "tokyo": (35.6762, 139.6503),
    "singapore": (1.3521, 103.8198),
    "sydney": (-33.8688, 151.2093),
    "toronto": (43.6532, -79.3832),
}


def resolve_city(name: str) -> tuple[float, float]:
    key = name.strip().lower()
    if key not in KNOWN_CITIES:
        known = ", ".join(sorted(KNOWN_CITIES))
        raise KeyError(
            f"Unknown city {name!r}. Known cities: {known}. "
            "Use --lat/--lon to search any other location."
        )
    return KNOWN_CITIES[key]
