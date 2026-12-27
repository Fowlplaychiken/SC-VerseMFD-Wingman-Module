# SPDX-License-Identifier: GPL-3.0-only
"""Play navigation reports with prepared local audio or an installed Microsoft voice."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import os
import re
import stat
import subprocess
import threading
import wave
from collections.abc import Awaitable, Callable
from contextlib import suppress
from pathlib import Path
from typing import Protocol, TypeVar

from .navigation import _UNAVAILABLE, _WARNING_TEXT
from .panel_reports import FIXED as _PANEL_PHRASES

_POLL_SECONDS = 0.02
_SYNTHESIS_SECONDS = 2
_MAX_TEXT_LENGTH = 240
_MAX_WAV_BYTES = 2 * 1024 * 1024
_MAX_AUDIO_SECONDS = 20

# Use installed Microsoft desktop voices, even if the system default is a
# third-party engine. Feed text via stdin and capture the WAV from stdout.
_WINDOWS_SYNTHESIS = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$synth = [System.Speech.Synthesis.SpeechSynthesizer]::new()
$wav = [System.IO.MemoryStream]::new()
try {
    $voice = $synth.GetInstalledVoices() |
        Where-Object { $_.Enabled -and $_.VoiceInfo.Id -in @(
            'TTS_MS_EN-US_DAVID_11.0', 'TTS_MS_EN-US_ZIRA_11.0',
            'TTS_MS_EN-GB_HAZEL_11.0'
        ) } | Select-Object -First 1
    if ($null -eq $voice) { exit 2 }
    $synth.SelectVoice($voice.VoiceInfo.Name)
    if ($synth.Voice.Id -ne $voice.VoiceInfo.Id) { exit 2 }
    $text = [Text.Encoding]::UTF8.GetString(
        [Convert]::FromBase64String([Console]::ReadLine()))
    $synth.SetOutputToWaveStream($wav)
    $synth.Speak($text)
    $synth.SetOutputToNull()
    $wav.WriteTo([Console]::OpenStandardOutput())
} finally {
    $synth.Dispose()
    $wav.Dispose()
}
"""

_T = TypeVar("_T")
Current = Callable[[], bool]


class _OutputDevice(Protocol):
    name: str
    hostapi: int | None


async def _while_current(operation: Awaitable[_T], current: Current) -> _T | None:
    task = asyncio.ensure_future(operation)
    try:
        while current():
            done, _ = await asyncio.wait((task,), timeout=_POLL_SECONDS)
            if done:
                return task.result() if current() else None
        return None
    finally:
        if not task.done():
            task.cancel()
        with suppress(Exception, asyncio.CancelledError):
            await task


def _pcm(wav: bytes) -> tuple[bytes, int]:
    if not wav or len(wav) > _MAX_WAV_BYTES:
        raise ValueError("Invalid WAV size")
    with wave.open(io.BytesIO(wav), "rb") as reader:
        sample_rate = reader.getframerate()
        count = reader.getnframes()
        if (
            reader.getnchannels() != 1
            or reader.getsampwidth() != 2
            or not 8000 <= sample_rate <= 48000
            or not 0 < count <= sample_rate * _MAX_AUDIO_SECONDS
        ):
            raise ValueError("Expected bounded mono 16-bit PCM")
        pcm = reader.readframes(count)
        if len(pcm) != 2 * count:
            raise ValueError("Truncated WAV data")
        return pcm, sample_rate


def _local_directory(directory: Path) -> Path:
    if os.name == "nt":
        import ctypes

        if str(directory).startswith(("\\\\", "//")):
            raise ValueError("Voice clips require a local directory")
        directory = directory.resolve()
        if ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(directory.anchor)) != 3:
            raise ValueError("Voice clips require a local fixed drive")
    return directory


def _clip_name(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest() + ".wav"


def _prepared_clip(directory: Path, text: str) -> bytes:
    path = directory / _clip_name(text)
    entry = path.lstat()
    if not stat.S_ISREG(entry.st_mode) or (
        getattr(entry, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError("Not a local regular clip")
    with path.open("rb") as clip:
        return clip.read(_MAX_WAV_BYTES + 1)


_FIXED_PHRASES = frozenset({
    *_PANEL_PHRASES,
    *_UNAVAILABLE.values(),
    *(part + "." for alert in _WARNING_TEXT.values() for part in alert[:-1].split(". ")),
    "Navigation reading unavailable.",
    "VerseGuide link unavailable.",
    "GPS needs a fresh fix.",
    "VerseGuide received a new position fix.",
    "No new position fix confirmed.",
    "VerseGuide tracking restored.",
    "On course.",
    "Route from last fix.",
    "Near the destination.",
    "Destination at your altitude.",
    "Daylight at last fix.",
    "Daylight at estimated position.",
    "Night at last fix.",
    "Night at estimated position.",
    "Estimated position.",
    "Position uncertain.",
    "Get a fresh fix.",
    "Sunrise imminent.",
    "Sunset imminent.",
    "Heading guide available.",
    "No active VerseGuide terrain warning.",
    "No active route.",
    "Route fix is stale.",
    "Live telemetry unavailable.",
    "Location fix is old.",
    "Location fix just received.",
})

_HEADS = ("Heading", "Ship heading", "Destination bearing", "Left", "Right",
          "Initial heading", "Constant heading")
_DISTANCE_HEADS = ("Destination", "Uncertainty", "Radar height")
_DISTANCE_UNITS = ("meter", "meters", "kilometer", "kilometers", "million kilometers")
_DISTANCE_ENDS = ("remaining", "above", "below")
_DURATION_HEADS = ("Estimated arrival in", "Sunrise in about", "Sunset in about", "Last location fix")
_DURATION_UNITS = ("second", "seconds", "minute", "minutes", "hour", "hours")
_NUMBER = r"(?:0|[1-9][0-9]{0,4})(?:\.[0-9])?"
_DURATION_PART = re.compile(rf"([0-9]{{1,3}}) ({'|'.join(_DURATION_UNITS)})")
_HEADING = re.compile(rf"({'|'.join(_HEADS)}) ([0-9]{{1,3}}) degrees\.")
_DISTANCE = re.compile(
    rf"(?:({'|'.join(_DISTANCE_HEADS)}) )?({_NUMBER}) "
    rf"({'|'.join(_DISTANCE_UNITS)})(?: ({'|'.join(_DISTANCE_ENDS)}))?\."
)
_DURATION = re.compile(rf"({'|'.join(_DURATION_HEADS)}) (.+?)( ago)?\.")
_RATE = re.compile(rf"(Descending at|Climbing at) ({_NUMBER}) (meters?) per second\.")
_DRIVE = re.compile(r"(Spool|Calibration) (100|[1-9]?[0-9]) percent\.")


def _keys(words: tuple[str, ...]) -> list[str]:
    return [word.capitalize() + "." for word in words]


def prepared_voice_fragments() -> tuple[str, ...]:
    """Enumerate the finite static personal-voice vocabulary without live readings."""
    words = (
        *_HEADS, *_DISTANCE_HEADS, *_DISTANCE_UNITS, *_DISTANCE_ENDS, *_DURATION_HEADS,
        *_DURATION_UNITS, "Ago", "Degrees", "Point", "Hundred", "Thousand", "Less than 1 second",
        "Descending at", "Climbing at", "Per second", "Spool", "Calibration", "Percent",
    )
    return tuple(sorted(_FIXED_PHRASES | set(_keys(words)) | {f"{i}." for i in range(100)}))


def missing_prepared_fragments(directory: Path) -> tuple[str, ...]:
    """List fixed fragments with no usable WAV at their local content-addressed path."""
    directory = _local_directory(directory)
    missing = []
    for phrase in prepared_voice_fragments():
        try:
            _pcm(_prepared_clip(directory, phrase))
        except (OSError, ValueError, EOFError, wave.Error):
            missing.append(phrase)
    return tuple(missing)


def _number_parts(number: str) -> list[str]:
    """Speak grouped numbers naturally with the existing zero-to-99 clip bank."""
    whole, _, fraction = number.partition(".")
    thousands, rest = divmod(int(whole), 1000)
    hundreds, rest = divmod(rest, 100)
    pieces = []
    if thousands:
        pieces.extend((f"{thousands}.", "Thousand."))
    if hundreds:
        pieces.extend((f"{hundreds}.", "Hundred."))
    if rest or not pieces:
        pieces.append(f"{rest}.")
    if fraction:
        pieces.extend(("Point.", f"{fraction}."))
    return pieces


def _fragments(sentence: str) -> list[str]:
    if sentence in _FIXED_PHRASES:
        return [sentence]
    if match := _HEADING.fullmatch(sentence):
        prefix, number = match.groups()
        return [prefix + ".", *_number_parts(number), "Degrees."]
    if match := _RATE.fullmatch(sentence):
        direction, number, unit = match.groups()
        return [direction + ".", *_number_parts(number), unit.capitalize() + ".", "Per second."]
    if match := _DRIVE.fullmatch(sentence):
        label, number = match.groups()
        return [label + ".", *_number_parts(number), "Percent."]
    if match := _DISTANCE.fullmatch(sentence):
        prefix, number, unit, suffix = match.groups()
        keys = [prefix + "."] if prefix else []
        keys.extend(_number_parts(number))
        keys.extend(_keys(tuple(word for word in (unit, suffix) if word)))
        return keys
    if match := _DURATION.fullmatch(sentence):
        prefix, duration, suffix = match.groups()
        if (prefix == "Last location fix") != bool(suffix):
            raise ValueError("Unsupported navigation duration")
        if duration == "less than 1 second":
            return [prefix + ".", "Less than 1 second.", *(_keys(("ago",)) if suffix else ())]
        parts = duration.split()
        if len(parts) in (2, 4):
            pairs = [" ".join(parts[i:i + 2]) for i in range(0, len(parts), 2)]
            keys = [prefix + "."]
            for pair in pairs:
                item = _DURATION_PART.fullmatch(pair)
                if item is None:
                    raise ValueError("Unsupported navigation duration")
                keys.extend(_number_parts(item[1]) + _keys((item[2],)))
            return keys + (["Ago."] if suffix else [])
    raise ValueError("Unsupported navigation phrase")


def _clip_plan(text: str) -> list[tuple[str, list[str]]]:
    sentences = re.split(r"(?<=\.)\s+", text)
    if not 1 <= len(sentences) <= 5:
        raise ValueError("Too many navigation sentences")
    return [(sentence, _fragments(sentence)) for sentence in sentences]


def _trim_join_padding(pcm: bytes, rate: int) -> bytes:
    """Shorten quiet clip edges only. Preserve consonants and the recorded pace."""
    # The prepared voice can surround each isolated word with half a second
    # of near-silence. Leave quiet audio alone if no clear edge can be found.
    samples = memoryview(pcm).cast("h")
    limit = min(len(samples) // 2, rate * 3 // 4)

    def padding(edge, keep):
        for i, value in enumerate(edge):
            if abs(value) > 64:
                return max(0, i - keep)
        return 0

    left = padding(samples[:limit], rate // 20)
    right = padding(samples[::-1][:limit], rate * 8 // 100)
    return pcm[2 * left : len(pcm) - 2 * right]


def _readout(directory: Path, text: str, plan: list[tuple[str, list[str]]]) -> bytes:
    directory = _local_directory(directory)
    try:
        wav = _prepared_clip(directory, text)
    except FileNotFoundError:
        pass
    else:
        _pcm(wav)
        return wav

    rate = None
    data = bytearray()
    for sentence, keys in plan:
        try:
            clips = [_prepared_clip(directory, sentence)]
        except FileNotFoundError:
            clips = (_prepared_clip(directory, key) for key in keys)
        for i, clip in enumerate(clips):
            pcm, sample_rate = _pcm(clip)
            if rate is None:
                rate = sample_rate
            if rate != sample_rate:
                raise ValueError("Voice segments have different rates")
            if data:
                gap = rate // 10 if i == 0 else rate // 50
                data.extend(bytes(2 * gap))
            data.extend(_trim_join_padding(pcm, rate))
            if len(data) > min(_MAX_WAV_BYTES - 64, 2 * rate * _MAX_AUDIO_SECONDS):
                raise ValueError("Voice readout exceeds the local playback budget")
    result = io.BytesIO()
    with wave.open(result, "wb") as writer:
        writer.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        writer.writeframes(data)
    return result.getvalue()


async def _synthesize(text: str) -> bytes:
    if os.name != "nt":
        return b""

    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / (
        "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    arguments = (
        str(powershell),
        "-NoLogo",
        "-NoProfile",
        "-NonInteractive",
        "-Command",
        _WINDOWS_SYNTHESIS,
    )
    # Windows selector loops (including some ASGI hosts) have no async
    # subprocess transport. Keep the exact child handle until its pipes settle.
    with subprocess.Popen(
        arguments,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW,
    ) as process:
        data = base64.b64encode(text.encode("utf-8")) + b"\n"
        pipes = asyncio.create_task(asyncio.to_thread(process.communicate, data))
        try:
            async with asyncio.timeout(_SYNTHESIS_SECONDS):
                output, _ = await asyncio.shield(pipes)
            return output if process.returncode == 0 else b""
        finally:
            if process.poll() is None:
                with suppress(ProcessLookupError):
                    process.kill()
            await pipes


def _device_index(sounddevice, output):
    if output is None or type(output) is int:
        return output
    name = output if isinstance(output, str) else getattr(output, "name", None)
    hostapi = None if isinstance(output, str) else getattr(output, "hostapi", None)
    choices = [
        device["index"]
        for device in sounddevice.query_devices()
        if device["max_output_channels"] > 0
        and device["name"] == name
        and (hostapi is None or device["hostapi"] == hostapi)
    ]
    if len(choices) != 1:
        raise ValueError("Configured output is unavailable or ambiguous")
    return choices[0]


def _at_device_rate(pcm: bytes, source_rate: int, device_rate: int) -> bytes:
    if device_rate == source_rate:
        return pcm
    import numpy
    from services.audio.resample import RateConverter

    samples = numpy.frombuffer(pcm, dtype="<i2")
    result = RateConverter(source_rate, device_rate).convert(samples)
    return numpy.clip(result, -32768, 32767).astype("<i2").tobytes()


async def _play_local(wav: bytes, output, current: Current, on_start: Callable[[], None]) -> bool:
    import sounddevice

    pcm, sample_rate = _pcm(wav)
    device = _device_index(sounddevice, output)
    device_rate = round(sounddevice.query_devices(device, kind="output")["default_samplerate"])
    if not 8000 <= device_rate <= 192000:
        return False
    pcm = _at_device_rate(pcm, sample_rate, device_rate)
    if not pcm:
        return False
    finished = threading.Event()
    offset = 0

    def fill_buffer(outdata, _frames, _time, _status):
        nonlocal offset
        chunk = pcm[offset : offset + len(outdata)]
        outdata[:] = chunk.ljust(len(outdata), b"\0")
        if chunk and not offset:
            on_start()
        offset += len(chunk)
        if offset >= len(pcm):
            raise sounddevice.CallbackStop

    if not current():
        return False
    stream = sounddevice.RawOutputStream(
        device=device,
        samplerate=device_rate,
        channels=1,
        dtype="int16",
        callback=fill_buffer,
        finished_callback=finished.set,
    )
    try:
        if not current():
            return False
        stream.start()
        async with asyncio.timeout(len(pcm) / (2 * device_rate) + 2):
            while not finished.is_set():
                await asyncio.sleep(_POLL_SECONDS)
        return offset == len(pcm)
    finally:
        try:
            if not finished.is_set():
                stream.abort()
        finally:
            stream.close()


class LocalVoice:
    """One private utterance at a time. A second request never waits in a queue."""

    def __init__(self, *, directory: Path | None = None) -> None:
        self._directory = directory
        self._lock = threading.Lock()
        self._active = False
        self._closed = False
        self._output_started = False

    @property
    def output_started(self) -> bool:
        """Audio reached the output buffer. Preparing a clip does not count."""
        return self._output_started

    @property
    def active(self) -> bool:
        with self._lock:
            return self._active

    async def speak(
        self,
        text: str,
        *,
        current: Current,
        output: int | str | _OutputDevice | None = None,
    ) -> bool:
        """Use an exact prepared WAV first, then the installed Microsoft voice."""
        if not isinstance(text, str) or len(text) > _MAX_TEXT_LENGTH:
            return False
        text = " ".join(text.split())
        try:
            plan = _clip_plan(text)
        except ValueError:
            return False
        with self._lock:
            if self._closed or self._active:
                return False
            self._active = True

        def still_current() -> bool:
            with self._lock:
                if self._closed:
                    return False
            try:
                return bool(current())
            except Exception:
                return False

        try:
            if not still_current():
                return False
            wav = None
            if self._directory is not None:
                with suppress(OSError, ValueError, EOFError, wave.Error):
                    wav = _readout(self._directory, text, plan)
            if wav is None and still_current():
                wav = await _while_current(_synthesize(text), still_current)
                if not wav:
                    return False
                _pcm(wav)
            if not wav or not still_current():
                return False

            def on_start():
                # Runs in the device callback. Do not take locks or check game state here.
                self._output_started = True

            playback = _play_local(wav, output, still_current, on_start)
            return (await _while_current(playback, still_current)) is True
        except Exception:
            # A local engine/device error must not expose private text or trigger
            # a fallback through Wingman's configured (possibly remote) provider.
            return False
        finally:
            with self._lock:
                self._output_started = False
                self._active = False

    async def close(self) -> None:
        """Withdraw the active request and wait for its local playback to stop."""
        with self._lock:
            self._closed = True
        while True:
            with self._lock:
                if not self._active:
                    return
            await asyncio.sleep(_POLL_SECONDS)
