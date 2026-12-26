# How it works

This page explains the design for people who want to understand or build on E33 Wardrobe.
For using it, see [USAGE.md](USAGE.md). The research behind it, with sources, is in
[RESEARCH.md](RESEARCH.md).

- [Replacers and a wardrobe](#replacers-and-a-wardrobe)
- [Relocation](#relocation)
- [Why runtime hooks are enough](#why-runtime-hooks-are-enough)
- [Runtime swapping](#runtime-swapping)
- [Which actors, which character](#which-actors-which-character)
- [Pick order and overlaps](#pick-order-and-overlaps)
- [Outfit mods apply as a whole; Wear and Auto Wear](#outfit-mods-apply-as-a-whole-wear-and-auto-wear)
- [Matched groups](#matched-groups)
- [Clean](#clean)
- [Fix look](#fix-look)
- [Threading model](#threading-model)
- [Session recorder and watchdog](#session-recorder-and-watchdog)
- [In-game menu](#in-game-menu)
- [Mod Mixer](#mod-mixer)

## Replacers and a wardrobe

An outfit mod for Clair Obscur: Expedition 33 is usually a *replacer*. Its pak contains an
asset at the same path as a game asset, for example a skeletal mesh at
`/Game/Characters/Heros/Lune/Customization/Skin/SK_Lune_Chic_Skin`. The engine loads the
mod's copy instead of the game's. Only one version of a path can win, so variants of a mod
("sleeves" / "sleeveless", ten colours) are separate paks, and switching means moving files
while the game is closed.

E33 Wardrobe offers two ways around that:

1. The **Mod Mixer** keeps every mod in a library and installs exactly the paks of the chosen
   combination. It is still file switching, but done by a tool, with conflict checks.
2. **In-game switching**: the relocator gives every variant its own asset paths, so all of
   them can be installed at once and none replaces the game. The UE4SS Lua mod then puts the
   chosen variant's assets on the characters while the game runs, which is what the engine
   would have done with that variant installed as a replacer.

## Relocation

`tools/e33_relocate.py` with retoc:

1. Each variant is extracted to legacy `.uasset/.uexp/.ubulk` files with `retoc to-legacy`.
   The mod's other paks are included for lookups, so a variant that uses a material from a
   colour or common pak still resolves.
2. Every package path the variant ships is moved to a unique path of **identical length**,
   e.g. `/Game/Characters/...` → `/Game/ZW7K2Q...`.
3. The variant is packed again with `retoc to-zen` into `Paks\~mods\_E33Wardrobe\<mod>\`. A
   variant that carries its own shaders gets its own `pakchunkNNNNN` name, so its shader
   library loads.
4. One `<Mod>_Shared_P` pak keeps the mod's own new assets (paths that don't exist in the
   game) at their original paths. It replaces nothing, and keeps references between options
   working: an outfit's mesh still finds its material.
5. A `variants.lua` table maps each original path to each variant's relocated path, per
   slot. The Lua mod reads it.

### Why same-length paths are safe

E33's cooked packages are unversioned and store zeroed name-map hashes. If every occurrence of
a package path is replaced by a path of the same length:

- no header offset, export `SerialOffset`, bulk-data offset or `FString` length changes;
- imports between relocated packages follow automatically, because they are name-map entries;
- `retoc to-zen` recomputes package IDs from the new names.

The exception is names ending in `_<number>`. Unreal stores `/Game/X/T_Body_1` as the name
`/Game/X/T_Body` plus the number 2, and `T_Body_2` shares that entry. So headers are rewritten
structurally (`tools/e33legacy.py`):

- entries whose whole string is a relocated path are renamed in place;
- every header name reference (index plus number) is resolved;
- references that still need the old string, or need a numbered relocated path, point at an
  existing or newly appended entry, and later offsets are shifted.

Every rewritten header is parsed again and compared before packing. A numbered reference
*inside export data* to a vanilla sibling of a renamed entry would follow the rename; that is
rare, and the verification catches header problems either way.

### Skeletons, physics and missing imports

Replacer mods often ship a copy of a game skeleton. By default the relocator drops a copy that
*replaces* a game skeleton, and the variant uses the game's, so animations keep working
(`--skeletons override` keeps the mod's). Physics assets travel with the variant by default
(`--physics mod`); `--physics game` drops the mod's copy and uses the game's. A reference retoc
can't resolve is kept and reported, sorted by cause: an asset in neither the game nor the mod (the
game sees it as empty too, as with the original mod installed), a package that exists but whose
spelling or object retoc rejected, or not checked. `--strict-imports` refuses such variants.
A reference that differs from one of the mod's own packages only in letter case is respelled
before extraction: the game resolves it, retoc wouldn't. References to game packages are left as
they are.

## Why runtime hooks are enough

An outfit in E33 is a **separate actor**: a skin Blueprint (subclass of
`BP_CharacterSkinBase_C`) that the character's `BP_CharacterSkinComponent_C` spawns through the
native `CharacterSkinAssignPolicy`. It is spawned on every outfit change, battle, cutscene and
menu preview; with the pooling policy `CSAP_SwapAssign` (the walking character) an existing actor
is also shown again without a new BeginPlay (PC 22 Oct: party leader switched back to Lune). Skin
actors have no owner, so the mod learns which character a skin actor dresses from the skin
component's own handler `OnSkinAssignCompleted` (a Blueprint hook): it names the skin and face
actors, and the component's owner is the character. A known skin shown again is looked at again.
Hooking actor BeginPlay, that handler and the policy's `AssignBodySkin` / `AssignFaceSkin` /
`AssignBodyAndFaceSkin` (and their `Async` versions), and editing the spawned actor's
components, reaches every appearance of a character. Details:
[RESEARCH.md](RESEARCH.md#the-outfit-pipeline).

## Runtime swapping

For every component of a character (`Body`, `Face`, `Hair`, …, and `CharacterMesh0` on AI
companion pawns), one pass:

1. Looks up the component's mesh, each material slot and each texture parameter in the table
   of the variants active for that character.
2. Loads the relocated copy (through `AssetRegistryHelpers.GetAsset`, the way UE4SS's own
   BPModLoaderMod loads mod assets, since relocated assets aren't in the game's asset
   registry) and sets it on the component. A game asset is first looked for in memory with the
   same library's `IsAssetLoaded`. UE4SS's `StaticFindObject` is not used for assets: for one that
   isn't in memory it walks every object, which crashed the game at battle starts. One such search
   is left, for a part an outfit's Blueprint may not have ("part search:" in the live log). If the
   game's answers are missing or wrong three times, the old lookup is used for the session.
   - Texture swaps use a dynamic material instance.
   - When it replaces one of the game's dynamic instances, it copies the game's scalar and
     vector values (wetness, opacity) and updates the game's own list of instances, so those
     effects keep working.
3. If a variant replaces the skin Blueprint itself, the Blueprint's component templates are
   copied onto the live actor.
4. When the mesh changes, each slot follows the **new mesh's own material**: a slot that
   showed the old mesh's material (or a material left by another variant) takes the new
   mesh's choice, and only then is a variant's remap applied. This matters for meshes that
   hide parts with the game's `Hide_Material`: a fresh skin's slot shows the game's instance
   of the old material, and remapping that first would leave hidden parts visible.
5. Switching a variant off restores the game's own mesh (from the live Blueprint's component
   template) and materials.

The outfit's `Body` on a skin actor and the world pawn's `Body` are the same component (the
swap policy renders the outfit through the pawn), so each component is handled once per pass.

At the end of a pass the mod counts, per character, how many bodies in the map show what is
picked. It looks for them by another rule than the pass does (any `Body` or `CharacterMesh0` whose
actor's class names the character), so a body the pass left out shows up as "not looked at" in the
live log's "not dressed:" line, in `dump.txt` (BODIES) and in the menu.

Within one game-thread call (one loop tick), what has been read from the game is kept and
reused: a material's texture parameters, a mesh's path, a class's property types, a character.
It is dropped at the end of the call, after any asset load and after the game re-dresses a
character, so nothing read in one frame is used in the next (the game frees objects between
frames).

What the mod reads is limited to what is safe to read:

- A property is read by name only when its class lists it as a plain object reference (or a
  name, number or yes/no value). Weak and soft references crash UE4SS 1125.
- A character's mesh components come from the game's own list (`K2_GetComponentsByClass`),
  named by their object names (Body, Face, CharacterMesh0, ...). Properties are read by name only
  on outfit actors (skin and face Blueprints), whose Body and Face point at the walking
  character's components. Two crashes at camp happened inside UE4SS 1176's property cache while
  reading a camp character's "Face"; camp Blueprints are loaded again on every visit, and the
  likely cause is a cached property of the freed class (not confirmed).
- A read by name is skipped when that cache could answer with a leftover: the name was read before at
  the same class address, and the mod has seen another class there since ("risky read skipped: ..." in
  the live log; classes are told apart by their paths). If the skipped name is an outfit actor's Body, the body is found by its mesh instead:
  the one component, on the outfit actor or on the character who wears it now, that shows the mesh
  the outfit's own Blueprint names (or what an option put there). When none or several fit, it is
  left as it is and the log says "its body is not known without that read". Face and hair are found on
  that character by their names; a face with a run-time name waits for the next full pass. Other
  skipped values (a cutscene's blood level, the list the game's effects use) are left alone, and a
  few scene copies whose character is known only by such a value stay as the game dressed them.
- Nothing is read from an object whose class is still loading or being removed. The live log
  says so once per class ("skipped reading ... its class is ..."), and the object is looked at
  again later.
- After a map load, a pass runs as soon as the game has dressed the walking character and no burst of
  new actors is going on (about 0.6 s of calm). A second one follows 3 s after the load, or 6 s when
  the map loaded within 30 s of the previous one, for what was still loading.
- A new outfit actor is left alone for about 1 s after it appears. The walking character's is looked at
  as soon as the game says it has dressed it, unless the game is busy, and once more after that second.

## Which actors, which character

- Skin actors (`BP_CharacterSkinBase_C`), face actors (`BP_CharacterFaceBase_C`) and cutscene
  pawns (`BP_CineCharacter_Main_C`) are found by class.
- Body mods replace `SK_<Character>_Placeholder`, the character's default-outfit mesh (with its
  coat, top, belt and pants materials). The default skin actor shows it (`BP_CharacterSkinBase_<Char>`
  imports it), and so do world and menu pawns that are not skin actors. Those are found by the
  meshes they show; their classes are remembered for later spawns, and the scan is repeated once
  after each level load.
- A slot belongs to the character named in its slot name (`Lune outfit`, `Sciel color`), else
  in its mod's name, else in the paths of the assets it replaces. It only touches that
  character. If the mod can't tell whose skin an actor is, only slots without a character
  apply.
- Whose actor it is: the name on its skin component, else its class name, else the body mesh it
  shows. The mesh comes last because outfits share meshes: 12 of Sciel's use Lune's, and Verso's
  Mirror uses Gustave's. A cutscene character kept with the NPCs or enemies whose class name names no
  such character (`TRACE.bystander`: Lune's father carries Gustave's name) is not given a worn outfit.
  Enemies that are copies of a party character (the Chroma fights, final bosses) are.
- `tests/game_bodies.json` lists the game's outfits and characters with their body meshes (names
  only); `tests/test_lua_game_list.py` runs these rules over all of them.

## Pick order and overlaps

When two selected variants replace the same asset for the same character, the one picked last
wins. Pick order is saved in `selection.txt`. The menu marks the other one "hidden" and offers
**Bring to front**. Counts such as "6/6 pieces on screen" are per variant: a texture shown
because another mod also ships it doesn't count for both.

## Outfit mods apply as a whole; Wear and Auto Wear

Most outfit mods replace one game outfit (an outfit's skeletal mesh, often with the textures
of the body under it). A variant that brings a skeletal mesh is treated as one piece: on a
body component its materials and textures only apply where its mesh is the one shown.
Otherwise a mod made for another outfit would change that outfit's skin textures, and the
looks would mix. If two variants ship the same asset and the later one doesn't fit, the earlier
one's version is used.

One exception: a **skin mod**, a variant whose only meshes are base bodies
(`SK_<Character>_Placeholder`) and whose textures and materials are all the body's or the skin's
by name ("body" or "skin" in the file name; `Wear.isSkinMod`). Costume mods replace the base body
too; one that also brings belt, coat or pants textures is an outfit. On whatever outfit the body
shows, the game's or a mod's, a skin mod still gives its textures and materials, for every asset
no picked variant of that outfit brings. This is what installing it as a replacer shows, and
some outfit mods are built for it (their skin parts use the game's body textures). It never lends
its mesh or animation Blueprint (`forOutfit` in main.lua). `skin_under = false` in settings.txt
(Settings > Skin mods) turns this off; then a skin mod only shows as its own body.

**Wear** puts a variant's mesh on the character's body in place of whatever outfit is worn. The
body is one mesh, so the two never layer. The outfit that was on before is remembered per body
and character (mesh and the game's material on each slot, the "Wear record"), also while you
switch between worn variants and through Fix look, and comes back on Unwear. For each of the
game's dynamic material copies the record also keeps its parent and settings: the game frees
copies that nothing else holds (on hidden outfit actors, within seconds), and Unwear then builds
a new copy with the same parent and settings. The walking
character's body is one component the game moves between the party pawn and the outfit actors,
so a record is matched by the component's address, its own name and the character, not its full
path. An outfit actor that still shows a leftover worn mesh with no record goes back to its own
outfit by itself: its Blueprint's mesh, every slot cleared, then what the Blueprint sets and the
game's own material copies where the game still holds them. Empty slots of the game's own meshes
stay empty (only a mod's mesh gets its empty slots filled). When a mod's mesh comes off without a
record (the pick replaced the game's mesh itself, no Wear), a slot the game's mesh ships empty is
emptied if what it holds came from the mod's mesh or a variant: the game makes its own copies of
the mod mesh's materials, and following the game's mesh does nothing where it has no material
(Sciel's `lambert1` kept a skin mod's scarf material, 17 Nov). A material the game put there
itself stays.

An option that brings an outfit's own Blueprint (a "fix" option, or an outfit mod with its own
Blueprint) puts that Blueprint's parts on the outfit actor: each part's mesh and the materials
the Blueprint sets on it, which stay even when the mesh is another one. A part whose mesh came
from such a Blueprint is noted (`Wear.bp`); when the option is switched off, the part goes back to
the live outfit Blueprint's own mesh and materials.

**Pieces on screen** (the "on screen" line and the menu's "n/m pieces") count a pick's showable
assets that the last pass put on a body. An asset nothing on that character's bodies uses (a
texture only another character's skin uses, an outfit Blueprint that isn't the one worn) is left
out, unless nothing of the pick shows at all. A skin mod shown under the outfit worn leaves its
own body off on purpose; that body is not counted either.

**Auto Wear** (on by default) switches Wear on after the pass that follows a pick, if the picked
variant's mesh shows nowhere on its character. It waits until the character is loaded, and for
the pick's own pass (not a look at a new character in between). A skin mod whose textures show
under the outfit worn is left as it is. An explicit Unwear is respected until the slot is picked
again.

## Matched groups

Labels from the relocator carry their variant group ("Lace dress: …", "Non-Lace dress: …"). When
a slot's pick is in one group, sibling slots of the same mod and character that hold a pick
from another group switch to their closest variant in the same group (some mods need matching
pieces, e.g. textures that carry a group's normal maps). Slots that are off stay off, and
Blueprint-only "fix" slots never take part.

## Clean

The game draws blood, dirt, sweat and tears through masks: textures under
`/Game/MetaHumans/BTLS_Textures/` that the characters' skin materials take as texture parameters
(`BTLS_Map` on faces, `BTLS_Map_Tiling` on bodies, plus normal maps). Popular clean mods replace
those textures with all-zero ones ([RESEARCH.md](RESEARCH.md#blood-and-dirt)).

Clean does the same at runtime:

- It makes one 4×4 RGBA8 render target cleared to 0 (alpha 0 too) with
  `KismetRenderingLibrary.CreateRenderTarget2D`, owned by the game instance.
- Every texture parameter on a character's materials that currently shows a BTLS mask (not a
  normal map) is pointed at it. A slot whose material has no dynamic instance gets one.
- The game's masks are remembered per instance and put back when Clean is switched off.
- Cutscene pawns' `BloodLevel`, `DirtLevel` and `DustingLevel` are set to 0, and again every
  second while Clean is on, because sequences animate them. `SweatLevel` and `TearsLevel` stay.
- New characters are cleaned when they spawn (BeginPlay + 1 s), after level loads, and after
  each outfit pass (which can create new instances).

The render target is freed by the engine once nothing uses it, and made again when needed.

## Fix look

`BP_CharacterSkinComponent_C.ApplyCurrentCharacterSkin` re-dresses a character the way the game
does when an outfit is equipped. It takes one parameter, `Name "Character Name"`. The mod reads
the parameter list from the function at runtime, and passes the name the game itself used when
it last assigned that character's skin (recorded by the `CharacterSkinAssignPolicy` hook), or a
cutscene component's `CharacterHardcodedName`. The current picks are applied again 0.8 s later.
The Wear records stay: the game re-dresses only the character it shows, and a kept outfit comes
back as it was left. In that pass, a party character's body on its outfit's own (game) mesh also
gets its empty slots emptied: the game sets only the slots it knows, so a leftover there survived
its re-dress. Enemies have the same component and are not asked (told by their class, or by the
name the game dressed them as). Cutscene NPCs are left alone (looking up their Blueprints' parts costs ~17 ms each).
Slots the outfit's Blueprint sets keep their material.

## Threading model

UE4SS runs a mod's hooks and game-thread work on one shared Lua stack. In UE4SS
3.0.1-1125-g527a483b, calling `ExecuteInGameThread`, `LoopAsync` or `ExecuteWithDelay` from a thread other
than the game thread races with the game thread on that stack ("Ref was not function" in
UE4SS.log; see [RESEARCH.md](RESEARCH.md#ue4ss-threading)). So:

- At load, the mod makes its only `ExecuteInGameThread` call. On the game thread it registers
  its hooks, reads its files and starts **one** `LoopInGameThreadWithDelay` loop (50 ms).
- Key binds and console commands only add an entry to an inbox; the loop runs them.
- Hooks already run on the game thread.
- Timers are counted in loop ticks. Picks within about 200 ms are merged into one pass.
- The menu is drawn by the same loop.
- Builds without `LoopInGameThreadWithDelay` (older than December 2025) have no safe way to do
  this, so the mod doesn't start there and says so in UE4SS.log.
- A menu that fails to draw closes itself and logs the error once.

## Session recorder and watchdog

While Record session is on, `live_log.txt` gets one timestamped line per menu click or key,
console command, setting change, spawn, map load and error, and one line per change a pass
makes (mesh, material slot, texture parameter, anim class, Wear), per character and component.
Before every asset that actually has to be loaded it writes `loading <path>`, and after every
mesh set `mesh set (N ms)`, so if the game hangs the last line says what it was doing. Lines are
flushed as they are written. The log stops at 20 MB; the previous session is kept as
`live_log_previous.txt`. Report.txt replaces Windows user names in paths with `<user>`.

Cost, measured on real sessions: about 1,800 lines (290 KB) in a busy 10 minutes, at most about
130 lines in one second (about 3 ms of writing in that second). That is why recording is on by
default.

The watchdog is an async loop (every second) that only reads a timestamp the game-thread loop
writes. If the loop hasn't run for 6 s it writes one line with the mod's state at the time
(`idle` means the mod wasn't working: the stall is in the game or engine). It never calls into
UE4SS or the engine.

Two more files help find bugs. `scenes.txt` (`TRACE.recordScene`) lists every body in a map with its actor's
Blueprint and the mesh the game put there (under a worn outfit too), for `tests/test_lua_scenes.py`.
`selftest.txt` comes from the self-test (`TRACE.testStart`): it applies each option alone through the normal
pass and judges it with the body count above, which searches bodies by another rule than the pass does. One that shows
nothing alone goes on once more over an outfit of its mod and group (`TRACE.testPartner`), picked after it. While it
runs, `selection.txt` and `settings.txt` are not written (`FILES.hold`).

## In-game menu

The menu is native UMG built from Lua: a bare `/Script/UMG.UserWidget` with a hand-made
`WidgetTree` (canvas, border, size boxes, horizontal/vertical boxes, text blocks, buttons). No
Blueprint and nothing from `/Game` is instantiated. Widgets are built once per level, then only
hidden and shown, and text, colour and visibility are only sent to UMG when they change, so an
idle tick costs nothing. Clicks are read by matching the left mouse button against the hovered
button, because `OnClicked` can't be bound from Lua. The game's input mode is left alone unless
the "UI input mode" setting is on.

## Mod Mixer

`tools/e33_mixer.py` keeps a state file in the library and a manifest in
`Paks\~mods\_E33Mixer\`, and installs selected paks there as hard links (copies across drives).
`tools/e33rules.py` turns a rules file (or the folder layout) into choices and pak lists.
`tools/e33utoc.py` reads each `.utoc`'s file list to find paks that override the same asset and
tells which one wins (load order). It refuses to change files while the game runs (process list
and locked paks).
