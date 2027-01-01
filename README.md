# G502 Hub for Windows

**Latest: version 1.0.4, January 1, 2027** ·
[Download `G502Hub.exe` or the zip](https://github.com/MudMan54/g502-hub-windows/releases/latest) ·
Windows 10 and 11 · G502 HERO, Proteus Spectrum, Proteus Core, LIGHTSPEED, X, X LIGHTSPEED and
X PLUS ([details](#supported-mice)) · Quit G HUB first ([why](#before-you-start-quit-g-hub)) ·
Based on G502 Hub 0.11.1 by Ahmed Saad · Free and open source (GPL-3)

## What's new

**1.0.4 · January 1, 2027**

<img src="docs/screenshots/app-icon-light.gif" width="80" align="right" alt="The light app icon: the mouse running on a white tile">
<img src="docs/screenshots/app-icon.gif" width="80" align="right" alt="The dark app icon: a grey mouse running on a black tile">

- **A new app icon: a running mouse.** A grey mouse with pink ears, nose, paws and tail, on a
  black tile (**Dark**) or a white one (**Light**), picked in **Settings › App icon**. While G502
  Hub is open it runs on the taskbar button and in the tray: its legs stride, its tail waves and
  its ears and nose twitch, ten frames a second. The EXE shows the Dark one standing mid-stride.
  **Settings › Running mouse icon** stops it.
- **Low battery is hard to miss**: at 20 % and below (not charging), the battery readout's
  background flashes red and green, half a second each, with the level and percentage in white.

**1.0.3 · January 1, 2027**

- **Each rule shows its program's icon**, the one Windows shows for the game's or app's `.exe`: on
  the rule cards, beside the profile name in the top bar while the rule is on (with the profile's
  color as a dot on its corner), in the profile menu, on the card over the tray icon, and in
  **+ New rule** and **Pick a program…**. Icons are kept in `%LOCALAPPDATA%\G502 Hub\icons`, so
  they still show after the program closes. [More](#games--apps-rules)

**1.0.2 · December 31, 2026**

- The GitHub build runs on the Node.js 24 versions of its actions. No changes to the app.

**1.0.1 · December 30, 2026**

- **Everything in `Documents\g502`**: profiles, with `rules`, `macros` (now a file each) and
  `scripts` folders, and every Load and Save opens there. 1.0.0's `Documents\G502 Hub` moves over
  by itself at the first start.
- **Editing in the top bar, for everything**: buttons, Sensitivity, lighting, rules, macros and
  scripts. The DPI and battery step aside, a yellow **Discard** and a dark red **Save** slide in,
  and **Esc** puts it all back. The rule editor has its own **Discard** too.
- **Double-click speed measuring**: click the number beside the DPI and double-click three times
  at your usual pace; the speed that suits you is set. [More](#double-click-speed)
- **Each profile keeps its own DPI level**, when you switch away and back and after a restart.
- **Room for messages**: the note when an app comes to the front shows for three seconds, and the
  DPI and battery step aside while any note shows.
- The **?** help button is in the left rail below GAMES & APPS, scrollbars flash toward what's out
  of sight, and the Scripts page has **Save to .lua…**.
- A smaller, faster-starting EXE (the zip has a folder version that starts quicker still), Qt's
  dialog buttons in your language, and a rare crash fixed.

**1.0.0 · December 29, 2026**

- The first Windows release: **Windows Mode** (profiles on this PC, as many as you like) and
  **ON-BOARD memory**, G HUB-style rules for games and apps with a wait before letting go, the
  double-click speed beside the DPI, labelled buttons, and the profile and rule on the tray icon.
  [What's different from G HUB](#whats-different-from-logitech-g-hub)

Every change is in [CHANGELOG.md](CHANGELOG.md).

## Overview

An unofficial G HUB alternative for Logitech G502 mice, on Windows 10 and 11. Version 1.0.4 is a
Windows version of [G502 Hub](https://github.com/Ahmedxsaad/g502-hub) 0.11.1 by Ahmed Saad (see
[Credits](#credits)): it talks to the mouse over
HID++ 2.0 and sets up DPI levels and DPI shift, buttons and G-Shift, lighting with live screen, audio
and Lightsync effects, macros, Lua scripts, and rules that change all of it when you start a game or a
video. How it differs from Logitech G HUB is [listed below](#whats-different-from-logitech-g-hub);
what's new compared to the original G502 Hub is in [CHANGELOG.md](CHANGELOG.md), and every change
is listed file by file in [WINDOWS-PORT.md](WINDOWS-PORT.md).

Profiles can live on this PC (**Windows Mode**, the default), as many as you like, each with its
own script, picked by your rules, or in the mouse itself (**ON-BOARD memory**), so they work on any
computer with the app closed.

![G502 Hub for Windows: live lighting following the screen, rules for games and apps, and the buttons](docs/screenshots/hero.webp)

## What's different from Logitech G HUB

G502 Hub for Windows does G HUB's job for a G502 in one small program. Here is what it does that
G HUB doesn't, or does its own way.

**Editing and profiles**

- **Nothing changes until you press Save.** Edits to buttons, DPI, lighting, rules, macros and
  scripts wait, with a yellow **Discard** and a dark red **Save** in the top bar (or Ctrl+S), and
  **Esc** puts everything back as it was. G HUB applies each change at once. Lighting still shows
  on the mouse as you change it, and Discard brings the saved colors back.
- **Your profile keeps working with the app closed.** In Windows Mode the profile in use is also
  written into the mouse (slot 1), so it stays after G502 Hub quits, and on any other PC.
- **Profiles, rules and macros are plain files** in `Documents\g502` (with `rules`, `macros` and
  `scripts` folders), easy to back up, copy and share, instead of one database file in AppData.
- **Two ways to keep profiles**, switched from the mark at the top left: as many as you like on
  the PC (**Windows Mode**), or the mouse's own slots (**ON-BOARD memory**).
- **Edit any profile without it taking over**: an **EDITING** chip shows which one, clicking into
  another app asks whether you're done, and edit mode ends by itself after 1 to 15 minutes.

**Rules for games and apps**

- **Fast switching.** Rules check the app in front five times a second, and the card over the tray
  icon shows the new profile a quarter of a second after the switch settles (Windows'
  notifications take a second or more).
- **More to watch for than a program**: an app in front, text in the window title, or what's
  playing in Windows' media controls (a YouTube video, a Spotify song).
- **A wait before a rule lets go** (0 to 10 seconds), so a quick Alt+Tab doesn't swap profiles. The
  taskbar, Alt+Tab and the Start menu never count as another app.
- **+ New rule lists the programs running now** and the ones used recently, or picks any `.exe`.
- **Each profile remembers its DPI level**: switch away and back, or restart the PC, and it's on
  the level you left it on.
- **A rule can change the lighting** while it's on, colors from the game's Steam cover art
  included, and **rules are saved and shared as files** with copies of their profiles.
- **Each rule and profile shows its program's icon**: on the rule's card, beside the profile name
  in the top bar and the profile menu, and on the card over the tray icon.

**Sensitivity**

- **Windows' double-click speed, right beside the DPI**: pick a step from Slow (900 ms) to Fast
  (200 ms), with Windows' default starred, or click the number and double-click three times to
  have **your speed measured and set** for you. G HUB has no double-click setting; normally it's in
  Control Panel.
- **DPI levels are tried on the page before they're saved**, so the mouse doesn't jump around
  while you type values.

**Buttons, macros and scripts**

- **Every button labelled around the mouse**: an oval with its name and what it does, with a line
  to a dot on the button.
- **G HUB-style Lua scripts**, one per profile, with a syntax-checked editor, a log and the API
  reference built in. They import from `.lua` files and Logitech `.xml` profiles, add calls G HUB
  doesn't have (`SetDPI`, `NextDPI`, `SetProfile` and more), and run sandboxed: a runaway loop
  stops cleanly.
- Macros and scripts type with scancodes that follow your keyboard layout (AZERTY, QWERTZ and so
  on).

**Always in view**

- **The tray icon tells you the profile and rule in use** (hover or right-click it), and a small
  card pops up right over it when a rule switches profile. It never takes the focus from a game.
- **Messages get room**: while a note shows after the profile name (a rule taking over as an app
  comes to the front, for three seconds; Saved…), the DPI and battery step aside for it.
- **The battery readout flashes red and green at 20 % and below** when the mouse isn't charging.
- **The window opens where you left it**: same monitor and size, even with monitors scaled
  differently.
- **Scrollbar hints** flash toward the part of a page that's out of sight.

**Safety and openness**

- **A full backup of the mouse's memory** before the first change of each session; every write is
  read back and checked, and the factory profiles are never touched.
- **One program, no background services**: no account, no updater (the update check is off until
  you turn it on), nothing left running when you quit.
- **Open source** (GPL-3), in 13 languages (English and 12 more), Arabic right to left included.

## Supported mice

| | |
|---|---|
| <a href="docs/screenshots/models/g502-hero.webp"><img src="docs/screenshots/models/g502-hero.webp" width="320" alt="G502 Hub with a G502 HERO"></a> | **G502 HERO**<br>Wired (`046d:c08b`). 5 profiles, DPI lights and logo. |
| <a href="docs/screenshots/models/g502-proteus-spectrum.webp"><img src="docs/screenshots/models/g502-proteus-spectrum.webp" width="320" alt="G502 Hub with a G502 Proteus Spectrum"></a> | **G502 Proteus Spectrum**<br>Wired (`046d:c332`). 3 profiles, DPI lights and logo. It has the HERO's shape, so the app shows the HERO's photo. |
| <a href="docs/screenshots/models/g502-proteus-core.webp"><img src="docs/screenshots/models/g502-proteus-core.webp" width="320" alt="G502 Hub with a G502 Proteus Core"></a> | **G502 Proteus Core**<br>The first G502, wired (`046d:c07d`). 3 profiles. Its lights aren't supported yet (it uses an older lighting feature). |
| <a href="docs/screenshots/models/g502-lightspeed.webp"><img src="docs/screenshots/models/g502-lightspeed.webp" width="320" alt="G502 Hub with a G502 LIGHTSPEED"></a> | **G502 LIGHTSPEED**<br>On its cable (`046d:c08d`) or its LIGHTSPEED receiver. 5 profiles, the battery level, DPI lights and logo. |
| <a href="docs/screenshots/models/g502-x-lightspeed.webp"><img src="docs/screenshots/models/g502-x-lightspeed.webp" width="320" alt="G502 Hub with a G502 X LIGHTSPEED"></a> | **G502 X LIGHTSPEED**<br>On its cable (`046d:c098`), its LIGHTSPEED receiver or a POWERPLAY mousepad. 5 profiles and the battery level; it has no lights. |
| <a href="docs/screenshots/models/g502-x.webp"><img src="docs/screenshots/models/g502-x.webp" width="320" alt="G502 Hub with a G502 X"></a> | **G502 X**<br>Wired (`046d:c099`). 5 profiles; it has no lights. |
| <a href="docs/screenshots/models/g502-x-plus.webp"><img src="docs/screenshots/models/g502-x-plus.webp" width="320" alt="G502 Hub with a G502 X PLUS"></a> | **G502 X PLUS**<br>On its cable (`046d:c095`) or its LIGHTSPEED receiver. 5 profiles, the battery level and its lights, all together (each zone by itself isn't supported yet). |

## Before you start: quit G HUB

G HUB rewrites the mouse whenever it runs and can leave it in "host mode", where the profiles
stored in it are ignored. Quit G HUB from the tray, then turn it off in **Task Manager › Startup
apps** ("LGHUB"). G502 Hub shows a red warning while any G HUB process is running. Uninstalling
G HUB is the cleanest choice once you're happy.

## Install

### The EXE

From [Releases](https://github.com/MudMan54/g502-hub-windows/releases), either:

- **`G502Hub-windows-x64.zip`** (recommended): unzip it anywhere and run `G502Hub.exe` in the
  **G502 Hub** folder it makes. The program's parts sit beside it in `_internal`, so it **starts
  faster**. Keep the folder together.
- **`G502Hub.exe`**: one file to put anywhere. It unpacks itself to a temporary folder each time it
  starts, so it takes a few seconds longer to open.

Nothing else is needed. If Microsoft Defender SmartScreen warns about an unknown app, choose
**More info › Run anyway**; single-file Python EXEs are flagged more often than the folder.

### From source

With Python 3.11 or newer (3.13 recommended, 64-bit):

    pip install -r requirements-windows.txt
    pythonw G502Hub.pyw

Double-clicking `G502Hub.pyw` works too. There's no console window either way.

### Building the EXE yourself

Double-click **`build-exe.bat`** in the G502 Hub folder (Python 3.11 or newer, 64-bit, has to be
installed; 3.13 is used when it's there). It makes its own Python environment in `.build-env`,
installs what the build needs into it (the first run downloads them, a few minutes), and builds:

- `dist\G502Hub.exe`, one file
- `dist\G502Hub-folder\G502Hub.exe`, the folder version that starts faster
- `G502Hub-windows-x64.zip`, with the folder version, the readme and the licence, like the release's

Either way the EXE carries only what G502 Hub uses: Qt's parts for 3D, Qt Quick, PDF and on-screen
keyboards, Qt's translations for languages G502 Hub doesn't have, and every Lua but 5.3 are left
out.

The EXE carries the day it was built: once the mouse is found, the top bar shows the version and
that day after the mouse's name ("G502 X PLUS ● v1.0.4 · Jan 1, 2027"), and the About page shows
them too. Run from the Python files, it shows the day that copy was made.

Its own environment keeps the build apart from the Python you use for other things: PyInstaller
won't build with two Qt libraries (such as PyQt5 and PySide6) installed side by side. If
G502Hub.exe is running, it asks you to quit it first, since a running EXE can't be replaced.

From a command prompt: `build-exe.bat test` runs all the tests before building, and
`build-exe.bat clean` starts over with a fresh build environment (after a Python upgrade, say).

By hand, in a Python environment of your own:

    pip install -r requirements-windows.txt pyinstaller
    pyinstaller packaging/windows/G502Hub.spec --noconfirm

Both are written to `dist`. On GitHub, the **Windows** workflow does the same on every push: it
runs all the tests, starts the app once, builds both versions, **starts each built EXE once**
(`G502Hub.exe --startup-check` opens the window, shows every page and closes, so a part left out
by mistake fails the build rather than reaching you), zips the folder version, and attaches the
single EXE and the zip to the release when a `v…` tag is pushed.

## Windows Mode and ON-BOARD memory

Click the G502 Hub mark at the top left and pick **Windows Mode** or **ON-BOARD memory**. Its dot is
cyan in Windows Mode and red with ON-BOARD memory. The same choice is a switch in **Settings ›
Onboard memory**. The app starts in Windows Mode.

**Windows Mode: profiles saved on this PC.**

- **Like G HUB, each game or app has its own profiles.** A rule (**Games & apps**) says which game
  or app, which profiles go with it, and which of them is its default: that one loads while the
  game runs, and the Profile window at the top shows its name. The **Windows** rule is always
  there: it has the profiles no other rule has, and its default (**Windows Default** to start
  with) is used for every game and app without a rule, like G HUB's Desktop: Default.
- **The Profile window shows the active rule's profile**: the game's default while its rule
  matches, the Windows rule's default otherwise (and while G502 Hub is in front).
- **Editing another profile.** Pick a profile in the Profile window to edit it: it's loaded, and
  an amber **EDITING COD ✓** chip sits beside the Profile window. Click the chip when you're done
  (with unsaved changes it asks **Save**, **Discard** or **Cancel**) and the active rule's profile
  loads again.
- **Clicking out of G502 Hub while editing asks "Are you done editing “COD”?"**, on a small card
  at the bottom right of the screen that doesn't take the focus from the app you clicked into.
  **Done** (or **Save** / **Discard**, when there are unsaved changes) lets the rules take over;
  **Keep editing** keeps COD loaded everywhere until you click the chip. Coming back to G502 Hub
  before answering just carries on editing. Leaving G502 Hub without editing anything switches
  to the rules' profile without asking.
- **Edit mode times out.** **Settings › Edit mode › Edit mode ends after** (1 to 15 minutes, 5 at
  first): after that long without a change to the profile or a click or key press in G502 Hub,
  editing ends and the rules' profile loads again (the status line says so). With unsaved changes
  nothing is saved or thrown away on its own: the card asks "Edit mode timed out. Are you done
  editing “COD”?" with **Save**, **Discard** and **Keep editing**, and **Keep editing** starts the
  time over.
- **Windows Default** is always there, and it's the only profile made for you: the first time, it's
  saved from the profile the mouse runs (with its Lua script and the buttons the app runs). It
  can't be renamed or deleted. (What slot 1 held before Windows Mode used it is in the backup of
  the mouse's memory.) There are no ready-made rules either: you add the ones you want.
- Every profile is a file in **Documents\g502**, one `.g502profile` file each. The rules are in its
  `rules` folder, the macros in `macros` and Lua scripts you save in `scripts`, and every Load and
  Save opens in the folder that goes with it. Renaming a profile renames it in its rules too;
  deleting it takes it out of them. What 1.0.0 kept in `Documents\G502 Hub` (and an earlier version
  in `%APPDATA%\G502 Hub\profiles`) is moved there at the first start; the status line says so.
- The profile in use is copied into **slot 1** of the mouse when it's loaded or saved, so the mouse
  runs it like any onboard profile, even after the app closes. The mouse's other slots aren't
  touched. (If slot 1 held another profile, it's saved on the PC too, as "Profile 1".)
- Changes wait for **Save**, on every page (buttons, DPI, lighting and the rest). **While anything
  is being edited** (the profile's buttons, Sensitivity, lighting, a rule in its editor, a macro in
  its editor, a Lua script not applied yet), the top bar puts away the **DPI** and **battery** to
  make room for the text after the profile name (**Unsaved**, or **Editing** while an editor is open
  with nothing changed yet), and a yellow **Discard** (black letters) and a dark red **Save** slide
  in at the right and stay until the editing is done. Then the DPI and battery come back. The
  profile name gets a dot while the profile has changes. Ctrl+S saves; saving writes the file and
  the mouse, and the status line says which profile was saved. The top bar's Save and Discard work
  on whatever is being edited: a rule (as **Done**), a macro (as **Save macro**), a script (as
  **Apply**), and the profile. A rule or macro opened and left unchanged closes when you go to
  another page, and the editing ends with it.
- **Discard**, or **Esc**, goes back to how things were before the editing began. Esc doesn't ask
  first; Discard does. In a box being typed in (a DPI value, a name), the first Esc leaves the box
  and the next one discards. Esc in a menu or a dialog still just closes that.
- When a rule switches the profile because an app came to the front, the note after the profile
  name ("Rule “Elden Ring” is on", "Loaded “Souls”") shows for **three seconds**. While it shows,
  and while any other note is there ("Saved…", a problem), the DPI and battery step aside to give
  the words room, as they do while editing, and come back once it's gone.
- On the **Sensitivity** page, DPI levels, the default and shift levels and the report rate are
  tried out on the page first (the mouse's DPI doesn't change while you try values), with the same
  **Discard** and **Save** in the top bar. With ON-BOARD memory on, Save is **Write to mouse**.
- Lighting changes show on the mouse as you make them, on the G502 X models too, so you can see the
  colors before saving. Discard or loading another profile puts the saved lighting back.
- **Save** and **Load**, on the left above Settings: **Save** saves the settings as a profile,
  under the name of the one in use or a new one (a new name becomes the profile in use). **Load**
  picks a profile file (one from elsewhere is copied into the profiles folder) and loads it.
- The **Profile** drop-down at the top shows the profile in use and lists only the saved profiles,
  each with the rule it belongs to ("Elden Ring (default)", "Windows"). Pick one to load it.
  **Right-click** a profile for **New profile…**, **Rename…**, **Duplicate**, **Export to a file…**
  and **Delete**.
- **New profile**: the **+ New profile** button beside the Sensitivity title, or right-click the
  Profile window at the top (the one showing WINDOWS DEFAULT) for **New profile…**. It asks for a
  name ("New profile", "New profile (2)" and so on are suggested), makes a profile with the
  mouse's **factory settings** (no script, no buttons the app runs) and loads it to edit, so the
  **EDITING** chip shows. Unsaved changes to the profile in use are asked about first. The name
  can't be Windows Default's or the profile in use. (**Save** on the left makes a copy of the
  settings in use instead.) Add the new profile to a rule on the Games & Apps page.
- Picking another profile with unsaved changes asks first: **Save**, **Discard** or **Cancel**. So
  do switching to ON-BOARD memory and quitting.
- Rules, G9 and scripts never throw changes away or save them without asking: while changes are
  unsaved, a profile a rule asks for waits (the status line says so) and loads once you save or
  discard.
- **G9** (the profile button) loads the next saved profile into slot 1.
- The **Profiles** button on the left is hidden (it shows the mouse's own slots), and the
  **Scripts** page lists only the saved profiles. **Apply** saves a script into that profile's file
  straight away; the script of the profile in use runs. **Save to .lua…** writes the script in the
  editor to a file in `Documents\g502\scripts`, and **Import from .lua / .xml…** opens there.

**ON-BOARD memory: the mouse's own profiles.**

The profiles are the mouse's slots (5 on most G502s, 3 on the Proteus models). Changes are written
to the mouse a moment after you make them, G9 cycles through the slots you include, the Profiles
page manages them, and every slot has its own script on the Scripts page. This is how G502 Hub has
always worked.

Switching to ON-BOARD memory leaves slot 1 holding the last profile you loaded from the PC.
Switching back to Windows Mode starts on Windows Default.

## Games & apps rules

A rule says "while this happens, use these profiles (and this lighting)".

- **In Windows Mode** the page lists the rules for games and apps, each with its profiles (★ is
  its default), and the **Windows** rule last. **+ New rule** adds one: for an app or game you
  used recently, for any program running now with a window (whether or not it's been in front
  yet), or a blank one; **Load…** brings in a rule file. Click a rule to edit it:
  - **Name**, and **When**: an app is in front (games too), the window title contains some text,
    or playing media contains some text. For an app, type its program name or **Pick a
    program…**: the ones seen recently, the ones running now (**Running now: name.exe**), or
    **Browse for a program file…** to pick any program's `.exe`, a game's too.
  - **Wait before letting go**: how long the rule stays on after what it watches for goes away,
    in case it's back at once. **Default for this kind** (0.5 s for an app or a window title, 3 s
    for playing media), **Right away**, or 0.5, 1, 2, 3, 5 or 10 seconds. A rule with its own wait
    says so on its card ("lets go after 2 s").
  - **Profiles**: the rule's profiles; ● marks the default, loaded while the rule matches. ×
    takes a profile out of the rule (it stays saved). **Add a profile…** adds a saved one, or
    **New profile from the settings in use…** saves the settings you're using as a new profile
    and adds it. A profile can be in several rules.
  - **Lighting**: **Don't change** keeps the profile's own lighting; the others (a color, the
    cover art, Lightsync effects) replace it while the rule matches. (Game-driven lighting for
    CS2 and Dota 2 is gone with the game integrations: those rules show the game's cover art.)
  - Only **Done** saves the rule: until then it stays as it was, and the editor's title shows a
    • ("Edit rule •"). **Discard**, beside Done, or **Esc** throws the changes away and goes back
    to the list (a new rule isn't added). Leaving it another way with changes (another page,
    **New**, **Copy**, **Load…**, switching to ON-BOARD memory, quitting) asks first: "The rule
    “COD” hasn't been saved." with **Save**, **Discard** and **Keep editing**. **Done** saves a new rule
    as soon as anything in it is set (just a name will do). A rule without a game or app to watch
    for, or without a profile, is saved but **not used yet**: its card says what's missing ("Not
    used yet: add a profile.").
  - **New** starts another rule, **Copy** opens a copy with the same profiles (to change the game;
    **Done** saves it), **Delete** deletes it (Undo brings it back; its profiles stay saved),
    **Save…** writes the rule as the editor shows it, with a copy of its profiles, to a
    `.g502rule` file, to keep or share, and **Load…** opens one (**Done** adds it): its profiles
    join yours (a different profile with the same name is kept, and the one from the file gets a
    name of its own). **Copy** and **Save…** are also on each rule's **···** menu.
  - The **Windows** rule has no **When** and no lighting: pick which of its profiles is the
    default. It can't be copied, saved or deleted.
  - Rules from earlier versions came over: each one that loaded a profile has it as its only
    profile, and a Windows default rule's profile became the Windows rule's default.
- **With ON-BOARD memory** the page lists ON-BOARD memory's own rules; the first enabled one that
  matches wins. **When** also offers **Windows default (nothing else matches)**: it applies
  whenever no other rule does. The panel has **Wait before letting go** too, a **Profile slot** to
  switch to, and **Delete**, **Cancel** and **Save rule**.
- There's no **A game is running** any more: a game is an app in front, like G HUB. Rules from
  earlier versions for a game's program file became app rules for that program (keeping their
  one-second wait); ones for a Steam game or any game kept their name and profiles but say "Not
  used yet: pick what it watches for." until you pick the game's program.
- When a rule ends, Windows Mode goes back to the Windows rule's default; ON-BOARD memory goes
  back to the slot you were on. Unless the rule sets its own wait, a rule for an app or a window
  title lets go half a second after its window goes; playing media three seconds after (it comes
  and goes for a moment when the next song begins). The taskbar, Alt+Tab, Task View and the Start menu don't
  count as another app: on the way through them, nothing changes.
- **Each profile keeps its own DPI level.** A level picked with the DPI buttons stays with that
  window's profile: it doesn't follow you into the next one, and when you come back (by a rule,
  G9, a script or the Profile drop-down) the profile is on the level you left it on. The levels
  are kept after G502 Hub closes and the PC restarts (renaming a profile keeps its level);
  a profile you haven't left yet starts on its default level. Two windows that use the same
  profile share it, level and all, and the mouse waking up or a save keeps the level you're on. The DPI pop-up doesn't appear for a switch: the one over the tray icon says which
  profile came in.
- Long game names and window titles are cut short in the drop-downs (and shown whole in their
  lists), so the panel always fits.
- **Each rule shows its program's icon**, the one Windows shows for its `.exe`: on its card, beside
  the profile name in the top bar while the rule is on (with the profile's color as a small dot on
  its corner), beside each profile in the Profile drop-down (from the rule it's the default of
  first), on the card over the tray icon, and in **+ New rule** and **Pick a program…**. Rules
  keep only a program's name, so G502 Hub takes the icon the first time the program comes to the
  front, is running, or is picked with **Browse for a program file…**, and keeps it in
  `%LOCALAPPDATA%\G502 Hub\icons`: it still shows after the program closes. Until then, and for a
  window title, playing media or the Windows rule, the card shows a small sign of its kind (a
  gamepad, a magnifier, a playlist, a screen).

## Double-click speed

On the **Sensitivity** page, to the right of the big DPI number: how quickly two clicks must follow
each other to count as a double-click. It's **Windows' own setting** (the one in Control Panel ›
Mouse), so it counts for every mouse and program, in Windows Mode and ON-BOARD memory alike, and
isn't part of a profile.

- The number is the time allowed between the clicks, in ms (milliseconds). The row of steps below
  runs from **Slow** (900 ms) on the left to **Fast** (200 ms) on the right, as Windows' slider
  does.
- **Windows' default, 500 ms, is highlighted**: a cyan ring and a star mark its step, whichever
  speed is chosen, so it's easy to go back to.
- Click a step, or drag along the row, to choose a speed. With the control picked from the
  keyboard (Tab), the left and right arrow keys move a step at a time.
- It takes at once, with no Save or Apply, and stays after Windows restarts.
- **Measure yours**: click the number. It says **Measuring**; double-click on the control three
  times at your usual pace, with a pause between. Each double-click's time shows in green, and a
  dot fills for each. After the third, the speed is set to the quickest step that still takes your
  slowest double-click with 30% to spare (180, 200 and 220 ms → 300 ms; 450, 500 and 520 ms →
  700 ms), it shows in green for a moment, and the status line says what it came to. **Esc**,
  leaving the page or 10 seconds without a click stops it without changing anything. From the
  keyboard, Space or Enter starts it.
- The page shows the speed Windows has each time it opens, so a change made in Control Panel shows
  up here too.

## The Buttons page

Every button has an oval beside the mouse with its name and what it does, like **G4 · BACK**,
with a line to a large dot on the button. The ovals sit in two columns, left and right of the
mouse, so none of them cover each other or the mouse. Click an oval, its dot or the button itself
to pick it. A long mapping
(a macro's name, say) is cut short in its oval and shown whole when the button is picked.

## Settings › Onboard memory and Edit mode

- **ON-BOARD memory**: off is Windows Mode, as above.
- **Edit mode ends after** (Windows Mode): 1 to 15 minutes, 5 at first; see "Edit mode times out"
  above. There are no **Game integrations** settings any more (CS2 and Dota 2 live lighting).
- **Ask before changing the primary and secondary buttons**: on by default. Changing what G1 (left
  click) or G2 (right click) does, on either layer, asks first and says what the button will do
  instead. Removing the only left click always asks, whatever this switch says.
- **Erase onboard profiles** (shown with ON-BOARD memory): pick the profile slots to erase. At
  least one always stays. A backup of the whole onboard memory is saved first, every time. Erased
  slots leave the profile cycle (the mouse moves off the active one if you erase it) and are
  filled from their factory profile when you next use them. **Restore a backup…** on the Profiles
  page brings them back.

## About

The About page says this is the **Windows-only version** and who made it, next to G502 Hub's own
author and the projects it's built on, with the version and the day it was built ("Version 1.0.4 ·
built Jan 1, 2027"; also in **Copy for a bug report**). The same version and day follow the
mouse's name in the top bar once the mouse is found.

## What works on Windows

| Feature | How it works |
|---|---|
| DPI, report rate, buttons, G-Shift, onboard lighting, profiles, on-mouse macros, backups | HID++ through `hidapi` |
| Battery level | From the mouse (0x1004), or its voltage (0x1001 on the G502 LIGHTSPEED); at 20 % and below (not charging) its background flashes red and green in the top bar |
| Toggle buttons, macros played by the app, Lua scripts | `SendInput` with keyboard scancodes |
| Key names and typed text | The active Windows keyboard layout (AZERTY, QWERTZ and so on) |
| `IsModifierPressed()` and lock keys in Lua | Asked from Windows directly; no setup |
| Screen sampler | GDI copy of one monitor, scaled down to 64×36 by the graphics driver |
| Audio visualizer | WASAPI loopback of the default playback device (`soundcard`) |
| "An app is in front" / "window title contains" rules | The foreground window and its program |
| "Media contains" rules | Windows' media controls (the same sessions as the volume popup) |
| Cover art colors of a game | The Steam game Steam reports as running, and its cover in the Steam library |
| Start with Windows | `HKCU\…\CurrentVersion\Run`, starting in the tray |
| Double-click speed | Windows' double-click time (`GetDoubleClickTime`, saved with `SystemParametersInfo`), for every mouse and program |
| Window position | Saved in the settings a moment after the window moves or resizes, and on closing: it opens on the same monitor, at the same size, maximized if it was |
| DPI / profile popup | Drawn by the app near the bottom of the screen the pointer is on |

## Windows notes

- **The tray icon** says which profile and rule are on: hover it for a pop-up ("Profile: COD",
  "Rule: Call of Duty"), or right-click it for the same two lines (clicking either opens the
  window), **Open G502 Hub** and **Quit**. Minimized to the taskbar, the window's own pop-up there
  says them too. Live lighting is turned on and off on the Lighting page.
- **A pop-up over the tray icon when the profile switches**: a small card right above the icon,
  "Profile: COD" and "Rule: Call of Duty", for 2.5 seconds. G502 Hub draws it itself, so it shows
  at once (a quarter of a second after switching settles; quick Alt+Tabs give one, for where you
  end up), a newer one replaces it straight away, and it never takes focus or clicks, so a game
  keeps both. Windows' own notifications were too slow for this: they take a second or more to
  slide in and queue up behind each other. Not while G502 Hub is in front, nor for the profile it
  starts with; in ON-BOARD memory, slot changes already show the on-screen popup. With the icon
  hidden in the tray's overflow (˄), the card shows by the clock instead: drag the icon onto the
  taskbar to have it right above. **Settings › Pop-up from the tray icon when the profile
  switches** turns it off.
- **The running mouse.** The app's icon is a mouse (the rodent) that runs on the taskbar button
  and in the tray while G502 Hub is open. **Settings › App icon** puts it on a black tile
  (**Dark**, the default) or a white one with a grey edge (**Light**, for a light taskbar); it
  changes at once. **Settings › Running mouse icon** makes it stand still. Both settings are
  kept. Shortcuts and the EXE in Explorer show the Dark one standing still: Windows can't move an
  icon file, and the EXE's icon is fixed when it's built.
- **More of the page below (or above)?** When a page doesn't fit the window, its scrollbar
  flashes toward the rest of it: small pills light up one after another from the scrollbar's
  handle toward the part out of sight, three times. That happens when the page opens, when the
  rule or macro editor opens or closes, or when the window gets too short for it, and stops as
  soon as you scroll. Scroll to the bottom and it flashes upward (more above); back at the top, it
  flashes downward (more below).
- **The ? help button** is in the left rail, just below **GAMES & APPS**; its menu opens beside it.
- **The window opens where you left it**: same monitor (with one or several), same size, maximized
  if it was, also with monitors scaled differently (say 150 % and 100 %): it's placed on its
  monitor before it appears, and for its first second anything that moves it off is undone. If
  that monitor isn't connected any more, or the layout changed so it would be off every screen,
  it opens on the main monitor instead, centred and no larger than it.
- **Games run as administrator.** Windows doesn't let a normal program send keystrokes to a game
  running as administrator. If toggles, app macros or Lua scripts do nothing in such a game, run
  G502 Hub as administrator too. Everything stored on the mouse works regardless.
- **App names in rules** are the program's file name without `.exe`, in lower case (`chrome`,
  `spotify`, `cs2`). The Games & apps page shows what's in front.
- **Media rules in browsers.** Windows' media controls give the title and channel but not the page
  address, so G502 Hub reads the browser window's title instead. Rules like "YouTube" match
  because the tab title ends in "- YouTube".
- **Screen sampler.** Works with desktop apps, videos and borderless or windowed games. Exclusive
  fullscreen games and DRM-protected video can come out black, as with any screen copy. **Pick
  another screen** under the live preview moves to the next monitor.
- **Audio visualizer** follows the default playback device.
- **Screen brightness keys** can't be sent on Windows; a button or macro set to them does nothing.
- **Updates.** The update check is off until you turn it on in About; it watches this version's
  [releases](https://github.com/MudMan54/g502-hub-windows/releases), not the original G502 Hub's
  (those are for Linux). Until the first release is out it just finds nothing newer.

## Where things are kept

| What | Where |
|---|---|
| Profiles saved on this PC (with their scripts) | `Documents\g502\*.g502profile` |
| Rules, both modes' (one file each, named after the rule) | `Documents\g502\rules\*.g502rule` |
| Macros (one file each, named after the macro) | `Documents\g502\macros\*.g502macro` |
| Lua scripts saved with **Save to .lua…** (and where **Import** starts) | `Documents\g502\scripts` |
| Settings, the onboard slots' scripts, each profile's DPI level | `%APPDATA%\G502 Hub\settings.json` |
| Backups of the mouse's memory | `%LOCALAPPDATA%\G502 Hub\backups` |
| The mouse photo, cover art | `%LOCALAPPDATA%\G502 Hub` |
| Programs' icons for the rules (a PNG each) | `%LOCALAPPDATA%\G502 Hub\icons` |

A saved profile is also an ordinary exported profile: on another PC, **Import from a file…** on a
slot takes it (its macros stay behind, as with any shared profile). A file in the `rules` folder is
also an ordinary rule file: **Load…** takes it (without copies of its profiles, which are saved
next to the folder). Since **Save…** and **Load…** open in the `rules` folder: a rule saved there
under a new name is an extra rule at the next start, and loading one that's already there adds a
copy. Documents is the folder Windows has for it (`C:\Users\<you>\Documents` unless it's been
moved to OneDrive or another drive). Rules kept in the settings by earlier versions move to the
`rules` folder at the first start, and macros the settings held before 1.0.1 to `macros`.
Scripts stay inside their profiles; the `scripts` folder is only where **Save to .lua…** and
**Import from .lua / .xml…** open.

The picture of the mouse is Logitech's product photo. The app downloads it once from
logitechg.com the first time it sees the mouse; it isn't part of this program (see NOTICE.md).

## Safety

A full backup of the mouse's memory before the first change of each session, only the user profile
area is ever written (never the factory profiles), every write is read back and checked, bytes the
app doesn't understand are kept, and live effects only change the lights' RAM. Profiles on the PC
are written to a temporary file first, so a crash never leaves half a profile.

## Reporting a problem

Open an issue on [this version's GitHub page](https://github.com/MudMan54/g502-hub-windows/issues)
(not the original G502 Hub's: it's for Linux). From the Python files, run it from a console with
tracing on, which prints every HID++ report:

    set G502HUB_TRACE=1
    python -m g502hub.gui

Include that output and what **About › Copy for a bug report** copies.

## Tests

    set QT_QPA_PLATFORM=offscreen
    python -m pytest -q

`tests/test_windows.py` plays a LIGHTSPEED receiver with a G502 X PLUS paired, built from the X
PLUS's real memory dump; `tests/test_pc_profiles.py`, `test_pc_rules.py` and `test_pc_pages.py`
run Windows Mode against it (Windows Default, saving, loading, G9, waiting rules, the rule panel and
the drop-down actions). The tests also run on other systems, with the Windows parts simulated.

## Credits

**G502 Hub** was made by **Ahmed Saad**: [ahmedxsaad.me](https://ahmedxsaad.me) ·
[GitHub](https://github.com/Ahmedxsaad) · [LinkedIn](https://www.linkedin.com/in/ahmedsaad0/).
This Windows version is built from his [G502 Hub 0.11.1](https://github.com/Ahmedxsaad/g502-hub):
the way it talks to the mouse, the onboard memory format, the pages, the lighting effects, the
macros and the safety rules are his work. What changed for Windows is listed in
[WINDOWS-PORT.md](WINDOWS-PORT.md).

G502 Hub is built on the public work of [libratbag](https://github.com/libratbag/libratbag),
[Solaar](https://github.com/pwr-Solaar/Solaar),
[cvuchener/hidpp](https://github.com/cvuchener/hidpp),
[OpenRGB](https://gitlab.com/CalcProgrammer1/OpenRGB) and the Linux kernel's
`hid-logitech-hidpp` driver, whose notes on Logitech's HID++ protocol helped map the mouse (see
[docs/protocol.md](docs/protocol.md)).

The Lua scripting runtime is adapted from [pxmouse](https://github.com/Gianlz/pxmouse) by Gianlz
(MIT licence). The icons are [Lucide](https://lucide.dev) (ISC licence), the font is
[Inter](https://github.com/rsms/inter) by The Inter Project Authors (SIL Open Font Licence), and
the app runs on [Qt 6 / PySide6](https://www.qt.io/qt-for-python),
[NumPy](https://numpy.org), [hidapi](https://github.com/trezor/cython-hidapi),
[soundcard](https://github.com/bastibe/SoundCard), [pywinrt](https://github.com/pywinrt/pywinrt)
and [lupa](https://github.com/scoder/lupa). Their licences are listed in [NOTICE.md](NOTICE.md).

Ahmed Saad, the protocol projects and pxmouse are also credited on the app's About page.

## Licence

[GNU GPL v3 or later](LICENSE), like G502 Hub. See [NOTICE.md](NOTICE.md) for trademarks, the
mouse photo and third-party components.

An unofficial, independent project. Not affiliated with, endorsed or supported by Logitech.
Logitech, Logitech G, G HUB, LIGHTSYNC, HERO and G502 are trademarks of Logitech Europe S.A.
