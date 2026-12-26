"""After a loading screen and after a party change: how long until the walking character wears the mod outfit.

The pass after a map load waits 3 s, or 6 s for a map right after another one, plus a calm moment. In the game that
was 4-9 s after it ran again (logs of 26 Dec). The game says itself when it has dressed the walking character
(OnSkinAssignCompleted), so a pass comes then, once it is calm. The timed one still follows, for what was still loading.
After a party change the new leader stood there in the game's outfit for the second the mod leaves a new skin alone;
the same signal lets it dress her at once.
Runs on the test world of test_lua_stale_read.py.  Usage:  python tests/test_lua_map_wait.py
"""
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_lua_game_list as gl         # noqa: E402
import test_lua_stale_read as sr        # noqa: E402

MOD = gl.MOD_MESH.format('Lune')
WORLD = '''
  function map(name) for i = #ACTORS, 1, -1 do ACTORS[i] = nil end COMPS = {}
    MAPLOADED({ get = function() return new("World", "/Game/L." .. name) end }) end
  -- the game dresses the walking character: only the skin component's own hook says so
  function link(skin, face)
    local sc = new("BP_CharacterSkinComponent_C", WALKER._path .. ".BP_CharacterSkinComponent")
    local w = WALKER sc._f.GetOwner = function() return w end
    local o = IN_GT IN_GT = true
    BEGINPLAY({ get = function() return skin end })
    if face then BEGINPLAY({ get = function() return face end }) end
    SPAWN_T.compHook({ get = function() return sc end }, { get = function() return skin end },
                     face and { get = function() return face end } or nil) IN_GT = o
  end
  -- loop ticks until the body shows that mesh (-1: not within max); each tick calls also()
  function wait(c, mesh, max, also)
    for i = 1, max do if also then also(i) end tickGT(1)
      if c._mesh and c._mesh._path:find(mesh, 1, true) then return i end end
    return -1
  end
'''


def world(wear=True):
    G, W, shown, mod, L = sr.game(wear=wear)
    L.execute(WORLD)
    L.execute('map("Level_One") tickGT(1000)')          # the session's first map, long over
    return G, W, shown, mod, L


def lune(L, addr=990700, name='nil', owner='WALKER'):
    L.execute(f'''walker()
      B = part({owner}, {name}, "{sr.CHIC}")
      S = outfit(loadclass("{sr.H}Lune/Customization/Skin/BP_CharacterSkin_LuneOutfit_Chic", {addr}, "BP_CharacterSkinBase_C", {sr.PARTS}, "{sr.CHIC}"), {{ Body = B }})''')


def passes(mod, what=' pass ('):
    return [x[9:] for x in sr.log(mod, what)]


def main():
    fails = 0

    def check(name, cond, extra=''):
        nonlocal fails
        print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'   -> {extra}'))
        fails += (not cond)

    def end(mod):
        shutil.rmtree(os.path.dirname(mod), ignore_errors=True)

    for quick in (False, True):
        G, W, shown, mod, L = world()
        if quick:                                       # another map less than 30 s before
            L.execute('map("Level_Between") tickGT(200)')
        L.execute('map("Level_Two")')
        lune(L)
        n0 = len(passes(mod))
        n = L.eval(f'(function() link(S) return wait(B, "{MOD}", 200) end)()')
        check(f'a map {"right after another one" if quick else "after a while"}: dressed within 1 s (20 ticks) of the game dressing her',
              0 < n <= 20, n)
        L.execute('tickGT(200)')
        got = passes(mod)[n0:]
        check('  the timed pass still comes, once, and changes nothing', len(got) == 2 and 'after map load' in got[-1]
              and ' 0 change(s)' in got[-1], got)
        end(mod)

    # a burst of new actors: not in the middle of it, but 10 calm ticks after it
    G, W, shown, mod, L = world()
    L.execute('map("Level_Two")')
    lune(L)
    n = L.eval(f'(function() link(S) return wait(B, "{MOD}", 200, function(i) if i <= 30 then TRACE_T.bp = 9 end end) end)()')
    check('while the map is still setting up (many new actors each tick): not before it is calm, then soon', 38 <= n <= 50, n)
    end(mod)

    # her mesh is still loading at the early pass: the timed one gets it, as before
    G, W, shown, mod, L = world()
    L.execute('map("Level_Two")')
    lune(L)
    n = L.eval(f'''(function() link(S) LOAD = true
      B._mesh._f.HasAnyInternalFlags = function(_, m) return LOAD and (m & 0x8000000) ~= 0 end
      return wait(B, "{MOD}", 200, function(i) if i == 40 then LOAD = false end end) end)()''')
    check('a mesh that is still loading at the early pass: put on by the timed pass, no later than before', 40 <= n <= 80, n)
    end(mod)

    # what must not ask for a full pass
    G, W, shown, mod, L = world()
    L.execute('map("Level_Two")')
    lune(L)
    L.execute('WALKER._path = WALKER._path:gsub("BP_jRPG_Character_World", "BP_GameMenu_Lune")')
    n0 = len(passes(mod))
    L.execute('link(S) tickGT(35)')
    check('a menu copy being dressed is no sign that the map is ready: no early pass', len(passes(mod)) == n0, passes(mod)[n0:])
    L.execute('tickGT(200)')
    end(mod)

    G, W, shown, mod, L = world()
    lune(L)
    n0 = len(passes(mod))
    L.execute('link(S) tickGT(200)')
    check('a party change later on: no full pass, only the new outfit is looked at', len(passes(mod)) == n0
          and shown(L.globals().B) == MOD, (passes(mod)[n0:], shown(L.globals().B)))
    check('  and the menu\'s state follows: the re-check says what was put on', len(passes(mod, 're-check after spawn: 1 change')) == 1,
          passes(mod, 're-check'))
    L.execute('link(S) tickGT(200)')
    check('  once: she comes forward again, still dressed, and nothing is told', len(passes(mod, 're-check after spawn')) == 1,
          passes(mod, 're-check'))
    end(mod)

    G, W, shown, mod, L = world()
    lune(L)
    n = L.eval(f'(function() link(S) return wait(B, "{MOD}", 200) end)()')
    check('a party change: the new leader is dressed in the next ticks (3 at most), not a second later', 0 < n <= 3, n)
    L.execute('tickGT(200)')
    L.eval('function(m) B._mesh = m end')(L.eval('mesh_')(sr.CHIC))         # shown again from the game's pool, undressed
    n = L.eval(f'(function() link(S) return wait(B, "{MOD}", 200) end)()')
    check('  the same for an outfit the game kept and shows again', 0 < n <= 3, n)
    end(mod)

    G, W, shown, mod, L = world()
    lune(L)
    n = L.eval(f'(function() TRACE_T.bp = 9 tickGT(1) link(S) return wait(B, "{MOD}", 200, function(i) if i <= 30 then TRACE_T.bp = 9 end end) end)()')
    check('a party change while the game is setting things up: left alone until it is calm', 38 <= n <= 60, n)
    end(mod)

    G, W, shown, mod, L = world()
    lune(L)
    n = L.eval(f'''(function() link(S) LOAD = true
      B._mesh._f.HasAnyInternalFlags = function(_, m) return LOAD and (m & 0x8000000) ~= 0 end
      return wait(B, "{MOD}", 200, function(i) if i == 10 then LOAD = false end end) end)()''')
    check('  her mesh still loading at that moment: the look a second later gets it', 10 <= n <= 30, n)
    end(mod)

    G, W, shown, mod, L = world()
    lune(L)
    L.execute('WALKER._path = WALKER._path:gsub("BP_jRPG_Character_World", "BP_Lune_Battle") link(S) tickGT(5)')
    check('another character than the walking one (battle, menus): not at once, as before', shown(L.globals().B) == sr.CHIC, shown(L.globals().B))
    end(mod)

    # her hair is the face actor's part
    G, W, shown, mod, L = sr.game(sr.one('Hair', 'Lune', sr.H + 'Lune/SK_Hair', '/Game/ZWHAIR/SK_Hair'))
    L.execute(WORLD)
    L.execute('map("Level_One") tickGT(1000) mesh_("/Game/ZWHAIR/SK_Hair")')
    sr.pick(G, W, 'Hair/Main', 1, False)
    lune(L)
    L.execute(f'''HAIR = part(WALKER, "Haircut_SkeletalMesh", "{sr.H}Lune/SK_Hair")
      F = outfit(loadclass("{sr.H}Lune/Customization/Face/BP_CharacterFace_Lune_Ponytail", 990750, "BP_CharacterFaceBase_C", {sr.FACE}), {{ Haircut_SkeletalMesh = HAIR }})
      link(S, F) tickGT(3)''')
    got = shown(L.globals().HAIR), shown(L.globals().B)
    check('  a hair mod goes on at once too', got == ('/Game/ZWHAIR/SK_Hair', MOD), got)
    end(mod)

    G, W, shown, mod, L = world(wear=False)
    L.execute('map("Level_Two")')
    lune(L)
    n0 = len(passes(mod))
    L.execute('link(S) tickGT(200)')
    check('nothing picked: no pass at all', len(passes(mod)) == n0, passes(mod)[n0:])
    end(mod)

    print('\nALL PASS' if not fails else f'\n{fails} FAILURES')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
