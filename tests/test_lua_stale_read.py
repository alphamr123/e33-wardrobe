"""Reads by name that a leftover entry in UE4SS's property cache could break are skipped (needs lupa).

The likely cause of the crashes of 17 Oct and 2 Nov: UE4SS keeps, for a class address and a property name, where
that property is. When the game unloads the class and another one gets its address, the old entry stays, and the
next read of that name uses it. The mock here does just that and counts each such read (CRASHES).

What must hold: no such read, and the character is still dressed. In the game the walking character's body can have a
run-time name (SkeletalMeshComponent_<n>; 5 of 38 in the saved reports), and only the outfit actor's "Body" property says that
it is the body, so a plain skip would undress the character the player walks with. Its hair keeps its own name.
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_lua_game_list as gl  # noqa: E402
import test_lua_switching as sw  # noqa: E402

GAME = r'''
local function prop(name)
  return { GetClass = function() return { GetFName = function() return FName("ObjectProperty") end } end, GetFName = function() return FName(name) end }
end
CACHE, CRASHES, READS = {}, {}, {}
SEQ = 100
WALKER = nil
-- the walking character: its component list holds the bodies the outfits brought, by their run-time names
function walker()
  local cls = new("BlueprintGeneratedClass", "/Game/jRPGTemplate/Blueprints/Basics/BP_jRPG_Character_World.BP_jRPG_Character_World_C")
  cls._super = { GetFName = function() return FName("Character") end, IsValid = function() return true end, GetSuperStruct = function() return nil end }
  cls._f.ForEachProperty = function() end
  SEQ = SEQ + 1
  local p = new("BP_jRPG_Character_World_C", "/Game/Map.PersistentLevel.BP_jRPG_Character_World_C_2147459" .. SEQ)
  p._class, p._list, p._skin = cls, {}, "BP_jRPG_Character_World_C"
  ACTORS[#ACTORS + 1] = p
  p._f.K2_GetComponentsByClass = function(self, c)
    local out = {}
    for _, x in ipairs(self._list) do if x:IsA(c) then out[#out + 1] = x end end
    return TArray(out)
  end
  WALKER = p
  return p
end
function part(owner, leaf, mesh)              -- a mesh component of the walking character or of an outfit
  SEQ = SEQ + 1
  local c = meshComp(leaf or ("SkeletalMeshComponent_2147447" .. SEQ), mesh_(mesh))
  c._path = owner._path .. "." .. (leaf or ("SkeletalMeshComponent_2147447" .. SEQ))
  c._f.GetOwner = function() return owner end
  owner._list[#owner._list + 1] = c
  COMPS[#COMPS + 1] = c
  return c
end
-- a Blueprint class loaded at an address (as the game does it: the one before it there is gone)
function loadclass(path, addr, base, names, bodyMesh)
  local leaf = path:match("[^/]+$") .. "_C"
  local cls = new("BlueprintGeneratedClass", path .. "." .. leaf)
  cls._addr, cls._names = addr, names
  cls._super = { GetFName = function() return FName(base) end, IsValid = function() return true end, GetSuperStruct = function() return nil end }
  cls._f.ForEachProperty = function(_, cb) for _, n in ipairs(names) do cb(prop(n)) end end
  if bodyMesh then
    local t = meshComp("Body_GEN_VARIABLE", mesh_(bodyMesh))
    t._path = path .. "." .. leaf .. ":Body_GEN_VARIABLE"
    REGSET(t._path, t)
  end
  return cls
end
-- an outfit (or face) actor of that class; parts: property -> component. Read by name through UE4SS's cache
function outfit(cls, parts)
  SEQ = SEQ + 1
  local leaf = cls._path:match("[^%.]+$")
  local a = new(leaf, "/Game/Map.PersistentLevel." .. leaf .. "_2147448" .. SEQ)
  a._class, a._skin, a._list = cls, cls._super.GetFName():ToString(), {}
  a._f.K2_GetComponentsByClass = function(self, c)
    local out = {}
    for _, x in ipairs(self._list) do if x:IsA(c) then out[#out + 1] = x end end
    return TArray(out)
  end
  rawset(a, "_p", setmetatable({}, { __index = function(_, k)
    local listed = false
    for _, n in ipairs(cls._names) do listed = listed or n == k end
    if not listed then return nil end
    READS[#READS + 1] = leaf .. "." .. k
    local key = cls._addr .. "|" .. k
    if CACHE[key] == nil then CACHE[key] = cls end
    if CACHE[key] ~= cls then CRASHES[#CRASHES + 1] = leaf .. "." .. k end
    return parts[k]
  end }))
  ACTORS[#ACTORS + 1] = a
  return a
end
-- the game dresses the walking character: a new outfit and face, then its component says so
function dress(skin, face, faceFirst)
  local sc = new("BP_CharacterSkinComponent_C", WALKER._path .. ".BP_CharacterSkinComponent")
  sc._f.GetOwner = function() return WALKER end
  if face and faceFirst then BEGINPLAY({ get = function() return face end }) end
  BEGINPLAY({ get = function() return skin end })
  if face and not faceFirst then BEGINPLAY({ get = function() return face end }) end
  SPAWN_T.linked(sc, skin, face)
  runDelayed(); settle(); settle(); settle()
end
-- a swap: the parts of the outfit before go back to its pooled actor, or are gone with it
function pool(a, c) WALKER._list = {} a._list = { c } c._path = a._path .. "." .. c._path:match("[^%.]+$") c._f.GetOwner = function() return a end end
function clear() WALKER._list = {} for _, c in ipairs(COMPS) do c._path = "None" end COMPS = {} end
function unload(a) for i, x in ipairs(ACTORS) do if x == a then table.remove(ACTORS, i) break end end a._path = "None" end
function reads(what) local n = 0; for _, r in ipairs(READS) do if r:find(what, 1, true) then n = n + 1 end end return n end
'''
H = '/Game/Characters/Heros/'
CHIC = H + 'Lune/Customization/Skin/SK_Lune_Chic_Skin'
SCIEL = H + 'Sciel/Customization/Skin/SK_Sciel_Coat_Skin'     # not the mesh the test's mod replaces: only Wear dresses it
PARTS = '{ "Body", "Face", "Hair", "Beard" }'
FACE = '{ "Face", "Hair", "Beard", "Haircut_SkeletalMesh" }'


def one(mod, char, orig, new, kind='SkeletalMesh'):
    """A mod with one option that replaces one asset."""
    name = new.rsplit('/', 1)[1] + ('_C' if kind == 'BlueprintGeneratedClass' else '')
    return (f'{{ mod = "{mod}", slots = {{ {{ id = "{mod}/Main", label = "{mod}", character = "{char}", variants = {{ {{ id = "{mod}/", '
            f'label = "on", map = {{ ["{orig}"] = {{ "{new}", "{name}", "{kind}", true }} }} }} }} }} }} }}')


def game(extra='', wear=True):
    G, W, act, shown, mod = gl.session(options=gl.variants().rstrip()[:-1] + ',\n' + extra + '\n}\n' if extra else None)
    L = gl.LAST
    L.execute(sw.UPVAL)
    L.execute('SPAWN_T = UPVAL("SPAWN"); KNOWN_T = UPVAL("KNOWN_SKINS"); TRACE_T = UPVAL("TRACE"); RECORDS = UPVAL("FORCED_FROM"); WEAR_T = UPVAL("Wear")')
    L.execute(GAME)
    if wear:
        gl.wear_all(G, W)
    return G, W, shown, mod, L


def pick(G, W, sid, variant, wear=None):
    i = next(i for i, s in W.slots().items() if s.id == sid)
    if wear is not None:
        W.setWear(sid, wear)
    G.ExecuteInGameThread(lambda: W.gt(lambda: W.setVariant(i, variant)))
    for _ in range(12):
        G.settle()


def a_pass(G, W):
    W.applyAll()
    for _ in range(12):
        G.settle()


# Verso's outfit read at 990900 and gone: whatever class comes there next must not be read by those names
BEFORE = f'''walker()
  local v = loadclass("{H}Verso/BP_CharacterSkin_VersoOutfit_Chic", 990900, "BP_CharacterSkinBase_C", {PARTS}, "{H}Verso/SK_Verso_Old")
  local o = outfit(v, {{ Body = part(WALKER, nil, "{H}Verso/SK_Verso_Old") }})
  dress(o) unload(o) clear()'''


def log(mod, what):
    return [x for x in open(os.path.join(mod, 'live_log.txt'), encoding='utf-8').read().splitlines() if what in x]


def swap(check):
    """The swap of 26 Dec 01:20:08 in Gestral Village, and then the same address again and again."""
    G, W, shown, mod, L = game()
    L.execute(f'''
      walker()
      HAIR = part(WALKER, nil, "{H}Lune/SK_Hair")
      MONOCO = loadclass("{H}BP_CharacterFaceBase_Monoco", 990900, "BP_CharacterFaceBase_C", {{ "Face", "Hair", "Beard" }})
      SKIN0 = loadclass("{H}Verso/BP_CharacterSkin_VersoOutfit_Chic", 990800, "BP_CharacterSkinBase_C", {PARTS}, "{H}Verso/Customization/Skin/SK_Verso_Chic_Skin")
      BODY0 = part(WALKER, nil, "{H}Verso/Customization/Skin/SK_Verso_Chic_Skin")
      OLDFACE, OLDSKIN = outfit(MONOCO, {{}}), outfit(SKIN0, {{ Body = BODY0 }})
      dress(OLDSKIN, OLDFACE)''')
    check('before any address is used again: the outfit is read as always and its body dressed',
          shown(G.BODY0) == gl.MOD_MESH.format('Verso') and L.eval('reads(".Body")') > 0 and not log(mod, 'risky read'),
          (shown(G.BODY0), L.eval('reads(".Body")')))
    L.execute(f'''
      unload(OLDFACE)
      SKIN1 = loadclass("{H}BP_CharacterSkinBase_Sciel", 990900, "BP_CharacterSkinBase_C", {PARTS}, "{SCIEL}")
      BODY1 = part(WALKER, nil, "{SCIEL}")
      S1 = outfit(SKIN1, {{ Body = BODY1, Face = HAIR }})
      dress(S1)''')
    got = log(mod, 'risky read')
    check('an outfit class where a face class was: Face, Hair and Beard are not read, one line each',
          len(got) == 3 and all(f'risky read skipped: {n} on BP_CharacterSkinBase_Sciel_C at 0xf1eb4 (990900); {n} was read '
                                'there on BP_CharacterFaceBase_Monoco_C' in ' '.join(got) for n in ('Face', 'Hair', 'Beard'))
          and L.eval('reads("Sciel_C.Face") + reads("Sciel_C.Hair") + reads("Sciel_C.Beard")') == 0, got)
    check('  nothing read through a leftover entry', L.eval('#CRASHES') == 0, L.eval('table.concat(CRASHES, ", ")'))
    check('  Body, never read there before, still is, and the character is dressed',
          shown(G.BODY1) == gl.MOD_MESH.format('Sciel'), shown(G.BODY1))

    L.execute(f'''
      unload(S1)
      SKIN2 = loadclass("{H}Lune/Customization/Skin/BP_CharacterSkin_LuneOutfit_Chic", 990900, "BP_CharacterSkinBase_C", {PARTS}, "{CHIC}")
      BODY2 = part(WALKER, nil, "{CHIC}")
      S2 = outfit(SKIN2, {{ Body = BODY2 }})
      dress(S2)''')
    check('an outfit class where another outfit class was: not even Body is read there',
          L.eval('#CRASHES') == 0 and L.eval('reads("Chic_C.Body")') == L.eval('reads("VersoOutfit_Chic_C.Body")'),
          L.eval('table.concat(CRASHES, ", ")'))
    check('  the character is dressed all the same: the body with a run-time name is found by its outfit\'s mesh',
          shown(G.BODY2) == gl.MOD_MESH.format('Lune'), shown(G.BODY2))
    check('  the other parts and the bodies of the outfits before it stay as they were',
          shown(G.HAIR) == H + 'Lune/SK_Hair' and shown(G.BODY1) == gl.MOD_MESH.format('Sciel')
          and shown(G.BODY0) == gl.MOD_MESH.format('Verso'), (shown(G.HAIR), shown(G.BODY1), shown(G.BODY0)))

    # the same class loaded again at its own old address: the name says nothing, only that another class was there
    n = L.eval('#READS')
    L.execute(f'''
      unload(S2)
      SKIN3 = loadclass("{H}BP_CharacterSkinBase_Sciel", 990900, "BP_CharacterSkinBase_C", {PARTS}, "{SCIEL}")
      BODY3 = part(WALKER, nil, "{SCIEL}")
      S3 = outfit(SKIN3, {{ Body = BODY3 }})
      WALKER._list = {{ HAIR, BODY3 }}
      dress(S3)''')
    check('the first class back at that address (loaded again): its old entries are not used either',
          L.eval('#CRASHES') == 0 and not any('Sciel' in L.eval(f'READS[{i}]') for i in range(n + 1, L.eval('#READS') + 1)),
          L.eval('table.concat(CRASHES, ", ")'))
    check('  and it is dressed', shown(G.BODY3) == gl.MOD_MESH.format('Sciel'), shown(G.BODY3))

    # dressed, its mesh is no longer the outfit's own: it must still be found, to take the mod's outfit off again
    for i, s in W.slots().items():
        if s.id == 'Sciel/Main':
            W.setWear(s.id, False)
            G.ExecuteInGameThread(lambda i=i: W.gt(lambda: W.setVariant(i, 0)))
    for _ in range(12):
        G.settle()
    check('  taking the outfit off gives that body the game\'s mesh back', shown(G.BODY3) == SCIEL, shown(G.BODY3))
    check('  in all of it: nothing read through a leftover entry, no access violation',
          L.eval('#CRASHES') == 0 and L.eval('AV') == 0, (L.eval('table.concat(CRASHES, ", ")'), L.eval('AVREPORT()')))
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)


def unsure(check):
    """When the body can't be told for certain, nothing is guessed: another character's body must not be dressed."""
    def lune(setup):
        G, W, shown, mod, L = game()
        L.execute(f'''
          walker()
          OLD = loadclass("{H}Verso/BP_CharacterSkin_VersoOutfit_Chic", 990900, "BP_CharacterSkinBase_C", {PARTS}, "{H}Verso/SK_Verso_Old")
          O = outfit(OLD, {{ Body = part(WALKER, nil, "{H}Verso/SK_Verso_Old") }})
          dress(O)
          unload(O); WALKER._list = {{}}
          NEW = loadclass("{H}Lune/Customization/Skin/BP_CharacterSkin_LuneOutfit_Chic", 990900, "BP_CharacterSkinBase_C", {PARTS}, "{CHIC}")
          {setup}''')
        return G, shown, mod, L

    G, shown, mod, L = lune(f'''A, B = part(WALKER, nil, "{CHIC}"), part(WALKER, nil, "{CHIC}")
                                dress(outfit(NEW, {{ Body = A }}))''')
    said = log(mod, 'its body is not known without that read')
    check('two components show that outfit\'s mesh: neither is taken for the body, and the log says so once',
          shown(G.A) == CHIC and shown(G.B) == CHIC and len(said) == 1 and L.eval('#CRASHES') == 0, (shown(G.A), shown(G.B), said))
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)

    G, shown, mod, L = lune(f'''A = part(WALKER, nil, "{SCIEL}")
                                dress(outfit(NEW, {{ Body = A }}))''')
    check('the walking character shows another outfit by now: that body does not get Lune\'s outfit',
          shown(G.A) == SCIEL and L.eval('#CRASHES') == 0, shown(G.A))
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)

    G, shown, mod, L = lune(f'''S = outfit(NEW, {{}}); A = part(S, nil, "{CHIC}")
                                BEGINPLAY({{ get = function() return S end }}); runDelayed(); settle(); settle(); settle()''')
    check('an outfit whose body is its own component with a run-time name, linked to nobody: found and dressed',
          shown(G.A) == gl.MOD_MESH.format('Lune') and L.eval('#CRASHES') == 0, shown(G.A))
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)

    G, shown, mod, L = lune(f'''S = outfit(NEW, {{}}); A, HAIR2 = part(S, "Body", "{CHIC}"), part(S, "Hair", "{CHIC}")
                                BEGINPLAY({{ get = function() return S end }}); runDelayed(); settle(); settle(); settle()''')
    check('an outfit whose own component is named Body: dressed, its other parts not',
          shown(G.A) == gl.MOD_MESH.format('Lune') and shown(G.HAIR2) == CHIC and L.eval('#CRASHES') == 0
          and not log(mod, 'its body is not known'), (shown(G.A), shown(G.HAIR2)))
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)

    # another walking character stands where the linked one was: its body is not this outfit's
    G, shown, mod, L = lune(f'''S = outfit(NEW, {{}})
                                local real = SPAWN_T.linked
                                SPAWN_T.linked = function(...) real(...) WALKER._path = "/Game/Map.PersistentLevel.BP_jRPG_Character_World_C_1"
                                  A._mesh = mesh_("{CHIC}") end      -- the other one's body, in the game's outfit
                                A = part(WALKER, nil, "{CHIC}")
                                dress(S)''')
    check('the character it was linked to is another object by now: nothing of it is touched',
          shown(G.A) == CHIC and L.eval('#CRASHES') == 0, shown(G.A))
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)


def hair(check):
    """Skipped parts other than the body: a hair mod must show at once, not after the next full pass."""
    for body, first in ((None, False), (None, True), ('Body', True)):
        G, W, shown, mod, L = game(one('Hair', 'Lune', H + 'Lune/SK_Hair', '/Game/ZWHAIR/SK_Hair'))
        L.eval('mesh_')('/Game/ZWHAIR/SK_Hair')
        pick(G, W, 'Hair/Main', 1, False)
        name = f'"{body}"' if body else 'nil'
        L.execute(BEFORE + f'''
          local mf = loadclass("{H}BP_CharacterFaceBase_Monoco", 990950, "BP_CharacterFaceBase_C", {FACE})
          local f, s = outfit(mf, {{}}), outfit(loadclass("{H}BP_CharacterSkinBase_Monoco", 990800, "BP_CharacterSkinBase_C", {PARTS}, "{H}Monoco/SK_X"), {{}})
          dress(s, f) unload(f) unload(s) clear()
          B = part(WALKER, {name}, "{CHIC}")
          HAIR, HEAD = part(WALKER, "Haircut_SkeletalMesh", "{H}Lune/SK_Hair"), part(WALKER, "Face", "{H}Lune/SK_Head")
          F = outfit(loadclass("{H}Lune/Customization/Face/BP_CharacterFace_Lune_Ponytail", 990950, "BP_CharacterFaceBase_C", {FACE}),
                     {{ Haircut_SkeletalMesh = HAIR, Face = HEAD }})
          S = outfit(loadclass("{H}Lune/Customization/Skin/BP_CharacterSkin_LuneOutfit_Chic", 990900, "BP_CharacterSkinBase_C", {PARTS}, "{CHIC}"),
                     {{ Body = B, Face = HEAD }})
          dress(S, F, {str(first).lower()})''')
        what = f'body {"named Body" if body else "with a run-time name"}, {"face" if first else "outfit"} looked at first'
        got = shown(G.HAIR), shown(G.B)
        check(f'a hair mod shows right after a swap, no pass needed; the body is dressed ({what})',
              got == ('/Game/ZWHAIR/SK_Hair', gl.MOD_MESH.format('Lune')) and L.eval('#CRASHES') == 0, got)
        L.eval('function(m) B._mesh = m end')(L.eval('mesh_')(CHIC))      # the game put its own mesh back
        a_pass(G, W)
        check('  and the next pass keeps it so', (shown(G.HAIR), shown(G.B)) == got, (shown(G.HAIR), shown(G.B)))
        shutil.rmtree(os.path.dirname(mod), ignore_errors=True)


def options(check):
    """The body shows a mesh an option put there: still found, to put on the next one or take it off."""
    # "game dresses (B)": the outfit actor is of the option's own copy of the Blueprint, whose mesh is the mod's
    G, W, shown, mod, L = game(one('Chic', 'Lune', CHIC, '/Game/ZWCHICA/SK_Lune_Chic_Skin'), wear=False)
    L.execute(f'mesh_("/Game/ZWCHICA/SK_Lune_Chic_Skin") mesh_("{CHIC}")')
    pick(G, W, 'Chic/Main', 1, False)
    L.execute(BEFORE + f'''
      A = part(WALKER, nil, "/Game/ZWCHICA/SK_Lune_Chic_Skin")
      dress(outfit(loadclass("/Game/ZWBPA/Heros/Lune/BP_CharacterSkin_LuneOutfit_Chic", 990900, "BP_CharacterSkinBase_C", {PARTS},
                             "/Game/ZWCHICA/SK_Lune_Chic_Skin"), {{ Body = A }}))''')
    pick(G, W, 'Chic/Main', 0)
    off = shown(G.A)
    pick(G, W, 'Lune/Main', 1, True)
    check('an outfit made from the option\'s own Blueprint: option off, another one worn: the body is found by either mesh',
          (off, shown(G.A)) == (CHIC, gl.MOD_MESH.format('Lune')) and L.eval('#CRASHES') == 0, (off, shown(G.A)))
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)

    # an option that brings its own Blueprint for the outfit, with another of the game's meshes on it (Wear.bp)
    cls = H + 'Sciel/Customization/Skin/BP_CharacterSkin_ScielOutfit_Coat'
    fix = '/Game/ZWFIX/BP_CharacterSkin_ScielOutfit_Coat'
    G, W, shown, mod, L = game(one('Fix', 'Sciel', cls, fix, 'BlueprintGeneratedClass'), wear=False)
    L.execute(f'''asset("BlueprintGeneratedClass", "{fix}", "BP_CharacterSkin_ScielOutfit_Coat_C")
      local t = meshComp("Body_GEN_VARIABLE", mesh_("{CHIC}"))
      t._path = "{fix}.BP_CharacterSkin_ScielOutfit_Coat_C:Body_GEN_VARIABLE" REGSET(t._path, t)''')
    pick(G, W, 'Fix/Main', 1, False)
    L.execute(BEFORE + f'''
      A = part(WALKER, nil, "{SCIEL}")
      dress(outfit(loadclass("{cls}", 990900, "BP_CharacterSkinBase_C", {PARTS}, "{SCIEL}"), {{ Body = A }}))''')
    on = shown(G.A)
    pick(G, W, 'Fix/Main', 0)
    check('an option that puts another mesh on by its Blueprint: on, and off again',
          (on, shown(G.A)) == (CHIC, SCIEL) and L.eval('#CRASHES') == 0, (on, shown(G.A)))
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)


def two(mod, char, *maps):
    """A mod with one option that replaces several assets: (game's, mod's, kind, is the first one the game's own)."""
    m = ', '.join(f'["{o}"] = {{ "{n}", "{n.rsplit("/", 1)[1]}{"_C" if k[0] == "B" else ""}", "{k}", {str(own).lower()} }}' for o, n, k, own in maps)
    return (f'{{ mod = "{mod}", slots = {{ {{ id = "{mod}/Main", label = "{mod}", character = "{char}", variants = {{ {{ id = "{mod}/", '
            f'label = "on", map = {{ {m} }} }} }} }} }} }}')


def blueprint(path, mesh, comp='Body'):
    """An option's own outfit Blueprint, with that mesh on its body."""
    leaf = path.rsplit('/', 1)[1]
    return f'''asset("BlueprintGeneratedClass", "{path}", "{leaf}_C")
      do local t = meshComp("{comp}_GEN_VARIABLE", mesh_("{mesh}")) t._path = "{path}.{leaf}_C:{comp}_GEN_VARIABLE" REGSET(t._path, t) end'''


def off_again(check):
    """An option that brings its own Blueprint for the outfit must come off again, also after the mod has looked at the
    walking character itself (second audit, 26 Dec: that look threw away what findBody needs)."""
    cls, own = H + 'Sciel/Customization/Skin/BP_CharacterSkin_ScielOutfit_Chic', H + 'Sciel/Customization/Skin/SK_Sciel_Chic_skin'
    bp, mesh = '/Game/ZWS4/BP_CharacterSkin_ScielOutfit_Chic', '/Game/ZWS4/SK_Sciel_Chic_skin'
    opt = two('Cheek', 'Sciel', (own, mesh, 'SkeletalMesh', False), (cls, bp, 'BlueprintGeneratedClass', True))
    for name in ('"Body"', 'nil'):
        for before in (True, False):
            G, W, shown, mod, L = game(opt, wear=False)
            L.execute(f'mesh_("{mesh}") ' + blueprint(bp, mesh))
            if before:
                pick(G, W, 'Cheek/Main', 1, False)
            L.execute(BEFORE + f'''
              A = part(WALKER, {name}, "{CHIC}")
              dress(outfit(loadclass("{cls}", 990900, "BP_CharacterSkinBase_C", {PARTS}, "{CHIC}"), {{ Body = A }}))''')
            if not before:
                pick(G, W, 'Cheek/Main', 1, False)
            on = shown(G.A)
            a_pass(G, W)
            L.execute('SPAWN_T.watch() settle() settle()')
            pick(G, W, 'Cheek/Main', 0)
            a_pass(G, W)
            check(f'an option with its own Blueprint and mesh, picked {"before" if before else "after"} the swap, a pass, then off '
                  f'(body {"named Body" if name != "nil" else "with a run-time name"}): the game\'s mesh is back',
                  (on, shown(G.A)) == (mesh, CHIC) and L.eval('#CRASHES') == 0, (on, shown(G.A)))
            shutil.rmtree(os.path.dirname(mod), ignore_errors=True)

    # another outfit worn over such an option, then the option off, then the outfit off
    lcls, lbp, bik = H + 'Lune/Customization/Skin/BP_CharacterSkin_LuneOutfit_Chic', '/Game/ZWL3/BP_CharacterSkin_LuneOutfit_Chic', H + 'Lune/Customization/Skin/SK_Lune_Bikini_Skin'
    for name in ('"Body"', 'nil'):
        G, W, shown, mod, L = game(one('Colors', 'Lune', lcls, lbp, 'BlueprintGeneratedClass'), wear=False)
        L.execute(blueprint(lbp, bik) + '\n' + BEFORE + f'''
          A = part(WALKER, {name}, "{CHIC}")
          dress(outfit(loadclass("{lcls}", 990900, "BP_CharacterSkinBase_C", {PARTS}, "{CHIC}"), {{ Body = A }}))''')
        s = []
        pick(G, W, 'Colors/Main', 1, False); a_pass(G, W); s.append(shown(G.A))
        pick(G, W, 'Lune/Main', 1, True); a_pass(G, W); s.append(shown(G.A))
        pick(G, W, 'Colors/Main', 0); a_pass(G, W); s.append(shown(G.A))
        W.setWear('Lune/Main', False); a_pass(G, W); pick(G, W, 'Lune/Main', 0); a_pass(G, W); s.append(shown(G.A))
        lune = gl.MOD_MESH.format('Lune')
        # step 2, both on, isn't judged: on a body with a run-time name a pass puts the option's mesh back over the worn
        # one, before this change too (its Blueprint is looked at before Wear)
        check(f'  an outfit worn over such an option, the option off, the outfit off (body {name}): each step shows what it should',
              s[0] == bik and s[2:] == [lune, CHIC] and L.eval('#CRASHES') == 0, s)
        shutil.rmtree(os.path.dirname(mod), ignore_errors=True)

    # its Blueprint puts one of the game's meshes on, which another option replaces
    ccls, cbp, second = H + 'Sciel/Customization/Skin/BP_CharacterSkin_ScielOutfit_Coat', '/Game/ZWS3/BP_CharacterSkin_ScielOutfit_Coat', '/Game/ZWS2/SK_Lune_Chic_Skin'
    for name in ('"Body"', 'nil'):
        G, W, shown, mod, L = game(one('Fix', 'Sciel', ccls, cbp, 'BlueprintGeneratedClass') + ',\n' + one('Second', 'Sciel', CHIC, second), wear=False)
        L.execute(f'mesh_("{second}") ' + blueprint(cbp, CHIC))
        pick(G, W, 'Fix/Main', 1, False); pick(G, W, 'Second/Main', 1, False)
        L.execute(BEFORE + f'''
          A = part(WALKER, {name}, "{SCIEL}")
          dress(outfit(loadclass("{ccls}", 990900, "BP_CharacterSkinBase_C", {PARTS}, "{SCIEL}"), {{ Body = A }}))''')
        a_pass(G, W); a_pass(G, W)
        pick(G, W, 'Fix/Main', 0); a_pass(G, W); a = shown(G.A)
        pick(G, W, 'Second/Main', 0); a_pass(G, W)
        check(f'  such an option and one for the mesh it puts on, both off again (body {name})',
              (a, shown(G.A)) == (SCIEL, SCIEL) and L.eval('#CRASHES') == 0, (a, shown(G.A)))
        shutil.rmtree(os.path.dirname(mod), ignore_errors=True)

    # a character that is no outfit actor (a battle character) and gets its mesh from an option's own Blueprint
    pcls, pbp = H + 'Lune/BP_Lune_Battle', '/Game/ZWBT/BP_Lune_Battle'
    G, W, shown, mod, L = game(one('Battle', 'Lune', pcls, pbp, 'BlueprintGeneratedClass'), wear=False)
    L.execute(blueprint(pbp, bik) + f''' walker()
      P = outfit(loadclass("{pcls}", 990950, "Character", {{ "bHidden" }}, "{CHIC}"), {{}})
      PB = part(P, "Body", "{CHIC}")''')
    look = '''BEGINPLAY({ get = function() return P end }) runDelayed() settle() settle() settle()'''
    pick(G, W, 'Battle/Main', 1, False); L.execute(look); on = shown(G.PB)
    pick(G, W, 'Battle/Main', 0); L.execute(look)
    check('  a battle character with an option\'s own Blueprint: on, and off again', (on, shown(G.PB)) == (bik, CHIC), (on, shown(G.PB)))
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)


def same_name(check):
    """Two classes with one name: an option's own copy of an outfit Blueprint keeps the game's name ("game dresses (B)")."""
    G, W, shown, mod, L = game()
    leaf = 'BP_CharacterSkin_LuneOutfit_Chic'
    L.execute(f'''walker()
      A = part(WALKER, nil, "{CHIC}")
      local s = outfit(loadclass("/Game/ZWONE/Heros/Lune/{leaf}", 990900, "BP_CharacterSkinBase_C", {PARTS}, "{CHIC}"), {{ Body = A }})
      dress(s) unload(s) clear()
      B = part(WALKER, nil, "{CHIC}")
      dress(outfit(loadclass("/Game/ZWTWO/Heros/Lune/{leaf}", 990900, "BP_CharacterSkinBase_C", {PARTS}, "{CHIC}"), {{ Body = B }}))''')
    got = log(mod, 'risky read skipped: Body')
    check('two options\' copies of one outfit Blueprint, one after the other at one address: not read, and dressed',
          L.eval('#CRASHES') == 0 and shown(G.B) == gl.MOD_MESH.format('Lune'), (L.eval('#CRASHES'), shown(G.B)))
    check('  the log line tells them apart by their paths', len(got) == 1 and f'Body on /Game/ZWTWO/Heros/Lune/{leaf}.{leaf}_C at' in got[0]
          and got[0].endswith(f'read there on /Game/ZWONE/Heros/Lune/{leaf}.{leaf}_C'), got)
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)


def shared(check):
    """Lune's Chic mesh is Sciel's Chic mesh too: Lune's outfit of before the swap must not take Sciel's body."""
    for what, how in (('empty', 'pool(LS, LB) LB._f.GetSkeletalMeshAsset = function() return NULLOBJ() end'), ('gone', 'clear()')):
        G, W, shown, mod, L = game()
        L.execute(BEFORE + f'''
          LB = part(WALKER, nil, "{CHIC}")
          LS = outfit(loadclass("{H}Lune/Customization/Skin/BP_CharacterSkin_LuneOutfit_Chic", 990900, "BP_CharacterSkinBase_C", {PARTS}, "{CHIC}"),
                      {{ Body = LB }})
          dress(LS)
          LUNE = LB._mesh._path
          {how}
          SB = part(WALKER, nil, "{CHIC}")
          SS = outfit(loadclass("{H}Sciel/Customization/Skin/BP_CharacterSkin_ScielOutfit_Chic", 990800, "BP_CharacterSkinBase_C", {PARTS}, "{CHIC}"),
                      {{ Body = SB }})
          dress(SS)''')
        got = [shown(G.SB)]
        for _ in range(3):
            a_pass(G, W)
            got.append(shown(G.SB))
        check(f'two characters whose outfits share a mesh, the body of the one before {what}: the one walking keeps her own outfit',
              G.LUNE.startswith(gl.MOD_MESH.format('Lune')) and got == [gl.MOD_MESH.format('Sciel')] * 4
              and L.eval('#CRASHES') == 0, (G.LUNE, got))
        n = [x for x in log(mod, 'change ') if 'LuneOutfit' in x and 'SK_Sciel' in x]
        check('  and nothing of hers is changed for the other one', not n, n[:2])
        if what == 'empty':                     # swapped back: the pooled outfit is shown again, and is the current one
            L.execute(f'''pool(SS, SB)
              LS._list = {{}} LB2 = part(WALKER, nil, "{CHIC}") dress(LS)''')
            check('  swapped back to the pooled outfit: its body is found again',
                  shown(G.LB2) == gl.MOD_MESH.format('Lune') and L.eval('#CRASHES') == 0, shown(G.LB2))
        shutil.rmtree(os.path.dirname(mod), ignore_errors=True)


def between(check):
    """A class the mod only looks at (no read by those names) also ends what was read at the address before it."""
    for what, setup in (
            ('an outfit class without those names', f'''P = outfit(loadclass("{H}BP_CharacterSkin_Plain_Lune", 990950, "BP_CharacterSkinBase_C",
                {{ "Other" }}, "{CHIC}"), {{}})'''),
            ('a battle character', f'''P = outfit(loadclass("{H}Lune/BP_Lune_Battle", 990950, "Character", {{ "bHidden" }}), {{}})
                part(P, "CharacterMesh0", "{CHIC}")''')):
        G, W, shown, mod, L = game()
        L.execute(BEFORE + f'''
          S = outfit(loadclass("{H}BP_CharacterSkinBase_Monoco", 990800, "BP_CharacterSkinBase_C", {{ "Body" }}, "{H}Monoco/SK_X"), {{}})
          F = outfit(loadclass("{H}BP_CharacterFaceBase_Monoco", 990950, "BP_CharacterFaceBase_C", {FACE}), {{}})
          dress(S, F) unload(F)
          {setup}
          BEGINPLAY({{ get = function() return P end }}) runDelayed() settle() settle() settle() unload(P)
          F2 = outfit(loadclass("{H}BP_CharacterFaceBase_Monoco", 990950, "BP_CharacterFaceBase_C", {FACE}), {{}})
          dress(S, F2)''')
        check(f'a face class, then {what} the mod only looked at, then the face class again: not read through old entries',
              L.eval('#CRASHES') == 0 and len(log(mod, 'risky read skipped')) >= 4, (L.eval('#CRASHES'), log(mod, 'risky read')))
        shutil.rmtree(os.path.dirname(mod), ignore_errors=True)


def rules(check):
    """What counts as the body, asked one condition at a time (TRACE.findBody itself)."""
    G, W, shown, mod, L = game()
    L.execute(BEFORE + f'''
      A = part(WALKER, nil, "{CHIC}")
      S = outfit(loadclass("{H}Lune/Customization/Skin/BP_CharacterSkin_LuneOutfit_Chic", 990900, "BP_CharacterSkinBase_C", {PARTS}, "{CHIC}"), {{ Body = A }})
      dress(S)
      function ask(own) local r API_OUT.gt(function() r = TRACE_T.findBody(S, own or {{}}) end) return r end
      function rec() for k, r in pairs(RECORDS) do if k:sub(1, #tostring(A._addr) + 1) == A._addr .. "|" then return k, r end end end''')
    ask = lambda code: L.execute(code)
    check('findBody: the worn body, by the record of what it was put over', ask('return ask() == A') is True)
    check('  not when it shows another mesh by now', ask(f'''local was = A._mesh A._mesh = mesh_("{SCIEL}")
      local r = ask() A._mesh = was return r == nil''') is True)
    check('  not when the record is of a component with another name (its address used again)', ask('''local _, r = rec()
      local was = r.comp r.comp = "/Game/Map.PersistentLevel.X.SkeletalMeshComponent_1" local got = ask() r.comp = was return got == nil''') is True)
    check('  not when the record is another component\'s', ask('''local k, r = rec()
      RECORDS[k] = nil RECORDS["1" .. k] = r local got = ask() RECORDS["1" .. k] = nil RECORDS[k] = r return got == nil''') is True)
    check('  not a component that isn\'t a skeletal mesh one, nor one being destroyed', ask(f'''
      local was, mesh = A._kind, A._mesh A._mesh = mesh_("{CHIC}")
      local ok = ask() == A
      A._kind = "StaticMeshComponent" local a = ask() A._kind = was
      A._f.HasAnyFlags = function() return true end local b = ask() A._f.HasAnyFlags = nil
      A._mesh = mesh return ok and a == nil and b == nil''') is True)
    check('  its own component that fits comes first: the walking character is not searched', ask(f'''
      OWN = part(S, nil, "{CHIC}") local was = A._mesh A._mesh = mesh_("{CHIC}")
      local r = ask({{ {{ name = "x", comp = OWN }} }}) A._mesh = was return r == OWN''') is True)
    check('  a mesh an option\'s Blueprint put there counts, by the record of it: same component, same name, same mesh', ask(f'''
      local k, r = rec() local mesh = A._mesh RECORDS[k] = nil A._mesh = mesh_("{SCIEL}")
      local bp, key = WEAR_T.bp, A._addr .. "|Lune"
      local none = ask()
      bp[key] = {{ mesh = "{SCIEL}", comp = A._path }} local ok = ask()
      bp[key] = {{ mesh = "{SCIEL}", comp = "/Game/Map.PersistentLevel.X.SkeletalMeshComponent_1" }} local a = ask()
      bp[key] = {{ mesh = "{H}Lune/SK_Other", comp = A._path }} local b = ask()
      bp[key] = nil bp["1" .. key] = {{ mesh = "{SCIEL}", comp = A._path }} local c = ask()
      bp["1" .. key] = nil RECORDS[k] = r A._mesh = mesh
      return none == nil and ok == A and a == nil and b == nil and c == nil''') is True)
    check('  the character who wears it: not by the link of an actor whose address another one has now, nor one being destroyed', ask('''
      local k = KNOWN_T[S._addr] local ok = TRACE_T.pawnOf(S) == WALKER
      local was = k.name k.name = "BP_X_C /Game/Map.PersistentLevel.BP_X_C_1" local a = TRACE_T.pawnOf(S) k.name = was
      WALKER._f.HasAnyFlags = function() return true end local b = TRACE_T.pawnOf(S) WALKER._f.HasAnyFlags = nil
      return ok and a == nil and b == nil and TRACE_T.pawnOf(S) == WALKER''') is True)
    check('  another character being dressed doesn\'t end this one\'s link', ask(f'''local w = WALKER walker()
      dress(outfit(loadclass("{H}Sciel/Customization/Skin/BP_CharacterSkin_ScielOutfit_Chic", 990800, "BP_CharacterSkinBase_C", {PARTS}, "{CHIC}"),
                   {{ Body = part(WALKER, nil, "{CHIC}") }}))
      WALKER = w return TRACE_T.pawnOf(S) == w''') is True)
    n = L.eval('#SCANS')
    L.execute(f'''FC = loadclass("{H}Lune/Customization/Face/BP_CharacterFace_Lune_Bun", 990900, "BP_CharacterFaceBase_C", {FACE})
      unload(S) FF = outfit(FC, {{}}) BEGINPLAY({{ get = function() return FF end }}) runDelayed() settle() settle()''')
    new = [L.eval(f'SCANS[{i}]') for i in range(n + 1, L.eval('#SCANS') + 1)]
    check('a face class (no Body): its body isn\'t looked for, which would search every object of the game',
          not any('Body_GEN' in s for s in new) and len(log(mod, 'risky read skipped: Hair on BP_CharacterFace_Lune_Bun_C')) == 1, new)
    check('no access violation in any of it', L.eval('AV') == 0, L.eval('AVREPORT()'))
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)


def main():
    fails = 0

    def check(name, cond, extra=''):
        nonlocal fails
        print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'   -> {extra}'))
        fails += (not cond)

    swap(check)
    unsure(check)
    hair(check)
    options(check)
    off_again(check)
    same_name(check)
    shared(check)
    between(check)
    rules(check)
    print('\nALL PASS' if not fails else f'\n{fails} FAILURES')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
