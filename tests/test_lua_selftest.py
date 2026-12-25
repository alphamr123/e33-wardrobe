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


HERO = '/Game/Characters/Heros/'


def option(name, label, **assets):
    """One option: {what it replaces: where its own version is}, by the asset's kind."""
    kind = {'SK': 'SkeletalMesh', 'MI': 'MaterialInstanceConstant', 'T': 'Texture2D'}
    rows = [f'["{HERO}{k.replace("__", "/")}"] = {{ "/Game/{v}/{k.split("__")[1]}", "{k.split("__")[1]}", "{kind[k.split("__")[1].split("_")[0]]}", '
            f'{"true" if "Placeholder" in k else "false"} }}' for k, v in assets.items()]
    return f'{{ id = "Dress/{name}", label = "{label}", map = {{ {", ".join(rows)} }} }}'


def slot(mod, name, char, *options):
    return (f'{{ mod = "{mod}", slots = {{ {{ id = "{mod}/{name}", label = "{mod}: {name}", character = "{char}", '
            f'variants = {{ {", ".join(options)} }} }} }} }},\n')


# A dress mod as they come (Cheekier Chic for Sciel): outfits and colours in groups, the colours replace textures
# only the mod's own outfits use, so alone they show nothing. Before Sciel's outfits: what must not be taken.
DRESS = (slot('Other mod', 'Sciel outfit', 'Sciel', option('other', 'Lace dress: other mod red', Sciel__SK_Sciel_Placeholder='ZWOTHER'))
         + slot('Dress', 'Lune outfit', 'Lune', option('lune', 'Lace dress: lune red', Lune__SK_Lune_Placeholder='ZWLUNEDRESS'))
         + slot('Dress', 'Sciel color', 'Sciel',
                option('red', 'Lace dress: red', Sciel__T_Lace='ZWRED'),
                option('short', 'Lace dress: blue short', Sciel__T_Lace='ZWBLUE'),
                option('gone', 'Lace dress: gone', Sciel__T_Lace='ZWNOFILE'),
                option('own', 'Lace dress: own material', Sciel__MI_Lace='ZWOWNMI'),
                option('unused', 'Lace dress: button', Sciel__T_Button='ZWBUTTON'),
                option('plain', 'Plain dress: white', Sciel__T_Plain='ZWWHITE'),
                option('silk', 'Silk dress: gold', Sciel__T_Silk='ZWGOLD'))
         + slot('Dress', 'Sciel outfit', 'Sciel',
                option('plain-long', 'Plain dress: long', Sciel__SK_Sciel_Placeholder='ZWPLAIN'),
                option('lace-long', 'Lace dress: long', Sciel__SK_Sciel_Placeholder='ZWLACE', Sciel__MI_Lace='ZWLACE'),
                option('lace-short', 'Lace dress: short', Sciel__SK_Sciel_Placeholder='ZWLACESHORT', Sciel__MI_Lace='ZWLACE')))
DRESS_ASSETS = '''
local H = "/Game/Characters/Heros/Sciel/"
for _, p in ipairs({ H .. "T_Lace", H .. "T_Plain", "/Game/ZWRED/T_Lace", "/Game/ZWBLUE/T_Lace", "/Game/ZWWHITE/T_Plain",
                     "/Game/ZWBUTTON/T_Button", "/Game/ZWGOLD/T_Silk" }) do
  asset("Texture2D", p, p:match("[^/]+$"))
end
local function mi(pkg, tex)
  asset("MaterialInstanceConstant", pkg, pkg:match("[^/]+$"), { TextureParameterValues = TArray({
    { ParameterInfo = { Name = FName("BaseColor") }, ParameterValue = get(tex .. "." .. tex:match("[^/]+$")) } }) })
end
mi("/Game/ZWLACE/MI_Lace", H .. "T_Lace")
mi("/Game/ZWOWNMI/MI_Lace", H .. "T_Lace")
mi("/Game/ZWPLAIN/MI_Plain", H .. "T_Plain")
for pkg, m in pairs({ ZWLACE = "/Game/ZWLACE/MI_Lace.MI_Lace", ZWLACESHORT = "/Game/ZWLACE/MI_Lace.MI_Lace",
                      ZWPLAIN = "/Game/ZWPLAIN/MI_Plain.MI_Plain", ZWOTHER = "/Game/Mat/MI_Body.MI_Body" }) do
  asset("SkeletalMesh", "/Game/" .. pkg .. "/SK_Sciel_Placeholder", "SK_Sciel_Placeholder",
    { Materials = TArray({ { MaterialInterface = get(m) } }) })
end
mesh_("/Game/ZWLUNEDRESS/SK_Lune_Placeholder")
'''


def partners(check, camp):
    """An option that shows nothing alone is tried on an outfit of its own mod."""
    text = gl.variants().replace('return {\n', 'return {\n' + DRESS)
    G, W, act, shown, mod = gl.session('auto_wear = true\n', text)
    gl.LAST.execute(DRESS_ASSETS)
    bodies = sc.load(act, gl.LAST, camp)
    pick(G, W, 'Lune')
    for _ in range(12):
        G.settle()
    look, disk = [shown(b) for b in bodies], (read(mod, 'selection.txt'), read(mod, 'settings.txt'))
    G.CMDS['wardrobe'](None, gl.LAST.table_from(['test', 'sciel']))
    k = 0
    while W.testing() and k < 600:
        G.tickGT(4)
        k += 1
    out = read(mod, 'selftest.txt').splitlines()
    line = {n: next((x for x in out if f' = {n}: ' in x), '') for n in (
        'Lace dress: red', 'Lace dress: blue short', 'Lace dress: gone', 'Lace dress: own material', 'Lace dress: button',
        'Plain dress: white', 'Silk dress: gold', 'Lace dress: long', 'Lace dress: other mod red')}
    live = read(mod, 'live_log.txt')
    check('a colour that shows nothing alone is tried on an outfit of its mod, group and character, and is ok there',
          ': ok, on Lace dress: long (' in line['Lace dress: red'] and '1/1 assets' in line['Lace dress: red']
          and "on 10 of Sciel's 10" not in line['Lace dress: red'], line['Lace dress: red'])
    check('  its texture really went on, on all ten Sciels', sum(
        1 for x in live[live.find('= Lace dress: red on Lace dress: long'):live.find(' = Lace dress: red: ok')].splitlines()
        if 'texture BaseColor: ' in x and x.endswith('/Game/ZWRED/T_Lace')) >= 10, line['Lace dress: red'])
    check('  of several outfits, the one named most like it', ': ok, on Lace dress: short (' in line['Lace dress: blue short'],
          line['Lace dress: blue short'])
    check('  one that replaces the outfit\'s own material wins over it (picked after it)',
          ': ok, on Lace dress: long (' in line['Lace dress: own material'], line['Lace dress: own material'])
    check('  another group gets its own outfit', ': ok, on Plain dress: long (' in line['Plain dress: white'], line['Plain dress: white'])
    check('one whose file is gone is a problem there', ': PROBLEM: ' in line['Lace dress: gone']
          and "it doesn't show on Lace dress: long" in line['Lace dress: gone'] and '0/1 assets' in line['Lace dress: gone'],
          line['Lace dress: gone'])
    check('one the outfit has no use for is no problem, and the line says what it was tried on',
          ': not shown here (nor on Lace dress: long) (' in line['Lace dress: button'], line['Lace dress: button'])
    check('without an outfit in its group it is not tested', ': not tested: ' in line['Silk dress: gold']
          and 'gold on ' not in live, line['Silk dress: gold'])
    check('an outfit is tried alone, as before', ": ok (on 10 of Sciel's 10 bodies, " in line['Lace dress: long']
          and ": ok (on 10 of Sciel's 10 bodies, " in line['Lace dress: other mod red']
          and ' = Lace dress: long on ' not in live, (line['Lace dress: long'], line['Lace dress: other mod red']))
    check('each option counts once', out[1] == '12 option(s): 9 ok, 1 problem(s), 2 not shown here', out[1])
    check('the player\'s picks are back, on the bodies and on disk', [shown(b) for b in bodies] == look
          and (read(mod, 'selection.txt'), read(mod, 'settings.txt')) == disk
          and any('your own picks again: every body has the mesh and' in x for x in out), out[-3:])
    G.CMDS['wardrobe'](None, gl.LAST.table_from(['test', 'sciel']))
    while W.testing() and k < 1200:
        G.tickGT(4)
        k += 1
    again = read(mod, 'selftest.txt').splitlines()
    gone = next((x for x in again if ' = Lace dress: gone: ' in x), '')
    check('a second run says the same (a missing file is only reported once in the log)', again[1] == out[1]
          and ': PROBLEM: ' in gone and '0/1 assets' in gone, (again[1], gone))
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)


def session(rows, options, picks=(), settings='auto_wear = true\n'):
    """A session with these mods besides the party's own ones, and some of those picked."""
    G, W, act, shown, mod = gl.session(settings, gl.variants().replace('return {\n', 'return {\n' + options))
    gl.LAST.execute(DRESS_ASSETS)
    bodies = sc.load(act, gl.LAST, rows)
    for c in picks:
        pick(G, W, c)
    for _ in range(12):
        G.settle()
    return G, W, shown, mod, bodies


def test_sciel(G, W, mod):
    """The self-test on Sciel's options, to its end: {option: its result line}, all lines."""
    G.CMDS['wardrobe'](None, gl.LAST.table_from(['test', 'sciel']))
    k = 0
    while W.testing() and k < 900:
        G.tickGT(4)
        k += 1
    out = read(mod, 'selftest.txt').splitlines()
    return {x.split(' = ', 1)[1].split(': ok')[0].split(': PROBLEM')[0].split(': not ')[0]: x for x in out if ' = ' in x}, out


def look_at(bodies, shown):
    tex = gl.LAST.eval("""function(b)
      local s, m = "", b:GetMaterial(0)
      m.TextureParameterValues:ForEach(function(_, e) s = s .. e:get().ParameterValue._path end)
      return (m._kind == "MaterialInstanceDynamic" and m.Parent or m)._path .. " " .. s
    end""")
    return [(shown(b), tex(b)) for b in bodies]


def faults(check, camp):
    """Files that are gone (audit of 25 Dec): each fault is said of the option whose it is, and of no other."""
    red = option('red', 'Lace dress: red', Sciel__T_Lace='ZWRED')
    blue = option('blue', 'Lace dress: blue', Sciel__T_Lace='ZWBLUE')
    plain = option('plain', 'Plain dress: white', Sciel__T_Plain='ZWWHITE')
    # of the Lace outfits the first lacks a material, the second its mesh; so does the only Plain one
    options = (slot('Dress', 'Sciel color', 'Sciel', red, blue, plain)
               + slot('Dress', 'Sciel outfit', 'Sciel',
                      option('torn', 'Lace dress: torn', Sciel__SK_Sciel_Placeholder='ZWLACE', Sciel__MI_Lace='ZWNOFILE'),
                      option('bare', 'Lace dress: bare', Sciel__SK_Sciel_Placeholder='ZWNOMESH'),
                      option('good', 'Lace dress: good', Sciel__SK_Sciel_Placeholder='ZWLACESHORT', Sciel__MI_Lace='ZWLACE'),
                      option('none', 'Plain dress: none', Sciel__SK_Sciel_Placeholder='ZWNOMESH2'))
               + slot('Dress', 'Sciel more', 'Sciel',
                      option('more', 'Lace dress: more', Sciel__SK_Sciel_Placeholder='ZWLACESHORT', Sciel__MI_Lace='ZWLACE')))
    G, W, shown, mod, bodies = session(camp, options)
    for run in ('first', 'second'):             # a missing file is logged once: the second run must not need that
        line, out = test_sciel(G, W, mod)
        check(f'{run} run: a colour is ok although outfits of its mod are broken',
              all(': ok, on Lace dress: ' in line.get(f'Lace dress: {c}', '') for c in ('red', 'blue')),
              [line.get(f'Lace dress: {c}') for c in ('red', 'blue')])
        check('  the outfits with a file gone are the problems, and say so',
              all(': PROBLEM: ' in line.get(f'Lace dress: {c}', '') and '1 of its files could not be loaded' in line[f'Lace dress: {c}']
                  for c in ('torn', 'bare')) and ': PROBLEM: ' in line.get('Plain dress: none', '')
              and ': ok' in line.get('Lace dress: good', ''), out)
        check('  an outfit is not tried on another one', ' none on ' not in read(mod, 'live_log.txt')
              and ' bare on ' not in read(mod, 'live_log.txt'), '')
        check('  a colour whose only outfit doesn\'t show is not tested, and says why',      # later the outfit isn't tried again
              (': not tested: Plain dress: none doesn\'t show itself (' if run == 'first' else ': not tested: ')
              in line.get('Plain dress: white', ''), line.get('Plain dress: white'))
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)

    # normal play: an outfit that fits, with its file gone, is not Auto Wear's business
    G, W, shown, mod, bodies = session(camp, slot('Gone', 'Main', 'Sciel', option('gone', 'on', Sciel__SK_Sciel_Placeholder='ZWNOMESH')))
    i = next(i for i, s in W.slots().items() if s.id == 'Gone/Main')
    G.ExecuteInGameThread(lambda: W.gt(lambda: W.setVariant(i, 1)))
    for _ in range(12):
        G.settle()
    live = read(mod, 'live_log.txt')
    check('a picked outfit whose file is gone is not put on over everything (Auto Wear)', 'could not load' in live
          and "doesn't fit what" not in live and 'Gone/Main' not in read(mod, 'settings.txt'),
          [x for x in live.splitlines() if 'Auto Wear' in x])
    check('  it reads 0/1, and the menu is told a file is gone', 'Gone: Main = on: 0/1 asset(s)' in live
          and W.lost(W.slots()[i]) == 1 and all(W.lost(s) == 0 for k, s in W.slots().items() if k != i),
          [x for x in live.splitlines() if 'on screen: Gone' in x][-2:])
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)

    # nobody here to wear the outfit
    G, W, shown, mod, bodies = session([r for r in camp if 'Sciel' not in r[1]], DRESS)
    line, out = test_sciel(G, W, mod)
    check('with no Sciel here nothing of hers is tried on an outfit', line and ' red on ' not in read(mod, 'live_log.txt')
          and not any(': ok' in x or 'PROBLEM' in x for x in line.values()), out)
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)


def stops(check, camp):
    """Stopped while an option is tried on an outfit: everything of the player's comes back."""
    for what in ('the command', 'a battle', 'a menu button', 'Ctrl+F8'):
        for ticks in (0, 3, 8):
            G, W, shown, mod, bodies = session(camp, DRESS, ('Verso', 'Lune'))
            for name, on in (('Sciel outfit', 2), ('Sciel color', 2)):
                i = next(i for i, s in W.slots().items() if s.id == f'Dress/{name}')
                G.ExecuteInGameThread(lambda: W.gt(lambda: W.setVariant(i, on)))
                for _ in range(6):
                    G.settle()
            was = look_at(bodies, shown), read(mod, 'selection.txt'), read(mod, 'settings.txt'), W.autoWorn('Lune/Main')
            G.CMDS['wardrobe'](None, gl.LAST.table_from(['test', 'sciel']))
            k = 0
            on = ' blue short on Lace dress: short'       # not the first one: the command itself lets 16 ticks go by
            while W.testing() and on not in read(mod, 'live_log.txt') and k < 400:
                G.tickGT(1)
                k += 1
            G.tickGT(ticks)
            said = read(mod, 'live_log.txt')
            mid = W.testing() is not None and on in said and (ticks > 3 or 'blue short: ok, on ' not in said)
            if what == 'a battle':
                gl.LAST.execute("""local a = new("BP_Maelle_Battle_C", "/Game/Map.PersistentLevel.BP_Maelle_Battle_C_9")
                  a._class = new("BlueprintGeneratedClass", "/Game/X/BP_Maelle_Battle.BP_Maelle_Battle_C")
                  BEGINPLAY({ get = function() return a end })""")
            elif what == 'the command':
                G.CMDS['wardrobe'](None, gl.LAST.table_from(['test']))
            elif what == 'Ctrl+F8':
                G.KEYS['C+F8']()
            else:
                W.stopTest()
            G.tickGT(2)
            gone = W.testing() is None
            for _ in range(30):
                G.settle()
            now = look_at(bodies, shown), read(mod, 'selection.txt'), read(mod, 'settings.txt'), W.autoWorn('Lune/Main')
            check(f'{what}, {ticks} ticks into a try on an outfit, stops it: bodies, picks, their order and settings are back',
                  mid and gone and now == was and was[1].count('\n') == 4, (mid, gone, [a == b for a, b in zip(now, was)], was[1], now[1]))
            pick(G, W, 'Monoco')                # writes the file again, in the order the mod has in memory
            order = [y.split('\t')[0] for y in read(mod, 'selection.txt').splitlines()]
            check('  the next pick is saved after them', order == [y.split('\t')[0] for y in was[1].splitlines()] + ['Monoco/Main'], order)
            shutil.rmtree(os.path.dirname(mod), ignore_errors=True)

    # held back for more than 30 s
    G, W, shown, mod, bodies = session(camp, DRESS)
    was = look_at(bodies, shown)
    gl.LAST.execute('local real = os.clock; JUMP = 0; os.clock = function() return real() + JUMP end')
    storm = gl.LAST.eval("""function(jump)
      local a = new("Dust_C", "/Game/Map.PersistentLevel.Dust_C_1")
      for _ = 1, 8 do BEGINPLAY({ get = function() return a end }) end
      JUMP = jump
    end""")
    G.CMDS['wardrobe'](None, gl.LAST.table_from(['test', 'sciel']))
    jump = k = 0
    while W.testing() and k < 4000:
        if ' blue short on Lace dress: short' in read(mod, 'live_log.txt') and jump < 80:
            jump += 40                          # more than 30 s in one tick, like the test further down
            storm(jump)
        G.tickGT(1)
        k += 1
    red = next((x for x in read(mod, 'selftest.txt').splitlines() if ' = Lace dress: blue short: ' in x), '')
    check('a try on an outfit held back for 30 s is a problem, and the test goes on', jump and W.testing() is None
          and 'no pass finished within 30 s' in red and ' finished,' in read(mod, 'selftest.txt'), (jump, k, red))
    for _ in range(30):
        G.settle()
    check('  and everybody looks as before', look_at(bodies, shown) == was, '')
    shutil.rmtree(os.path.dirname(mod), ignore_errors=True)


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
    fresh = gl.LAST.eval('function(b, mesh) b._mesh = mesh_(mesh); for i = 0, 9 do b:SetMaterial(i, nil) end end')

    def other_map():                            # the game makes every body anew there, in its own outfit
        for b, row in zip(bodies, camp):
            fresh(b, row[5])
        gl.LAST.execute('MAPLOADED({ get = function() return new("World", "/Game/L.Level_Camp_Main") end })')
    other_map()
    for _ in range(20):
        G.settle()
    look, disk = [shown(b) for b in bodies], (read(mod, 'selection.txt'), read(mod, 'settings.txt'))
    for what, stop, ticks in [('another map', other_map, n) for n in (14, 20, 26, 34)] + [
            ('the command again', lambda: cmd('test'), n) for n in (14, 20, 26, 34)]:
        cmd('test')
        G.tickGT(ticks)
        mid = W.testing()
        stop()
        G.tickGT(2)
        gone = W.testing() is None
        for _ in range(20):
            G.settle()
        check(f'{what} stops it after {ticks} ticks: the player\'s picks are back, on the bodies and on disk', mid and gone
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

    partners(check, camp)
    faults(check, camp)
    stops(check, camp)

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
