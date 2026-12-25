# Troubleshooting

What to do when something doesn't work, and how to send a report.

- [Quick answers](#quick-answers)
- [report.txt](#reporttxt)
- [Session recording](#session-recording)
- [The watchdog line](#the-watchdog-line)
- [If the game freezes](#if-the-game-freezes)
- [If the game crashes](#if-the-game-crashes)
- [Reporting a problem](#reporting-a-problem)

## Quick answers

| Symptom | What to do |
|---|---|
| Delete does nothing | Load a save first (the menu needs a player). Check that `UE4SS.log` says `Mod 'E33Wardrobe' has enabled.txt, starting mod.` and that the folder isn't nested one level too deep ([INSTALL.md](INSTALL.md#1-the-in-game-menu)). If you changed the key in `config.lua`, use that key. |
| `UE4SS.log` says "This UE4SS build is too old for E33Wardrobe" | Install a newer UE4SS: the experimental build from December 2025 or later; 3.0.1-1176 or newer is recommended ([INSTALL.md](INSTALL.md#1-the-in-game-menu)). Older builds have no safe way to run the mod's work on the game thread, so the mod stays off. |
| The menu key also reloads Blueprint mods | You set the menu to Insert, which UE4SS's BPModLoaderMod also uses. Pick another key ([USAGE.md](USAGE.md#changing-keys-and-outfit-names)). |
| The app won't start, or Windows warns about it | The app isn't signed, so SmartScreen asks once: **More info > Run anyway**. Extract the whole zip first; don't run it from inside the zip. |
| The menu says "No outfit mods relocated yet." | Drop the mod on the app ([APP.md](APP.md)), or run the relocator ([RELOCATOR.md](RELOCATOR.md)), then press **Reload files** in the menu. |
| Part of a character shows grey | Some mods leave a texture or material empty and count on the game to fill it. The menu fills these since 1.2.1 and says so in the app's **Game log** tab. If it's still grey, press Ctrl+F9 while it's on screen and send `report.txt`. |
| I picked something and nothing changed | Read the status line under the title; it says why, for example "made for Potato bag; Lune wears Chic". Use **Wear** or **Bring to front** on that row or the line under it, or **Fix look** in the bottom row ([USAGE.md](USAGE.md#outfits-tab)). |
| The menu says "only on 1 of 10 Maelle bodies" | Some copies of the character in this place (camp and the party menu hold several) don't show your pick. Press **Fix look**. If it stays, press Ctrl+F9 right there and send `report.txt`: it names those copies and why. |
| Something still looks wrong after switching a slot off | Press **Fix look**, or re-equip the outfit in the game's menu. |
| Clicks don't reach the menu | Use the keyboard (Ctrl+arrows, Ctrl+Enter), or open the game's own menu first and then press Delete. As a last resort, switch on Settings > UI input mode. |
| A character falls through the floor, or cloth and hair behave oddly, with one variant | Relocate that mod again with `--physics game` ([RELOCATOR.md](RELOCATOR.md#skeletons-and-physics)). |
| An option is missing from the menu | The app's mod details list options that couldn't be prepared, and why. The relocator's console output says the same ([RELOCATOR.md](RELOCATOR.md#when-a-variant-is-refused)). |

## report.txt

`ue4ss\Mods\E33Wardrobe\report.txt` is one file with what is needed to look into a problem:

- the settings and the picks (in pick order);
- this session's and the previous session's log (see below);
- the latest dump: every character's meshes, materials, texture and scalar parameters, skeleton,
  physics and animation, then a check of each picked variant's assets: shown (and where) or absent;
- the E33Wardrobe and error lines of `UE4SS.log`, and its last 80 lines;
- the relocator's console output.

It is written at every game start while Settings > **Record session** is on (the default), so after
a freeze, start the game once. You can also write it with Settings > **Report**, **Ctrl+F9** or the
console command `wardrobe report`. With Settings > Auto report on (and recording on), it is also
rewritten 4 s after each change.

**Privacy**: user names in folder paths (`C:\Users\<user>\...`) are replaced by `<user>` in
report.txt, and so is your Windows user name where it is a whole folder name in a path (spelled as
Windows spells it, if it has 2 or more characters). It still lists your mods and folder names; look through it
before posting it publicly.

## Session recording

While Settings > **Record session** is on, the mod writes `live_log.txt` next to itself. Each line
has a time. It records:

- every menu click and key, with the row and button it hit, and what the menu then showed;
- console commands and setting changes;
- for each pass: why it ran, and every change it made (mesh, material slot, texture parameter,
  animation class, Wear), per character and component; a pass that changed nothing says so;
- after each pass, one line per picked variant: how much of it is on screen, what isn't, and which
  other slot it overlaps;
- characters the game spawns or re-dresses, level loads, and errors.

The previous session is kept as `live_log_previous.txt`. The log stops at 20 MB.

## Self-test

Settings > **Self-test** (or the console command `wardrobe test`) puts on every installed option, one after
another, and checks each on the characters who are there: on how many of their bodies its mesh shows, whether one
that should show it doesn't, did anything fail. It doesn't look at the picture: clipping or a wrong colour is for
you to see. An option that shows nothing alone (a colour of a dress nobody wears) is tried again on an outfit of its
own mod, and the line says which: "ok, on Lace dress: ...", or "not shown here (nor on ...)" when that outfit has no
use for it either. Without such an outfit, or when the outfit itself doesn't show, it is not tested. Best
at camp, where everybody is; expect a few minutes and short hitches. It ends with your own picks back on, and
nothing is saved while it runs, so your picks survive a crash in the middle. Any menu button but the tabs, a
changed pick, another map, a battle or a scene stops it. The result is `selftest.txt` next to the mod, problems first; send it along
with report.txt when an outfit doesn't show.

## The watchdog line

While recording is on, a watchdog writes
`WATCHDOG: the game thread has not run for N s; mod state: …` when the mod's game-thread loop
(every 50 ms) hasn't run for 6 seconds (at most one line per 15 s):

- State `idle`: the mod wasn't doing anything when the game stopped. The stall is in the game or
  engine. Loading screens do this for a few seconds (battles and map loads: 5-6 s); a stall that
  goes on much longer and never ends with `ran again` is a freeze.
- Another state (`mod work`, `dump`, …): the game stopped while the mod was working. The next
  line, `WATCHDOG: last mod step: …`, names the call it was making, and the `step` lines after it
  show the steps before (settings.txt `trace = true`, the default).
- **No** watchdog line during a freeze: UE4SS is writing a crash dump (look for a new
  `ue4ss\crash_*.dmp`), UE4SS's background thread was stuck too, or the process died. Only a process dump can tell more.

## If the game freezes

Before you close the game:

1. Note the time, and whether the picture, the sound and the mouse still move.
2. Press Delete twice and wait 5 s. The mod's game-thread loop writes key presses to
   `live_log.txt`: `key DEL` lines appear only if that loop still runs. If they don't, the game
   thread is stuck.
3. Task Manager > Details: note the CPU % of `SandFall-Win64-Shipping.exe` (Game Pass:
   `SandFall-WinGDK-Shipping.exe`). About one core's worth means a loop; about 0 means it waits.
4. Optional, a small dump (tens of MB instead of Task Manager's full 16 GB): download
   [ProcDump](https://learn.microsoft.com/en-us/sysinternals/downloads/procdump), and in a command
   prompt in its folder run
   `procdump64.exe -accepteula -mm -n 2 -s 5 SandFall-Win64-Shipping.exe %USERPROFILE%\Desktop`.
   It writes two small dumps 5 s apart to the desktop.
5. Copy `ue4ss\UE4SS.log` and `Mods\E33Wardrobe\live_log.txt` **before starting the game again**:
   UE4SS overwrites its log at every start.

To make freezes less likely, use the recommended UE4SS settings in
[INSTALL.md](INSTALL.md#1-the-in-game-menu) (hot reload off, GUI closed).

After the game is closed, the app's **Game log** tab shows a stall that never ended as "The game
froze" (or, for a short one while the menu was idle, "then the session ended": perhaps a loading
screen you closed). Short stutters are listed too, grouped as long frames: those "with no mod work
before them" are usually the game's own (loading screens, map changes and battles starting do this);
those "right after mod work" or made by "the mod's own work" are worth a report only if frequent.

## If the game crashes

When the game closes with a crash message, UE4SS has written `ue4ss\crash_<date>.dmp`. Before you
start the game again:

1. Copy `ue4ss\UE4SS.log`, `Mods\E33Wardrobe\live_log.txt` and the newest `crash_*.dmp` to another
   folder. A new start overwrites UE4SS.log and moves live_log.txt to `live_log_previous.txt`.
2. Send the logs (see below). Send the `.dmp` only when asked: it contains memory of the game's
   process.

`[CrashDump] FullMemoryDump = 1` in `UE4SS-settings.ini` makes UE4SS write a full dump (several GB,
and the game looks frozen for minutes while it is written). Leave it at 0 unless asked for one.

## Reporting a problem

Open an issue on GitHub, or post in the Bugs tab of the Nexus Mods page, with:

- what you did and what you expected;
- your E33 Wardrobe and UE4SS versions (UE4SS: the Git SHA on the second line of `UE4SS.log`), and Steam or Game Pass;
- the mods you relocated;
- from the app: **Copy problems** on the Game log tab, pasted into the post;
- `report.txt` (checked for personal paths first). For a freeze or crash, also the copied
  `UE4SS.log`; a `.dmp` file only when asked (it is large and contains memory of your PC's process).
