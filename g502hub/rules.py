"""Rules: "while this is happening, use this lighting / profile".

A rule's trigger looks at a context.Context (active window, running Steam
game or program, playing media); the first enabled rule that matches wins.
A "Windows default" rule applies when no other rule does.
"""

import uuid
from dataclasses import asdict, dataclass, field


def QT_TRANSLATE_NOOP(context, text):
    return text


TRIGGERS = {
    "app": QT_TRANSLATE_NOOP("GamesPage", "This app is in front"),
    "title": QT_TRANSLATE_NOOP("GamesPage", "The window title contains"),
    "media": QT_TRANSLATE_NOOP("GamesPage", "Playing media contains"),
    "default": QT_TRANSLATE_NOOP("GamesPage", "Windows default (nothing else matches)"),
}
EXE = "exe:"  # earlier versions' "a game is running" rules for a program file: "exe:eldenring"
DEFAULT = "default"  # the value of a Windows default rule

# Lighting a rule can apply; None in a rule means "leave the lighting alone"
LIGHTING = {
    "color": QT_TRANSLATE_NOOP("GamesPage", "Color"),
    "breathing": QT_TRANSLATE_NOOP("GamesPage", "Breathing"),
    "art": QT_TRANSLATE_NOOP("GamesPage", "Cover art colors"),
    "screen": QT_TRANSLATE_NOOP("GamesPage", "Screen sampler"),
    "audio": QT_TRANSLATE_NOOP("GamesPage", "Audio visualizer"),
    "wave": QT_TRANSLATE_NOOP("GamesPage", "Color wave"),
    "dpi": QT_TRANSLATE_NOOP("GamesPage", "DPI colors"),
}


# How long a rule stays on after what it matched goes away, in case it's back at once. By kind,
# unless the rule sets its own (Rule.wait_s): playing media comes and goes for a moment (the next
# song); an app or a window title is just the window in front (the taskbar and Alt+Tab don't
# count, see context).
WAIT_DEFAULT_S = {"media": 3.0, "app": 0.5, "title": 0.5, "default": 0.0}
WAIT_CHOICES_S = (0.0, 0.5, 1.0, 2.0, 3.0, 5.0, 10.0)  # what the editor offers
WAIT_MAX_S = 10.0


@dataclass
class Rule:
    name: str
    trigger: str              # a TRIGGERS key
    value: str                # app: the program's name (no .exe); title/media: text to find
    lighting: str | None = None
    color: str = "#14b4ff"    # for color / breathing
    period_ms: int = 4000     # for breathing
    slot: int | None = None   # onboard profile slot to switch to (its DPI levels, buttons...)
    enabled: bool = True
    profile: str | None = None  # Windows Mode: the rule's default profile (loaded while it matches)
    id: str = field(default_factory=lambda: new_id())
    pc: bool = False  # a Windows Mode rule (profiles saved on the PC) rather than ON-BOARD memory's
    profiles: list = field(default_factory=list)  # Windows Mode: the rule's profiles, its default among them
    wait_s: float | None = None  # how long it stays on after what it matched goes; None: the default for its kind

    def default_wait(self):
        return WAIT_DEFAULT_S.get(self.trigger, WAIT_DEFAULT_S["media"])

    def wait(self):
        """Seconds it stays on after what it matched goes away: its own, or its kind's."""
        return self.default_wait() if self.wait_s is None else self.wait_s

    def matches(self, ctx):
        if not self.enabled or not self.value:
            return False
        want = self.value.strip().lower()
        if self.trigger == "default":
            return True
        if self.trigger == "app":
            return ctx.app.lower() == want
        if self.trigger == "title":
            return want in ctx.title.lower()
        if self.trigger == "media":
            return any(m.status == "Playing" and want in media_text(m) for m in ctx.media)
        return False



    def to_dict(self):
        return asdict(self)

    @staticmethod
    def from_dict(d):
        known = {k: d[k] for k in Rule.__dataclass_fields__ if k in d}
        if known.get("trigger") == "game":  # "A game is running" is gone: a game's program now counts in front
            value = str(known.get("value") or "")
            known["trigger"] = "app"
            known["value"] = value[len(EXE):] if value.lower().startswith(EXE) else ""  # a Steam game: pick it again
            if known.get("wait_s") is None and value.lower().startswith(EXE):
                known["wait_s"] = 1.0  # as long as before
        rule = Rule(**known)
        rule.profiles = [str(p) for p in rule.profiles if isinstance(p, str) and p] \
            if isinstance(rule.profiles, (list, tuple)) else []
        if rule.trigger not in TRIGGERS:
            raise ValueError(f"unknown trigger {rule.trigger!r}")
        if rule.lighting == "game":  # "Game-driven" (CS2 and Dota 2) is gone: it showed cover art otherwise
            rule.lighting = "art"
        if rule.lighting is not None and rule.lighting not in LIGHTING:
            rule.lighting = None
        try:  # 0 to 10 seconds, to a tenth
            rule.wait_s = None if rule.wait_s is None else round(min(max(float(rule.wait_s), 0.0), WAIT_MAX_S), 1)
        except (TypeError, ValueError):
            rule.wait_s = None
        return rule


def new_id():
    return uuid.uuid4().hex[:8]


def media_text(m):
    return " ".join((m.title, m.artist, m.album, m.url, m.identity)).lower()


def art_for(rule, ctx):
    """The picture whose colors a rule's "cover art colors" take: the playing track's or video's
    (the one a media rule matched), else the cover of the Steam game running. An app's rule takes
    the game's cover first: the app is likely the game."""
    playing = [m for m in ctx.media if m.status == "Playing" and m.art]
    game_art = ctx.game.art if ctx.game is not None and ctx.game.art else None
    if rule is not None and rule.trigger == "app" and game_art:
        return game_art
    if rule is not None and rule.trigger == "media":
        want = rule.value.strip().lower()
        playing = [m for m in playing if want in media_text(m)] or playing
    return playing[0].art if playing else game_art


def first_match(rules, ctx):
    """The first enabled rule that matches; a Windows default only when no other rule does."""
    return (next((r for r in rules if r.trigger != "default" and r.matches(ctx)), None) or
            next((r for r in rules if r.trigger == "default" and r.matches(ctx)), None))


def load(items):
    """Rules from settings, skipping any that are malformed."""
    out = []
    for d in items or []:
        try:
            out.append(Rule.from_dict(d))
        except (TypeError, ValueError):
            continue
    return out

