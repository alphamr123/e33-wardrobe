"""Recorded scenes of the real game, played against main.lua (needs lupa).

The other suites use actors made up by us; every bug found in the game in the week of 24 Dec came from
something they didn't have (an outfit kept in an enemy's folder, copies kept inside cutscene assets).
game_scenes.txt holds real maps: every body in them, whose Blueprint it is and which mesh the game had put on it
(paths and names only). The mod writes the same lines to scenes.txt while it runs (TRACE.recordScene).

    python tests/test_lua_scenes.py                      the scenes in the repository
    python tests/test_lua_scenes.py <...>/scenes.txt     a file from the game, before trusting a new build

For each scene, with a mod outfit worn on all six party characters:
  * every party character's body in the map shows that character's mod outfit, and nobody else's body changes
  * the mod's own count agrees: all dressed, none missed, nothing counted that isn't in the map
  * recorded again while the outfits are worn, the scene comes out the same
  * with everything off, every body shows the game's own mesh again
Whose body it is comes from test_lua_game_list.expected (class names), not from main.lua.
Then: when the mod records on its own.
"""
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_lua_game_list as gl  # noqa: E402

FILE = os.path.join(HERE, 'game_scenes.txt')
PLACE = '''function(b, path, comp, inMap)
  local a = b._f.GetOwner()
  a._path, b._path = path, path .. "." .. comp
  if not inMap then a._f.K2_GetComponentsByClass = function() return TArray({}) end end    -- never registered
end'''


def scenes(path):
    """[(title, [(actor path, class path, skin class or None, name, component, mesh)])]"""
    out, acts = [], {}
    for line in open(path, encoding='utf-8').read().splitlines():
        if line.startswith('# '):
            out.append((line[2:], []))
            acts = {}
        elif line.startswith('A\t'):
            _, i, at, cls, skin, name = line.split('\t')
            acts[i] = (at, cls, None if skin == '-' else skin, '' if name == '-' else name)
        elif line.startswith('C\t'):
            _, i, comp, mesh = line.split('\t')
            out[-1][1].append((*acts[i], comp, mesh))
    return out


def whose(cls, mesh):
    if 'BP_jRPG_Character_World' in cls:         # the walking body: whoever leads
        m = re.search(r'/Characters/Heros/(\w+)/', mesh)
        return m and gl.WORDS.get(m[1].lower())
    return gl.expected(cls)


def load(act, L, rows):
    bodies = []
    for at, cls, skin, name, comp, mesh in rows:
        b = act(cls, comp, mesh, name, skin)
        L.eval(PLACE)(b, at, comp, ':PersistentLevel.' in at)
        bodies.append(b)
    return bodies


def play(check, title, rows):
    G, W, act, shown, mod = gl.session()
    lua = gl.LAST
    bodies = load(act, lua, rows)
    short = title.split()[3]
    gl.wear_all(G, W)
    owned = [(r, b, whose(r[1], r[5])) for r, b in zip(rows, bodies)]
    here = [x for x in owned if ':PersistentLevel.' in x[0][0]]
    n = {c: sum(1 for x in here if x[2] == c) for c in gl.PARTY}
    check(f'{short}: the scene has party characters in it ({len(rows)} bodies)', any(n.values()), n)
    bad = [f'{r[0].rsplit(".", 1)[1]} -> {shown(b)}' for r, b, c in here if c and shown(b) != gl.MOD_MESH.format(c)]
    check(f'{short}: every party body in the map wears its mod outfit', not bad, f'{len(bad)} wrong: {bad[:4]}')
    bad = [f'{r[0].rsplit(".", 1)[1]} -> {shown(b)}' for r, b, c in owned if not c and shown(b) != r[5]]
    check(f'{short}: nobody else\'s body changes', not bad, f'{len(bad)} wrong: {bad[:4]}')

    # skin actors aren't counted (a pass always looks at them)
    want = {c: sum(1 for r, _, w in here if w == c and not r[2]) for c in gl.PARTY}
    got = {c: (W.bodies(c).ok, W.bodies(c).n) if W.bodies(c) else (0, 0) for c in gl.PARTY}
    check(f'{short}: the mod counts the same bodies, all dressed', got == {c: (k, k) for c, k in want.items()}, (got, want))
    live = open(os.path.join(mod, 'live_log.txt'), encoding='utf-8').read().splitlines()
    last = max((i for i, x in enumerate(live) if '  bodies: ' in x), default=0)
    miss = [x for x in live[last:] if 'not dressed: ' in x]
    check(f'{short}: no "not dressed" line', not miss, miss[:2])

    G.CMDS['wardrobe'](None, lua.table_from(['scene']))
    f = os.path.join(mod, 'scenes.txt')
    again = scenes(f)[-1][1] if os.path.exists(f) else []

    def named(r):                               # names are read on party and skin actors only
        return r if r[2] or '/characters/heros/' in r[1].lower() or 'AICompanion' in r[1] else (*r[:3], '', *r[4:])
    diff = set(map(named, rows)) ^ set(again)
    check(f'{short}: recorded while worn, it is the same scene', again and not diff, sorted(diff)[:4])

    for i, s in W.slots().items():
        W.setWear(s.id, False)
        G.ExecuteInGameThread(lambda i=i: W.gt(lambda: W.setVariant(i, 0)))
    for _ in range(20):
        G.settle()
    bad = [f'{r[0].rsplit(".", 1)[1]} -> {shown(b)}' for r, b in zip(rows, bodies) if shown(b) != r[5]]
    check(f'{short}: all off, every body as the game had it', not bad, f'{len(bad)} wrong: {bad[:4]}')
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)


def recorder(check, rows):
    """When the mod records without being asked: test sessions only (b_swap on)."""
    for swap in ('param', 'off'):
        G, W, act, shown, mod = gl.session(f'auto_wear = false\nb_swap = {swap}\n')
        load(act, gl.LAST, rows)
        f = os.path.join(mod, 'scenes.txt')
        gl.wear_all(G, W)
        if os.path.exists(f):
            os.remove(f)
        gl.LAST.execute('MAPLOADED({ get = function() return new("World", "/Game/L.Level_Camp_Main") end })')
        for _ in range(20):
            G.settle()
        got = scenes(f) if os.path.exists(f) else []
        live = open(os.path.join(mod, 'live_log.txt'), encoding='utf-8').read()
        if swap == 'off':
            check('without test sessions switched on, nothing is recorded on its own', not got and 'scene recorded' not in live,
                  [t for t, _ in got])
            G.KEYS['C+F9']()
            check('  Ctrl+F9 still records', len(scenes(f)) == 1 if os.path.exists(f) else False)
        else:
            gl.LAST.execute('MAPLEAVING()')
            line = open(os.path.join(mod, 'live_log.txt'), encoding='utf-8').read().splitlines()[-1]
            check('the log says a map is being opened before it is (a crash in between leaves that line last)',
                  line.endswith('map loading: leaving Level_Camp_Main'), line)
            after = live[live.index('map loaded: Level_Camp_Main'):]
            check('a new map is recorded once, before the first pass there', len(got) == 1 and 'Level_Camp_Main' in got[0][0]
                  and len(got[0][1]) == len(rows) and 0 < after.find('scene recorded') < after.find('  bodies: '),
                  ([t for t, _ in got], after[:400]))
            gl.LAST.execute('''local a = new("BP_Lune_Battle_C", "/Game/Map.PersistentLevel.BP_Lune_Battle_C_9")
              a._class = new("BlueprintGeneratedClass", "/Game/X/BP_Lune_Battle.BP_Lune_Battle_C")
              BEGINPLAY({ get = function() return a end })''')
            for _ in range(4):                  # longer than the loop's second between two looks
                G.settle()
            early = len(scenes(f))
            gl.LAST.execute('local real = os.clock; os.clock = function() return real() + 30 end')
            for _ in range(20):
                G.settle()
            check('a battle is recorded once, not at its start but some seconds in', (early, len(scenes(f))) == (1, 2)
                  and '(battle)' in scenes(f)[-1][0], (early, [t for t, _ in scenes(f)]))
        shutil.rmtree(os.path.dirname(mod), ignore_errors=True)


def main():
    fails = 0

    def check(name, cond, extra=''):
        nonlocal fails
        print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'   -> {extra}'))
        fails += (not cond)

    mine = sys.argv[1:]
    for path in mine or [FILE]:
        got = scenes(path)
        check(f'{os.path.basename(path)} holds scenes', got and all(r for _, r in got), len(got))
        for title, rows in got:
            play(check, title, rows)
    if not mine:
        recorder(check, scenes(FILE)[0][1])
    print('ALL PASS' if not fails else f'{fails} FAIL')
    return fails


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
