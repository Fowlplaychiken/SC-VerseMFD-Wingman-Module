"""Interpret one player request. Only complete, positive orders can change an app."""

from __future__ import annotations

from dataclasses import dataclass
import re
import time

from .destinations import destination

REPORTS = frozenset(("course", "heading", "distance", "arrival", "daylight",
                     "status", "terrain", "eta", "fix"))
PAGES = {
    "map": "https://verseguide.com/search",
    "nyx": "https://verseguide.com/location/NYX/I#globe",
    "radar": "https://verseguide.com/tools/addons",
    "builder": "https://mfd.verseguide.com/#/builder",
    "marketplace": "https://mfd.verseguide.com/#/marketplace",
    "navigation_listing": "https://mfd.verseguide.com/#/marketplace/modules?open=wingman-nav-7n9km",
}
_APPS = {"versemfd": "mfd", "verseguide": "guide", "verseguide desktop": "guide"}
_INSTRUMENTS = {
    "landing radar": "landing", "landing radar altimeter": "landing", "landing panel": "landing",
    "quantum suite": "quantum", "quantum panel": "quantum", "quantum travel panel": "quantum",
    "power panel": "power", "power pips": "power", "power pips panel": "power",
}
_PANELS = {
    "all navigation cards": "all", "all navigation overlays": "all",
    "all verseguide cards": "all", "all verseguide overlays": "all",
    "directions": "route", "route": "route", "navigation overlay": "route",
    "heading guide": "guide", "heading overlay": "guide", "heading bar": "guide",
    "location card": "card", "location overlay": "card",
    "first extra overlay": "extra1", "extra overlay one": "extra1", "extra overlay 1": "extra1",
    "second extra overlay": "extra2", "extra overlay two": "extra2", "extra overlay 2": "extra2",
}
_QUESTIONS = {
    "course": ("course check", "which way", "which way to go", "which way do i turn",
               "which way to my destination", "which way to the destination", "read my course",
               "what's my course correction", "which way should i turn",
               "am i on course", "am i on track", "how far off course am i", "give me directions",
               "read my directions", "give me a course correction", "how far should i turn"),
    "heading": ("target heading", "destination bearing", "what heading do i need",
                "what is my bearing to the destination", "what's my destination bearing"),
    "arrival": ("arrival check", "are we there yet", "is my destination above or below me",
                "how far above the destination am i", "how far below the destination am i"),
    "distance": ("distance to destination", "how far to the destination", "how much farther",
                 "how far do we have to go", "how far is my destination", "distance remaining",
                 "how far to my destination", "how far to go", "how far away is my destination"),
    "daylight": ("daylight check", "how much daylight is left", "when is sunset", "when is sunrise",
                 "is it daylight", "is it dark outside", "how long until sunset"),
    "fix": ("how old is my position", "how old is my fix", "last fix", "check my position fix"),
    "eta": ("when will we arrive", "what's my route eta", "time to destination", "route eta"),
    "terrain": ("check terrain", "terrain check", "any terrain warnings"),
    "status": ("check navigation", "navigation status", "connection status", "are you connected"),
}


@dataclass(frozen=True)
class Intent:
    kind: str
    item: str = ""


def normalize(message: str, *, pilot: str = "") -> str | None:
    if type(message) is not str or not 0 < len(message) <= 180:
        return None
    text = " ".join(message.casefold().replace("’", "'").split()).rstrip(".!?")
    text = re.sub(r"^(?:(?:hey|ok|okay|please)[,!: ]+)+", "", text)
    if isinstance(pilot, str) and pilot.strip():
        name = " ".join(pilot.casefold().replace("’", "'").split())
        if name not in ("no", "do not", "don't", "never", "cancel", "stop"):
            text = re.sub(r"^" + re.escape(name) + r"[,!: ]+", "", text)
    text = re.sub(r"^(?:(?:please|navigator)[,!: ]+)+", "", text)
    text = re.sub(r"(?:,? please|,? thanks)$", "", text)
    text = re.sub(r"^(?:can|could|would) you (?:please )?", "", text)
    text = re.sub(r"\bverse ?(?:m ?f ?d|em ef dee)\b", "versemfd", text)
    text = re.sub(r"\bverse guide\b", "verseguide", text)
    text = re.sub(r"\bg p s\b", "gps", text)
    # A quoted example, conditional instruction or two requests are not an order.
    if not re.fullmatch(r"(?:[a-z0-9 ']|(?<=[a-z0-9])-(?=[a-z0-9]))+", text):
        return None
    return text


def parse(message: str, *, pilot: str = "") -> Intent | None:
    text = normalize(message, pilot=pilot)
    if not text:
        return None
    # Keep generic landing checks, route ETA and ship commands with their existing owners.
    query = re.fullmatch(r"(?:read|check) (?:my |the )?(?:versemfd )?([a-z ]+)", text)
    if query and query[1] in _INSTRUMENTS:
        return Intent("panel", _INSTRUMENTS[query[1]])
    if text in {"start navigation", "start my navigation apps", "start both navigation apps",
                "open navigation apps", "open the navigation apps", "start my navigation displays",
                "open verseguide and versemfd", "open verseguide desktop and versemfd"}:
        return Intent("start")
    if text in {"set up navigation", "setup navigation", "check navigation setup",
                "set up verseguide", "navigation setup", "how do i set up navigation"}:
        return Intent("setup")
    if text in {"refresh my gps", "refresh gps", "update my gps", "refresh my position",
                "update my position", "refresh my location", "get a fresh fix",
                "update my location", "refresh my position fix", "refresh my gps fix"}:
        return Intent("refresh")
    checks = r"(?:auto(?:matic)? gps(?: checks| updates| refresh)?|gps (?:monitoring|checks|watch))"
    if re.fullmatch(r"(?:start|enable|turn on) " + checks + "|" + checks + " on", text):
        return Intent("gps_start")
    if re.fullmatch(r"confirm " + checks, text):
        return Intent("confirm", "auto_gps")
    if re.fullmatch(r"(?:stop|disable|cancel|turn off) " + checks + "|(?:turn )?" + checks + " off", text):
        return Intent("gps_stop")
    if re.fullmatch(checks + r" status|is " + checks + " on", text):
        return Intent("gps_status")
    if text in {"flight director check", "flight director brief", "give me a flight director briefing",
                "brief me on the approach", "approach brief"}:
        return Intent("brief")
    if text in {"stop flight director", "stop the flight director", "flight director off",
                "cancel flight director", "stop navigation callouts", "silence the flight director"}:
        return Intent("director_stop")
    if text in {"flight director status", "check flight director", "is the flight director on"}:
        return Intent("director_status")
    if text in {"start flight director", "start the flight director", "flight director on",
                "start navigation callouts"}:
        return Intent("director_start")
    watch = re.fullmatch(
        r"start (?:the )?flight director at ([1-9][0-9]{2,4}) (?:meters|metres) above (?:the )?destination",
        text,
    )
    if watch and 500 <= int(watch[1]) <= 20000:
        return Intent("director_start", watch[1])
    if text in {"install the navigation bridge", "install wingman navigation",
                "install navigation bridge", "install the versemfd bridge"}:
        return Intent("bridge")
    if text in {"update the navigation bridge", "update navigation bridge", "update the versemfd bridge"}:
        return Intent("update")
    if text in {"install wingman controls", "install wingman tablet controls",
                "install versemfd controls", "install the wingman controls add on"}:
        return Intent("controls_install")
    if text in {"install wingman flight", "install the wingman flight add on",
                "install the wingman flight module"}:
        return Intent("flight_install")
    if text in {"check wingman controls", "check tablet controls", "tablet controls status",
                "are my tablet controls connected", "check my versemfd controls",
                "why does versemfd say open wingman", "why are my wingman panels offline",
                "why is my radio panel offline", "why does my tablet say open wingman"}:
        return Intent("controls_status")
    if text in {"open the versemfd builder", "open versemfd builder", "open versemfd panel builder",
                "open the versemfd panel builder"}:
        return Intent("page", "builder")
    if text in {"open versemfd marketplace", "open the versemfd marketplace", "open versemfd add ons"}:
        return Intent("page", "marketplace")
    if text in {"open wingman navigation listing", "open the wingman navigation listing",
                "open wingman navigation marketplace listing", "open the wingman navigation marketplace listing"}:
        return Intent("page", "navigation_listing")
    if text in {"bring back the location card", "bring back my location card",
                "show my last location card", "show the last location card",
                "show the location card again", "show my last verseguide location"}:
        return Intent("recall")
    if text.removeprefix("how do i ") in {
        "connect my tablet to versemfd", "connect a tablet to versemfd",
        "connect versemfd to my tablet", "set up my tablet for versemfd",
        "pair my tablet with versemfd", "pair a tablet with versemfd",
        "set up versemfd on my tablet", "use versemfd on my tablet",
        "set up my navigation tablet", "setup my navigation tablet",
        "use a tablet with versemfd", "versemfd tablet help",
    }:
        return Intent("help", "tablet")
    if text in {"how do i set a destination", "how do i plot a route", "navigation help",
                "how do i get directions", "how do i get a position fix"}:
        return Intent("help")
    if text in {"open the nyx one map", "open the nyx 1 map", "open nyx one in verseguide",
                "open nyx i in verseguide", "open the nyx i map", "open nyx 1 in verseguide"}:
        return Intent("page", "nyx")
    if text in {"open verseguide search", "open the verseguide map", "open verseguide map"}:
        return Intent("page", "map")
    if text in {"open the radar catalog", "open the verseguide add ons",
                "open verseguide add ons", "open the planetary radar catalog"}:
        return Intent("page", "radar")
    if text in {"add verse planetary radar", "install verse planetary radar",
                "install planetary radar", "add planetary radar"}:
        return Intent("radar")
    if text in {"check planetary radar", "check planetary radar setup", "check my planetary radar",
                "check radar setup", "planetary radar status", "is my planetary radar on",
                "why can't i see the planetary radar", "why is my planetary radar missing"}:
        return Intent("radar_status")
    if text in {"clear my verseguide route", "clear the verseguide route", "clear verseguide directions",
                "clear verseguide route", "cancel my verseguide directions"}:
        return Intent("clear")
    if text in {"confirm clear verseguide route", "confirm clear my verseguide route"}:
        return Intent("confirm", "clear")
    for label, app in _APPS.items():
        if text in ("install " + label, "get " + label):
            return Intent("install", app)
        if text == "confirm install " + label:
            return Intent("confirm", app)
        if text in ("open " + label, "launch " + label, "start " + label,
                    "connect " + label, "sign in to " + label):
            return Intent("open", app)
    display = re.fullmatch(
        r"(show|hide|toggle|turn on|turn off) (?:my |the )?(?:verseguide )?([a-z0-9 ]+)", text
    )
    if display:
        action = {"turn on": "show", "turn off": "hide"}.get(display[1], display[1])
        if display[2] in ("planetary radar", "verse planetary radar"):
            return Intent(action, "radar")
        if display[2] in _PANELS:
            return Intent(action, _PANELS[display[2]])
    name = destination(text)
    if name:
        if re.fullmatch(r"set (?:my |the )?gps to " + re.escape(name), text):
            return Intent("gps", name)
        return Intent("destination", name)
    text = text.removeprefix("verseguide ")
    for topic in REPORTS:
        if text == topic or text in _QUESTIONS[topic]:
            return Intent("read", topic)
    return None


class Orders:
    """Retain a bounded intent only. Confirmation belongs to the very next turn."""

    def __init__(self):
        self.current = None
        self.pending = None
        self.revision = 0
        self.used = False
        self.started = 0.0

    def hear(self, message, *, pilot=""):
        self.revision += 1
        self.used = False
        self.started = time.monotonic()
        self.current = parse(message, pilot=pilot)
        pending, self.pending = self.pending, None
        if self.current and self.current.kind == "confirm":
            if (not pending or pending[0] != self.current.item
                    or not 0 <= self.started - pending[1] <= 45):
                self.current = Intent("unmatched")

    def take(self, suggested: str):
        # A model, memory entry or timer cannot supply an action. A second call
        # in the same turn cannot consume an old confirmation or repeat a change.
        if self.used or not 0 <= time.monotonic() - self.started <= 15:
            return None
        self.used = True
        intent = self.current
        if intent and intent.kind in ("install", "clear"):
            self.pending = (intent.item or "clear", time.monotonic())
        # Never coerce a negated, unmatched or compound utterance into a query.
        return intent
