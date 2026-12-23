# Glossary

Words used in the code, the logs and the docs. Add a term when you introduce one.

**Mod (outfit mod)**: a download from Nexus that replaces game assets (meshes, materials,
textures) for an outfit. Usually several **options** (variants) as separate paks.

**Option / variant**: one choice of a mod, e.g. "Lace dress: sleeves, barefoot". In `variants.lua`
a variant has an `id` and a `map` from original asset paths to relocated ones.

**Slot / row**: a group of options of which one (or none) is picked, e.g. "Lune outfit",
"Sciel color". One menu row. A slot for several characters is split per character: id
`<slot id>@<Character>`.

**Relocate**: copy a mod's assets to new, unique paths of the same length (the longest folder
replaced by a **token**, e.g. `…/Lune/ZWPPKCX38MY9M/Skin/…`), so all options can be installed at
once without overwriting each other. Done by `tools/e33_relocate.py`.

**Token**: the same-length name the relocator puts in place of one folder of a path (`_token`):
built from a SHAKE-256 hash, letters and digits without `I`, `O`, `0`, `1`, starting with `ZW`
when it is 4 characters or more (book ch 12).

**Composite / sibling**: the relocator's work folder for one run: a hard link to each game
container plus the mod's containers under high-priority names (`zzz_variant_…`; every other
container of the mod as a **sibling**, `zzy_sibling_<n>_500_P`), so retoc can resolve the option's
imports (book ch 7, 12).

**Bundle**: a small container of files copied from another mod in the library (`make_bundle`,
`bundles\<key>\<id>\`) for an option that links to a file only another mod ships. It joins the
composite as a sibling and goes into the shared pak.

**Unversioned properties**: package flag `0x2000`: property values written without names or sizes,
which is why the relocator only replaces paths of the same length in `.uexp` data (book ch 12).

**PrimaryAssetLabel**: a mod's cook-metadata asset (e.g. `/Game/Lune`); it does nothing in game
(`shared_clashes`).

**Shared pak**: `<Mod>_Shared_P`, the mod's own new assets (paths the game doesn't have), used by
all its options.

**Flat file index**: a container whose file index lists its files without folders (retoc shows
them as `../../../<name>.uasset`). Neither the game nor retoc minds, but the relocator would lose
track of which package a link means, so `repair_flat` gives them their real folders first (book
ch 6, 13).

**Library**: the folder where the app keeps the downloads (`Paks_ModLibrary` by default).

**Reinstall**: the app's action that rebuilds a mod from its copy in the library.

**Pick / selection**: the option chosen per slot, kept in `selection.txt`.

**Wear**: put an option's mesh on over whatever outfit the character wears now. **Auto Wear**
turns Wear on when a pick doesn't fit the worn outfit (by default not for a skin mod: see Skin mod).

**Skin mod**: an option whose only meshes are base bodies (Placeholder) and whose textures and
materials are all named for the body or the skin (`Lune_Body_BaseColor`, `body_high_Normal`). A
costume on the base body that brings other textures too is an outfit, not a skin mod.
Under the outfit worn (the game's or a mod's) a skin mod gives that outfit the textures it has
none of its own for ("skin under outfit"); it is not worn over it unless the player presses Wear.
`skin_under = false` turns this off.

**Wear record**: what the game had on a body (mesh, and the material on each slot) when Wear put
a mesh over it; kept per body component and character (`FORCED_FROM`), put back on Unwear. The
"under it" and "now" lines in live_log.txt show it.

**Skin actor**: the actor the game spawns to show a character's outfit
(`BP_CharacterSkinBase_<Char>_C` and subclasses; faces `BP_CharacterFaceBase_*`). It has no
owner. On the walking character (CSAP_SwapAssign) the visible `Body` is the skin actor's `Body`;
the battle pawn (CSAP_AssetAssign, the default) copies the outfit onto its own mesh and the skin
actor is thrown away. Menu, camp and companion pawns lose their skin actors the same way; their
policy, and the cutscene pawns', is not recorded (book ch 10).

**Copy (scene copy, "Default" copy)**: a character actor other than the walking one (camp,
dialogue, cutscene, battle or menu pawn) with its own skin component, which the game dresses with
the character name "Default". Many are hidden. The game puts their base body back often; after 3
quick resets (each within 10 s) Wear leaves that body alone for 30 s. `scene_copies = false` leaves
them alone.

**Material slot**: a numbered place on a mesh for one material, with a slot name. Not the same
as a menu **slot** (a row). Indices don't carry over between meshes of one outfit (book ch 8).

**Donor / namesake**: the donor is the texture a body showed under a parameter name before its mesh
changed, the last choice for an empty texture link. A namesake is a texture of a picked variant
whose name starts with another texture's name and goes on (`Wear.likeTex`); namesakes score the
candidates for an empty material slot (book ch 18).

**Companion**: `BP_Pawn_AICompanion_<Char>_C`, the party members walking behind the leader. Shows
the outfit on `CharacterMesh0`. Re-created after battles; found by the 2 s watch.

**Pass**: one run over every skin actor and every actor showing a replaced mesh (`runApply`), after
a pick, a map load or Fix look. Once something is picked, also every party character's body, whatever
mesh it shows (`TRACE.partyActor`).

**Bodies (count)**: how many of a character's bodies in the map show what is picked, counted after
every pass (`TRACE.countBodies`): the "bodies:" and "not dressed:" lines, the menu's "only on 1 of 10
Maelle bodies", BODIES in `dump.txt`. Found by class name, not by the rule the pass uses, so it also
sees bodies a pass left out. **Re-check**: a look at newly spawned actors, or skin actors the
game shows again (pooled; `SPAWN.linked`), about 1 s and 3 s later (`recheckPending`).

**Shown again**: a known skin actor (`KNOWN_SKINS`) the game shows again as the same object; it gets
a re-check, and a re-clean when Clean is on.

**Loop tick**: one run of the mod's loop on the game thread (`loopBody`, `loopTicks`): 50 ms apart
on paper, about 65 ms in game (book ch 16). The mod's timers (`later`, `SCHED`) count in loop ticks.

**Job (pass job)**: a pass spread over loop ticks (`PASS.job`): `runApply` collects the actors and
`PASS.step` looks at them one at a time until 12 ms have passed in a tick. Not the app's jobs
(`app/backend/jobs.py`: add, reinstall, remove, run one after another by one worker thread).

**Look (actor look)**: one `applyToActor` call on one actor. Counted in the `stats` line.

**Fix look**: asks the game to re-dress the party characters (`ApplyCurrentCharacterSkin` on each skin component; camp and cutscene copies, enemies and NPCs skipped), then a pass. On 17 Nov the game re-dressed only Lune, the character shown.

**Clean**: blood and dirt off the characters (zero masks).

**Placeholder**: `SK_<Char>_Placeholder`, the base body: the mesh of the character's whole default outfit, which body mods replace. Not to be confused
with retoc's placeholder `/Engine/UnknownPackage`, which it writes for an import it couldn't
resolve when converting to legacy (see `--strict-imports`).

**Policy / assign**: `CharacterSkinAssignPolicy`, the game's code that spawns and assigns skins.
The game uses `AssignBodyAndFaceSkinAsync` (outfit passed as a soft class).

**Crossing**: one call from the mod's Lua into UE4SS/the engine (a method call, a property read,
`GetFullName`, `FindAllOf`). The cost unit of `tests/perf/count_crossings.py`.

**Memo**: what the mod has read from the game, kept for the rest of one game-thread call
(`TRACE.memo`) and dropped at its end, after loads and after the game re-dresses a character; the
mod's own texture writes drop the material results they change (`TRACE.forget`).

**Invalid object**: what UE4SS returns for a missing link or property. Calling anything on it
other than `IsValid` crashes inside UE4SS (pcall can't catch it). See `valid`, `alive`.

**alive**: valid for UE4SS and not being destroyed, not garbage, fully loaded (object flags).

**Garbage**: the internal flag `Destroy()` sets (UE4's "pending kill"); the object stays in memory
until the next collection. `alive` refuses it.

**propOf**: reads a property by name only if the class lists it as a safe type (plain object
pointer, name, number, bool, array). Weak/soft properties crash UE4SS 1125. It also reads nothing
of an object whose class is loading or being removed (**class-loading guard**; logged once per
class as "skipped reading … its class is …").

**Step / trace (breadcrumb)**: a note (`step(...)`) written before each risky engine call into a
ring of the last 40, with the time; a step repeated in a row is counted (`(xN)`) instead of taking
a new place. The watchdog prints them once per stall (`WATCHDOG: last mod step: …`).

**Watchdog**: a background loop that writes `WATCHDOG:` lines when the game thread hasn't run for
6 s, with the mod's state. "idle" means the stop was outside the mod's own calls.

**Mod state / since**: in a WATCHDOG line, `GT_STATE`: `mod work` while an outermost game-thread
call of the mod runs, `idle` otherwise, or a job's own name (`apply pass (<reason>)`, `new skin
<actor>`, …); *since* is `GT_STATE_SINCE`, when it last changed.

**Sequence number**: the `#N` after the time in a live-log line, counting lines from 1 in each
session.

**WARDROBE CHECK**: the end of `dump.txt`: for each pick, every asset it replaces, `SHOWN` with the
first place it was seen, or `absent`.

**Hitch**: a long frame. `hitch: a frame took N ms`: a gap of 150 ms to under 6 s between two loop
ticks (longer is left to the watchdog), with the mod's work in the tick before; `hitch: the mod's
own work took N ms in one frame`: one loop tick of the mod took 150 ms or more.

**Busy / calm**: a frame of 500 ms or more, or 5 or more new actors (BeginPlay calls) between two
loop ticks, within the last 10 loop ticks (0.5 s on paper, about 0.64 s in game); new skins and
passes wait for calm (at most 200 loop ticks, about 13 s in game).

**live_log.txt / report.txt / dump.txt**: the session log (one line per event, read by the app);
the report written by Ctrl+F9, and also at every game start when recording is on (settings,
selection, logs, the latest dump, dated since 1 Nov); the list of characters and their components.

**B (redesign B)**: giving the game the picked variant's own skin Blueprint in its own dressing
call, so the game dresses everyone itself. `B:` lines in the live log are its probe; `b_swap = param`
switches its test on. **Body check**: 2 s after a swap took, the dressed character's body (its
component named `Body`, else `CharacterMesh0`, found by name, never through a property) must show
a mesh; one without stops swaps to that Blueprint for the session.

**Companion watch**: every 2 s the classes of characters seen showing a replaced mesh are looked
up (`FindAllOf`) and re-dressed if their body changed; one class after another within 8 ms.

**Case repair**: the relocator respells a link that differs only in letter case from the name one
of the mod's own packages gives itself (the game ignores case, retoc doesn't). It never spells
toward the game's spellings: a link to a game path the mod doesn't ship is left alone.

**Real names**: `real_names`, the case repair's table of the names the mod's own packages give
themselves, never the game's; a name the mod spells two ways is left out (book ch 13).

**Soft reference**: a link to an asset by path, loaded only when asked for (for a class, a soft
class reference, `TSoftClassPtr`); the game's `AssignBodyAndFaceSkinAsync` takes the outfit as
one. UE4SS 1125 crashes reading them (#1433), 1176 doesn't.

**Minidump**: a Windows dump file (signature `MDMP`, a directory of streams). In everyday use, one
without the process's full memory (ProcDump `-mm`, UE4SS's small crash dump); one with it is a
**full dump** (UE4SS with `FullMemoryDump = 1`). Read with `scripts/analyze_dump.py`.

**SPINNING / HELD / BUSY**: `scripts/dump_threads.py`'s marks from two dumps of one freeze, in any
order (book ch 20). SPINNING: at one address outside a system call in both, CPU used for at least
half the time between (a busy loop). HELD: the same, no CPU used. BUSY: other CPU use; one clock
tick in a system call in both gets no mark. `SPINNING?`: at one place, but no usable CPU times
(none, or less in the second dump); or CPU used while the dump times are equal or missing.

**RemoteUnrealParam**: UE4SS's wrapper for a value inside a call's parameter block or the engine's
memory, read with `:get()`; an array comes back as a Lua table of them.

**fixes.json**: the user's fixes from the app (row edits, hidden options, disabled mods, texture
and material rules, bundles), applied whenever the menu list is written.

**Mock**: a stand-in that answers calls with behaviour written for the test: `MOCK` in
`tests/test_lua_mock.py` models the UE4SS API (not the engine) for `main.lua` run under **lupa**;
`app/ui/mock.js` is a fake app backend with canned data (`?mock`).

**Fixture**: prepared test data on disk that the repository doesn't hold (game-format files); a
suite whose fixture is missing prints `SKIP`.

**Sabotage**: `tests/sabotage.py` breaks one line on purpose, runs a suite and puts the line back; a
change (mutant) that no test catches survives, and nothing guards that line.

**Bridge**: how the app's page reaches the backend: pywebview's `window.pywebview.api`, the dev/test
HTTP bridge (`POST /api/<method>`), or `mock.js`. Only the methods in `METHODS`, the contract in
`app/API.md`, are exposed.

**Audit / falsify**: an audit is a check by an independent agent given only the code and the
question ("use independent audit agents before big changes"); falsify means looking for the case
that would show a claim wrong, not for cases that agree (CLAUDE.md).

**Negative cache**: `TRACE.notPawn`, the classes known not to be pawns, which the BeginPlay hook
skips.

**Code fingerprint**: the first 12 hex digits of a SHA-256 over the relocator's seven source files
(`FINGERPRINT_FILES` in `tools/e33common.py`; line endings don't count), in each
`relocate_console.txt` header and in `--version`. It tells fix builds apart, since VERSION changes
only at a release. A relocator run started from the app writes the one stamped into the app when it
was built. It doesn't cover the Mixer, `tools/rules/` or the in-game mod (book ch 22).

**Build id**: which build of the in-game menu or the app made a log, since VERSION changes only at
a release. The menu's: 12 hex digits main.lua works out at start from its own main.lua and
menu.lua (FNV-1a 64; line endings don't count; not `variants.lua` or `config.lua`), in the ready
line ("1.4.0 ready (6 policy hook(s), build 0d1dfcd5a7c7)"), `report.txt` and `dump.txt`; "build
unknown" when main.lua can't read itself. The app's: SHA-256 over the tools' and the app's sources
(`app_fingerprint` in `tools/e33common.py`), stamped in when it is built, in its window title and
`backend.log`. `python scripts/build_id.py` prints both, and the code fingerprint.
