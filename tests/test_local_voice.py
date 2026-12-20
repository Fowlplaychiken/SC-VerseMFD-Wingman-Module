# SPDX-License-Identifier: GPL-3.0-only
import asyncio
import io
import sys
import wave
from types import SimpleNamespace

import pytest

from wingman_navigation import local_voice
from wingman_navigation.navigation import report
from test_navigation import LIVE, NOW


def wav(rate=24000, signal=b"\x10\x00" * 24):
    data = io.BytesIO()
    with wave.open(data, "wb") as writer:
        writer.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        writer.writeframes(signal)
    return data.getvalue()


def add_clip(directory, phrase, content=None):
    clip = directory / local_voice._clip_name(phrase)
    clip.write_bytes(wav() if content is None else content)
    return clip


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Heading 123 degrees.", ["Heading.", "1.", "Hundred.", "23.", "Degrees."]),
        ("Right 22 degrees.", ["Right.", "22.", "Degrees."]),
        ("1.2 kilometers.", ["1.", "Point.", "2.", "Kilometers."]),
        ("500 meters.", ["5.", "Hundred.", "Meters."]),
        ("Destination 12 meters below.", ["Destination.", "12.", "Meters.", "Below."]),
        ("50000 kilometers remaining.", ["50.", "Thousand.", "Kilometers.", "Remaining."]),
        ("Sunrise in about 2 hours 1 minute.",
         ["Sunrise in about.", "2.", "Hours.", "1.", "Minute."]),
        ("Last location fix 5 seconds ago.",
         ["Last location fix.", "5.", "Seconds.", "Ago."]),
        ("Estimated arrival in less than 1 second.",
         ["Estimated arrival in.", "Less than 1 second."]),
    ],
)
def test_navigation_fragments_preserve_spoken_quantities(line, expected):
    assert local_voice._fragments(line) == expected


def test_current_report_vocabulary_is_finite_and_complete():
    bank = set(local_voice.prepared_voice_fragments())
    assert 100 < len(bank) < 200
    force_estimate = {"guide.estimated": True, "guide.drift_m": 80}
    for topic in ("course", "heading", "distance", "arrival", "eta", "daylight", "fix", "terrain", "status"):
        for values in ({}, LIVE, LIVE | force_estimate, LIVE | {"guide.warning": "pull_up"}):
            text = report(topic, values, now_ms=NOW)
            for _, keys in local_voice._clip_plan(" ".join(text.split())):
                assert set(keys) <= bank
    with pytest.raises(ValueError):
        local_voice._clip_plan("Destination coordinates 123.456, 321.123.")


def test_exact_recording_priority_and_mixed_fragments(tmp_path):
    text = "Heading 123 degrees. 1.2 kilometers."
    plan = local_voice._clip_plan(text)
    full_clip = add_clip(tmp_path, text)
    assert local_voice._readout(tmp_path, text, plan) == wav()
    full_clip.unlink()
    for _, keys in plan:
        for key in keys:
            add_clip(tmp_path, key)
    joined, rate = local_voice._pcm(local_voice._readout(tmp_path, text, plan))
    assert rate == 24000 and len(joined) > 2 * 24 * 9
    add_clip(tmp_path, "Degrees.", wav(rate=22050))
    with pytest.raises(ValueError, match="different rates"):
        local_voice._readout(tmp_path, text, plan)


def test_inventory_lists_only_missing_static_validated_clips(tmp_path):
    add_clip(tmp_path, "1.")
    add_clip(tmp_path, "On course.", wav()[:-1])
    missing = local_voice.missing_prepared_fragments(tmp_path)
    assert set(missing) == set(local_voice.prepared_voice_fragments()) - {"1."}
    assert len(list(tmp_path.iterdir())) == 2


def test_incomplete_or_corrupt_personal_clips_use_one_full_microsoft_readout(tmp_path, monkeypatch):
    calls = []
    text = "Left 15 degrees. Heading 123 degrees."
    add_clip(tmp_path, "Left.")
    add_clip(tmp_path, "15.", b"invalid")

    async def synthesize(value):
        calls.append(value)
        return wav()

    async def play(value, output, current, started):
        assert current() and output == 3
        started()
        calls.append(value)
        return True

    monkeypatch.setattr(local_voice, "_synthesize", synthesize)
    monkeypatch.setattr(local_voice, "_play_local", play)

    async def exercise():
        voice = local_voice.LocalVoice(directory=tmp_path)
        assert not await voice.speak("Private coordinates 10, 20.", current=lambda: True, output=3)
        assert await voice.speak(text, current=lambda: True, output=3)
        assert not voice.output_started

    asyncio.run(exercise())
    assert calls == [text, wav()]


def test_stale_synthesis_is_cancelled_and_busy_requests_do_not_queue(monkeypatch):
    async def exercise():
        started = asyncio.Event()
        cancelled = asyncio.Event()
        current = True

        async def synthesize(_):
            started.set()
            try:
                await asyncio.Future()
            finally:
                cancelled.set()

        async def play(*_):
            raise AssertionError("Stale report reached playback")

        monkeypatch.setattr(local_voice, "_synthesize", synthesize)
        monkeypatch.setattr(local_voice, "_play_local", play)
        voice = local_voice.LocalVoice()

        first = asyncio.create_task(voice.speak("On course.", current=lambda: current))
        await asyncio.wait_for(started.wait(), 1)
        assert voice.active and not voice.output_started
        assert not await voice.speak("Near the destination.", current=lambda: True)
        current = False
        assert not await asyncio.wait_for(first, 1)
        assert cancelled.is_set() and not voice.active
        await voice.close()
        assert not await voice.speak("On course.", current=lambda: True)

    asyncio.run(exercise())


def test_selected_local_device_aborts_and_closes_on_unload(monkeypatch):
    async def exercise():
        started = asyncio.Event()
        events = []

        class FakeStream:
            def __init__(self, **options):
                assert options["device"] == 3
                assert options["samplerate"] == 24000

            def start(self):
                started.set()

            def abort(self):
                events.append("abort")

            def close(self):
                events.append("close")

        def query_devices(device=None, *, kind=None):
            if kind == "output":
                assert device == 3
                return {"default_samplerate": 24000}
            return [
                {"index": 1, "name": "Headset", "hostapi": 1, "max_output_channels": 2},
                {"index": 3, "name": "Headset", "hostapi": 2, "max_output_channels": 2},
            ]

        async def synthesize(_):
            return wav()

        monkeypatch.setattr(local_voice, "_synthesize", synthesize)
        monkeypatch.setitem(
            sys.modules, "sounddevice",
            SimpleNamespace(RawOutputStream=FakeStream, query_devices=query_devices),
        )
        voice = local_voice.LocalVoice()
        assert not await voice.speak("On course.", current=lambda: True, output="Headset")
        output = SimpleNamespace(name="Headset", hostapi=2)
        speaking = asyncio.create_task(voice.speak("On course.", current=lambda: True, output=output))
        await asyncio.wait_for(started.wait(), 1)
        assert voice.active and not voice.output_started
        await asyncio.wait_for(voice.close(), 1)
        assert not await speaking
        assert events == ["abort", "close"]

    asyncio.run(exercise())
