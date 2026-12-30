# Desktop VST3 build

Any port built from a `vst.json` with the generic wrapper can also be built as a VST3 plugin for a desktop DAW on Linux,
from the same engine and parameters. This is for local use beside the device build: MPC OS loads only VST2
(docs/NOTES.md, "VST3: not supported by MPC OS"), so `tools/build_port.sh` stays the build that goes to a device, and
nothing here changes it.

```sh
tools/build_vst3.sh <port>/vst.json             # <port>/build/vst3/<name>.vst3
tools/build_vst3.sh <port>/vst.json --install   # and copy it to ~/.vst3
tools/test_vst3.sh <port>/vst.json              # offline test under ASan/UBSan (below)
```

Build the port's skin first with `tools/build_port.sh` (it writes `build/skin/`), or set `VST3_SKIN` to a built skin folder.
The plugin window then shows that skin (below). Without a skin it has no editor, and the DAW shows its generic parameter view.

It uses the host's `gcc`/`g++`, with no Docker, and builds for the machine it runs on (x86_64 or aarch64 Linux). Ports with
their own hand-written wrapper, or no `params`/`build.sources` in `vst.json`, are not covered.

**Status (2026-10-30):** the wrapper and its editor pass their tests offline. Six ports load in Reaper 7.82 on Linux
(Hyprland, Reaper under Xwayland), and their plugin windows show the port's MPC skin with live values.

![Keyscope in Reaper: the KEY page of its MPC skin, scaled to a tiled window](images/desktop-vst3/reaper-keyscope.png)

![Stompbox in Reaper: the INPUT page, with each knob named by the chosen model](images/desktop-vst3/reaper-stompbox.png)

![Chordsmith in Reaper: the PLAY page](images/desktop-vst3/reaper-chordsmith.png)

## Windows (prepared, 2026-10-31, offline under Wine only)

`VST3_TARGET=windows tools/build_vst3.sh <port>/vst.json` cross-builds a 64-bit Windows bundle,
`<name>.vst3/Contents/x86_64-win/<name>.vst3`, with mingw-w64 (`x86_64-w64-mingw32-gcc`). The DLL is static (engine, winpthreads
and the C++ runtime), exports `GetPluginFactory`, `InitDll` and `ExitDll`, and `plugin_dir.h` finds its folder with
`GetModuleFileName`. `VST3_TARGET=windows tools/test_vst3.sh <port>/vst.json` builds the same and runs `vst3_host_test.c`
(built for Windows) under Wine: factory, parameters, audio at three rates, state.

What is not done:

- **Not run on a real Windows host or DAW.** Wine passes the test with `poc/uiprobe`; nobody has loaded a bundle in a
  Windows DAW yet. Copy the bundle to `C:\Program Files\Common Files\VST3`. `--install` is Linux-only.
- **No editor.** `vst3_editor.c` is X11 + cairo + FreeType; a DAW shows its generic parameter view. A Windows editor needs a
  `"HWND"` platform type view and a window/paint layer in place of the X11 one (cairo's win32 surface, or GDI), and cairo and
  FreeType built for mingw (not packaged here). The skin loading and drawing code is platform-neutral and can stay.
- **Engines are POSIX code.** The wrapper builds, but an engine that includes `dlfcn.h`, `unistd.h`, ALSA or similar
  (the Maschine engine does) needs those parts guarded for `_WIN32` first. Self-contained engines such as the probes build as is.
- No installer or catalog entry for Windows binaries.

## macOS and releases (2026-11-12)

`VST3_TARGET=macos tools/build_vst3.sh <port>/vst.json` (on a Mac) builds a universal bundle (arm64 + x86_64, macOS 10.13+):
`Contents/MacOS/<name>`, `Info.plist`, engine data (`MODULE_SUBDIR`) in `Contents/Resources/<subdir>` (Contents/MacOS holds
only code, for signing), ad-hoc signed. The editor is `wrapper/vst3_editor_mac.m`: an NSView that shows the page cairo draws,
at the screen's pixel density, with a 33 ms NSTimer on the main run loop; its Objective-C class name carries the plugin's
name, uid and version, since every plugin in a process shares one class namespace. It needs a static universal cairo
(`tools/build_cairo_macos.sh <prefix>`, then `CAIRO_PREFIX=<prefix>`); without one the bundle has no editor.
`VST3_DATA=<folder>` copies the engine's data into the bundle (any target).

Windows layout (2026-11-12, user report: MPC 3 on Windows did not list bundle folders, while single-file VST3s in the
same folder showed): releases ship `<name>.vst3` as one file, with a `<name>\` folder beside it for the skin and engine data
(`flat_dir()` in vst3_wrap.c finds it; a bundle still works). build_vst3.sh writes it to `build/vst3/windows/`.

Windows (2026-11-12): the same editor in a child HWND (`wrapper/vst3_editor_win.c`: WM_TIMER tick, SetDIBitsToDevice, window
class named per plugin and version and unregistered with the last view), built when `CAIRO_PREFIX` points at a static
mingw cairo (`tools/build_cairo_windows.sh <prefix>`, cross-built on Linux). `vst3_host_test` opens it in a real window under
Wine (paint, click, drag, wheel, close).

Programs (2026-11-12): both "presets" (NPRESETS) and "programs" (PROG_PARAM, the engine's preset parameter) ports get the
program-change parameter and an IUnitInfo program list (one root unit, list 1), and a program picked on the page or by the
engine is sent to the host through outputParameterChanges. Before, PROG_PARAM ports had no program parameter, so MPC
Desktop showed "*" for the program name, and NPRESETS ports had no IUnitInfo (user report on macOS: OB-Xd and Sonix showed
"*", OxZygen kept "Init" after a preset change). `vst3_host_test` checks the list's names against the parameter's.

Program names, follow-up (2026-11-12, user video, MPC 3 on macOS with Sonix): a program picked in the host showed, but one
picked on the page (the engine's own browser) left the host's Preset field on the old name. The editor now tells the host
from its UI-thread tick: beginEdit/performEdit/endEdit on the program parameter, then restartComponent(kParamValuesChanged).
A program set on the controller (setParamNormalized) also reads back at once, before process() applies it.

Program changes, second follow-up (2026-11-12, user on MPC 3 macOS/Windows: the Preset field kept the first name plus "*"):
a program change no longer reaches the host as parameter edits. For 0.6 s after one (a preset may load over several blocks)
process() sends no parameter changes, then the UI tick restarts with kParamValuesChanged so the host re-reads every value; a
host pick (setParamNormalized on the program parameter) is applied there and then, as JUCE plugins do, and restarts at once.
"live" parameters (meters, an orb) are read-only and never sent as changes. Checked offline with a JUCE 8 host on Linux:
picks read back by name, 0 parameter edits after them (OxZygen, Sonix, OB-Xd). Momentary buttons hold for at least 2048
engine frames, so a click whose press and release land in one host block still reaches the engine.

Host parameter list (2026-11-13, user report: MPC 3's controller-mode screen showed "random parameters"): tools/gen_vst.py
`host_hidden` marks everything that isn't a sound control (a layout knob, slider, switch, option row or Q-Link) as kIsHidden and
not automatable, the way JUCE plugins mark their MIDI helpers: theme, browser, page and list controls, buttons, readouts, meters,
"live"/"legacy" values and the engine's program parameter. They still work from the plugin's page and in saved state, and never
go out as parameter changes. Checked with a JUCE 8 host: Sonix offers 61 automatable parameters (was about 150 incl. internals).
User check (MPC 3, 2026-11-13): Dexed shows the same fixed Preset name after a preset change inside it, so that field not following
a pick on a plugin's own page is MPC 3's behaviour, not something a plugin can change.

Window size (2026-11-12): right-click (Control-click on macOS) the window for 50-125%; one setting for every plugin built with
this wrapper (`mpc-vst3-window-size.txt` in ~/Library/Preferences, %APPDATA% or ~/.config), default 75%; the host is asked
to resize with IPlugFrame::resizeView.

Gatekeeper: a bundle downloaded in a browser is quarantined, and without Apple notarization macOS refuses it ("can't be
verified"). `tools/install_mac_vst3.sh` installs with curl (no quarantine) and clears the flag from copies already downloaded;
each macOS zip's README gives its one-line command. With the optional workflow secrets `MACOS_CERT_P12`, `MACOS_CERT_PASSWORD`,
`APPLE_ID`, `APPLE_TEAM_ID`, `APPLE_APP_PASSWORD` (an Apple Developer Program account; callers pass `secrets: inherit`), the
macOS job signs with the Developer ID (hardened runtime), notarizes and staples, and the prompt goes away for everyone.

Releases: `vst-release.yml` with `desktop: true` (and `desktop_data: <data folder>`, `desktop_targets` default
`["macos", "windows"]`) runs `tools/release_vst3.sh` after the device zip, on a macOS runner and on Linux (mingw, tested under
Wine), and attaches `<Name>-<version>-macos-vst3.zip` / `-windows-vst3.zip` to the same draft. The macOS job also uploads the
editor's pages as drawn by the bundle (`shots/`) for review. Windows builds force-include `wrapper/win_compat.h` (`mkdir`).

Why: MPC Desktop's controller mode opens the device's projects on the computer, and a desktop host can't load the device's
ARM VST2, so without a desktop build of the same identity the track comes up empty. Status: offline (Linux host test,
Windows under Wine); the macOS build runs in CI; **not yet opened in MPC Desktop with a device project** (docs/NOTES.md when it is).

## Audio Unit for Logic Pro and GarageBand (2026-11-13, CI: auval -strict on a macOS runner)

`VST3_TARGET=macos` also builds `<name>.component` (AUv2) next to `<name>.vst3`. `wrapper/au_wrap.m`, linked into the same
binary, is an AU that drives the port's own VST3 interfaces in process, so sound, skin window, programs, state and the
window-size menu are the VST3's:

- Type `aumu` (instrument) or `aufx` (`PLUG_EFFECT`); subtype = the vst.json `uid`; manufacturer = vst.json `au_manufacturer`,
  or the first four letters of `vendor` with a capital first letter. Keep all three fixed across releases (Logic saves by them).
- Logic lists Audio Units under a vendor: vst.json `au_vendor` (else `vendor`). Give every plugin of one maker the same
  `au_vendor` and `au_manufacturer`, or Logic shows them under separate vendors.
- The VST3 shows `au_vendor` (else `vendor`) as its maker too (2026-12-30, offline). Its class ID still comes from `vendor` and
  `name`, and the MPC build keeps `vendor` (its folder name), so changing how the maker is written breaks no saved project.
- Parameters: the controls the VST3 lists (not hidden, not the program or bypass parameter); list parameters are Indexed
  with their names, the rest 0..1 with the VST3's value text.
- Factory presets and the present preset: the VST3 program list. Saved state (`ClassInfo`): the VST3 `getState` bytes in
  `vst3-state`, so it is the same text as the MPC's chunk.
- MIDI: notes as VST3 events; CC, pitch bend and aftertouch through `IMidiMapping`. Tempo and transport from the host callbacks.
- Version: a release build reports its own release number (`VERSION` X.Y.Z, set by the workflow) in both Info.plists, the VST3
  class and the AU's `version`; a local build falls back to vst.json `version`. Before 2026-12-30 every release reported vst.json's. macOS
  picks the highest AU `version` when two copies are installed, so an old copy left behind can win: keep one copy.
- Window: the VST3 editor (`NSView`) inside the AU's Cocoa view; Objective-C classes carry `<name>_<uid>_<version>`.

`tools/release_vst3.sh` installs the component on the runner, runs `auval -strict -v <type> <uid> <manufacturer>` (a fail
stops the release) and zips the component on its own as `<name>-<version>-macos-au.zip`, next to the `-macos-vst3.zip`;
`tools/install_mac_vst3.sh` installs either or both; `--check` runs auval on every installed one and prints a pass/fail summary.

## Mono layouts, mouse areas, the output safety net (2026-11-13, offline: tools/vst3_host_test.c; auval in releases)

- Buses: an effect takes mono or stereo in and out (Logic's Mono, Mono -> Stereo, Stereo; the AU lists those three), an
  instrument stereo or mono out. The engine stays stereo: a mono input feeds both sides, a mono output is their average.
  The host test runs every pair and checks a mono output writes one channel only.
- vst.json `"desktop_items"`: a file of desktop-only items, `<page> xy x= y= w= h= key=<param>` in layout.conf
  coordinates (`*` for every page). In the plugin window a press, drag, release or wheel inside goes to the engine as
  `set_param(key, "down|drag|up|wheel+|wheel- <x> <y>")`, x and y 0..1 across the box; the MPC skin never has it. The engine
  reports what it moved with `mpc_engine_changed`. Shapey uses one over its graph to drag bands freely. `edge=<px>`: a
  press that far outside counts too where no control is, since points at the edge are drawn half outside.
- The desktop output silences a sample that is not a number or runs past +-8 (18 dB over full scale), so one bad block
  can't reach the rest of a project. A crash handler was considered and left out: catching a crash inside a host's
  process can't be made safe (the host, Logic's sandbox and its own crash reporter own those signals).

## How it maps onto VST3

`wrapper/vst3_wrap.c` drives the same `mpc_engine_t` as `vst2_wrap.c`, from the same generated `params.h`. The VST3 ABI is
hand-written in `wrapper/vst3_abi.h`, with struct sizes asserted against the SDK's headers; no Steinberg SDK is in this
repository.

- **One object.** The plugin is a single component: processor and edit controller in one object, so the controller
  reads the engine directly and nothing passes messages between them.
- **Sample rate.** The engine still runs at 44100 Hz. `wrapper/resample.h` (windowed sinc) converts on the way in and out
  at any host rate. Its time mapping is exact, so it adds no delay of its own beyond the filter's look-ahead.
- **Blocks and latency.** Audio goes through the engine in 128-frame blocks. An effect reports a fixed latency, which the DAW
  compensates: 128 frames at 44.1 kHz, 179 at 48 kHz, 355 at 96 kHz. An instrument renders ahead on demand and reports none.
  MIDI goes in before the engine block that holds it, or at its exact frame with `SAMPLE_ACCURATE`.
- **Parameters** keep their VST2 index as their VST3 ID, so the numbering is the same in both builds. These are left out
  or added:
  - Popup flags are left out (screen-only).
  - Option lists are list parameters, and whole numbers are stepped.
  - Text readouts (`"display": "string"`) are read-only parameters whose text is the engine's.
  - Host changes are applied in `process()` at the block start.
  - Values the engine changes by itself go back to the host through `outputParameterChanges`. That covers presets,
    `display_rev`, `mpc_engine_changed`, CC-mapped parameters and momentary releases.
- **Bypass.** A bypass parameter is added. A bypassed effect outputs its input, delayed by the same latency, so switching
  never shifts timing. A bypassed instrument goes silent. The engine keeps running either way.
- **Presets.** `vst.json` `"presets"` become a program-change parameter. `"programs"` ports keep their own preset
  parameter.
- **MIDI.** Notes arrive as events. VST3 hosts send CCs, pitch bend and channel pressure only as parameters, so hidden
  parameters (one per controller per channel, through IMidiMapping) turn them back into MIDI bytes for the engine. The CC
  20-35 and NRPN control of `vst2_wrap.c` works the same. Every controller move becomes a message, a repeated value too,
  so NRPN data entry can set two parameters to the same value in a row.
- **Transport.** `HAS_LFO_BPM`, `HAS_TRANSPORT` and `HAS_SONG_POS` read the host's tempo, play state and song position.
- **State.** The engine's `"state"` text when it has one. Otherwise every setting is saved as `key=value` lines, leaving
  out `"live"` values. Program and bypass come after them.
- **Identity.** The class ID is `MPC3`, then the four-character `uid`, then a hash of vendor and name. It is stable across
  builds, so saved projects find the plugin again. With `"VST3_REPLACES_VST2": 1` in `defines` it is instead the ID
  Steinberg's VST2 compatibility gives a VST3 that replaces a VST2 (`"VST"`, the VST2 `uniqueID`, the first nine characters
  of the name in lower case; COM byte order on Windows), the same one JUCE's `JUCE_VST3_CAN_REPLACE_VST2` makes. A host
  that has a project saved with the device VST2 then uses this VST3 for it (below).
- **The same state as the device.** `wrapper/state_text.h` is shared by both wrappers: the VST2 chunk and the VST3 state
  hold the same text, and `setState` also takes a VST2 chunk as a host hands it over (raw, or wrapped as `VstW` + a `CcnK`
  fxBank/fxProgram block). An engine without `"state"` now saves its settings in the VST2 chunk too (2026-11-12; before,
  its chunk was empty and a saved MPC project brought it back at its defaults). `tools/vst3_host_test.c` checks both
  chunk forms (offline).
- **MPC-specific behaviour is left out:** the parameter-0 hold, Q-Link tick counting and settling, button debounce, and the
  UpdateDisplay throttling.
- **`MPC_DESKTOP`.** Every source is compiled with `-DMPC_DESKTOP=1`, so an engine can leave out what only works on a device,
  such as drawing on MPC's screen (the Tuner does this).
- **Engine data.** A port with a `MODULE_SUBDIR` define gets that folder, empty, next to the `.so`
  (`<Name>.vst3/Contents/x86_64-linux/<subdir>`), where its engine looks for data such as DrumGizmo's kits. `--install` keeps
  the files already in the installed bundle's folder.

## The editor: the MPC skin in the plugin window

`wrapper/vst3_editor.c` draws the port's built skin in the plugin window: the same skin the device shows. It reads values
and text from the engine, as the device does. It is built in when the port's skin has been built and cairo, FreeType and
X11 are installed (`pkg-config cairo freetype2 x11`).

- **Skin.** `tools/desktop_skin.py` flattens `TUI.json` into `Contents/Resources/skin/desktop.skin`: one line per image,
  filmstrip, button, label and touch area, in drawing order. It copies the images next to it, and the build adds the
  Titillium Web fonts with their licence (SIL OFL). Items are drawn as `tools/studio.py preview` draws them:
  - filmstrip frames
  - on/off button images
  - `IndexedEnabling` panels and popups
  - value labels, which show the engine's text; name labels show the engine's name for a `dynamic_name` parameter
  - Akai SDK parts a `skin_post.py` adds (Shapey): rows of `ColourBar` or `TrackAndThumb` sliders on consecutive parameters become
    one smooth filled shape or line, `Pitch` envelopes that overlap become one line, an `XYPad` places its image by two parameters, a `ValueSlider` is text you drag
- **What a host lists** comes from the layout's controls (`gen_vst.py host_hidden`). Controls a `skin_post.py` draws aren't in the
  layout: give those parameters `"host": true` (or `false` to leave one out), or a DAW can't see or automate them.
- **Pages.** MPC puts page tabs on its function keys; here a strip above the page holds them. The window is the page
  (1280 x 628) plus the 44 px strip, and resizes keeping that shape.
  Pages on the same function key (FX and FX 2) share one tab, as on the device: click it again for the next one, and dots on
  the tab show which is open (2026-12-30, offline: tools/vst3_host_test.c). A skin can have any number of images; each loads
  when its page is first drawn.
- **Mouse.** A click is a touch:
  - buttons and list options pick their option
  - toggles flip
  - momentary buttons are held while pressed
  - knobs and sliders drag vertically (300 px for the whole range, in steps for stepped parameters)
  - the wheel nudges a control
  - a popup field opens its list; picking an option closes it
- **Host.** It is an X11 view (`X11EmbedWindowID`) in a child window of the host's, with its own X connection. Events and a
  33 ms redraw timer go through the host's `IRunLoop`, as the VST3 rule on Linux requires.
  - Edits reach the host as `beginEdit`/`performEdit`/`endEdit`, so they are automatable and undoable.
  - Read-only parameters and popup flags are kept by the plugin: a click on one is applied in the next `process()`.
  - With no run loop, a thread of the plugin's own runs events and redraws, and all edits go through `process()`.
  - The page is redrawn only when what it shows has changed.
- **Not on the desktop:** the Q-Link knobs and pads, and anything an engine draws straight onto MPC's screen (the Tuner's
  needle; its page shows "NO MPC SCREEN ON THE DESKTOP").

## Testing

`tools/test_vst3.sh <port>/vst.json [--passthrough]` builds the bundle with ASan/UBSan and loads it with
`tools/vst3_host_test.c` the way a DAW does. It checks:

- the factory, and one object answering all three interfaces
- every parameter's info, text and text-to-value round trip
- audio at 44.1, 48 and 96 kHz in uneven block sizes, one of them 16384 frames (an offline render's size: the wrapper
  processes a host block in pieces of 4096)
- that a bypassed effect is its input delayed by exactly the reported latency
- that picking a program reads back and moves parameters
- that CC 1 and pitch bend are mapped, and the readouts after them are printed
- that a parameter set through `process()` survives `getState`/`setState` into a second instance
- the editor: `createView`, the X11 platform type, its size and the shape it keeps when resized
- the editor in a real X11 window that is never mapped (nothing shows on screen), when `DISPLAY` is set:
  - a fake host frame supplies an `IRunLoop`
  - the test clicks a page tab, then a list option on that page
  - the click must reach the host as one `beginEdit`/`performEdit`/`endEdit`, and the value must move once `process()` runs
  - `removed()` must unregister from the run loop and destroy the window

`--shots <dir>` also writes every page as the editor draws it to `<dir>/page<N>.png`, after the audio and MIDI tests so
readouts show something. Use it to look over a skin without a DAW.

`--passthrough` is for an effect that passes audio unchanged, such as an analyser. Its output must then equal its input
at the reported latency, which checks the resampling and the latency together.

Set `VST3_VALIDATOR` to Steinberg's `validator` to also run `validator -e` on the normal build. Build it from the VST3
SDK outside this repo; it needs only the `validator` target. `public.sdk/samples/vst-hosting` also holds a GTK editor
host, so build only that target.

Results on 2026-10-30, offline (x86_64, gcc 15):

- **Keyscope:** passthrough error -86 dB at 44.1 kHz and -85/-84 dB at 48/96 kHz. That is the engine's 16-bit audio, not the
  converter. Its readouts named the test tones' chord (A5) and key (A major) at 48 kHz. `validator -e`: 537 passed, 0
  failed.
- **A test synth with presets and `SAMPLE_ACCURATE`:** `validator -e`: 537/537.
- **Passing `test_vst3.sh`:** Tuner, Maschine Group (the same output at all three rates), DrumGizmo, Chordsmith, Groover,
  Plugin Manager, and the `poc/` probes.
  - Maschine's LeakSanitizer report comes from ALSA's config cache, and `test_port.sh` shows the same.
- **With the editor (2026-10-30, offline):** Keyscope, Chordsmith, Groover, Tuner, DrumGizmo and Stompbox pass `test_vst3.sh`
  under ASan, with the hidden window drawn. `validator -e` gives 537/537 for each, and every page snapshot was checked
  against the skin.
  - In Keyscope, Chordsmith, Tuner and DrumGizmo the window test clicked a list option. Groover and Stompbox have none that
    is always shown, so they were only drawn.
  - Stompbox needs `ASAN_OPTIONS=alloc_dealloc_mismatch=0` (upstream guitarix), as its own tests do.
  - The test found that cairo caches a copy of each image drawn onto an X surface, which kept the X connection alive after
    `removed()`. The editor now draws into an image and copies that to the window.
- **Reaper 7.82, Linux (Hyprland, Reaper under Xwayland), 2026-10-30:** Keyscope, Stompbox, Groover, Chordsmith, DrumGizmo and
  the Tuner each loaded from `~/.vst3`, and their windows opened and drew their skins. A tiled window scaled the page up.
  Nothing was clicked in Reaper; mouse input is covered by the offline window test only.

## MPC desktop software (MPC 3, VST2 with the MPC skin)

MPC 3 on Windows and macOS, **3.10.2 or later** (Akai MPC Plugin SDK 1.2, `docs/desktop-gui.md`), loads the same kind of
plugin folder as a standalone MPC from `<Documents>/MPC 3/VST2 Plugins` (also `C:\ProgramData\Akai\MPC 3\VST2 Plugins`,
`~/Library/Application Support/Akai/MPC 3/VST2 Plugins`) and draws the plugin's own `Plugin Skins/` in its plugin window
(and, for an instrument, in the Program Edit panel). `tools/build_mpc_desktop.sh <vst.json> [windows|macos]` builds that
folder from a port (after `build_port.sh`, whose skin it copies): `build/mpc-desktop/<Manufacturer> - VST - <Name>/` with
`plugin.json` (`windows-intel64`, or `macOS-arm64` and `macOS-intel64`), the binary at the folder root (so `mpc_plugin_dir()`
finds the folder's files) and the skin unchanged. Sources get `-DMPC_DESKTOP=1 -DMPC_DESKTOP_VST2=1`.

- **windows**: mingw-w64 (the `shapey-ci`/GitHub Ubuntu toolchain), static; exports only `VSTPluginMain`/`main`, imports
  only `KERNEL32` and `msvcrt`. `tools/vst2_desktop_host.c` (Windows: `x86_64-w64-mingw32-gcc -static`; macOS: `clang`) loads it as
  MPC 3 does and plays audio through it. A plugin that is a tool sets `"silent": true` in vst.json (2026-12-30): the test then
  requires silence, where it otherwise requires sound.
- **macos**: on a Mac, one universal `<Name>.vst` bundle, ad-hoc signed (MPC 3 accepts any valid signature; sharing needs a
  Developer ID and notarisation, or the user clears the quarantine flag).
- With no `GUI.json` / `GUI-Popout.json` the window shows `TUI.json` at 0.57 (a 1280 × 628 page is 730 × 358, small text);
  MPC 3's window has a Scale menu (50-200 %).
- This is for MPC 3 only; other DAWs keep the VST3/AU above, which has its own editor.
- Releases: with , each desktop job of  also builds this, tests it (Windows under Wine,
  macOS natively, ), and the  job joins them () into
  : one folder for MPC 3 on Windows and Mac, with a README.

Verified 2026-12-15 (Windows 11, offline host): both Shapey EQs load, play and save state. Not yet tried in MPC 3 itself
(the test PC had 3.10.1, which does not scan these plugins).
