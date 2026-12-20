from wingman_navigation.destinations import resolve
from wingman_navigation.orders import parse, Intent


def test_known_body_page_is_not_claimed_as_an_active_route():
    for phrase, body in [
        ("Open Port Tressler in VerseGuide.", "STANTON/IV"),
        ("Find Area Eighteen in Verse Guide.", "STANTON/III"),
        ("Open Ruin Station in VerseGuide.", "PYRO/VI"),
        ("Show me Levski in VerseGuide.", "NYX"),
    ]:
        order = parse(phrase)
        assert order.kind == "destination"
        url, next_step = resolve(order.item, "")
        assert url == "https://verseguide.com/location/" + body
        assert "Select" in next_step


def test_exact_named_link_and_untrusted_or_ambiguous_settings():
    url = "https://verseguide.com/location/STANTON/IV#poi|test-only"
    for phrase in ("Open my VerseGuide bookmark home base", "VerseGuide find home base",
                   "Scout, look up Home Base on VerseGuide."):
        assert parse(phrase, pilot="Scout") == Intent("destination", "home base")
    assert resolve("home base", "Other = ignored\n Home  Base = " + url)[0] == url
    for bad in ("file:/program", "https://verseguide.com.evil/location/STANTON/IV",
                "https://verseguide.com@elsewhere.invalid/location/NYX", url + "?token=test",
                url + "\nHOME BASE=" + url, url + "/../../", "verseguide:add?entry=x",
                url + "%0a", url.replace("https:", "http:")):
        assert resolve("home base", "home base = " + bad)[0] is None
    assert resolve("unknown", "")[0] is None
    for phrase in ("open home and then shoot in verseguide", "don't look up base in verseguide",
                   "find home in verseguide tomorrow", "Open home", "search for an outpost"):
        assert parse(phrase) is None
