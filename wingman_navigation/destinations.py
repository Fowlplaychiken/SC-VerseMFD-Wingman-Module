"""Open a pilot's own VerseGuide links. Never scrape or submit a route."""
import re

# These pages are body indexes, not individual landing locations.
_INDEX = {
    "hurston": "STANTON/I", "lorville": "STANTON/I",
    "crusader": "STANTON/II", "orison": "STANTON/II",
    "arccorp": "STANTON/III", "arc corp": "STANTON/III",
    "area 18": "STANTON/III", "area eighteen": "STANTON/III",
    "microtech": "STANTON/IV", "micro tech": "STANTON/IV",
    "new babbage": "STANTON/IV", "port tressler": "STANTON/IV",
    "terminus": "PYRO/VI", "ruin station": "PYRO/VI",
    "nyx": "NYX", "delamar": "NYX", "levski": "NYX",
    "stanton": "STANTON", "pyro": "PYRO",
    "nyx 1": "NYX/I", "nyx i": "NYX/I", "nyx one": "NYX/I",
}
_ROOT = "https://verseguide.com/location/"
# The site publishes body links as well as #poi|... links. Only pass on links
# from settings. No arbitrary schemes, parameters, alternate hosts or scripts.
_LOCATION = re.compile(
    r"https://verseguide\.com/location/[A-Z][A-Z0-9_-]{0,31}"
    r"(?:/[A-Za-z0-9][A-Za-z0-9_-]{0,50}(?:\.[A-Za-z0-9_-]{1,32})?){0,3}"
    r"/?(?:#(?:globe|poi(?:\||%7[Cc])[A-Za-z0-9_-]{1,256}))?"
)
_LABEL = re.compile(r"[a-z0-9]+(?:[ '-][a-z0-9]+){0,8}")
_RISK = re.compile(
    r"\b(?:then|or|and|if|unless|except|please|not|don'?t|never|instead|after|before|"
    r"without|cancel|ignore|rather|when|but|until|stop|mission|missions|followed by|"
    r"no|wait|i mean|scratch that|actually|correction|sorry|nevermind|hang on|hold on|"
    r"forget|disregard|except|abort|maybe|unless|not now|in case|also)\b"
)


def destination(text: str) -> str | None:
    match = re.fullmatch(
        r"(?:(?:open|find|look up|show me) (.+) (?:in|on) verseguide|"
        r"verseguide (?:find|open|look up) (.+)|"
        r"open (?:my )?verseguide bookmark (.+)|"
        r"set (?:my |the )?(?:verseguide |versemfd )?gps to (.+?) (?:on|in|with) (?:versemfd|verseguide)|"
        r"set (?:my |the )?(?:verseguide |versemfd )?gps to (.+)|"
        r"(?:navigate|get directions|plot a route) to (.+?) (?:on|in|with) (?:versemfd|verseguide)|"
        r"(?:verseguide|versemfd) (?:navigate|get directions|plot a route) to (.+))", text
    )
    if not match:
        return None
    name = next(group for group in match.groups() if group)
    if len(name) <= 56 and _LABEL.fullmatch(name) and not _RISK.search(name):
        return name
    return None


def bookmark(name: str, saved: str) -> tuple[str | None, str] | None:
    """Return only a trusted URL and a brief next step. Never echo bookmark data."""
    if not isinstance(saved, str) or len(saved) > 32768:
        return None, "Check your VerseGuide bookmarks in Wingman Navigation."
    matches = []
    for row in saved.splitlines():
        label, _, url = row.partition("=")
        if " ".join(label.casefold().replace("’", "'").split()) == name:
            matches.append(url.strip())
    if len(matches) > 1:
        return None, "That bookmark has two entries. Give each a different name."
    if matches:
        if not _LOCATION.fullmatch(matches[0]):
            return None, "Check the location link for that bookmark in Wingman Navigation."
        return matches[0], "Choose Directions, then Send to VerseGuide Desktop."
    return None


def resolve(name: str, saved: str) -> tuple[str | None, str]:
    entry = bookmark(name, saved)
    if entry is not None:
        return entry
    if name in _INDEX:
        return _ROOT + _INDEX[name], "Select the destination, then Directions and Send to VerseGuide Desktop."
    return None, "I don't know that location yet. Say open VerseGuide search."
