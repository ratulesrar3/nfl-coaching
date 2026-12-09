"""Team abbreviations (nflverse style) and their Wikipedia names by season."""

FIRST_SEASON = 1999
LAST_SEASON = 2026

_STATIC = {
    "ARI": "Arizona Cardinals",
    "ATL": "Atlanta Falcons",
    "BAL": "Baltimore Ravens",
    "BUF": "Buffalo Bills",
    "CAR": "Carolina Panthers",
    "CHI": "Chicago Bears",
    "CIN": "Cincinnati Bengals",
    "CLE": "Cleveland Browns",
    "DAL": "Dallas Cowboys",
    "DEN": "Denver Broncos",
    "DET": "Detroit Lions",
    "GB": "Green Bay Packers",
    "HOU": "Houston Texans",
    "IND": "Indianapolis Colts",
    "JAX": "Jacksonville Jaguars",
    "KC": "Kansas City Chiefs",
    "MIA": "Miami Dolphins",
    "MIN": "Minnesota Vikings",
    "NE": "New England Patriots",
    "NO": "New Orleans Saints",
    "NYG": "New York Giants",
    "NYJ": "New York Jets",
    "PHI": "Philadelphia Eagles",
    "PIT": "Pittsburgh Steelers",
    "SEA": "Seattle Seahawks",
    "SF": "San Francisco 49ers",
    "TB": "Tampa Bay Buccaneers",
    "TEN": "Tennessee Titans",
}


def team_name(abbr: str, season: int) -> str | None:
    """Wikipedia team name for a franchise in a season (None if it didn't exist)."""
    if abbr == "HOU" and season < 2002:
        return None
    if abbr == "LV":
        return "Oakland Raiders" if season <= 2019 else "Las Vegas Raiders"
    if abbr == "LAC":
        return "San Diego Chargers" if season <= 2016 else "Los Angeles Chargers"
    if abbr == "LA":
        return "St. Louis Rams" if season <= 2015 else "Los Angeles Rams"
    if abbr == "WAS":
        if season <= 2019:
            return "Washington Redskins"
        if season <= 2021:
            return "Washington Football Team"
        return "Washington Commanders"
    return _STATIC[abbr]


ALL_TEAMS = sorted(list(_STATIC) + ["LV", "LAC", "LA", "WAS"])


def team_seasons(first=FIRST_SEASON, last=LAST_SEASON):
    for season in range(first, last + 1):
        for abbr in ALL_TEAMS:
            name = team_name(abbr, season)
            if name:
                yield abbr, season, f"{season} {name} season"
