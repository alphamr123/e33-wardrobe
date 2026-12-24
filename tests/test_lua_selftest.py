"""The mod's in-game self-test (console "wardrobe test"), run on the recorded camp of game_scenes.txt (needs lupa).

It must say PROBLEM for an option that doesn't show and ok for one that does, put the player's own picks back,
and never write them over on disk while it runs (a crash in the middle must not cost the player their picks).
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_lua_game_list as gl  # noqa: E402
import test_lua_scenes as sc  # noqa: E402

BROKEN = ('{ mod = "Broken mod", slots = { { id = "Broken/Main", label = "Broken mod: Main", character = "Lune", variants = { '
          '{ id = "Broken/", label = "on", map = { ["/Game/Characters/Heros/Lune/SK_Lune_Placeholder"] = '
          '{ "/Game/ZWGONE/Heros/Lune/SK_Lune_Placeholder", "SK_Lune_Placeholder", "SkeletalMesh", true } } } } } } },\n')


def start(rows, broken=False, picks=('Lune',), settings='auto_wear = true\n', wear=()):
    text = gl.variants()
    text = text.replace(gl.FUR, '/Game/Characters/Enemies/Mime/SK_Mime').replace('Bernast fur', 'Enemy mod')     # nobody here
    if broken:
        text = text.replace('return {\n', 'return {\n' + BROKEN)
    G, W, act, shown, mod = gl.session(settings, text)
    bodies = sc.load(act, gl.LAST, rows)
    for c in picks:                             # the player's: Lune's mod outfit, if nothing else is said
        pick(G, W, c)
    for c in wear:
        W.setWear(f'{c}/Main', True)
    for _ in range(12):
        G.settle()
    return G, W, shown, mod, bodies


def pick(G, W, c, on=1):
    i = next(i for i, s in W.slots().items() if s.id == f'{c}/Main')
    G.ExecuteInGameThread(lambda: W.gt(lambda: W.setVariant(i, on)))
    for _ in range(6):
        G.settle()


def read(mod, name):
    p = os.path.join(mod, name)
    return open(p, encoding='utf-8').read() if os.path.exists(p) else ''


def main():
    fails = 0

    def check(name, cond, extra=''):
        nonlocal fails
        print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'   -> {extra}'))
        fails += (not cond)

    camp = sc.scenes(sc.FILE)[0][1]
    G, W, shown, mod, bodies = start(camp, broken=True)
    look = [shown(b) for b in bodies]
    disk = read(mod, 'selection.txt'), read(mod, 'settings.txt')
    n_lune = look.count(gl.MOD_MESH.format('Lune'))
    check('set-up: the player wears Lune\'s mod outfit at the recorded camp', n_lune == 10 and 'Lune/Main' in disk[0]
          and 'wear = Lune/Main' in disk[1], (n_lune, disk))

    def cmd(*a):
        G.CMDS['wardrobe'](None, gl.LAST.table_from(list(a)))

    def run(steps=400, each=None):
        k = 0
        while W.testing() and k < steps:
            G.tickGT(4)
            k += 1
            if each:
                each()
        return k

    changed, seen = set(), set()

    def watch():
        if W.testing() and (read(mod, 'selection.txt'), read(mod, 'settings.txt')) != disk:
            changed.add(W.testing())
        seen.update(shown(b) for b in bodies)

    cmd('test')
    check('it starts', W.testing() is not None, W.testing())
    run(each=watch)
    out = read(mod, 'selftest.txt').splitlines()
    check('it ends by itself', W.testing() is None and out and ' finished,' in out[0], (W.testing(), out[:2]))
    line = {c: next((x for x in out if f'Test {c}: Main = on' in x), '') for c in gl.PARTY}
    check('every option is tried and really put on', all(line.values()) and all(gl.MOD_MESH.format(c) in seen for c in gl.PARTY),
          (line, sorted(seen)[:12]))
    check('  the ones that work are ok, on every body of their character',
          all(': ok (on ' in x for x in line.values()) and "on 9 of Lune's 9" in line['Lune']
          and "on 9 of Maelle's 9" in line['Maelle'] and "on 10 of Sciel's 10" in line['Sciel'], line)
    bad = [x for x in out if 'PROBLEM' in x]
    check('  the broken one is the only problem, listed first, and says how many bodies', len(bad) == 1 and 'Broken mod' in bad[0]
          and "9 of Lune's 9 bodies" in bad[0] and '(its mesh could not be loaded)' in bad[0] and '0/1 assets' in bad[0] and out.index(bad[0]) == 3, (bad, out[:6]))
    check('  and that a failure was reported while it was put on', bad and 'failure(s) reported' in bad[0], bad)
    enemy = next((x for x in out if 'Enemy mod' in x), '')
    check('  one for somebody who isn\'t here is no problem', 'not shown here' in enemy, enemy)
    check('  the numbers at the top are those of the lines', out[1] == '8 option(s): 6 ok, 1 problem(s), 1 not shown here', out[1])
    check('with everything off, and with the player\'s picks again, it looks at every body',
          any('all off again: every body has the mesh and' in x for x in out)
          and any('your own picks again: every body has the mesh and' in x for x in out), out[-3:])
    check('the player\'s files are never touched while it runs', not changed, sorted(changed)[:5])
    check('  nor after it', (read(mod, 'selection.txt'), read(mod, 'settings.txt')) == disk, disk)
    check('every body looks as it did before', [shown(b) for b in bodies] == look,
          [(a, shown(b)) for a, b in zip(look, bodies) if a != shown(b)][:3])

    # something it can't put back is said: a body that changes for good in the middle
    cmd('test')
    G.tickGT(20)
    gl.LAST.eval('function(b) b._mesh = mesh_("/Game/Characters/Heros/Verso/SK_Other") end')(
        next(b for b, r in zip(bodies, camp) if 'Camp_Monoco_Relationship_Lvl1' in r[1]))
    run()
    bad = [x for x in read(mod, 'selftest.txt').splitlines() if 'PROBLEM' in x and 'before' in x]
    check('a body that isn\'t as it was before is reported, in both looks at the end', len(bad) == 2
          and all('1 bodies differ' in x and 'shows SK_Other, before SK_Monoco_UE5' in x for x in bad), bad)

    red = gl.LAST.eval('function(b) b:SetMaterial(0, asset("Material", "/Game/Mat/M_Grey", "M_Grey") or get("/Game/Mat/M_Grey.M_Grey")) end')
    monoco = next(b for b, r in zip(bodies, camp) if 'Camp_Monoco_Relationship_Lvl2' in r[1])
    cmd('test')
    G.tickGT(20)
    red(monoco)
    run()
    bad = [x for x in read(mod, 'selftest.txt').splitlines() if 'PROBLEM' in x and 'before' in x]
    check('  and so is one with its mesh but another material (a grey body)', len(bad) == 2
          and all('the materials M_Grey, before MI_Body' in x for x in bad), bad)

    # stopped by the player: a pick made meanwhile is kept, on disk too
    cmd('test')
    G.tickGT(20)
    mid = W.testing()
    maelle = next(i for i, s in W.slots().items() if s.id == 'Maelle/Main')
    G.ExecuteInGameThread(lambda: W.gt(lambda: W.setVariant(maelle, 1)))
    for _ in range(12):
        G.settle()
    sel = read(mod, 'selection.txt')
    check('a pick made while it runs stops it and is kept, with the player\'s others', mid and W.testing() is None
          and 'Lune/Main' in sel and 'Maelle/Main' in sel and sel.count('\n') == 2 and ' stopped ' in read(mod, 'selftest.txt'),
          (mid, W.testing(), sel))
    now = [shown(b) for b in bodies]
    check('  and both show', now.count(gl.MOD_MESH.format('Lune')) == n_lune and now.count(gl.MOD_MESH.format('Maelle')) == 10,
          (now.count(gl.MOD_MESH.format('Lune')), now.count(gl.MOD_MESH.format('Maelle'))))

    # another map in the middle; the same command again; one character
    look, disk = now, (read(mod, 'selection.txt'), read(mod, 'settings.txt'))
    for what, stop in (('another map', lambda: gl.LAST.execute(
            'MAPLOADED({ get = function() return new("World", "/Game/L.Level_Camp_Main") end })')), ('the command again', lambda: cmd('test'))):
        cmd('test')
        G.tickGT(20)
        mid = W.testing()
        stop()
        G.tickGT(2)
        gone = W.testing() is None
        for _ in range(20):
            G.settle()
        check(f'{what} stops it: the player\'s picks are back, on the bodies and on disk', mid and gone
              and [shown(b) for b in bodies] == look and (read(mod, 'selection.txt'), read(mod, 'settings.txt')) == disk,
              (mid, gone, [(a, shown(b)) for a, b in zip(look, bodies) if a != shown(b)][:2]))
    cmd('test', 'maelle')
    run()
    out = read(mod, 'selftest.txt').splitlines()
    check('"wardrobe test maelle" tries only her options', out[1].startswith('1 option(s): 1 ok') and any('Test Maelle' in x for x in out)
          and not any('Test Lune' in x for x in out), out[:5])
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)

    # what must come back besides the picks: their order, Auto Wear's flag, the setting; and what stops it
    G, W, shown, mod, bodies = start(camp, picks=('Verso', 'Lune'), settings='auto_wear = true\nlegacy_keys = true\n')
    look = [shown(b) for b in bodies]

    def go():
        cmd('test')
        G.tickGT(20)
        return W.testing() is not None

    def calm():
        for _ in range(20):
            G.settle()
        return [shown(b) for b in bodies] == look
    worn = W.autoWorn('Lune/Main')
    cmd('test')
    run()
    check('Auto Wear\'s mark on a pick comes back, and on no other', worn and W.autoWorn('Lune/Main')
          and not W.autoWorn('Monoco/Main'), (worn, W.autoWorn('Lune/Main'), W.autoWorn('Monoco/Main')))
    pick(G, W, 'Sciel')
    order = [x.split('/')[0] for x in read(mod, 'selection.txt').splitlines()]
    check('the order the player picked in comes back (it decides which mod wins)', order == ['Verso', 'Lune', 'Sciel'], order)
    pick(G, W, 'Sciel', 0)
    look, disk = [shown(b) for b in bodies], read(mod, 'selection.txt')
    ran = go()
    mine = dict(W.selection().items())
    check('while it runs, the menu is told the player\'s picks, not the option being tried',
          ran and mine == {'Lune/Main': 'Lune/', 'Verso/Main': 'Verso/'}, mine)
    for what, stop in (('Ctrl+F8', lambda: G.KEYS['C+F8']()), ('a battle', lambda: gl.LAST.execute('''
          local a = new("BP_Maelle_Battle_C", "/Game/Map.PersistentLevel.BP_Maelle_Battle_C_9")
          a._class = new("BlueprintGeneratedClass", "/Game/X/BP_Maelle_Battle.BP_Maelle_Battle_C")
          BEGINPLAY({ get = function() return a end })''')), ('a menu button', lambda: W.stopTest())):
        if W.testing() is None:
            ran = go()
        stop()
        G.tickGT(2)
        gone = W.testing() is None
        same = calm()
        check(f'{what} stops it, and the player\'s picks are back', ran and gone and same and read(mod, 'selection.txt') == disk,
              (ran, gone, same, read(mod, 'selection.txt')))
    go()
    G.KEYS['C+F6']()                             # the old key: the next option of the first slot (Lune's: off)
    calm()
    check('the old Ctrl+F6 key works on the player\'s picks, also on disk', W.testing() is None
          and read(mod, 'selection.txt') == 'Verso/Main\tVerso/\n', read(mod, 'selection.txt'))
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)

    G, W, shown, mod, bodies = start(camp, settings='auto_wear = false\n', wear=('Lune',))
    cmd('test')
    run()
    check('Auto Wear switched off stays off', 'auto_wear = false' in read(mod, 'settings.txt')
          and 'wear = Lune/Main' in read(mod, 'settings.txt'), read(mod, 'settings.txt'))
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)

    G, W, shown, mod, bodies = start([r for r in sc.scenes(sc.FILE)[1][1] if 'MovieScene' in r[0]])
    cmd('test')
    run()
    check('copies kept inside cutscene assets are nobody to test on', 'no party character here' in read(mod, 'selftest.txt'),
          read(mod, 'selftest.txt')[:300])
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)

    # a pass that doesn't come (the game keeps creating actors, 40 s long): said, and it goes on
    G, W, shown, mod, bodies = start(camp)
    look0 = [shown(b) for b in bodies]
    gl.LAST.execute('local real = os.clock; JUMP = 0; os.clock = function() return real() + JUMP end')
    storm = gl.LAST.eval("""function(jump)
      local a = new("Dust_C", "/Game/Map.PersistentLevel.Dust_C_1")
      for _ = 1, 8 do BEGINPLAY({ get = function() return a end }) end
      JUMP = jump
    end""")
    cmd('test')
    jump = 0
    while W.testing():                          # every pass is held back, and 40 s go by in each tick
        jump += 40
        storm(jump)
        G.tickGT(1)
        assert jump < 40000
    out = read(mod, 'selftest.txt')
    check('a pass that doesn\'t come within 30 s is a problem, not a self-test without end', ' finished,' in out
          and out.count('no pass finished within 30 s') >= 3 and 'bodies differ' not in out, out[:900])
    storm(jump)
    for _ in range(30):
        G.settle()
    check('  the player\'s own picks still come back once the game is calm', [shown(b) for b in bodies] == look0,
          [(a, shown(b)) for a, b in zip(look0, bodies) if a != shown(b)][:2])
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)

    # nobody here: it says so and stops
    G, W, shown, mod, bodies = start([])
    cmd('test')
    run()
    check('with no party character on the map it stops and says so', W.testing() is None
          and 'no party character here' in read(mod, 'selftest.txt') and read(mod, 'selection.txt') == 'Lune/Main\tLune/\n'
          and 'wear = \n' in read(mod, 'settings.txt') and 'auto_wear = true' in read(mod, 'settings.txt'),
          (read(mod, 'selftest.txt')[:200], read(mod, 'selection.txt'), read(mod, 'settings.txt')))
    # ... and Auto Wear still knows the pick the player made before anybody was there
    lune = sc.load(G.actor, gl.LAST, [r for r in camp if 'Camp_Lune' in r[1]])
    W.applyAll()
    for _ in range(12):
        G.settle()
    check('  a pick made with nobody there is still worn when she comes', [shown(b) for b in lune]
          == [gl.MOD_MESH.format('Lune')] * len(lune) and len(lune) == 9, [shown(b) for b in lune])
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)
    print('ALL PASS' if not fails else f'{fails} FAIL')
    return fails


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
