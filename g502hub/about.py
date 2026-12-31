"""Who made this, and where to find it. Shown on the About page."""

from . import __version__

APP_NAME = "G502 Hub"
TAGLINE = "An unofficial G HUB alternative for Logitech G502 mice, on Windows"
VERSION = __version__
AUTHOR = "Ahmed Saad"  # who made G502 Hub
# This copy: G502 Hub ported to Windows, and for Windows only (see WINDOWS-PORT.md)
EDITION = "Windows-only version"
WINDOWS_AUTHOR = "Don Muddiman"
BASED_ON = "0.11.1"  # the G502 Hub version this one was made from

# This version's repository: the About page's links, Report a bug, and the update check (its releases)
GITHUB = "MudMan54"            # the GitHub account that hosts it
REPO = "g502-hub-windows"      # the repository's name
REDDIT = ""   # Reddit username, without u/
DONATE = ""   # a Ko-fi, PayPal or GitHub Sponsors link

# The original G502 Hub, and the person who made it (credited on the About page)
ORIGINAL = "https://github.com/Ahmedxsaad/g502-hub"
AUTHOR_SITE = "https://ahmedxsaad.me"
AUTHOR_GITHUB = "Ahmedxsaad"
LINKEDIN = "https://www.linkedin.com/in/ahmedsaad0/"

DISCLAIMER = ("An unofficial, independent project. Not affiliated with, endorsed or supported by "
              "Logitech. Logitech, Logitech G, G HUB, LIGHTSYNC, HERO and G502 are trademarks of "
              "Logitech Europe S.A.; Counter-Strike 2, Dota 2 and Steam are trademarks of Valve "
              "Corporation. The mouse photo is Logitech's, downloaded from logitechg.com on first start.")

# Projects whose public code and notes on Logitech's HID++ protocol helped map the mouse
# (see docs/protocol.md for the exact references)
CREDITS = [
    ("libratbag", "https://github.com/libratbag/libratbag"),
    ("Solaar", "https://github.com/pwr-Solaar/Solaar"),
    ("cvuchener/hidpp", "https://github.com/cvuchener/hidpp"),
    ("OpenRGB", "https://gitlab.com/CalcProgrammer1/OpenRGB"),
    ("Linux hid-logitech-hidpp", "https://github.com/torvalds/linux"),
    ("pxmouse (Lua engine)", "https://github.com/Gianlz/pxmouse"),
]


def repo_url():
    return f"https://github.com/{GITHUB}/{REPO}" if GITHUB and REPO else ""


def guide_url():
    """The README on the repository's page: what the Help menu's "Website and guides" opens."""
    return repo_url() + "#readme" if repo_url() else ORIGINAL


def latest_release_api():
    return f"https://api.github.com/repos/{GITHUB}/{REPO}/releases/latest" if repo_url() else ""


def links():
    """(label, url) for the About page, only the ones that are set."""
    out = []
    if repo_url():
        out += [("Source code", repo_url()), ("Report a bug", repo_url() + "/issues")]
    out.append(("Original G502 Hub", ORIGINAL))
    if REDDIT:
        out.append(("Reddit", f"https://www.reddit.com/user/{REDDIT}"))
    if DONATE:
        out.append(("Support the project", DONATE))
    return out


def author_links():
    """(label, url) for the person who made it."""
    return [(label, url) for label, url in (("ahmedxsaad.me", AUTHOR_SITE),
                                            (f"github.com/{AUTHOR_GITHUB}", f"https://github.com/{AUTHOR_GITHUB}"),
                                            ("LinkedIn", LINKEDIN)) if url]
