# Changelog

## 1.0.4 (2027-01-01)

### Changed

- **A new app icon: a running mouse** (the rodent), grey with pink ears, nose, paws and tail, on a
  black tile, in place of the dark tile with a cyan dot. While G502 Hub is open
  it runs on the taskbar button and in the tray (legs striding, tail waving, ears and nose
  twitching; eight frames a stride, ten a second). **Settings › App icon** picks a black tile
  (**Dark**, the default) or a white one with a grey edge and an outlined mouse (**Light**), and
  **Settings › Running mouse icon** makes it stand still. The EXE's icon is a still frame of the same drawing, written by `tools/make_icon.py`; at
  24 px and smaller the mouse is drawn closer and bolder so it stays clear.
- **Low battery**: at 20 % and below (it was under 20 %), when the mouse isn't charging, the
  battery readout's background flashes red and green, half a second each, with the level and the
  percentage in white on both.

## 1.0.3 (2027-01-01)

### Added

- **Each rule shows its program's icon**, taken from its `.exe`: on the rule's card, beside the
  profile name in the top bar while the rule is on (the profile's color as a dot on its corner),
  beside each profile in the Profile drop-down, on the card over the tray icon, and in **+ New
  rule** and **Pick a program…**. The icon is kept (in `%LOCALAPPDATA%\G502 Hub\icons`) from the
  first time the program comes to the front, runs or is picked with **Browse for a program
  file…**, so it shows after the program closes. Rules for a window title, playing media and the
  Windows rule show a small sign of their kind.

## 1.0.2 (2026-12-31)

- The GitHub build uses the Node.js 24 versions of its actions. No changes to the app.

## 1.0.1 (2026-12-30)

### Changed

- **Everything is kept in `Documents\g502`**: profiles there, rules in `rules`, macros in `macros`
  and Lua scripts you save in `scripts`. Every Load and Save opens in the folder that goes with it
  (rules, profiles, macros, scripts). What 1.0.0 kept in `Documents\G502 Hub` moves over at the
  first start.
- **Macros are files** now, one `.g502macro` each in `Documents\g502\macros`, instead of entries in
  the settings file; the ones there move at the first start.
- While anything is being edited (buttons, Sensitivity, lighting, a rule, a macro, a Lua script),
  the top bar puts the DPI and battery away to make room for the text after the profile name, and
  **Discard** and **Save** slide in at the right and stay until the editing is done. Then the DPI
  and battery come back. **Save** is dark red with white letters and **Discard** yellow with black
  letters, the same size. The text says **Unsaved** (it was "Unsaved changes: press Save"), or
  **Editing** while an editor is open with nothing changed. A rule or macro opened and left
  unchanged closes when you go to another page, and the editing ends with it.
- **Esc** discards the edits: the profile goes back to how it was before the editing began.
- Sensitivity changes use the top bar's **Discard** and **Save** too, instead of an **Apply** bar
  of their own.
- The rule editor has a **Discard** button beside **Done**, and **Esc** there discards the changes
  without asking.
- The message after the profile name when an app comes to the front (the rule that took over, the
  profile loaded) shows for three seconds. While it, or any other message, shows there, the DPI
  and battery step aside to give it room, and come back once it's gone.
- The **?** help button moved from the top bar to the left rail, below **GAMES & APPS**.
- The Scripts page has **Save to .lua…** to write the script in the editor to a file.
- **Double-click speed measuring**: click the number beside the DPI and double-click three times at
  your usual pace; the speed is set to the step that suits you, with room to spare. This replaces
  double-clicking the number to try the speed.
- When a page doesn't fit the window, its scrollbar flashes in turn toward the rest of the page.
  It does this again when the rule or macro editor opens or closes; at the bottom it flashes up
  (more above), and back at the top it flashes down (more below).
- A smaller EXE: Qt's parts for 3D, Qt Quick, PDF and on-screen keyboards, Qt's translations for
  languages G502 Hub doesn't have, and every Lua but 5.3 are left out.
- The zip now holds a **G502 Hub** folder with `G502Hub.exe` and its parts beside it, which starts
  faster than the single `G502Hub.exe` (still offered on its own). The build starts each EXE once
  before it's released.
- Leaner while running: edit mode no longer reads the settings file on every click, key and scroll,
  and the mouse picture's lights and the screen preview stop while the window is minimized.
- Code the app never used, left over from the Linux version, is gone.

### Fixed

- The README's **Credits** section is back (it was left out of 1.0.0's README): G502 Hub's author
  Ahmed Saad, the projects whose HID++ notes it's built on, pxmouse for the Lua runtime, and the
  icons, font and libraries. The keyboard monitor's source again says it's adapted from pxmouse.
- In Windows Mode, a DPI level picked with the mouse's DPI buttons followed you into the next
  window's profile. Now each profile keeps its own level: switch away and back, and it's on the
  level you left it on, also after G502 Hub closes and the PC restarts. A profile not left yet
  starts on its default level. The same profile written again (the mouse waking up, a save) keeps
  the level you're on, and the DPI pop-up doesn't appear for a profile switch.
- Qt's own buttons (Yes, No, Save, Cancel in its dialogs) stayed in English whatever the language:
  their translations were looked for in Linux folders. They now come from Qt's translations, which
  the EXE carries for G502 Hub's 12 languages.
- A rare crash: Python's garbage collection could free a part of the window on a background thread
  (the one talking to the mouse), leaving its timers to fire later on freed memory. Collection now
  runs on the window's own thread only.

## 1.0.0 (2026-12-29)

The first release of G502 Hub for Windows, made from [G502 Hub](https://github.com/Ahmedxsaad/g502-hub)
0.11.1 by Ahmed Saad. It runs on Windows 10 and 11 and talks to the mouse the same way (HID++ 2.0),
with the same pages, safety rules and onboard memory format. Below is what's new compared to the
original; every file-level change is in [WINDOWS-PORT.md](WINDOWS-PORT.md).

### New features

**Windows Mode and ON-BOARD memory**

- **Windows Mode** (the default): profiles saved on this PC, as many as you like, each with its
  own Lua script. The profile in use is copied into slot 1 of the mouse, so the mouse keeps running
  it with the app closed.
- **ON-BOARD memory**: the mouse's own profile slots, as in the original. Switch between the two
  from the G502 Hub mark at the top left or in Settings.
- Profiles are kept as files in **Documents\G502 Hub**, and **Windows Default** is made from the
  mouse's settings on first start.
- The **Profile** drop-down lists the saved profiles with the rule each belongs to. Right-click a
  profile for **New profile**, **Rename**, **Duplicate**, **Export** and **Delete**.
- **+ New profile** beside the Sensitivity title makes a profile with the mouse's factory settings.
- **Save** and **Load** in the left rail; **Save** / **Discard** in the top bar and **Ctrl+S**.
  Nothing unsaved is thrown away without asking.
- Lighting changes show on the mouse as you make them, before you save.

**Rules (Games & Apps), the G HUB way**

- Each rule (a game or app) has its own profiles and a ★ default, loaded while the rule matches.
  The **Windows** rule is used when nothing else matches and while G502 Hub is in front.
- Rules are kept as files in **Documents\G502 Hub\rules**, one per rule, with **Save…** and
  **Load…** to share them.
- **+ New rule** lists the programs used recently and every program running with a window.
- Each rule has its own **wait** before it lets go (0 to 10 seconds), so a quick Alt+Tab doesn't
  switch profiles.
- A rule changes only when **Done** is clicked; leaving with changes asks Save, Discard or Keep
  editing.
- An **EDITING** chip shows a profile picked to edit. Leaving G502 Hub while editing asks whether
  you're done, and edit mode ends after 1 to 15 minutes without use (set in Settings).
- No ready-made rules or profiles: you start with Windows Default only.

**Sensitivity**

- **Double-click speed**, to the right of the DPI: Windows' own setting, from Slow (900 ms) to Fast
  (200 ms), with Windows' 500 ms default ringed and starred. Double-click the number to try it.
- G6 is called G6, and its level DPI shift, everywhere.

**Buttons**

- Every button has an oval beside the mouse with its name and what it's mapped to, with a line to
  a dot on the button. Click an oval, its dot or the button to pick it.

**Tray icon and window**

- The tray icon's menu and hover text show the profile and rule in use.
- A pop-up over the tray icon when the profile switches, with the rule that switched it (instant,
  click-through, never takes the focus; can be turned off in Settings).
- The window opens where it was left: same monitor, size and maximized state, also on monitors
  with different scaling.
- The battery level flashes red under 20 % when the mouse isn't charging.
- The version and build date show beside the mouse's name and on the About page.

**Windows itself**

- The mouse through `hidapi`; macros and scripts type through `SendInput` with scancodes; key names
  follow your keyboard layout (AZERTY, QWERTZ and so on).
- Live lighting: the screen sampler copies a monitor through GDI, and the audio visualizer listens
  to the default playback device through WASAPI.
- "Media contains" rules read Windows' media controls.
- Start with Windows (in the tray), a warning when G HUB is running, and an update check (off until
  you turn it on).
- A single-file **G502Hub.exe**, built by GitHub Actions for each release, and **build-exe.bat** to
  build it on your own PC.
- Every text in 12 languages.
- The Inter font comes with the app, so names and numbers look the same on every PC (Windows
  doesn't have it, and a wider stand-in font cut some names short).

### Removed

- The Linux parts: the LIGHTSYNC bridge for Proton games, udev, KWin, the Linux packages and
  installer, the website and the self-updater.
- The game integrations (CS2 and Dota 2 live lighting), the "A game is running" trigger (a game is
  an app in front now; earlier rules come over as app rules), and the ready-made rules.
