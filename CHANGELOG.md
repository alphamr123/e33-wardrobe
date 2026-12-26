# Changelog

What changed in each version, newest first.

## Unreleased

## 1.4.1

In short: fixes for crashes at the start of a battle and (likely) at camp, mod outfits on sooner after a
loading screen, camp copies of Maelle that stayed undressed, a self-test for all installed options, and an
app that no longer puts an older menu over a newer one.

Logs and reports:
- scripts/analyze_dump.py no longer prints the minidump package's "PEB parsing error" traceback (it
  named the reader's install path, usually in the user's home folder), so collect_crash.py's
  analysis.txt no longer carries it. A real failure of the analysis is still written out.
- collect_crash.py writes analysis.txt with Windows user names in paths replaced by <user>, as
  report.txt does, so a crashed analysis keeps its traceback without the user's folder name.
- collect_crash.py names the crash folder after the crash time in the dump's name, so running it
  again while a full dump is still being written reuses that folder instead of making a second one.
- When the dump analysis itself fails, collect_crash.py says so on the console and shows how it
  ended (user names masked), instead of an empty summary.
- scripts/analyze_dump.py reads the Exception stream of a crash dump (the faulting thread, the
  record and the registers at the fault) and shows that thread without scanning every stack; it
  accepts a UE4SS.dll for names only when its CodeView GUID and age match the dump as well as its
  timestamp; and it prints the dump's Windows build, since system-call numbers differ between
  builds.
- scripts/dump_threads.py reads each thread's CPU time from both dumps: SPINNING now needs CPU used
  for at least half the time between them (a thread at the same place with none is HELD, as thread
  2756 of the 16:11 pair was), BUSY names threads that used CPU elsewhere (the AMD driver thread in
  a sleep call, 15 Oct), and "only one thread used CPU" is reported as a crash dump being written.
  Dumps without CPU times get "SPINNING?", and one dump no marks.
- scripts/dump_threads.py prints system-call numbers in hex (sc=0x34), as analyze_dump.py and the
  ntdll stubs do; it printed them in decimal (sc=52).
- docs/index.md's "Log lines the app reads" also lists, under "Other lines the monitor reads", the
  lines the app reads for the Game log's state (session start, passes, the on-screen table, map
  loaded, the steps the game was taking, UE4SS's start lines, the Fix-button tag), generated from
  monitor.py like the Rule lines, including what its line methods read through helper functions.
- scripts/dump_threads.py reads two dumps in time order when the later one is given first (it
  said the whole process was held); with equal header times it marks `SPINNING?`, not SPINNING;
  and one clock tick of CPU while waiting in a system call in both dumps gets no mark, not BUSY.
- scripts/collect_crash.py adds a note when the live log looks like a crash dump was being written:
  a first WATCHDOG line a minute or more late, or none at the end although there is a crash dump
  made after the log's session started. When the dump is older than the log's session, it says the
  log is from a later session.
- live_log.txt (the "ready" line), report.txt and dump.txt name the build of the in-game menu
  ("build <12 hex digits>"), worked out from main.lua and menu.lua each time the game starts, so
  two builds with the same version number can be told apart. If it can't be worked out they say
  "build unknown", and the menu starts as before.
- live_log.txt gets a "risky read skipped:" line when the mod leaves out a read by name that a leftover
  entry in UE4SS's property cache could break (see "In-game menu, crash safety" below).
- scripts/build_id.py prints the menu, app and relocator ids of a folder, a zip or a git commit.

Relocator:
- The note about references the converter couldn't resolve no longer says they "exist nowhere"
  without checking. It now says which ones are in neither the game nor the mod, which point to a
  package that exists (the converter rejected the spelling, the object isn't in it, or its
  container was left out), and which couldn't be checked (including names on plugin paths), with a
  count for each in the run's last line and in the `--strict-imports` refusal. `--strict-imports`
  and its help text say the same. relocate_report.json keeps the split per package
  (`unresolved_kinds`).
- A bundle (files copied from another mod) is now letter-case repaired like the mod's own
  containers: a bundled file that links to a game file the mod replaces with a package spelled
  differently no longer loses that link in the shared pak.
- When a mod spells one of its own file names two ways (in different letter case), the relocator
  now says so: it doesn't case-repair links to such names (one repaired copy of a container serves
  both its option and the shared pak, where different copies can answer), and an option that loses
  such a link names it in its notes, or in its refusal with `--strict-imports`.
- Each run's header in relocate_console.txt, and `--version`, also name the code that ran: a short
  fingerprint of the relocator's sources (line endings don't count), since fix builds between
  releases keep the release's number. A run from the app writes the fingerprint the app was built
  from in that header, or says the code is unknown.
- Tests: a unit check that relocated paths avoid the game's own package paths, and of the
  game-package list the relocator reads for that; and unit checks, on a small synthetic package,
  that a relocated file keeps its size, that its header changes only in the relocated paths, and
  that its export and bulk data come out byte for byte.
- Reading a .utoc whose file index has a UTF-16 name with an unpaired surrogate no longer stops
  with a UnicodeDecodeError: the name is read as it is, as package name lists already were.
- A file name with an unpaired surrogate no longer stops a run while relocate_console.txt or
  relocate_log.txt is written; variants.lua writes it as `\u{D800}`, which Lua can read. A mod name
  like that no longer stops fixes.json from being saved.

Mod Mixer (repository only, not in the release download):
- The "changed by several paks" warning compares packages by their package ID, as the game does, so
  a pak whose file list has no folders, lists only some of its files, has none, or spells a path in
  another letter case is no longer missed. A package no pak names is shown by its package ID as
  retoc list prints it.
- That warning states a winner only when the paks' priorities differ. On a tie it names the paks
  that tie and calls its pick a guess, since the game's rule for ties hasn't been measured. The
  priority box and docs/MIXER.md say the same.

App:
- Adding or reinstalling a mod no longer puts the app's own in-game menu over a newer one. It copied its
  menu every time, whatever was installed: on 25 Dec the 1.3.1 app put its October menu over a 1.4.0
  build. An older menu is still updated. A newer one stays, and so does another build of the same
  version, since fix builds keep the version number and nothing says which is newer. Setup shows which
  it is, and its button is then "Replace...", which asks first. The relocator does the same on its own
  and says "Lua mod: kept the installed menu ..." in its log.
- An update of the menu that stops half way (a file in use) no longer leaves a file missing, and the
  next one finishes it.
- The live monitor warns when some of a character's bodies don't show the picks ("not dressed:" in
  live_log.txt), and clears the warning after a pass that dresses them all.
- The Mods tab says why an option lost a link, as the relocator does: the file is in neither the
  game nor the mod, it exists but couldn't be linked (a warning: please report it), or it wasn't
  checked. Only files on /Game/ or /Engine/ paths are named as missing. Mods prepared by an earlier
  version keep the old wording ("a file the mod doesn't include"). The Game log no longer says a
  filled-in texture is one the mod doesn't include.
- Setup, About, the window title and backend.log name the app's build, and Setup the builds of the
  installed and the bundled in-game menu. Copy problems names all of them and the running menu's.
- Game log: a stall the session ended in is shown as such. If it was long or came during the menu's
  own work it is called a freeze; a short one with the menu idle may be a loading screen the player
  closed. With log following off, the last session is read again when the game closes.
- Game log: long frames (the log's hitch lines) are shown, as three grouped entries at most: with no
  mod work before them, right after mod work, or made by the mod's own work.

In-game menu, crash safety:
- A read by name that a leftover entry in UE4SS's property cache could break is skipped: the same name
  was read earlier at the same class address, and the mod saw another class there since. That is the likely
  cause, supported by both dumps but not proved, of the 17 Oct 14:52 and 2 Nov crashes. It was only
  logged before; on 26 Dec the first such reads were seen in game (Gestral Village, Sciel's outfit class
  where Monoco's face class had been; no crash that time). The walking character's body can have a
  run-time name and is then known only through such a read, so when that one is skipped the body is found
  by the mesh the outfit's own Blueprint names, and left alone when that isn't certain; face and hair are
  found by their names. Two audits found faults in the first versions (a hair mod shown late after a
  swap, a body lost after an option was switched off, the wrong body taken when two outfits share a
  mesh, an option with its own outfit Blueprint that could not be switched off after a swap); all are
  fixed. A face with a run-time name can still get its mod late, at the next full pass. Tested in the
  mock only.
- Classes are told apart by their path, not their name: an option's own copy of an outfit Blueprint has
  the game's name ("game dresses (B)").
- An outfit worn over an option that brings its own outfit Blueprint: with the option off and then the
  outfit off, the body goes back to the game's own mesh. Before, the option's mesh stayed on.

In-game menu:
- After a loading screen the mod outfits go on as soon as the game has dressed the walking character and
  things are calm, no longer 3 or 6 seconds later. In game on 26 Dec: 1-4 s after the game ran again
  (before: 4-9).
- A party member who takes the lead no longer stands there in the game's own outfit for a second first.
  Tested in the mock only.
- Fixed a crash at the start of a battle (10 Nov on an October build, 24 Dec on this one; both
  dumps show the same call). To fill an empty skin slot of a worn mod outfit, the menu asked UE4SS for
  the game's own version of that mesh. When it wasn't in memory, UE4SS walked every object of the
  game to look for it, while the battle was creating and freeing some. Game assets, the skin
  component's class, its hook and its functions are now looked up through the game's own
  IsAssetLoaded and GetAsset, which don't do that. Still searched for the old way: a part an outfit's
  Blueprint doesn't have, once per map (nothing safer finds those). Tested in the mock only.
- A game asset that is still loading when the menu needs it is now finished on the spot instead of
  being left for the next look; the live log's "slow GetAsset" line shows it when that takes 50 ms or
  more.
- A worn outfit is now also put on a party character whose game outfit keeps its mesh outside the
  heroes' folder. Maelle's Alicia outfit uses an enemy's mesh, so after a map load her camp copies
  kept it, and Fix look changed nothing (24 Dec). Confirmed in game on 25 Dec (9 of 9 bodies at camp).
- The rules that tell whose body an actor is were checked against the game's own list: 101 outfits and
  204 character Blueprints, read from its files. Alicia is the only party outfit with its mesh elsewhere.
  Two mistakes came out and are fixed: battle Verso in the Mirror outfit was taken for Gustave (that
  mesh is Gustave's), and a worn outfit could be put on six cutscene characters who aren't in the
  party (Lune's father and Pierre got Gustave's, the Bernast Lune's, Osquio (two) Verso's, the
  Stalact Monoco's). Neither was seen in a log. Tested in the mock only.
- The menu, live_log.txt and dump.txt now say how many of a character's bodies in the map show what is
  picked. On 24 Dec they said "worn, 1/1" while nine of ten Maelles at camp were undressed: only the
  body the pass had looked at was counted. The menu shows "only on 1 of 10 Maelle bodies", the live log
  gets "bodies:" and "not dressed:" lines with the reason for each, and dump.txt a BODIES section that
  also lists every body the pass didn't look at. At camp it was right in game (25 Dec: 28 of 28). On the
  world map it also counted copies kept inside cutscene assets ("Maelle 1 of 10"): those are left out
  now, confirmed in game on 25 Dec.
- New: a self-test (Settings > Self-test, or `wardrobe test`). It tries every installed option on the
  characters who are there, says on how many of their bodies it shows and which that should show it don't, and
  writes selftest.txt; your own picks come back at the end. In game on 25 Dec: 93 options, 79 ok, no problem, 14 that
  showed nothing (13 colours and a material option for Sciel that show only on their own mod's outfits).
- The self-test now tries an option that shows nothing alone once more, on an outfit of its own mod (same group, for
  example "Lace dress"). If the outfit uses what the option replaces and it still doesn't show, that is a problem.
  In game on 25 Dec: 94 options, all ok, those 14 on an outfit of their mod. A missing file is said of the option
  whose it is, in every run (that part is tested in the mock only).
- An option whose texture or material file is gone read "1/1" in the menu and the log; it reads 0/1 now, and the menu
  says that its files could not be loaded. And an option
  no longer counts as shown because of a material that was just being taken off. Both found by the self-test's tests.
- New: the mod can record who is in a map and what the game put on them (scenes.txt, names only), and
  tests/test_lua_scenes.py plays such recordings against a new build. The camp and a battle of 25 Dec and a map
  of 24 Dec are in the repository.
- A worn option whose mesh can't be loaded (its mod's file is gone) read "1/1" and "worn" in the menu and the log.
  It reads 0/1 now, and the log says "its mesh could not be loaded". Found by the self-test in the mock.
- live_log.txt says when the game starts opening another map ("map loading:"), and scripts/analyze_dump.py names the
  map in a crash dump. On 25 Dec the game crashed while a region was opening, and no log said so.
- A skin mod picked while nothing is worn now also reaches camp and menu copies in an outfit no
  installed mod replaces; the menu said "on, 1/1" while they kept the game's skin. Seen in the mock.
- Fix look asks only party characters to dress again. In battle it also asked enemies (three of "7 of 9
  character(s)" on 24 Dec). Its status now ends with what the pass after it came to.
- One missing or wrong answer from the game's lookup no longer brings back, for the whole session, the
  search that crashed at battle starts: it takes three. The live log gets a "part search:" line for each
  search of that kind that is left (a part an outfit's Blueprint doesn't have) that finds nothing.
- live_log.txt says once per session whether the game's lookup can be trusted ("lookup check: ok", or
  "FAILED" and the old lookup is used). The "speed test" line no longer times a search that finds
  nothing.
- main.lua: the propOf comment no longer gives "class still loading" as the cause of the 17 Oct
  camp crash; it says the cause is a guess, that no archived log shows its check firing (16
  sessions ran with it), and that class keys don't show a read. Comment only.
- main.lua: the threading comment now says its rules come from an audit of UE4SS 1125, and adds what
  the 1176 source excerpts show (a mutex guards the queues, key binds and Blueprint-function hooks,
  not queued actions, native hooks or LoopAsync) and what is unchecked there (Lua's global lock).
  Comment only.
- main.lua: the comment above meshComponents no longer says no camp visit has crashed since the
  camp fix (the 2 Nov crash had the same fault, place unknown) or that only outfit actors are read
  by property (other reads by name remain), no longer says both 17 Oct crashes were reads of Face,
  and marks how UE4SS's property cache is keyed as part of the guess. Comment only.
- main.lua, tests/test_lua_switching.py and the 1.3.1 entry below: the colour-variant rebuild fix
  now says what was counted (three slots per swapped Sciel copy on every look; 36 and 18 rebuilds in
  two sessions). Comments only.
- tests: the companion-watch comment no longer blames the watch for a 757 ms frame (that frame held
  a 748 ms map-load pass), and the weak-reference check no longer says a character's "Face" was one
  (not confirmed; the camp's JMAP has ObjectProperty). Comments only.
- main.lua: the comment above PROP_TYPES no longer says a character's "Face" was a weak reference
  (not confirmed; the camp's JMAP has ObjectProperty) and names 1125 as the build that crashes on
  them (UE4SS #1433, fixed in 1176). Comment only.
- tests/test_lua_switching.py: a check that alive()'s flag masks and TRACE.FLAGS / IFLAGS (the
  names the log gives) agree bit by bit; a flag added to one and not the other now fails the suite.
- main.lua: an empty slot of a worn mesh is no longer filled from another material that took the
  address of one the game freed while the mesh was on: the kept outfit's materials are donors only
  while their name matches the recorded one, as Unwear already checked (the name is kept even when
  the material's snapshot fails, and Unwear checks it then too). Tested in the mock only.
- main.lua: when a body goes back to the game's own mesh, or in the pass after Fix look, one slot
  whose material can't be read no longer stops the body's other empty-by-design slots from being
  emptied; that slot is left as it is. Tested in the mock only.
- main.lua: comments brought up to the code (the Wear record's key and fields, the skin component's
  hook, what Fix look asks for and what the game re-dresses, the measured loop tick of about
  63.8 ms); the map-load quiet time uses TICK_MS like the pass it waits for (same value today).
- In-game menu and docs/USAGE.md: the Fix look help says the game may re-dress only the party
  leader (the mod still asks for everyone). Fix look's log line and status say the same: the game
  was asked to re-dress so many characters.

For developers:
- Tests: every Lua suite now fails if main.lua or menu.lua makes UE4SS search for a game asset that
  isn't in memory.
- tests/test_relocate_e2e.py: the "spelled two ways" check renamed a material to a shorter name,
  which the in-place rename refuses, so the suite stopped there; it uses a name of the same length.
- Running app/e33wardrobe.spec outside PyInstaller (without a workpath) no longer leaves an
  e33stamp_* folder in the temporary folder.
- docs/glossary.md: the dump marks (SPINNING, HELD, BUSY, `SPINNING?`), the busy window (about
  0.64 s) and Fix look brought up to the code, and a new entry for the code fingerprint.
  docs/DEVELOPMENT.md: the release step renames `## Unreleased` to the version.
- The GitHub build installs exact package versions (requirements-build.txt; the app's and the tests'
  are the ones the tests passed with) and pins its actions to commits, on releases that run on Node
  24. It runs the tests a second time outside UTF-8 mode, with cp1252 output, as when a player
  redirects a tool's output to a file. Not yet run on GitHub.

## 1.4.0

In short: a skin mod now shows under the outfit worn (the game's or a mod's) instead of replacing
it; switching outfits off puts the character's own outfit back as it was, also after Fix look;
"pieces on screen" no longer reports pieces as missing that can't show. Recommended UE4SS build as
for 1.3.1: 3.0.1-1176 or newer.

In-game menu, skin mods and outfits (a comment on the mod page, and the 17 Nov game session):
- A skin mod (a base body `SK_<Character>_Placeholder` whose textures and materials are all the
  body's or the skin's by name, such as a skin texture replacer) now puts its textures under the outfit the
  character wears, the game's own outfits included, wherever that outfit brings no version of its
  own. This is what installing it as a replacer shows. Before, a variant with a mesh applied only
  where its own mesh showed: the skin mod showed nothing under an outfit ("0/3 asset(s)" on 17
  Oct), and Auto Wear then put its bare body on in place of the outfit, so you had the skin or the
  outfit, not both.
  - Auto Wear leaves the outfit on then. The row reads `on · skin under outfit` and still has
    **Wear**, which puts the skin mod's own body on instead.
  - Settings > "Auto Wear / skin mods under outfits" > **Skin mods** switches this off
    (`skin_under = false` in settings.txt): then a skin mod only shows as its own body, as in 1.3.1.
  - Unchanged: an outfit that brings its own body texture keeps it; a costume built on the base
    body that also brings belt, coat or pants textures is an outfit and is worn in place as before;
    an outfit made for another outfit lends nothing.
  - Confirmed in game 17 Nov evening: a skin mod for Lune picked while she wore the game's Chic;
    Chic stayed on, its skin material got all 5 of the mod's body textures (walking and menu
    Lune), Auto Wear left it, and switching it off put the game's 5 textures back.
- Removing a worn outfit put the character's own outfit back wrong, and Fix look and All off
  didn't repair it (17 Nov: Sciel's coat and accessories showed skin, and two parts her outfit
  ships without a material got her skin material). Three causes, all fixed:
  - Fix look threw away the mod's record of what the game had on each body under a worn mesh, for
    every character, though the game re-dresses only the one it shows. The records are kept now.
  - The game moves the walking character's body between the party and the outfit actors when you
    switch leader. The mod took the moved body for a different object and dropped its record. It
    now checks the body by its own name. (Seen in the 17 Nov evening session: Sciel's record was
    gone before Fix look ran.)
  - Without a record, the mod put the outfit's mesh back but left the worn mesh's materials on its
    slots, and filled the slots the game leaves empty. It now clears every slot first, sets what
    the outfit's Blueprint sets, and reuses the game's own material copies where it still has
    them. Nothing is filled on the game's own meshes any more.
  - The walking character's body is one object for the whole party, so the record is now kept per
    character: Lune's Unwear no longer goes back to the outfit of whoever led last.
  - Confirmed in game 17 Nov evening: every switch-off of a worn outfit (a two-character outfit
    mod, Altered Flower Suit, Fitting Outfits, Cheekier Chic, for Lune and Sciel, on walking and menu characters, also
    after Fix look) put back the game's materials from the record, slot for slot as they were.
- With "Test: game dresses (B)" on, the game can dress a character in the variant's own copy of
  an outfit Blueprint. With that pick switched off, the mod set the same mesh again and reset the
  materials on every pass (seen once in game, 17 Nov). Such an outfit now shows the game's
  version of the mesh, and later passes leave it alone; Fix look gives the game's outfit back.
- Found by a run over every option in game (17 Nov evening), all fixed:
  - On a hidden outfit actor the game frees its own material copies while a mesh is worn over
    them; switching it off then put the plain materials back. The record now keeps each copy's
    parent and settings and rebuilds it when the game has freed it (a copy is checked by name, so
    a new object at the same address isn't taken for it).
  - An option that brings an outfit's own Blueprint (such as Cheekier Chic "Separate colors"): its
    Blueprint's materials were replaced by the defaults of the mesh it puts on, and switching the
    option off left that mesh on the character. The Blueprint's materials now stay, and switching
    it off puts the outfit's own part back.
  - A texture the mod puts into an empty link of an option's material counted as "not used" in
    the pass that put it there.
  - An outfit worn over another (Wear), then a second pick that replaces the same game mesh (an
    outfit option and a skin mod both replace the base body): the second pick's mesh took the
    worn one's place, the record of the outfit under it was lost, and with everything off Lune
    stood in the game's base body instead of her Chic. A body showing its worn mesh now keeps it.
  - Empty material slots the mod fills on a mod's mesh stayed filled when the game's own mesh came
    back (Sciel's own outfit kept a skin material on a slot the game leaves empty). They are
    cleared when the mesh changes.
- Found by a second run over every option (17 Nov, late), both fixed:
  - A mod that replaces the game's own outfit mesh, switched off without Wear: a slot the game's
    mesh ships empty kept the mod's material there. A skin mod for Sciel has the scarf material on
    the slot Sciel's own body leaves empty (`lambert1`), the game made its own copy of it, and that
    copy stayed after the pick was off, through Fix look and All off, for the rest of the run. Such
    a slot is now emptied when the game's mesh comes back, if what it holds came from the mod's
    mesh or a variant; a material the game put there itself stays. Fix look now also empties
    those slots on the party's own outfits, except where the outfit's Blueprint sets a material.
    (A first version also looked at the 13 cutscene NPCs and every part of their Blueprints, and
    the pass after Fix look took 458 ms instead of 55; it now looks only at party characters'
    bodies.) A third run didn't reproduce the leftover: that time the game made no copy on that
    slot, so this fix is tested in the mock only.
  - A skin mod under an outfit that replaces the same base body (under Lune Outfit Options or
    Neurolink Suit) read "5/6, not shown: SK_Lune_Placeholder". Its own body is left off
    on purpose, so it is no longer counted; the log says "its own body left off (skin under the
    outfit), not counted".
  - Everything else matched the game's own look after each switch-off: every option of all 27
    slots with Auto Wear, every slot worn by hand, the skin mods with the setting on and off, and
    nine combinations.
- The hitch line now names the steps of a pick (undo history, matched slots, writing
  selection.txt). One pick in that run took 2.4 s there, and the line could only say "idle".
- "Pieces on screen" no longer counts a piece nothing on the character's body uses as missing (a
  texture only another character's skin uses, an outfit Blueprint that isn't the one worn). The
  log says how many were left out. In game 17 Nov: Cheekier Chic "Lace lune-sleeves-barefoot" reads
  7/7 instead of 7/8. A pick that shows nothing keeps its whole count. A body whose character
  can't be told (an NPC) doesn't count for a character's pick.
- A cutscene NPC that carries a party member's weapon was taken for that character (the
  expeditioners counted as Gustave). An actor whose body shows a mesh is now told by that mesh.
- Auto Wear no longer judges a pick by the pass before it. A look at a new character between a
  pick and its pass, or a pick made while a pass was on its last actors, could find the pick's
  mesh "not shown" and wear it over the outfit it was made for. It now waits for the pick's own
  pass. Found by reading the code; tested in the mock.
- While a pass is under way (it takes several loop ticks since the change below), the menu shows
  the slot as it was and "<character> wears" as before the pass, instead of "not visible" and "not
  in this area" for a moment.
- A material the mod swaps on a battle, menu, companion or cutscene character is now also swapped
  in that character's own list of material instances (the game drives effects through it). The
  code meant to do this, but looked at nothing when the character had no owner, which is the
  usual case. What this changes on screen is not known.
- Of a variant's several meshes, the one Wear puts on is now the same in every game session (the
  first outfit mesh in a-z order). It depended on Lua's table order.

In-game menu, crash safety and logs:
- The "new skin" line in live_log.txt read a new battle, companion or camp character's body by
  property name. 1.3.1 stopped doing that everywhere else after the two camp crashes; this line
  was missed. It now uses the component list.
- dump.txt finds a character's skin component through the component list too, and now lists it
  for characters without an owner (it never did: 1 of 83 actors in the 17 Oct dump).
- If live_log.txt can't be renamed at game start (another program has it open), the last session
  is copied to live_log_previous.txt before the new log starts. Before, it was lost.
- More in live_log.txt, to check outfits from the log alone: "under it" (what the game had on each
  slot when a mesh is worn over it), "now" (each slot once a body is back on its outfit), and after
  every pass a "wears" line with what each character's body shows. dump.txt adds, per outfit actor,
  the body its own Blueprint defines, and per body the component (with its address), the mod's
  Wear record for it and the game's list of material copies.
- commands.txt: `wear` with an unknown slot id says so instead of saving the id; `set trace` and
  `set scoping` take effect at once. Lines may be up to 4000 characters (they were cut off at 300
  without a word, so `set wear` with a whole Wear list did nothing); a longer one is logged.

In-game menu:
- The pass after a map load is spread over several frames (at most ~12 ms of work per loop tick)
  instead of one long frame: at camp it took 244-259 ms for 48 actors (17 Oct) and 283 ms for 89
  (18 Oct) in one go, a visible stutter. A character removed while the pass waits for its turn is
  skipped. In the 19 Oct session the camp pass (70 actors, 203 ms of work) logged no long frame.
  (Note of 22 Dec 2026: none while the pass ran. The session wrote 36 hitch lines, 156 ms to 5.6 s,
  each with 0 ms of mod work in the tick before; BeginPlay hook calls in 29 of them, up to 454 ms.)
- A map that loads while the previous map's pass is still waiting (camp right after the world
  map) no longer gets that old pass 1-2 s after loading, before its own 6 s wait. Requests made
  just before a map load now wait for it. Found while writing the book (ch 16), not confirmed in
  game; the 17 Oct 14:52 camp crash fits this timing (a guess).
- The mod now learns which character an outfit actor dresses from the game's skin component
  ("component hook" lines in live_log.txt). The old way, by the outfit actor's owner, never
  matched: outfit actors have no owner. With it, on the walking character:
  - an outfit the game shows again without spawning it (switching the party leader back) is
    dressed again, and cleaned again when Clean is on (seen in game 22 Oct: the hook fires);
  - the walking character's own character comes from the outfit, not from its meshes (Sciel in
    the game's Chic outfit wears a Lune mesh);
  - a material the mod swaps on the outfit is also swapped in the game's list for the character.
  In game on 23 Oct the hook found 16 outfits shown again; each was looked at again (a "game
  re-assigned" line), and the pooled outfits had kept the mod's dressing, so nothing needed
  changing. The re-clean and list update are tested in the mock only.
- The 2 s companion watch no longer skips a class whose object lookup alone takes over its 8 ms
  budget, and a class cut short goes on where it stopped. Seen in the test mock only.
- The "on screen" count in live_log.txt no longer lists another character's assets as "not
  shown" (Sciel's body textures in a Lune option); they are counted only when they show.
- An empty texture link is no longer filled with a texture of a variant that is off (for example
  a colour you picked earlier). The next pass took it out again and the fill put it back, so the
  material was rebuilt on every pass. This also holds when you chose "the game's own" texture for
  that link; if the game's texture isn't available, that link now stays empty instead of getting
  a mod texture. Found in the test mock, not seen in a game log since 15 Oct.
- An NPC whose class name only mentions a party member (such as BP_Cine_Lune_Mother_C) is no
  longer taken for that character. Camp characters are still recognised by their skin component.
- Outfit actors' parts are read by property first again, so a body part the game names at run
  time keeps its "Body" label and Wear finds it (1.3.1 could miss it).

Logs and reports (found while writing the book, chapters 17, 19 and 20):
- The minute's stats line counts BeginPlay calls in the minute they happened; after a long frame
  they went into the next minute.
- The watchdog's breadcrumb times were 1 ms early (the last step read "-1 ms").
- report.txt no longer doubles line ends ("\r\r\n") in the files it bundles, and its "errors"
  section no longer lists UE4SS offset names like ArIsError. Its "last 80 lines" held 81.
- dump.txt starts with its date and the session it belongs to (reports bundle the latest dump,
  which can be days old).
- An outfit actor at an address a dead one had is recorded as new; the component hook checks the
  objects by the names taken when it fired; the name Fix look sends is kept with the character's
  full name. All three guard against reused addresses (tested in the mock).
- scripts/collect_crash.py prints the stall the mod's log ends in: its first WATCHDOG line and the
  mod's last steps after it, or the log's last lines when it doesn't end in a stall. Before, it
  printed the lines around the last WATCHDOG line wherever it was, so a crash with no watchdog
  line got an older stall that had gone on, and a long stall got its repeats instead of the steps
  (three new cases in tests/test_collect_crash.py). Its summary now also shows the game thread's
  line from analysis.txt, which labels it "GameThread" (no test covers this one).

App and relocator:
- Tests: the check that a class the mod never dresses is matched only once counted nothing (the
  mock hid the count); the empty-slot tie rule had no test; the perf scenario "re-dress" gave skin
  actors an owner, which they never have in game, so it measured no work. All three fixed.
- Relocator: a new path is also checked against the game's own packages (before, only against the
  run's and the wardrobe's). No clash was ever found; the check is cheap.
- Game log: a stall after one that went on by itself (a load) is its own item. Before, a load and
  a later freeze were one item reading "normal during a loading screen". An idle stall of 30 s or
  more no longer calls itself normal, and a stall while the menu worked names "the last thing it
  logged" instead of a second "last step" (the breadcrumb line is the call it was making).
- The note "Two versions of one mod? Keep only one in the library." now says what happens and
  covers both cases: only one copy of each shared file loads in game; an older download should
  go, but two different mods (such as Fitting Outfits for Lune and for Sciel) can both stay, and
  one may use the other's copy. The Compare dialog is now called "Same files in two mods".

Tools:
- e33legacy.split_number splits ten-digit FName numbers the way the engine does. No effect on
  real mods (such names are made at run time, not cooked).

## 1.3.1

Recommended UE4SS build: 3.0.1-1176 or newer (the second line of UE4SS.log gives its Git SHA:
1176 is 1ba38db4, 1125 is 527a483b). 1125 still runs the menu; "Test: game dresses (B)" needs 1176.

In-game menu, crashes and freezes:
- Crash at camp right after a fast travel (twice on 17 Oct, UE4SS 1176): UE4SS crashed inside its
  property cache while the mod read a camp character's "Face" by name. The likely cause: camp
  Blueprints are loaded again on each visit, and UE4SS hands back a property of the freed one. The
  mod now finds a character's parts through the game's own component list, by their names, and
  reads parts by property only on outfit actors (their parts belong to the walking character).
  Also: nothing is read from an object whose class is loading or being removed, and a map that
  loads within 30 s of the previous one gets 6 s before the mod dresses anyone. Not yet confirmed
  in game.
  Note added 7 Nov 2026: both crashes came on the session's first camp visit, so the camp
  Blueprints were not loaded again. The cause is still a guess (book ch 17). A 1.3.1 session crashed the same way on 2 Nov 2026; where in the game is not known (book ch 20).
- No longer touches a character that the game has already removed (seen a second after a
  battle, as "change None" in the log). Writing to it could corrupt memory.
- Never calls a method on an object UE4SS returns as "invalid" (a missing owner, parent or
  property). Inside UE4SS that is an access violation the mod can't catch. Eight such places were
  found and guarded, among them the character-name lookup in the first look at a new character,
  where earlier freezes stopped.
- When the game re-assigns a character's outfit at the start of a battle, the mod no longer reads
  the character's skin component (it can point to an object the game already freed).
- Reads a property by name only when the class says it is a plain object reference (or a name,
  number or yes/no value). A character's "Face" property is a weak reference, which UE4SS reads
  wrongly and crashes on (UE4SS issue #1433).
  Note added 7 Nov 2026: in the game's class data (JMAP) of the camp, every "Face" is a plain
  object reference, and the camp crashes ran on 1176, where #1433 is fixed. The weak "Face" was
  seen in one earlier dump and is not confirmed (book ch 2).
- Checks more than UE4SS's "valid": an object being destroyed, already garbage or still loading
  is not read or changed. It is looked at again later.
- Looks at new characters about 1 second after they appear and again 2 seconds later, never on
  the frame they appear, and leaves them to the map-load pass for 3 seconds after a map loads.
  New characters and that pass wait until the game is calm (no burst of new actors and no long
  frame in the last half second, at most 10 seconds).
- Leaves cutscene actors of no party character (Esquie, for example) alone, and Fix look leaves
  cutscene characters alone (re-dressing them during a dialogue could stop it from showing).
- Forgets objects of the previous map on every map load, so a new object at a reused address is
  never mistaken for an old one.
- A new map is also noticed through the game state starting, not only through UE4SS's LoadMap
  hook, so `HookLoadMap = 0` in UE4SS-settings.ini can be tested.

In-game menu, outfits:
- Battle and companion characters are dressed as soon as they appear. Before, no battle character
  was looked at until a pass had seen one, and no pass runs when a battle starts.
- Party members walking behind the leader get their outfit back after a battle without Fix look:
  every 2 seconds the mod checks them and dresses any whose body changed (nothing to do when
  nothing changed).
- Wear stops re-dressing a character when the game puts its own body back 3 times in a row
  within seconds (copies the game keeps for scenes; it caused stutter). It tries again after 30 s.
- An actor whose character can't be told counts as the character whose relocated mesh it shows.
  The walking character's body no longer flips between the game's mesh and the worn one.
- An outfit mesh with empty skin slots now gets the character's own skin material when the
  previous outfit's was another character's (Sciel's Chic outfit is a Lune mesh, so her lower body
  had Lune's skin tone): of the candidates, the one the mod's textures fit best.
- Colour-variant mods: textures the parent material shows too are no longer put back on every look
  (needless material rebuilds: three slots per swapped Sciel copy on every look; corrected 27 Nov
  2026, was "up to 6 per character", the most rebuilds of one slot of one class in one session).
- Settings > "Test: game dresses (B)", off by default (experimental, needs UE4SS 1176): the game is
  given the worn variant's own outfit Blueprint when it dresses a character. 2 s after a swap the
  character's body is checked; a body without a mesh stops swaps to that Blueprint for the session.
- In-game menu: classic look like the desktop app (title bar, classic tabs, square buttons,
  aligned value column, status bar). Same pages, buttons and keys.
- `scene_copies = false` in settings.txt leaves alone the copies the game dresses for dialogue and
  battle.

In-game menu, speed:
- Mod assets are found with the engine's GetAsset instead of UE4SS's StaticFindObject first: each
  miss cost 13-27 ms, most of the 150-360 ms looks.
- Within one frame the mod keeps what it has already read (texture lists, mesh paths, property
  types): a first look at a new character takes about half the engine calls, the pass after a map
  load about a seventh (tests/perf/count_crossings.py, 1.3.0 against 1.3.1).
- New characters get about 8 ms of the mod's time per frame; the four party-menu characters took
  95-309 ms each, all in one frame, after every map load.
- The check the mod runs for every actor the game creates (thousands a minute in battle) matches
  each class against the party's class names once, not once per actor (the class name is still
  read for the cache key).
- Run-time named components are no longer looked up as Blueprint templates.

In-game menu, logs (live_log.txt, report.txt):
- Freeze trace: before each engine call that could hang, the mod notes what it is about to do. If
  the game thread stops, the watchdog writes the last 40 steps, ending with the call that never
  returned; "the game thread ran again after N s" says it was a stall, not a freeze.
  `trace = false` in settings.txt turns it off.
- `hitch:` lines for long frames with the mod's work just before, "slow look" lines over 100 ms,
  and a `stats` line every minute (including the time spent on every actor the game creates).
- `scene:` lines when battle, cutscene and dialogue actors appear; "game spawned ... for <actor>"
  names what each new character belongs to; "new skin" lines say which mesh it shows, and a new
  skin that isn't looked at says why.
- dump.txt shows each skeletal mesh's running animation class and mode.
- commands.txt next to the mod: its lines (console words, pick, wear, set) are run about once a
  second and logged.

Relocator:
- Mods whose internal links differ from their own file names only in letter case now prepare
  completely. The game ignores the case, but the converter didn't, and such links were lost (a
  multi-outfit Sciel mod's outfit Blueprints showed no body). Links to game files are never
  changed. Reinstall such a mod to get the fix.
- Reinstall of a disabled mod failed with "Access is denied" on Windows. Fixed.

App:
- Game log: a "last step" line after a stall while the menu was idle no longer changes the details
  of an earlier stall.

Known, not fixed:
- After "All off", menu characters can show the game's version of the worn mesh until the game
  re-dresses them (Fix look, reopening the menu).

For developers:
- scripts/collect_crash.py (moves the newest crash dump and copies the logs into one folder, with
  a first reading), scripts/analyze_dump.py (names UE4SS frames with Windows' dbghelp when
  llvm-symbolizer is missing; all threads), scripts/dump_threads.py, scripts/gen_index.py,
  tests/sabotage.py (break a line, run a suite, restore), tests/perf/count_crossings.py.
- The test suites no longer fail when the game is running on the same PC.
- The Tools zip ships a fixed list of docs.

## 1.3.0

The fix tools below are experimental: check the result in game; every fix can be undone.

App:
- **Disable / Enable** a mod without removing it: its prepared files move out of the game, the
  menu leaves it out, picks are kept.
- **Edit rows...**: rename, add, move, order and hide rows and options of a mod in the in-game
  menu. Kept in fixes.json, so Reinstall keeps them.
- **Choose texture...** / **Choose material...** for empty texture links and empty material
  slots, from the option's details or from the Game log problem. Saved as rules for that option.
- **Bundle it...**: copy a missing file from another mod of the library (often an older version
  of the same mod) into this one.
- **Fixes** group in the details: every fix of a mod with Undo and Undo all.
- **Tools** button: **Check & repair...** (missing prepared files, an old menu list), **Find the
  problem mod...** (turns half of the suspects off per round; cleared mods stay on; survives an
  app restart), **Reinstall all**.
- **Compare...** on "Two versions of one mod?": both mods side by side, then remove one.
- The app remembers which downloads a mod came from (for Compare).

In-game menu:
- Uses the rules chosen in the app (Choose texture / Choose material) before its own guesses.
- Its lines about filled textures and material slots name the option, material or mesh and
  slot, so the app can offer a Fix button for them.

Relocator:
- Applies fixes.json (row edits, hidden options, disabled mods, rules, bundles) whenever it writes
  the menu list. A disabled mod stays disabled when it's prepared again; `--remove` also deletes
  its parked copy.
- Bundled files count as part of the mod: links to them resolve and they go into its shared pak.
  They aren't reported as "two versions of one mod".
- Safer with your files: moves of prepared folders are all or nothing, two mods whose names clean
  to the same folder no longer touch each other's files, and repairing one option never overwrites
  another's pak.
- The Tools zip of 1.2.0 and 1.2.1 was missing `e33tex.py`, so the command-line relocator didn't
  start. Fixed (the app was not affected).

## 1.2.1

App:
- Mod list: tick boxes (and Ctrl+click, Shift+click) for **Reinstall selected** and **Remove
  selected** with one dialog; **Reinstall all**; a filter box.
- Every list: drag a column header's edge to resize, double-click to fit; widths are remembered.
- Mod details name things: notes list the options and files they mean (expandable), overlaps list
  the shared files, each option lists its textures (size, format) and files. Links to files the mod
  doesn't include name the missing file when the mod's paks still say it.
- "Two versions of one mod?" no longer counts PrimaryAssetLabels (cook metadata that does nothing in
  game), which two mods by one author often share.
- Replaces says "Base body" instead of the mod's name; CamelCase folder names read as words.
- Options without a swatch show no empty square. Texture sizes that weren't recorded say
  "(size ?)"; Reinstall records them.
- Image viewer for swatches and skin textures: a bigger picture read from the prepared mod, zoom,
  pan, previous / next.
- Copy: details text can be selected; right-click menus with Copy, Copy option text, Copy file paths,
  Copy all details; Ctrl+C.
- Game log: click a problem or an on-screen row to see only its log lines. When the game is closed
  it shows the last session; Show: This session / Previous session / UE4SS.log. Copy problems
  includes each problem's log lines.
- Game log: explains the menu's new lines about empty material slots of a worn mod mesh (filled with
  the body's material, or left grey).

In-game menu:
- Fixed grey bodies from outfit mods whose mesh leaves a material slot empty for the game to fill
  (a Sciel outfit mod). When such a mesh is worn, an empty slot gets the body's own material (same
  slot name, else the skin material), with the mod's textures named like the body's ones on it.
  live_log.txt says what filled each slot.

Relocator:
- Texture sizes come from the texture header when the full read fails (colour-only options showed
  no sizes), and the reason is recorded.
- The "Two versions of one mod?" warning skips PrimaryAssetLabels.

## 1.2.0

- **App** (`E33 Wardrobe.exe`, on GitHub Releases): finds the game (or asks for the folder),
  checks UE4SS, installs the in-game menu, and prepares mods dropped on the window (zip, 7z, rar,
  folders). Several downloads of one Nexus mod become one mod; options are sorted into one menu row
  per outfit. Shows each mod's rows, options, texture sizes, skin textures, notes and overlaps.
  The Game log tab reads the game's logs while it runs and lists problems.
- Relocator: records texture sizes and saves small colour swatches for the app; retoc runs without
  console windows.
- In-game menu: an empty texture link is filled with a texture of the mod that fits the parameter
  (for mods whose material borrows another option's), before falling back to the previous one.

## 1.1.0

- **Favorites**: saved looks per character, in your own order (Favorites on the "wears" row; Save look,
  Use, Up, Down, Remove). Kept in `favorites.txt`.
- A mod with options for several characters (one costume for Lune, Maelle and Sciel) gets one menu
  row per character, so each is switched on its own. Old picks carry over.
- Wear and Auto Wear work for such mods: each character gets their own mesh.
- A mod material whose texture link is broken no longer shows grey: the empty texture is filled
  with the mod's own texture of the same name, or the one the body had before.
- The release Tools zip has only the relocator. The Mod Mixer stays in the repository as an
  optional, unsupported tool.
- Relocator: `--save` remembers the Paks folder (and `--library`, `--retoc`) in its own
  `tools\e33wardrobe_config.json`; the Mixer's settings file is still read if present.
- Docs: shorter README and install guide; tools download moved to GitHub Releases.

## 1.0.0 (first public release)

- **Mod Mixer**: a library of pak mods with a browser UI and a command line. Combinations,
  presets, rules files for multi-variant mods, conflict warnings that say which pak wins,
  priorities, previews from your own screenshots and colour swatches.
- **Relocator** (`e33_relocate.py`): repacks every variant of a mod to unique asset paths of the
  same length, so all variants can be installed side by side.
- **E33Wardrobe UE4SS mod**: an in-game menu (Delete) with one tab per character, step or choose
  variants by name, Wear / Auto Wear, Clean (blood and dirt), Fix look, Undo, Randomize, Lock,
  slideshow, Peek, 8 presets, A/B compare; a session recorder and `report.txt` for bug reports.

## Development history

Pre-release builds, tested on one PC (Steam version, UE4SS 3.0.1 build 527a483b, retoc 0.1.5).

- **Build 1**: the Lua mod loads and hooks `CharacterSkinAssignPolicy`; swaps on skin actors. The
  relocator handles a package directly under `/Game` and paks with a flat file index.
- **Build 2**: the in-game menu works with the mouse; live switching. A reference to an asset that
  exists nowhere is a note instead of an error (`--strict-imports` refuses it).
- **Build 3**: body mods on pawns that aren't skin actors; one-option mods get a character and a
  name; overlaps are reported.
- **Build 4**: the `Body` shared by the skin actor and the world pawn is handled once; outfits can
  be worn over any outfit (Wear); a fix for short menu stalls.
- **Build 5**: session recorder; asset loads are traced; Wear keeps the original outfit across
  variant switches; self-heal and Fix look.
- **Build 6**: automatic dump made opt-in; watchdog; Blueprint-only fix slots no longer change a
  colour group.
- **Build 7**: all work runs in one game-thread loop (after reading the UE4SS source); the menu was
  reworked from recorded click statistics: hidden technical slots, character tabs, the "wears"
  line, Wear only where it works, plain-language reasons, named chooser buttons, Peek.
- **Build 8**: buttons size to their captions; outfit mods apply as a whole; Auto Wear.
- **Build 9**: a later pick that doesn't fit gives way to the earlier outfit; "on screen" counts
  each variant's own pieces; Fix look logs why the game ignored it.
- **Build 10**: Fix look passes each character's name to the game. A 36-minute session across three
  areas with no freeze and no Lua errors.
- **Build 11**: Clean (blood and dirt), modelled on how the Nexus clean mods work; masks on plain
  materials are handled; barefoot outfit variants no longer show boot parts on freshly spawned
  characters.
- **Build 12** (release candidate): the menu key is Delete (Insert also reloads Blueprint mods in
  UE4SS's BPModLoaderMod); the mod refuses to start on UE4SS builds without
  `LoopInGameThreadWithDelay` and says why; report.txt hides user names; a menu that fails to
  draw closes itself; the relocator can `--remove` a mod, takes folders dropped on
  `E33 Relocate.bat`, and finds the Game Pass UE4SS folder.
