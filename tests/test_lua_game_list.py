"""The game's own outfits and characters against main.lua's "whose body is this?" rules (needs lupa).

24 Dec: camp Maelle in the Alicia outfit was never dressed, because that outfit's mesh is kept in an
enemy's folder. Nobody knew: the tests used made-up outfits. game_bodies.json lists the real ones (names
only, read from the game's files; no game data): 101 outfit Blueprints with their body mesh, and 204
character Blueprints (camp, menu, cutscene, battle, companions, enemies, NPCs) with theirs. Here:
  * every outfit of the game, on a camp copy, a battle character, a companion and an outfit actor of
    each character: a worn mod outfit goes on all of them
  * every character Blueprint as the game ships it: the six party characters get their own mod
    outfit, nobody gets another's, and everyone else keeps what they wear
Expected names come from the class names and the exceptions written out below, not from main.lua.
"""
import json
import os
import re
import shutil
import sys
import tempfile

from lupa import lua54

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_lua_mock as base  # noqa: E402

DATA = json.load(open(os.path.join(HERE, 'game_bodies.json'), encoding='utf-8'))
PARTY = ('Lune', 'Sciel', 'Maelle', 'Verso', 'Monoco', 'Gustave')
WORDS = {'noah': 'Gustave', 'frey': 'Gustave', **{c.lower(): c for c in PARTY}}
BATTLE = {'Gustave': 'BP_Noah_Battle', 'Verso': 'BP_Verso_Battle2'}
FUR = '/Game/Characters/Heros/Lune/Bernast/SK_Bernast_Fur_UE5'
FUR_MOD = '/Game/ZWGAMEFUR/Heros/Lune/Bernast/SK_Bernast_Fur_UE5'
MOD_MESH = '/Game/ZWGAME{0}/Heros/{0}/SK_{0}_Placeholder'

# Characters whose class name says one thing and who they are is another
NOBODY = {
    'BP_Cine_Lune_Father',            # an NPC; the game left Gustave's name on his skin component
    'BP_Cine_Lune_Mother',            # an NPC
    'Bp_Cine_Verso_Monolith',         # shows the faceless boy
    'BP_Cine_Sciel_Child_Civilian_SophieVersion',     # shows Sophie
}
FIRST_NAMED = {                       # several names in the class: whose copy it is, by its skin component
    'BP_Character_Camp_Maelle_DS_CampMaelleSciel': 'Maelle',
    'BP_Character_Camp_Sciel_DS_CampMaelleSciel': 'Sciel',
    'BP_Cine_Maelle_VersoEpilogue': 'Maelle',
}


def leaf(p):
    return p.rsplit('/', 1)[1]


def named(p):
    """The party characters in a class name: BP_Cine_MaelleChild -> Maelle, BP_EnemyBattle_ChromaLune -> Lune."""
    return {WORDS[w.lower()] for w in re.findall(r'[A-Z]?[a-z]+', leaf(p)) if w.lower() in WORDS}


def expected(p):
    n = leaf(p)
    if n in NOBODY:
        return None
    if n in FIRST_NAMED:
        return FIRST_NAMED[n]
    who = named(p)
    assert len(who) < 2, f'{n}: several characters named; add it to FIRST_NAMED'
    return next(iter(who), None)


SCEN = r'''
asset("MaterialInstanceConstant", "/Game/Mat/MI_Body", "MI_Body", { TextureParameterValues = TArray({}) })
function mesh_(pkg)
  local full = pkg .. "." .. pkg:match("([^/]+)$")
  if not LOADABLE[full] then
    asset("SkeletalMesh", pkg, pkg:match("([^/]+)$"), { Materials = TArray({ { MaterialInterface = get("/Game/Mat/MI_Body.MI_Body") } }) })
  end
  return get(full)
end
COMPS = {}
function RegisterLoadMapPreHook(fn) MAPLEAVING = fn end
function RegisterLoadMapPostHook(fn) MAPLOADED = function(world) fn(nil, world) end end
local baseFAO = FindAllOf
function FindAllOf(n)
  if n == "SkeletalMeshComponent" then return COMPS end
  return baseFAO(n)
end
local function prop(cls, name)
  return { GetClass = function() return { GetFName = function() return FName(cls) end } end, GetFName = function() return FName(name) end }
end
local SC = "/Game/Gameplay/CharacterCustomization/Blueprints/BP_CharacterSkinComponent.BP_CharacterSkinComponent_C"
local skinComp = new("BlueprintGeneratedClass", SC)
REGSET(SC, skinComp)
local cineComp = new("BlueprintGeneratedClass",
  "/Game/Gameplay/CharacterCustomization/Blueprints/BP_CinematicCharacterSkinComponent.BP_CinematicCharacterSkinComponent_C")
cineComp._f.ForEachProperty = function(_, cb) cb(prop("NameProperty", "CharacterHardcodedName")) end
local N, CLS = 0, {}
-- one actor of a class, as the game has it: its body component, the name on its skin component, and
-- the class it derives from when that makes it a skin actor
function actor(classPath, compName, meshPkg, name, skinBase)
  local l = classPath:match("([^/]+)$")
  N = N + 1
  local cls = CLS[classPath] or new("BlueprintGeneratedClass", classPath .. "." .. l .. "_C")
  CLS[classPath] = cls
  cls._super = { GetFName = function() return FName(skinBase or "Character") end, IsValid = function() return true end,
                 GetSuperStruct = function() return nil end }
  local path = "/Game/Map.PersistentLevel." .. l .. "_C_" .. N
  local body, sc = meshComp(compName, mesh_(meshPkg)), nil
  body._path = path .. "." .. compName
  if name ~= "" then
    sc = new("BP_CinematicCharacterSkinComponent_C", path .. ".BP_CinematicCharacterSkinComponent", { CharacterHardcodedName = FName(name) })
    sc._class = cineComp
  end
  cls._f.ForEachProperty = function(_, cb) cb(prop("ObjectProperty", compName)) end
  local a = new(l .. "_C", path, { [compName] = body }, { K2_GetComponentsByClass = function(_, c)
    if c == skinComp then return TArray({ sc }) end
    return TArray({ body })
  end })
  a._class, a._skin = cls, skinBase
  body._f.GetOwner = function() return a end
  COMPS[#COMPS + 1] = body
  if skinBase then ACTORS[#ACTORS + 1] = a end
  return body
end
'''


def variants():
    out = []
    for c in PARTY:
        orig = f'/Game/Characters/Heros/{"Noah" if c == "Gustave" else c}/SK_{c}_Placeholder'
        new = MOD_MESH.format(c)
        out.append(f'{{ mod = "Test {c}", slots = {{ {{ id = "{c}/Main", label = "Test {c}: Main", character = "{c}", variants = {{ '
                   f'{{ id = "{c}/", label = "on", map = {{ ["{orig}"] = {{ "{new}", "{new.rsplit("/", 1)[1]}", "SkeletalMesh", true }} }} }} }} }} }} }}')
    out.append(f'{{ mod = "Bernast fur", slots = {{ {{ id = "Fur/Main", label = "Bernast fur: Main", variants = {{ '
               f'{{ id = "Fur/", label = "on", map = {{ ["{FUR}"] = {{ "{FUR_MOD}", "{FUR.rsplit("/", 1)[1]}", "SkeletalMesh", true }} }} }} }} }} }} }}')
    return 'return {\n' + ',\n'.join(out) + '\n}\n'


LAST = None                                     # the newest session's Lua runtime


def session(settings='auto_wear = false\n', options=None):
    """The mod started in a mock of its own: (Lua globals, menu API, actor(), mesh shown by a body, folder)."""
    global LAST
    tmp = tempfile.mkdtemp(prefix='e33list_')
    mod = os.path.join(tmp, 'E33Wardrobe')
    scripts = os.path.join(mod, 'Scripts')
    os.makedirs(scripts)
    shutil.copy(base.MAIN, scripts)
    open(os.path.join(scripts, 'variants.lua'), 'w').write(options or variants())
    open(os.path.join(scripts, 'menu.lua'), 'w').write('return { init = function(api) API_OUT = api end }\n')
    open(os.path.join(mod, 'settings.txt'), 'w').write(settings)
    L = LAST = lua54.LuaRuntime(unpack_returned_tuples=True)
    L.execute(base.MOCK)
    L.execute(SCEN)
    L.eval('function(src, name) local f, e = load(src, name); if not f then error(e) end; return f end')(
        open(os.path.join(scripts, 'main.lua'), encoding='utf-8').read(), '@' + os.path.join(scripts, 'main.lua'))()
    G = L.globals()
    W = G.API_OUT
    for pkg in [MOD_MESH.format(c) for c in PARTY] + [FUR_MOD]:
        L.eval('mesh_')(pkg)                    # the mods' meshes
    return G, W, L.eval('actor'), L.eval('function(b) return b._mesh._path:match("^[^.]+") end'), mod


def copies(act, c, cls, body):
    """That outfit on the three kinds of copies the game makes of a character."""
    battle = '/Game/Characters/Heros/' + BATTLE.get(c, f'BP_{c}_Battle')
    return [(c, kind, cls, act(path, 'CharacterMesh0', body, name, None)) for kind, path, name in (
        ('camp', f'/Game/Characters/Heros/Camps/BP_Character_Camp_{c}', c), ('battle', battle, ''),
        ('companion', f'/Game/Gameplay/CompanionAI/Actors/BP_Pawn_AICompanion_{c}', c))]


def wear_all(G, W):
    for i, s in W.slots().items():
        if s.id == 'Fur/Main':
            continue
        G.ExecuteInGameThread(lambda i=i: W.gt(lambda: W.setVariant(i, 1)))
        W.setWear(s.id, True)
    G.settle()
    W.applyAll()
    for _ in range(40):
        G.settle()


def main():
    fails = 0

    def check(name, cond, extra=''):
        nonlocal fails
        print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'   -> {extra}'))
        fails += (not cond)

    mine = {c: MOD_MESH.format(c) for c in PARTY}
    G, W, act, shown, mod = session()
    # every outfit of the game on each kind of copy
    worn = []                                   # (character, kind, outfit, body component)
    for cls, body in DATA['outfits'].items():
        who = named(cls)
        if len(who) != 1:
            continue                            # Alicia's and Sophie's own: no party character
        c = next(iter(who))
        worn += copies(act, c, cls, body)
        worn.append((c, 'outfit actor', cls, act(cls, 'Body', body, '', 'BP_CharacterSkinBase_C')))
    # every character of the game as it ships
    people = [(p, name, cine, body, act(p, 'Body' if cine else 'CharacterMesh0', body, name,
                                        'BP_CineCharacter_Main_C' if cine else None))
              for p, name, cine, body in DATA['characters']]
    n_out = {c: sum(1 for x in worn if x[0] == c and x[1] == 'camp') for c in PARTY}
    check('the list is whole: 101 outfits, 204 characters, outfits for all six party characters',
          len(DATA['outfits']) == 101 and len(people) == 204 and all(n_out.values()), (len(DATA['outfits']), len(people), n_out))

    wear_all(G, W)

    for kind in ('camp', 'battle', 'companion', 'outfit actor'):
        bad = [f'{leaf(o)} -> {shown(b)}' for c, k, o, b in worn if k == kind and shown(b) != mine[c]]
        check(f'every outfit of the game on a {kind}: the worn mod outfit of that character goes on',
              not bad, f'{len(bad)} wrong: {bad[:6]}')

    def looked_at(p, cine, body):               # what the mod can reach: see HOW_IT_WORKS "Which actors"
        return cine or '/Characters/Heros/' in p or '/Characters/Heros/' in body or 'BP_Pawn_AICompanion_' in p

    bad = [f'{leaf(p)} -> {shown(b)}' for p, _, cine, body, b in people
           if expected(p) and looked_at(p, cine, body) and shown(b) != mine[expected(p)]]
    check('every copy of a party character the game ships wears that character\'s mod outfit', not bad, f'{len(bad)} wrong: {bad[:8]}')
    bad = [f'{leaf(p)} -> {shown(b)}' for p, _, cine, body, b in people if not expected(p) and shown(b) != body]
    check('everyone else keeps what they wear (Lune\'s parents, Pierre, the Bernast, Osquio, Sophie ...)',
          not bad, f'{len(bad)} wrong: {bad[:8]}')
    bad = [leaf(p) for p, _, cine, body, b in people if expected(p) and not looked_at(p, cine, body)]
    check('no copy of a party character is out of the mod\'s reach', not bad, bad)

    live = open(os.path.join(mod, 'live_log.txt'), encoding='utf-8').read().splitlines()
    said = ([x for x in live if '  bodies: ' in x] or [''])[-1]
    counts = {c: (W.bodies(c).ok, W.bodies(c).n) if W.bodies(c) else None for c in PARTY}
    check('the body count finds every one of them dressed: no false "not dressed" warning',
          all(v and v[0] == v[1] > 0 for v in counts.values()) and not any('not dressed: ' in x for x in live[live.index(said):] if said),
          (counts, [x for x in live if 'not dressed: ' in x][-3:]))
    # outfit actors and cutscene and menu characters aren't counted (every pass looks at them)
    want = {c: 3 * n_out[c] + sum(1 for p, _, cine, body, b in people if expected(p) == c and not cine) for c in PARTY}
    check('  and it leaves none out', {c: v and v[1] for c, v in counts.items()} == want, (counts, want))

    # a mod that replaces the very mesh a bystander shows still reaches it (its slot is Lune's, from the
    # mesh's folder)
    fur = next(b for p, _, _, _, b in people if leaf(p) == 'BP_Cine_Bernast')
    i = next(i for i, s in W.slots().items() if s.id == 'Fur/Main')
    G.ExecuteInGameThread(lambda: W.gt(lambda: W.setVariant(i, 1)))
    for _ in range(10):
        G.settle()
    check('a mod made for the Bernast itself is still put on it', shown(fur) == FUR_MOD, shown(fur))

    for i, s in W.slots().items():
        W.setWear(s.id, False)
        G.ExecuteInGameThread(lambda i=i: W.gt(lambda: W.setVariant(i, 0)))
    for _ in range(40):
        G.settle()
    back = [f'{k} {leaf(o)} -> {shown(b)}' for c, k, o, b in worn if shown(b) != DATA['outfits'][o]]
    back += [f'{leaf(p)} -> {shown(b)}' for p, _, _, body, b in people if shown(b) != body]
    check('all off: every body shows the game\'s own mesh again', not back, f'{len(back)} wrong: {back[:6]}')
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)

    # The outfits whose mesh is kept outside the heroes' folder, alone in the map: above, a copy in another
    # outfit teaches the mod the class, which hides a rule that doesn't know it (camp, 24 Dec: Maelle wore
    # nothing but the Alicia outfit).
    G, W, act, shown, mod = session()
    odd = [(next(iter(named(o))), o, b) for o, b in DATA['outfits'].items() if named(o) and '/Characters/Heros/' not in b]
    alone = [x for c, o, b in odd for x in copies(act, c, o, b)]
    wear_all(G, W)
    bad = [f'{k} {leaf(o)} -> {shown(b)}' for c, k, o, b in alone if shown(b) != mine[c]]
    check(f'an outfit whose mesh is outside the heroes\' folder ({", ".join(leaf(o) for _, o, _ in odd)}), nothing else '
          'around: worn over on every copy', odd and not bad, bad)
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)
    print('ALL PASS' if not fails else f'{fails} FAIL')
    return fails


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
