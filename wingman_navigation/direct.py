"""Route one explicit phrase through Wingman's native instant-command interface.

The host calls the user-message hook before matching instant commands. Stage only
a recognized navigation phrase for that turn. Never save the command or change
an existing binding. Older Wingman releases still have the ordinary skill tool.
"""

from __future__ import annotations

import asyncio
import re

from .orders import Intent, normalize

_NAME = "Wingman Navigation request"
# Leave ambiguous one-word subjects and general assistant questions to the LLM.
_GENERIC = {
    "status", "connection status", "are you connected", "heading", "distance",
    "course", "fix", "terrain", "daylight", "eta", "arrival", "which way",
    "when will we arrive", "how much farther", "are we there yet", "how far to go",
}


def _words(phrase: str) -> tuple[str, ...]:
    # Wingman strips punctuation and compares literal words before trying a
    # name-stripped match. Check all suffixes to keep user shortcuts first.
    return tuple(re.findall(r"[\w'-]+", phrase.lower()))


class DirectCommand:
    def __init__(self):
        self._entry = None
        self._owner = None
        self._expiry = None
        self.revision = None

    def release(self):
        owner, entry = self._owner, self._entry
        self._owner = self._entry = self.revision = None
        if self._expiry is not None:
            self._expiry.cancel()
            self._expiry = None
        if entry is not None:
            # Remove only the exact object we registered, never a replacement.
            matches = [c for c in owner.all() if c.name == _NAME]
            if len(matches) == 1 and matches[0] is entry:
                owner.remove(_NAME)

    def offer(self, owner, message: str, intent: Intent | None, revision, callback, *, pilot=""):
        self.release()
        if not intent or not owner or not all(
            callable(getattr(owner, name, None)) for name in ("add_skill_command", "all", "remove")
        ):
            return
        words = _words(message)
        if not words:
            return
        if intent.kind == "read" and normalize(message, pilot=pilot) in _GENERIC:
            return
        for command in owner.all():
            if command.name == _NAME:
                return
            for phrase in command.instant_activation or ():
                key = _words(phrase)
                if key and words[-len(key):] == key:
                    return
        owner.add_skill_command(_NAME, callback, instant_phrases=[message], respond="speak")
        entry = next((c for c in owner.all() if c.name == _NAME), None)
        if entry is None:
            return
        self._entry, self._owner, self.revision = entry, owner, revision
        # A delayed dispatcher must never consume a later turn.
        entry.actions[0].skill_action.parameters = {"turn": revision}
        # Normal removal happens when the host dispatches, before we access
        # either app. Also release if this turn is cancelled before dispatch.
        self._expiry = asyncio.get_running_loop().call_later(2.0, self._expire, entry)

    def _expire(self, entry):
        if self._entry is entry:
            self.release()
