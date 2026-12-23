"""Tests for the app's live game-log watcher, app/backend/monitor.py (run: python tests/test_app_monitor.py).

Small synthetic logs in the formats the game writes (UE4SS.log lines "[YYYY-MM-DD HH:MM:SS.fffffff] ...",
live_log.txt lines "HH:MM:SS #N ..."), appended between poll_once() calls.
"""
import datetime as dt
import importlib.util
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
_spec = importlib.util.spec_from_file_location('e33_monitor', os.path.join(ROOT, 'app', 'backend', 'monitor.py'))
mon = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mon)

fails = 0


def check(name, cond, extra=''):
    global fails
    print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'  -> {extra}'))
    fails += (not cond)


# The timeline: at(400) is about now, so the "60 s after UE4SS started" check can be driven by the
# log's own times.
T0 = dt.datetime.now().replace(microsecond=0) - dt.timedelta(seconds=400)


def at(s):
    return T0 + dt.timedelta(seconds=s)


def hms(s):
    return at(s).strftime('%H:%M:%S')


class Game:
    """A fake game folder; writes the two logs the way UE4SS and the menu do."""

    def __init__(self, root):
        self.root = root
        self.ue4ss = os.path.join(root, 'Sandfall', 'Binaries', 'Win64', 'ue4ss')
        self.menu = os.path.join(self.ue4ss, 'Mods', 'E33Wardrobe')
        self.crashes = os.path.join(root, 'Crashes')
        for d in (self.menu, self.crashes):
            os.makedirs(d, exist_ok=True)
        self.live_path = os.path.join(self.menu, 'live_log.txt')
        self.ue_path = os.path.join(self.ue4ss, 'UE4SS.log')
        self.seq = 0

    def paths(self):
        return {'game_root': self.root, 'paks': None, 'ue4ss_dir': self.ue4ss, 'menu_dir': self.menu}

    def raw(self, path, data, mode='ab'):
        with open(path, mode) as f:
            f.write(data.encode('utf-8') if isinstance(data, str) else data)

    def live(self, s, msg, mode='ab'):
        self.seq += 1
        self.raw(self.live_path, f'{hms(s)} #{self.seq} {msg}\r\n', mode)

    def new_live_session(self, s):
        if os.path.exists(self.live_path):
            os.replace(self.live_path, os.path.join(self.menu, 'live_log_previous.txt'))
        self.seq = 0
        self.live(s, f'session start {at(s):%Y-%m-%d %H:%M:%S}', 'wb')

    def ue(self, s, text, mode='ab'):
        frac = int((s % 1) * 10_000_000) or 1234567
        self.raw(self.ue_path, f'[{at(int(s)):%Y-%m-%d %H:%M:%S}.{frac:07d}] {text}\n', mode)

    def new_ue(self, s, menu=True, lua=8):
        """A game start: UE4SS rewrites its log; its Lua mods start `lua` seconds later."""
        mods = 'C:\\Games\\E33\\Sandfall\\Binaries\\Win64\\ue4ss\\Mods'
        self.ue(s, 'Console created', 'wb')
        self.ue(s + 0.01, 'UE4SS - v3.0.1 Beta #0 - Git SHA #527a483b')
        self.ue(s + 0.02, 'Setting up mods...')
        self.ue(s + 0.03, f'Starting mods (from mods.txt ({mods}\\mods.txt) load order)...')
        self.ue(s + 0.04, f'Starting mods (from enabled.txt ({mods}), no defined load order)...')
        self.ue(s + lua, f'Starting mods (from mods.txt ({mods}\\mods.txt) load order)...')
        self.ue(s + lua + 0.1, "Starting Lua mod 'Keybinds'")
        self.ue(s + lua + 0.2, f'Starting mods (from enabled.txt ({mods}), no defined load order)...')
        if menu:
            self.ue(s + lua + 0.3, "Mod 'E33Wardrobe' has enabled.txt, starting mod.")


def keys(m):
    return {p['key']: p for p in m.snapshot()['problems']}


tmp = tempfile.mkdtemp(prefix='e33mon_')
try:
    g = Game(os.path.join(tmp, 'game'))
    os.makedirs(os.path.join(g.crashes, 'UECC-Windows-OLD_0000'))     # a crash from before: not reported
    proc = {'v': False}
    m = mon.Monitor(g.paths, process_check=lambda: proc['v'], crash_dir=g.crashes, process_interval=0)

    # ------------------------------------------------------------------ nothing there yet
    m.poll_once()
    s = m.snapshot()
    check('no logs yet: nothing known, no problems',
          s['since'] is None and s['problems'] == [] and s['on_screen'] == [] and not s['game_running']
          and not s['watching'] and s['tail'] == [], s)

    # ------------------------------------------------------------------ the game starts; the files appear
    g.new_ue(0)
    g.new_live_session(8)
    g.live(8, 'report: start')
    g.live(10, 'log: loaded 3 slot(s)')
    g.ue(10.3, '[Lua] [E33Wardrobe] loaded 3 slot(s)')
    g.live(10, 'wardrobe: 3 slot(s)')
    g.live(10, '  slot 1 Lune Outfit Options: Variants [Lune] 4 variant(s), selected: off')
    g.live(10, '  slot 2 Altered Flower Suit: Main [Sciel] 1 variant(s), selected: off')
    g.live(10, '  slot 3 Maelle Travel Coat: Main [Maelle] 1 variant(s), selected: Maelle Travel Coat/Main')
    g.live(10, 'game-thread work runs in one game-thread loop every 50 ms (LoopInGameThreadWithDelay)')
    ready = '1.1.0 ready (6 policy hook(s)) - press DEL for the menu. slot 1/3 Lune Outfit Options: Variants [Lune only] = off (vanilla)'
    g.live(10, 'log: ' + ready)
    g.ue(10.4, '[Lua] [E33Wardrobe] ' + ready)
    g.live(11, 'log: applied to 12 skin actor(s)')
    g.live(11, 'pass (reload: variants.lua + selection.txt): 2 change(s)')
    g.live(11, '  on screen: Maelle Travel Coat: Main = on: 3/4 asset(s); not shown: Maelle_Coat_Normal; worn (Wear)')
    g.live(11, '  on screen: Lune Outfit Options: Variants = 843 Clea: Shorter Skirt: 2/2 asset(s)')
    m.poll_once()
    s = m.snapshot()
    check('files appearing later are read from the start', s['since'] == hms(8), s['since'])
    check('menu_active after the ready line', s['menu_active'] is True)
    check('on_screen parsed (labels with ": " inside, worn flag)', s['on_screen'] == [
        {'slot': 'Maelle Travel Coat: Main', 'variant': 'on', 'shown': 3, 'total': 4, 'worn': True},
        {'slot': 'Lune Outfit Options: Variants', 'variant': '843 Clea: Shorter Skirt', 'shown': 2, 'total': 2,
         'worn': False}], s['on_screen'])
    check('last_activity = time of the last live_log line', s['last_activity'] == hms(11), s['last_activity'])
    check('tail: session lines, "HH:MM:SS message" without the #N',
          s['tail'][0] == f'{hms(8)} session start {at(8):%Y-%m-%d %H:%M:%S}' and len(s['tail']) == 13
          and not any(' #' in t for t in s['tail']), s['tail'][:2])
    check('no problems in a clean start', s['problems'] == [], s['problems'])
    check('game_running: live_log.txt grew just now', s['game_running'] is True)

    # ------------------------------------------------------------------ rules and counting
    miss = 'could not load /Game/Mods/LuneOutfitOptions/Textures/Lune_Skirt_N.Lune_Skirt_N'
    g.live(20, 'log: ' + miss)
    g.ue(20.2, '[Lua] [E33Wardrobe] ' + miss)
    m.poll_once()
    p = keys(m).get('load:Lune_Skirt_N')
    check('"could not load" -> warn naming the asset', p and p['level'] == 'warn' and 'Lune_Skirt_N' in p['title'], p)
    check('the same message in both logs counts once', p and p['count'] == 1, p and p['count'])
    g.live(40, 'log: ' + miss)
    m.poll_once()
    g.ue(40.5, '[Lua] [E33Wardrobe] ' + miss)        # its UE4SS copy only in the next poll
    m.poll_once()
    p = keys(m)['load:Lune_Skirt_N']
    check('repeat counted, first/last kept, late copy from the other log not counted',
          p['count'] == 2 and p['first'] == hms(20) and p['last'] == hms(40), p)
    check('  the problem keeps the log lines that raised it, as the tail shows them (not the UE4SS copies)',
          p['lines'] == [f'{hms(20)} log: {miss}', f'{hms(40)} log: {miss}'], p['lines'])
    check('  every problem has its lines', all(isinstance(x.get('lines'), list) for x in m.snapshot()['problems']))

    # ------------------------------------------------------------------ watchdog
    g.live(60, '  change BP_CharacterSkinBase_Lune_C_1 [Lune].Body: mesh /Game/A/SK_A -> /Game/B/SK_B')
    g.live(60, '    loading /Game/Mods/LuneOutfitOptions/Meshes/SK_Lune_Clea.SK_Lune_Clea')
    for n in (6, 21, 36):
        g.live(60 + n, f'WATCHDOG: the game thread has not run for {n} s; mod state: apply pass (after map load) '
                       f'(since {hms(60)})')
    m.poll_once()
    p = keys(m).get('watchdog-work')
    check('watchdog while the menu works: warn, one stall, longest time in the title',
          p and p['level'] == 'warn' and p['count'] == 1 and p['title'] == 'The game stopped responding for 36 s', p)
    check('  detail names the state and the last thing the menu logged (not called a step: that is the breadcrumb)',
          p and 'apply pass (after map load)' in p['detail'] and 'The last thing it logged: ' in p['detail']
          and 'SK_Lune_Clea' in p['detail'] and 'step' not in p['detail'], p and p['detail'])
    g.live(66, 'WATCHDOG: last mod step: StaticFindObject /Game/Characters/Heros/Sciel/ZW1/SK_Sciel_Chic_skin')
    m.poll_once()
    p = keys(m).get('watchdog-work')
    check('  the breadcrumb line names the call it was making',
          p and 'The call it was making: StaticFindObject' in p['detail'] and 'apply pass' in p['detail'], p and p['detail'])
    check('  its lines: the three WATCHDOG lines of that stall', p and len(p['lines']) == 3
          and all('WATCHDOG' in x for x in p['lines']) and p['lines'][0].startswith(hms(66)), p and p['lines'])
    g.live(100, f'WATCHDOG: the game thread has not run for 7 s; mod state: idle (since {hms(93)})')
    m.poll_once()
    p = keys(m).get('watchdog-idle')
    check('watchdog while idle: the pause came from the game (info for a short stall)',
          p and p['level'] == 'info' and 'game itself' in p['detail'] and p['title'].endswith('7 s'), p)
    g.live(118, f'WATCHDOG: the game thread has not run for 31 s; mod state: idle (since {hms(87)})')
    m.poll_once()
    p = keys(m)['watchdog-idle']
    check('  a second, long idle stall: count 2, warn', p['count'] == 2 and p['level'] == 'warn' and '31 s' in p['title'], p)
    g.live(119, 'WATCHDOG: the game thread ran again after 32 s')
    m.poll_once()
    p = keys(m)['watchdog-idle']
    check('  the game went on afterwards: "paused, then went on", info, not a freeze',
          p['title'] == 'The game paused for 32 s, then went on' and p['level'] == 'info'
          and 'not a freeze' in p['detail'] and p['count'] == 2, p)
    check('    the work stall keeps its warning', keys(m)['watchdog-work']['level'] == 'warn')
    # the mod writes the breadcrumb after idle stalls too: it must not land on the older work stall
    g.live(120, 'WATCHDOG: last mod step: skin class check')
    m.poll_once()
    check('    a breadcrumb after an idle stall leaves the older work stall\'s detail alone',
          'StaticFindObject' in keys(m)['watchdog-work']['detail']
          and 'skin class check' not in keys(m)['watchdog-work']['detail'], keys(m)['watchdog-work']['detail'])
    # book ch 19 (PC 15 Oct 01:54): a load that went on, then a real freeze, became one item "x2,
    # stopped responding for 141 s ... normal during a loading screen"
    g.live(140, f'WATCHDOG: the game thread has not run for 9 s; mod state: idle (since {hms(131)})')
    g.live(170, f'WATCHDOG: the game thread has not run for 39 s; mod state: idle (since {hms(131)})')
    m.poll_once()
    k = keys(m)
    went, now = k.get('watchdog-idle-went-on'), k.get('watchdog-idle')
    check('  a stall after one that went on is its own item; the earlier ones are kept as "went on"',
          went and went['count'] == 2 and went['title'] == 'The game paused 2 times, then went on (longest 32 s)'
          and now and now['count'] == 1 and now['title'] == 'The game stopped responding for 39 s'
          and now['level'] == 'warn', (went and went['title'], now and (now['count'], now['title'])))
    check('    and a long idle stall is not called normal for a loading screen',
          now and 'longer than most loading screens' in now['detail'] and 'normal' not in now['detail']
          and 'froze' in now['hint'], now and (now['detail'], now['hint']))

    # ------------------------------------------------------------------ UE4SS.log errors
    g.ue(120, 'Ref was not function')
    g.ue(121, '[Lua::call_function] lua_pcall returned LUA_ERRRUN => C:\\Users\\Ann\\Games\\E33\\ue4ss\\Mods\\'
              'E33Wardrobe\\Scripts\\main.lua:120: attempt to index a nil value')
    g.ue(122, '[Lua::call_function] lua_pcall returned LUA_ERRRUN => [string "chunk"]:3: bad argument #1')
    g.raw(g.ue_path, 'stack traceback:\n\t[C]: in ?\n\tC:\\Games\\E33\\ue4ss\\Mods\\E33Wardrobe\\Scripts\\menu.lua:88: '
                     "in function 'draw'\n")
    g.ue(123, '[Lua::call_function] lua_pcall returned LUA_ERRRUN => OtherMod\\Scripts\\main.lua:5: oops')
    g.ue(124, '[Lua] [E33Wardrobe] applied to 12 skin actor(s)')
    g.ue(125, '[Lua] [OtherMod] error: something of its own')
    m.poll_once()
    k = keys(m)
    p = k.get('ref-not-function')
    check('"Ref was not function" -> error explaining the threading problem',
          p and p['level'] == 'error' and 'threading' in p['detail'] and 'Update UE4SS' in p['hint'], p)
    lua = [p for p in k.values() if p['key'].startswith('ue4ss-lua:')]
    check('Lua errors naming the menu: 2 (one direct, one through its stack traceback), none for another mod',
          len(lua) == 2 and all(p['level'] == 'error' for p in lua), [p['detail'] for p in lua])
    check('  user name in paths replaced by <user>', any('<user>' in p['detail'] for p in lua)
          and not any('Ann' in p['detail'] for p in lua), [p['detail'] for p in lua])
    check('  also in the log lines kept with them (they get copied into bug reports)',
          any('<user>' in ln for p in lua for ln in p['lines']) and not any('Ann' in ln for p in lua for ln in p['lines']),
          [p['lines'] for p in lua])
    check('  the traceback one carries the error text', any('bad argument' in p['detail'] for p in lua))
    tb = next((p for p in lua if 'bad argument' in p['detail']), None)
    check('  its lines: the error line and the stack frame naming the menu, marked [UE4SS]',
          tb and len(tb['lines']) == 2 and all(' [UE4SS] ' in x for x in tb['lines']) and 'bad argument' in tb['lines'][0]
          and 'menu.lua:88' in tb['lines'][1], tb and tb['lines'])

    # ------------------------------------------------------------------ the menu's own messages
    err = "apply failed on BP_CharacterSkinBase_Lune_C_2147: main.lua:900: attempt to index a nil value (field '?')"
    g.live(130, 'log: ' + err)
    g.ue(130.6, '[Lua] [E33Wardrobe] ' + err)
    g.live(131, "log: menu action 'Fix look' failed: menu.lua:12: boom")
    g.live(132, 'log: dropped 2 pick(s) of mods no longer in the wardrobe')
    g.live(132, 'log: slot 2/3 Altered Flower Suit: Main [Sciel only] = Failed Experiment')   # a label, not a problem
    m.poll_once()
    k = keys(m)
    ap = [p for p in k.values() if p['key'].startswith('apply:')]
    check('"apply failed" -> one error, counted once across both logs',
          len(ap) == 1 and ap[0]['level'] == 'error' and ap[0]['count'] == 1, ap)
    check("menu button failure names the button", any(p['title'] == "The menu button 'Fix look' failed" for p in k.values()))
    p = k.get('dropped-picks')
    check('"dropped" picks -> info', p and p['level'] == 'info' and p['title'] == 'Cleared 2 pick(s) of removed mods', p)
    check('slot descriptions are not problems', not any('Failed Experiment' in p['detail'] for p in k.values()))

    # ------------------------------------------------------------------ a pick that shows nothing, Auto Wear, empty textures
    g.live(140, 'menu shows: Sciel · Altered Flower: on')
    g.live(140, 'log: slot 2/3 Altered Flower Suit: Main [Sciel only] = on')
    g.live(141, 'log: applied to 12 skin actor(s)')
    g.live(141, 'pass (Altered Flower Suit: Main = on): 0 change(s) - nothing loaded needed changing')
    g.live(141, '  on screen: Maelle Travel Coat: Main = on: 3/4 asset(s); worn (Wear)')
    g.live(141, '  on screen: Altered Flower Suit: Main = on: 0/5 asset(s); not shown: SK_Sciel_Flower, Sciel_Flower_BaseColor')
    m.poll_once()
    s = m.snapshot()
    p = keys(m).get('unseen:Altered Flower Suit: Main')
    check('a new pass replaces the on-screen table', [r['slot'] for r in s['on_screen']] ==
          ['Maelle Travel Coat: Main', 'Altered Flower Suit: Main'] and s['on_screen'][1]['shown'] == 0, s['on_screen'])
    check('a pick showing 0 of its pieces -> info naming the character, Wear / Auto Wear hint',
          p and p['level'] == 'info' and 'Sciel' in p['detail'] and 'Auto Wear' in p['hint'], p)
    g.live(141, "Auto Wear: Altered Flower Suit: Main doesn't fit what Sciel wears; worn in place of it")
    g.live(141, 'log: setting wear = Altered Flower Suit/Main')
    g.live(142, "  change BP_CharacterSkinBase_Sciel_C_5 [Sciel].Body: mat2 texture Color_MAIN: empty (the mod's material "
                "points at a texture it doesn't have) -> /Game/Characters/Heros/Sciel/ZWABC123/Sciel_Body_Color "
                "(the mod's own texture for it)")
    g.live(142, "  change BP_GameMenu_Sciel_C_6 [Sciel].Body: mat2 texture Color_MAIN: empty (the mod's material "
                "points at a texture it doesn't have) -> /Game/Characters/Heros/Sciel/ZWABC123/Sciel_Body_Color "
                "(the mod's own texture for it)")
    g.live(142, 'pass (Auto Wear on: Altered Flower Suit: Main): 3 change(s)')
    g.live(142, '  on screen: Maelle Travel Coat: Main = on: 3/4 asset(s); worn (Wear)')
    g.live(142, '  on screen: Altered Flower Suit: Main = on: 5/5 asset(s); worn (Wear)')
    m.poll_once()
    k, s = keys(m), m.snapshot()
    check('Auto Wear line -> info, and the "nothing changed" item goes away',
          'auto-wear:Altered Flower Suit: Main' in k and 'unseen:Altered Flower Suit: Main' not in k, list(k))
    check('  on screen now 5/5, worn', s['on_screen'][1] == {'slot': 'Altered Flower Suit: Main', 'variant': 'on',
                                                             'shown': 5, 'total': 5, 'worn': True}, s['on_screen'])
    # 24 Dec: nine of Maelle's ten bodies at camp undressed, "1/1 asset(s); worn" all the same
    g.live(143, 'pass (after map load): 287 change(s); 39 actor(s) in 297 ms')
    g.live(143, '  bodies: Lune 11/11, Maelle 1/10')
    g.live(143, '  not dressed: Maelle 9 of 10 bodies: BP_Character_Camp_Maelle_C_1 (not looked at), '
                'BP_Character_Camp_Maelle_Relationship_Lvl2_C_1 (not looked at), +7 more')
    g.live(143, '  on screen: Altered Flower Suit: Main = on: 1/1 asset(s); worn (Wear)')
    m.poll_once()
    p, on = keys(m).get('not-dressed:Maelle'), m.snapshot()['on_screen']
    check('bodies without the picks -> warn naming the character, how many and the first of them',
          p and p['level'] == 'warn' and "9 of Maelle's 10" in p['title'] + p['detail']
          and 'BP_Character_Camp_Maelle_C_1' in p['detail'] and 'Fix look' in p['hint'] and len(on) == 1, (p, on))
    g.live(143, 'pass (after Fix look): 0 change(s) - nothing loaded needed changing; 39 actor(s) in 99 ms')
    g.live(143, '  bodies: Lune 11/11, Maelle 1/10')
    g.live(143, '  not dressed: Maelle 9 of 10 bodies: BP_Character_Camp_Maelle_C_1 (not looked at), +8 more')
    m.poll_once()
    p = keys(m).get('not-dressed:Maelle')
    check('  still so after the next pass: the same problem, seen twice', p and p['count'] == 2, p)
    g.live(144, 'pass (after Fix look): 9 change(s); 48 actor(s) in 300 ms')
    g.live(144, '  bodies: Lune 11/11, Maelle 10/10')
    m.poll_once()
    check('  and it goes away once all of them are dressed', 'not-dressed:Maelle' not in keys(m), list(keys(m)))
    p = k.get('empty-texture:Sciel:Color_MAIN:Sciel_Body_Color')
    check('empty texture filled -> info naming texture and source',
          p and p['level'] == 'info' and 'Sciel_Body_Color' in p['detail'] and "the mod's own" in p['detail']
          and 'automatically' in p['detail'], p)
    check('  the same fill on two actors in one pass counts once', p and p['count'] == 1, p and p['count'])
    check("  (C32 review) its words claim no cause: the texture is missing in game, the option's notes may say why "
          "(any lost link, or one empty in the original mod too), never \"the mod doesn't include\"",
          p and p['detail'].startswith("The outfit mod's material has no Color_MAIN texture in game; the option's notes "
                                       'in the Mods tab may say why. It was filled in automatically with Sciel_Body_Color')
          and "doesn't include" not in p['detail'], p and p['detail'])
    g.live(150, "  change BP_GameMenu_Lune_C_9 [Lune].Body: mat0 texture Normal_MAIN: empty (the mod's material points "
                "at a texture it doesn't have) -> /Game/Characters/Heros/Lune/ZW99/Lune_Body_N (what the body showed before)")
    g.live(150, 'pass (Lune Outfit Options: Variants = 843 Clea: Shorter Skirt): 4 change(s)')
    g.live(150, '  on screen: Lune Outfit Options: Variants = 843 Clea: Shorter Skirt: 2/2 asset(s)')
    m.poll_once()
    p = keys(m).get('empty-texture:Lune:Normal_MAIN:Lune_Body_N')
    check('  the pick of that pass is named', p and 'Seen after picking Lune Outfit Options: Variants = 843 Clea: '
                                                    'Shorter Skirt' in p['detail'], p and p['detail'])
    fill = ("  change BP_CharacterSkinBase_Sciel_C_5 [Sciel].Body: mat1 empty (the mod's mesh has no material for slot "
            "body) -> /Game/Characters/Heros/Sciel/Body/MI_Body_Sciel (the body's material for slot body)")
    g.live(152, fill)
    g.live(152, fill.replace('CharacterSkinBase_Sciel_C_5', 'GameMenu_Sciel_C_6'))
    g.live(152, "  change BP_CharacterSkinBase_Sciel_C_5 [Sciel].Body: mat2 empty (the mod's mesh has no material for "
                "slot extra) -> /Game/Characters/Heros/Sciel/Body/MI_Sciel_Skin (the body's skin material)")
    g.live(152, "  change BP_CharacterSkinBase_Sciel_C_5 [Sciel].Body: mat1 texture Color_MAIN: /Game/A/T_Old -> "
                "/Game/B/T_New (the mod's own, named like it)")
    g.live(152, "  change BP_CharacterSkinBase_Sciel_C_5 [Sciel].Body: mat3 empty (the mod's mesh has no material for "
                "slot ?) and nothing to fill it with")
    g.live(152, 'pass (Altered Flower Suit: Main = on): 4 change(s)')
    m.poll_once()
    k = keys(m)
    p = k.get('empty-material:Sciel:body:MI_Body_Sciel')
    check("empty material slot filled with the body's material -> info naming the slot and the material",
          p and p['level'] == 'info' and p['title'] == "Filled an empty material slot on Sciel's outfit"
          and 'slot body' in p['detail'] and 'MI_Body_Sciel' in p['detail'] and "the body's material for slot body"
          in p['detail'] and "isn't grey" in p['hint'] and 'report.txt' in p['hint'], p)
    check('  the same fill on two actors in one pass counts once, both lines kept', p and p['count'] == 1
          and len(p['lines']) == 2, p)
    p = k.get('empty-material:Sciel:extra:MI_Sciel_Skin')
    check("  the skin material for a slot the body doesn't have -> info too", p and p['level'] == 'info'
          and "the body's skin material" in p['detail'] and 'slot extra' in p['detail'], p)
    p = k.get('grey-slot:Sciel:?')
    check("  nothing to fill it with -> warn: that part shows grey", p and p['level'] == 'warn'
          and p['title'] == "An outfit part shows grey: the mod's mesh has no material for slot ?", p)
    g.live(153, "  change BP_CharacterSkinBase_Lune_C_7 [Lune].Body: mat1 texture Color_MAIN: empty (the mod's material "
                "points at a texture it doesn't have) -> /Game/Mods/ZW1/Lune_Body_Basecolor (the mod's own texture for it) "
                "{fix:tex|Chic Set/Lune color/Black_P|/game/characters/lune/body/mi_body_lune|Color_MAIN}")
    g.live(153, "  change BP_CharacterSkinBase_Sciel_C_5 [Sciel].Body: mat2 empty (the mod's mesh has no material for slot "
                "extra) and nothing to fill it with {fix:mat|Bikini Set/Sciel/B_P|/game/mods/bikini/sk_sciel_bikini_b_skin|2|extra}")
    g.live(153, "  change BP_CharacterSkinBase_Maelle_C_2 [Maelle].Body: mat0 texture Normal_MAIN: empty (the mod's material "
                "points at a texture it doesn't have) -> /Game/X/T_N (the mod's own texture for it) {fix:tex|?|/game/x/mi_other|Normal_MAIN}")
    g.live(153, 'pass (Altered Flower Suit: Main = on): 3 change(s)')
    m.poll_once()
    k, s = keys(m), m.snapshot()
    p = k.get('empty-texture:Lune:Color_MAIN:Lune_Body_Basecolor')
    check("the menu's {fix:tex|...} tag: the problem carries what Choose texture needs, the guess included",
          p and p['fix'] == {'kind': 'texture', 'mod': 'Chic Set', 'variant': 'Chic Set/Lune color/Black_P',
                             'material': '/game/characters/lune/body/mi_body_lune', 'param': 'Color_MAIN',
                             'guess': '/Game/Mods/ZW1/Lune_Body_Basecolor'}, p and p.get('fix'))
    check('  and nobody sees the tag: not in the problem, its lines or the tail',
          not any('{fix:' in x for x in s['tail']) and not any('{fix:' in ln or '{fix:' in q['detail']
                                                                for q in s['problems'] for ln in q['lines']), s['tail'][-5:])
    p = k.get('grey-slot:Sciel:extra')
    check("  {fix:mat|...}: mesh, slot index and name for Choose material", p and p['fix'] == {
        'kind': 'material', 'mod': 'Bikini Set', 'variant': 'Bikini Set/Sciel/B_P', 'mesh': '/game/mods/bikini/sk_sciel_bikini_b_skin',
        'slot': 2, 'slot_name': 'extra'}, p and p.get('fix'))
    p = k.get('empty-texture:Maelle:Normal_MAIN:T_N')
    check('  variant "?" (not a mod\'s material): no fix', p is not None and p['fix'] is None, p)
    check('  problems without a tag have fix null', all('fix' in q for q in s['problems']))
    check('  a texture swapped for one named like it is not a problem',
          not any(any('T_New' in ln for ln in x['lines']) for x in k.values()), list(k))
    g.live(160, 'pass (after map load): 0 change(s) - nothing loaded needed changing')
    g.live(160, 'map loaded: Level_Camp_Main')
    m.poll_once()
    check('a pass without on-screen lines empties the table', m.snapshot()['on_screen'] == [], m.snapshot()['on_screen'])

    # ------------------------------------------------------------------ partial last line, bad bytes
    g.raw(g.live_path, f'{hms(170)} #{g.seq + 1} log: could not lo')
    g.seq += 1
    m.poll_once()
    check('a partial last line waits', 'load:Sciel_Coat' not in keys(m))
    g.raw(g.live_path, 'ad /Game/Mods/TravelCoat/Sciel_Coat.Sciel_Coat\r\n')
    m.poll_once()
    check('  and is read once complete', keys(m).get('load:Sciel_Coat', {}).get('count') == 1, list(keys(m)))
    g.raw(g.live_path, f'{hms(171)} #{g.seq + 1} menu shows: '.encode() + b'\xff\xfe broken bytes\r\n')
    g.seq += 1
    m.poll_once()
    check('invalid UTF-8 is replaced, not fatal', any('\ufffd' in t for t in m.snapshot()['tail']))

    # ------------------------------------------------------------------ problems_text
    txt = m.problems_text()
    check('problems_text: blocks with level, time, title, detail, count, hint',
          "[ERROR] " in txt and "UE4SS reported 'Ref was not function'" in txt and 'What to do: ' in txt
          and f'{hms(20)} to {hms(40)}, 2 times' in txt and 'threading' in txt, txt[:600])
    check('problems_text: up to 3 log lines per problem, user names hidden', '  Log: ' in txt
          and f'  Log: {hms(40)} log: {miss}' in txt and 'Ann' not in txt, txt[:900])
    check('problems_text: header and the on-screen line', txt.startswith('E33 Wardrobe: game log problems')
          and 'in-game menu: started (1.1.0)' in txt and 'UE4SS v3.0.1 Beta #0 - Git SHA #527a483b' in txt
          and 'On screen: nothing reported yet.' in txt, txt[:300])
    errs = [i for i, ln in enumerate(txt.splitlines()) if ln.startswith('[ERROR]')]
    infos = [i for i, ln in enumerate(txt.splitlines()) if ln.startswith('[INFO]')]
    check('problems_text: errors before info', errs and infos and max(errs) < min(infos))

    # ------------------------------------------------------------------ the game process goes away
    proc['v'] = True
    m.poll_once()
    g.live(180, "  change BP_CharacterSkinBase_Lune_C_1 [Lune].Body: mat0 /Game/A/MI_A -> /Game/B/MI_B")
    m.poll_once()
    g.live(181, 'log: menu closed')
    m.poll_once()
    proc['v'] = False
    m.poll_once()
    check('game gone after the menu was closed: no warning (conservative)', 'stopped-working' not in keys(m))
    proc['v'] = True
    m.poll_once()
    g.live(190, "  change BP_CharacterSkinBase_Lune_C_1 [Lune].Body: mat1 /Game/A/MI_C -> /Game/B/MI_D")
    m.poll_once()
    proc['v'] = False
    m.poll_once()
    p = keys(m).get('stopped-working')
    check('game gone right after the menu changed something -> warn', p and p['level'] == 'warn'
          and 'changing an outfit' in p['detail'], p)
    m.poll_once()
    check('old crash folders are not reported', not any(k.startswith('crash:') for k in keys(m)))
    os.makedirs(os.path.join(g.crashes, 'UECC-Windows-1A2B3C_0000'))
    m.poll_once()
    k = keys(m)
    p = k.get('crash:UECC-Windows-1A2B3C_0000')
    check('a new crash folder -> error "The game crashed at HH:MM"',
          p and p['level'] == 'error' and p['title'].startswith('The game crashed at ') and len(p['title']) == 25
          and 'crash folder' in p['hint'] and 'report.txt' in p['hint'], p)
    check('  it replaces the "closed while working" warning and says the menu was working',
          'stopped-working' not in k and p and 'working' in p['detail'], list(k))

    # ------------------------------------------------------------------ a new session
    before = len(m.snapshot()['problems'])
    g.new_live_session(300)
    g.live(300, 'report: start')
    m.poll_once()
    s = m.snapshot()
    check('new session start line: since, empty table, tail of this session only',
          s['since'] == hms(300) and s['on_screen'] == [] and len(s['tail']) == 2 and not s['menu_active'], s)
    check('  problems reset to one "Previous session had N problem(s)" item',
          len(s['problems']) == 1 and s['problems'][0]['key'] == 'previous-session'
          and s['problems'][0]['title'] == f'Previous session had {before} problem(s)', s['problems'])

    # ------------------------------------------------------------------ UE4SS.log rewritten shorter, menu doesn't start
    size_before = os.path.getsize(g.ue_path)
    g.new_ue(400, menu=False, lua=40)                  # a slow PC: Lua mods start 40 s in
    check('(the rewritten UE4SS.log is shorter)', os.path.getsize(g.ue_path) < size_before)
    m.poll_once()
    s = m.snapshot()
    check('rewritten UE4SS.log = a game start: since moves, old items dropped',
          s['since'] == hms(400) and s['problems'] == [], s)
    g.ue(470, '[Lua] [Keybinds] loaded')
    m.poll_once()
    check('70 s after UE4SS started but 30 s after its Lua mods: no warning yet', 'menu-not-started' not in keys(m))
    g.ue(505, '[Lua] [Keybinds] tick')
    m.poll_once()
    p = keys(m).get('menu-not-started')
    check('65 s after the Lua mods and no E33Wardrobe start or ready line -> warn, hint names the missing enabled.txt',
          p and p['level'] == 'warn' and 'enabled.txt' in p['hint'], p)

    # ------------------------------------------------------------------ next game: UE4SS too old
    g.new_ue(520)
    g.new_live_session(528)
    old = ('This UE4SS build is too old for E33Wardrobe: it has no LoopInGameThreadWithDelay. Use a UE4SS experimental '
           'build from December 2025 or newer (tested: 3.0.1-1125-g527a483b). The mod stays off.')
    g.live(528, 'log: ' + old)
    g.ue(528.5, '[Lua] [E33Wardrobe] ' + old)
    m.poll_once()
    s, k = m.snapshot(), keys(m)
    check('UE4SS start then the menu session start: one session, since = the session line',
          s['since'] == hms(528) and k.get('previous-session', {}).get('title') == 'Previous session had 1 problem(s)', s)
    p = k.get('ue4ss-too-old')
    check('UE4SS too old -> error with what to install, counted once',
          p and p['level'] == 'error' and p['count'] == 1 and 'Experimental' in p['hint'], p)
    g.ue(620, '[Lua] [Keybinds] tick')
    m.poll_once()
    check('  the "too old" error explains the menu not being ready: no second warning',
          'menu-not-ready' not in keys(m) and 'menu-not-started' not in keys(m), list(keys(m)))

    # ------------------------------------------------------------------ first look at a big log: only the last 256 KB
    g2 = Game(os.path.join(tmp, 'game2'))
    lines = [f'{hms(0)} #1 session start {at(0):%Y-%m-%d %H:%M:%S}', f'{hms(1)} #2 log: could not load /Game/Old/Early_Asset.Early_Asset']
    filler = '  change BP_CharacterSkinBase_Lune_C_1 [Lune].Body: mat0 /Game/Characters/Lune/MI_Lune_Body -> /Game/X/MI_Y'
    lines += [f'{hms(2)} #{i} {filler}' for i in range(3, 6003)]
    lines += [f'{hms(3)} #6003 log: could not load /Game/New/Late_Asset.Late_Asset']
    g2.raw(g2.live_path, '\r\n'.join(lines) + '\r\n', 'wb')
    check('(the big log is over 512 KB)', os.path.getsize(g2.live_path) > 512 * 1024)
    check('the first look at a log (app start) reads a normal session whole: 2 MB or more', mon.FIRST_LOOK >= 2 << 20)
    g2.new_ue(-5)
    m2 = mon.Monitor(g2.paths, process_check=None, crash_dir=None, first_look=256 * 1024)
    m2.poll_once()
    s, k = m2.snapshot(), keys(m2)
    check('first look (256 KB here) reads the end only: late line seen, early line not',
          'load:Late_Asset' in k and 'load:Early_Asset' not in k, list(k))
    check('  since comes from the session line at the top of the file', s['since'] == hms(0), s['since'])
    check(f'  tail holds the last {mon.TAIL_LINES} lines', len(s['tail']) == mon.TAIL_LINES
          and 'Late_Asset' in s['tail'][-1], len(s['tail']))
    check('  a first look is not growth: game not running', s['game_running'] is False)
    proc2 = {'v': True}
    m5 = mon.Monitor(g2.paths, process_check=lambda: proc2['v'], crash_dir=None, process_interval=0,
                     first_look=256 * 1024)
    m5.poll_once()
    proc2['v'] = False
    m5.poll_once()
    check('  old work lines read at the first look don\'t make a game exit look like a crash',
          'stopped-working' not in keys(m5), list(keys(m5)))

    # rewritten with more bytes than before (the size alone doesn't show it; the first line does)
    g2.ue(-5, 'Console created', 'wb')
    for i in range(400):
        g2.ue(-4 + i * 0.01, f'Already constructed: ["/Script/Engine", "Thing{i}"]')
    g2.ue(10, 'Ref was not function')
    m2.poll_once()
    check('a rewritten UE4SS.log that is longer than before is still noticed', 'ref-not-function' in keys(m2),
          list(keys(m2)))

    # ------------------------------------------------------------------ analyse(): logs of a game that has ended
    g3 = Game(os.path.join(tmp, 'game3'))
    g3.new_ue(0)
    g3.new_live_session(8)
    g3.live(10, 'log: ' + ready)
    g3.ue(10.4, '[Lua] [E33Wardrobe] ' + ready)
    g3.live(20, 'log: could not load /Game/Mods/Old/Old_Asset.Old_Asset')
    g3.live(21, 'pass (Lune Outfit Options: Variants = 843 Clea: Shorter Skirt): 2 change(s)')
    g3.live(21, '  on screen: Lune Outfit Options: Variants = 843 Clea: Shorter Skirt: 2/2 asset(s)')
    g3.new_live_session(100)                         # the next game start: the first one is now the previous
    g3.live(130, 'log: could not load /Game/Mods/New/New_Asset.New_Asset')
    g3.ue(140, 'Ref was not function')
    prev = os.path.join(g3.menu, 'live_log_previous.txt')
    a = mon.analyse(live=prev)
    ak = {p['key']: p for p in a['problems']}
    check('analyse(previous): its problems, with lines, through the same rules',
          list(ak) == ['load:Old_Asset'] and ak['load:Old_Asset']['lines'] == [
              f'{hms(20)} log: could not load /Game/Mods/Old/Old_Asset.Old_Asset'], a['problems'])
    check('  since, ended and date of that session; on screen as it was; not running, not watching',
          a['since'] == hms(8) and a['ended'] == hms(21) and a['date'] == at(21).strftime('%Y-%m-%d')
          and a['on_screen'][0]['variant'] == '843 Clea: Shorter Skirt' and a['menu_active']
          and not a['game_running'] and not a['watching'], a)
    check('  its tail is the whole file; lines counted', len(a['tail']) == 5 and a['lines'] == 5
          and a['tail'][0].startswith(f'{hms(8)} session start'), a['tail'])
    a = mon.analyse(live=g3.live_path, ue=g3.ue_path)
    ak = {p['key']: p for p in a['problems']}
    check('analyse(last session): live_log.txt and UE4SS.log together',
          'load:New_Asset' in ak and 'ref-not-function' in ak and 'load:Old_Asset' not in ak
          and ak['ref-not-function']['lines'] == [f'{hms(140)} [UE4SS] Ref was not function'], list(ak))
    a = mon.analyse(ue=g3.ue_path)
    check('analyse(UE4SS.log only): its lines in ue_tail, "HH:MM:SS text"', len(a['ue_tail']) == 11
          and f'{hms(0)} Console created' in a['ue_tail'] and a['ue_tail'][-1] == f'{hms(140)} Ref was not function'
          and a['tail'] == [] and a['ended'] == hms(140)
          and a['ue4ss_version'] == 'v3.0.1 Beta #0 - Git SHA #527a483b', a['ue_tail'])
    g4 = Game(os.path.join(tmp, 'game4'))
    g4.new_ue(0, menu=False, lua=5)
    g4.ue(80, '[Lua] [Keybinds] tick')
    os.makedirs(os.path.join(g4.menu, 'Scripts'))
    with open(os.path.join(g4.menu, 'Scripts', 'main.lua'), 'w', encoding='utf-8') as fh:
        fh.write('-- menu')
    a = mon.analyse(ue=g4.ue_path, menu_dir=g4.menu)
    p = {x['key']: x for x in a['problems']}.get('menu-not-started')
    check('analyse(UE4SS.log) with the menu folder: the hint looks at the installed menu (here: no enabled.txt)',
          p and 'enabled.txt' in p['hint'], p)
    with open(os.path.join(g3.menu, 'binary.txt'), 'wb') as fh:
        fh.write(b'\x00\x01' * 600000 + b'\n')
    a = mon.analyse(live=os.path.join(g3.menu, 'binary.txt'))
    check('analyse() of a binary file: lines are cut, the answer stays small', max(map(len, a['tail'] or [''])) <= 1000, len(str(a)))
    a = mon.analyse(live=os.path.join(g3.menu, 'nope.txt'))
    check('analyse() of a missing file: empty, no error', a['problems'] == [] and a['tail'] == [] and a['lines'] == 0
          and a['ended'] is None, a)

    # ------------------------------------------------------------------ D8: a stall still open when the log ended
    # book ch 19: the session of 15 Oct 01:55 ended in a 141 s stall (no "ran again" after it), and the
    # tab gave it the item of a stall still going. A live, growing log must not be called one early.
    g5 = Game(os.path.join(tmp, 'game5'))
    proc5 = {'v': True}
    m5 = mon.Monitor(g5.paths, process_check=lambda: proc5['v'], crash_dir=None, process_interval=0)
    g5.new_live_session(600)
    g5.live(601, 'log: ' + ready)
    g5.live(610, f'WATCHDOG: the game thread has not run for 6 s; mod state: idle (since {hms(604)})')
    g5.live(611, 'WATCHDOG: the game thread ran again after 7 s')
    g5.live(650, f'WATCHDOG: the game thread has not run for 6 s; mod state: idle (since {hms(644)})')
    g5.live(650, 'WATCHDOG: last mod step: idle')
    m5.poll_once()
    g5.live(785, f'WATCHDOG: the game thread has not run for 141 s; mod state: idle (since {hms(644)})')
    m5.poll_once()
    k = keys(m5)
    p = k.get('watchdog-idle')
    check('D8 live: an open stall while the game runs is a stall still going, not a freeze',
          p and p['title'] == 'The game stopped responding for 141 s' and p['level'] == 'warn'
          and 'froze' not in p['title'], p)
    m5._live.grew -= 21                         # the game still runs, the log quiet (a crash dump holds the threads)
    m5.poll_once()
    p = keys(m5).get('watchdog-idle')
    check('D8 live: the game still runs and the log is quiet for 21 s: not a freeze',
          p and p['title'] == 'The game stopped responding for 141 s', p)
    m5._live.grew += 21
    proc5['v'] = False
    m5.poll_once()
    p = keys(m5).get('watchdog-idle')
    check('D8 live: the process check says gone, but the log grew just now: not yet (an exe the check may not know)',
          p and p['title'] == 'The game stopped responding for 141 s', p)
    m5._live.grew -= 16                         # 16 s later: a stall's next WATCHDOG line may still come (15 s)
    m5.poll_once()
    p = keys(m5).get('watchdog-idle')
    check('D8 live: the process gone and the log quiet for 16 s: not yet', p and 'froze' not in p['title'], p)
    m5._live.grew -= 5                          # 21 s: no WATCHDOG line came, as one does every 15 s
    m5.poll_once()
    k = keys(m5)
    p = k.get('watchdog-idle')
    check('D8 live: the game gone during the stall -> the freeze the session ended in, error, the same one item',
          p and p['title'] == 'The game froze: 141 s or more without a response, then the session ended'
          and p['level'] == 'error' and p['count'] == 1 and p['first'] == hms(650) and p['last'] == hms(785), p)
    check('  its detail: the menu was idle, the game never ran again; the hint: start once, send report.txt',
          p and 'The menu was idle, so the freeze came from the game itself' in p['detail']
          and 'did not run again' in p['detail'] and 'loading screens' not in p['detail']
          and 'Start the game once' in p['hint'] and 'report.txt' in p['hint'], p and (p['detail'], p['hint']))
    check('  the stall that went on before it stays "went on"',
          k.get('watchdog-idle-went-on', {}).get('title') == 'The game paused for 7 s, then went on', list(k))
    check('  problems_text says it too', 'The game froze: 141 s or more' in m5.problems_text())
    check('  the stored item is unchanged (the page view is worked out when the game is gone)',
          m5.problems['watchdog-idle']['title'] == 'The game stopped responding for 141 s')
    proc5['v'] = True
    g5.new_live_session(900)
    m5.poll_once()
    p = keys(m5).get('previous-session')
    check('  the next game start: the previous-session item names the freeze',
          p and 'The game froze: 141 s or more' in p['detail'], p)
    # a stall that went on, then the game closed: not a freeze
    g5.live(910, f'WATCHDOG: the game thread has not run for 9 s; mod state: idle (since {hms(901)})')
    g5.live(911, 'WATCHDOG: the game thread ran again after 10 s')
    m5.poll_once()
    proc5['v'] = False
    m5._live.grew -= 21
    m5.poll_once()
    p = keys(m5).get('watchdog-idle')
    check('D8 live: a stall that went on, then the game closed: still "paused, then went on"',
          p and p['title'] == 'The game paused for 10 s, then went on' and p['level'] == 'info', p)
    # no process check: growth can't tell a closed game from a stall (the watchdog writes every 15 s)
    m6 = mon.Monitor(g5.paths, process_check=None, crash_dir=None)
    g5.live(950, f'WATCHDOG: the game thread has not run for 36 s; mod state: idle (since {hms(914)})')
    m6.poll_once()
    m6.poll_once()
    p = keys(m6).get('watchdog-idle')
    check('D8 live: no process check: an open stall is never called a freeze',
          p and p['title'] == 'The game stopped responding for 36 s' and p['level'] == 'warn', p)
    # the process check hasn't answered yet (its thread is slow at app start): not a freeze either
    m7 = mon.Monitor(g5.paths, process_check=lambda: False, crash_dir=None)
    m7._proc_thread = type('T', (), {'is_alive': lambda self: True})()
    m7.poll_once()
    p = keys(m7).get('watchdog-idle')
    check('D8 live: before the first answer of the process check: not a freeze',
          p and p['title'] == 'The game stopped responding for 36 s', p)
    # review S2: the first look at a log that ends in a stall, the process check saying "not running" (an exe it
    # doesn't know, or tasklist failing): judged by the file's own time, as growth is not known yet
    g9 = Game(os.path.join(tmp, 'game9'))
    g9.new_live_session(600)
    g9.live(640, f'WATCHDOG: the game thread has not run for 36 s; mod state: idle (since {hms(604)})')
    m10 = mon.Monitor(g9.paths, process_check=lambda: False, crash_dir=None, process_interval=0)
    m10.poll_once()
    p = keys(m10).get('watchdog-idle')
    check('D8 live, first look at a file written just now, process "not running": not a freeze',
          p and p['title'] == 'The game stopped responding for 36 s', p)
    old = time.time() - 16
    os.utime(g9.live_path, (old, old))
    m10 = mon.Monitor(g9.paths, process_check=lambda: False, crash_dir=None, process_interval=0)
    m10.poll_once()
    p = keys(m10).get('watchdog-idle')
    check('  the same file last written 16 s ago: not yet (the watchdog writes every 15 s)',
          p and p['title'] == 'The game stopped responding for 36 s', p)
    old = time.time() - 60
    os.utime(g9.live_path, (old, old))
    m11 = mon.Monitor(g9.paths, process_check=lambda: False, crash_dir=None, process_interval=0)
    m11.poll_once()
    p = keys(m11).get('watchdog-idle')
    check('  the same file last written 60 s ago: the freeze the session ended in',
          p and p['title'].startswith('The game froze: 36 s or more'), p)
    # review S1: 1.3.0 wrote no "ran again"; its loop's other lines after the WATCHDOG line say the game went on
    g10 = Game(os.path.join(tmp, 'game10'))
    g10.new_live_session(600)
    g10.live(640, f'WATCHDOG: the game thread has not run for 36 s; mod state: idle (since {hms(604)})')
    g10.live(640, 'WATCHDOG: last mod step: skin class check')
    g10.live(640, '  step   -115 ms: skin class check (x29)')
    a = mon.analyse(live=g10.live_path, ended=True)
    p = {x['key']: x for x in a['problems']}.get('watchdog-idle')
    check('D8 (review S1): only the watchdog\'s own lines after the stall: froze', p and 'froze' in p['title'], p)
    g10.live(642, 'hitch: a frame took 353 ms (mod work in the tick before: 0 ms; last mod step: skin class check)')
    a = mon.analyse(live=g10.live_path, ended=True)
    p = {x['key']: x for x in a['problems']}.get('watchdog-idle')
    check('  a 1.3.0 log: a hitch line after it (no "ran again" in that build): the game went on, not a freeze',
          p and p['title'] == 'The game stopped responding for 36 s' and p['level'] == 'warn', p)
    g10.live(660, f'WATCHDOG: the game thread has not run for 41 s; mod state: idle (since {hms(619)})')
    a = mon.analyse(live=g10.live_path, ended=True)
    p = {x['key']: x for x in a['problems']}.get('watchdog-idle')
    check('  a later stall with nothing after it: froze', p and p['title'].startswith('The game froze: 41 s'), p)
    # review S3: an idle stall under 30 s open at the end may be a loading screen the player closed
    g11 = Game(os.path.join(tmp, 'game11'))
    g11.new_live_session(600)
    g11.live(610, f'WATCHDOG: the game thread has not run for 7 s; mod state: idle (since {hms(603)})')
    a = mon.analyse(live=g11.live_path, ended=True)
    p = {x['key']: x for x in a['problems']}.get('watchdog-idle')
    check('D8 (review S3): an idle stall of 7 s open at the end: warn, "then the session ended", not "froze"',
          p and p['level'] == 'warn'
          and p['title'] == 'The game stopped responding for 7 s or more, then the session ended'
          and 'froze' not in p['title'] and 'loading screen' in p['detail']
          and p['hint'].startswith('If the game froze'),
          p)
    g11.live(632, f'WATCHDOG: the game thread has not run for 29 s; mod state: idle (since {hms(603)})')
    a = mon.analyse(live=g11.live_path, ended=True)
    p = {x['key']: x for x in a['problems']}.get('watchdog-idle')
    check('  29 s: still the warning', p and p['level'] == 'warn' and 'froze' not in p['title'], p)
    g11.live(633, f'WATCHDOG: the game thread has not run for 30 s; mod state: idle (since {hms(603)})')
    a = mon.analyse(live=g11.live_path, ended=True)
    p = {x['key']: x for x in a['problems']}.get('watchdog-idle')
    check('  30 s: the freeze, error', p and p['level'] == 'error' and p['title'].startswith('The game froze: 30 s'), p)

    # analyse(): a finished log
    g6 = Game(os.path.join(tmp, 'game6'))
    g6.new_live_session(600)
    g6.live(601, 'log: ' + ready)
    g6.live(640, '  change BP_Character_Camp_Lune_C_1 [Lune].CharacterMesh0: mat7 texture Base Color Map: a -> b')
    g6.live(646, 'WATCHDOG: the game thread has not run for 6 s; mod state: apply pass (after map load) '
                 f'(since {hms(640)})')
    g6.live(646, 'WATCHDOG: last mod step: components: property Face')
    a = mon.analyse(live=g6.live_path, ended=True)
    p = {x['key']: x for x in a['problems']}.get('watchdog-work')
    check('D8 analyse(ended): a stall while the menu worked, open at the end -> froze, error',
          p and p['title'] == 'The game froze: 6 s or more without a response, then the session ended'
          and p['level'] == 'error', p)
    check('  its detail keeps the state, what the menu logged last and the call; adds that the game never ran again',
          p and 'apply pass (after map load)' in p['detail'] and 'The last thing it logged' in p['detail']
          and 'components: property Face' in p['detail']
          and p['detail'].endswith('did not run again before its log ended: it was closed, ended in Task Manager '
                                   'or crashed.'),
          p and p['detail'])
    a = mon.analyse(live=g6.live_path, ended=False)
    p = {x['key']: x for x in a['problems']}.get('watchdog-work')
    check('D8 analyse(ended=False): a live_log.txt the game still writes: not a freeze',
          p and p['title'] == 'The game stopped responding for 6 s' and p['level'] == 'warn', p)
    real = mon._game_running
    try:
        mon._game_running = lambda: True
        a = mon.analyse(live=g6.live_path)
        p = {x['key']: x for x in a['problems']}.get('watchdog-work')
        check('D8 analyse(live_log.txt) while the game runs: not a freeze', p and 'froze' not in p['title'], p)
        mon._game_running = lambda: False
        a = mon.analyse(live=g6.live_path)
        p = {x['key']: x for x in a['problems']}.get('watchdog-work')
        check('D8 analyse(live_log.txt) after the game closed: a freeze', p and 'froze' in p['title'], p)
        mon._game_running = lambda: True
        g6.new_live_session(700)                     # now live_log_previous.txt: always a finished log
        a = mon.analyse(live=os.path.join(g6.menu, 'live_log_previous.txt'))
        p = {x['key']: x for x in a['problems']}.get('watchdog-work')
        check('D8 analyse(live_log_previous.txt): finished, also while a game runs', p and 'froze' in p['title'], p)
    finally:
        mon._game_running = real

    # ------------------------------------------------------------------ D13: long frames (hitch lines)
    g7 = Game(os.path.join(tmp, 'game7'))
    g7.new_live_session(600)
    g7.live(601, 'log: ' + ready)
    for n in range(35):
        g7.live(602 + n, f'hitch: a frame took {150 + n} ms (mod work in the tick before: 0 ms; last mod step: idle; '
                         'BeginPlay hook meanwhile: 0 ms in 0 call(s))')
    g7.live(640, 'hitch: a frame took 5257 ms (mod work in the tick before: 0 ms; last mod step: skin class check)')
    g7.live(641, 'stats (60 s): 170 actor look(s) in 1073 ms (slowest BP_X 344 ms), 4 mesh set(s), '
                 '2 pass(es) in 300 ms, '
                 '36 hitch(es) (worst 5257 ms), 0 object(s) skipped (loading/destroyed), 0 wait(s) for calm, '
                 'BeginPlay hook 91 ms in 40 call(s)')
    g7.live(642, 'slow look: BP_CharacterSkinBase_Lune_C_2147468126 344 ms; most time in: mesh of a component 300 ms')
    m8 = mon.Monitor(g7.paths, process_check=lambda: True, crash_dir=None, process_interval=0)
    m8.poll_once()
    k = keys(m8)
    p = k.get('hitch-game')
    check('D13: 36 long frames with no mod work before them -> one info item, count 36, the longest in the title',
          p and p['level'] == 'info' and p['count'] == 36
          and p['title'] == '36 long frames (longest 5.3 s) with no mod work before them', p)
    check('  plainly: 0 ms of mod work in the tick before; loading screens do this; nothing to do',
          p and '0 ms of mod work in the tick before each one. Loading screens' in p['detail']
          and 'game itself' not in p['detail']
          and p['hint'] == 'Nothing to do.' and 'hook' not in p['detail'], p and (p['detail'], p['hint']))
    check('  its lines: the newest 25', p and len(p['lines']) == 25 and 'took 5257 ms' in p['lines'][-1],
          p and len(p['lines']))
    check('  stats and slow look lines are no items', set(k) == {'hitch-game'}, list(k))
    g7.live(650, 'hitch: a frame took 310 ms (mod work in the tick before: 0 ms; last mod step: skin class check; '
                 'BeginPlay hook meanwhile: 91 ms in 12 call(s))')
    g7.live(651, 'hitch: a frame took 400 ms (mod work in the tick before: 128 ms; last mod step: pass; '
                 'BeginPlay hook meanwhile: 3 ms in 1 call(s))')
    g7.live(652, "hitch: the mod's own work took 288 ms in one frame (last mod step: mesh of a component)")
    g7.live(653, "hitch: the mod's own work took 757 ms in one frame (last mod step: watch: FindAllOf BP_X_C)")
    g7.live(654, 'WATCHDOG: the game thread has not run for 7 s; mod state: idle (since 00:00:01)')
    m8.poll_once()
    k = keys(m8)
    p = k.get('hitch-game')
    check('  the mod\'s hook during one of them is named, with its time; "the game itself was busy" is dropped',
          p and p['count'] == 37 and p['title'] == '37 long frames (longest 5.3 s) with no mod work before them'
          and 'hook for new characters' in p['detail'] and '91 ms' in p['detail']
          and 'game itself' not in p['detail'], p)
    p = k.get('hitch-mod')
    check('D13: a long frame right after mod work: its own item, the mod\'s time named, no blame',
          p and p['level'] == 'info' and p['count'] == 1
          and p['title'] == 'A long frame (400 ms) right after mod work'
          and '128 ms' in p['detail'] and 'came after that work' in p['detail'] and "game's time" not in p['detail']
          and 'report.txt' in p['hint'], p)
    g7.live(655, 'hitch: a frame took 200 ms (mod work in the tick before: 5 ms; last mod step: pass; '
                 'BeginPlay hook meanwhile: 1 ms in 1 call(s))')
    m8.poll_once()
    p = keys(m8).get('hitch-mod')
    check('  a second, smaller one: the most mod work and hook time are kept, not the last',
          p and p['count'] == 2 and p['title'] == '2 long frames (longest 400 ms) right after mod work'
          and 'up to 128 ms' in p['detail'] and '3 ms at most' in p['detail'], p)
    p = k.get('hitch-own')
    check("D13: the mod's own work: its own item, said so",
          p and p['level'] == 'info' and p['count'] == 2
          and p['title'] == "The mod's own work made 2 long frames (longest 757 ms)", p)
    pr = [x['key'] for x in m8.snapshot()['problems']]
    hk = [i for i, x in enumerate(pr) if x.startswith('hitch-')]
    check('  they sort after other info items (here a short stall)', len(hk) == 3 and 'watchdog-idle' in pr
          and pr.index('watchdog-idle') < min(hk), pr)
    g8 = Game(os.path.join(tmp, 'game8'))
    g8.new_live_session(600)
    g8.live(602, "hitch: the mod's own work took 288 ms in one frame (last mod step: mesh of a component)")
    m9 = mon.Monitor(g8.paths, process_check=lambda: True, crash_dir=None, process_interval=0)
    m9.poll_once()
    p = keys(m9).get('hitch-own')
    check('D13: one frame: "a long frame", no "them"',
          p and p['title'] == "The mod's own work made a long frame (288 ms)", p)
    g8.live(603, 'hitch: a frame took 439 ms (mod work in the tick before: 0 ms; last mod step: idle)')
    m9.poll_once()
    p = keys(m9).get('hitch-game')
    check('  "before it", "the tick before it"', p and p['title'] == 'A long frame (439 ms) with no mod work before it'
          and 'in the tick before it. Loading screens' in p['detail'] and 'game itself' not in p['detail'], p)
    g8.live(604, 'hitch: a frame took 1000 ms (mod work in the tick before: 0 ms; last mod step: idle)')
    m9.poll_once()
    p = keys(m9).get('hitch-game')
    check('  exactly 1000 ms reads "1.0 s"',
          p and p['title'] == '2 long frames (longest 1.0 s) with no mod work before them', p)
    g8.new_live_session(700)
    m9.poll_once()
    check('D13: long frames alone are not "problems" of the previous session', keys(m9) == {}, list(keys(m9)))

    # ------------------------------------------------------------------ the archived logs (E33_ARCHIVED_LOGS)
    arch = os.environ.get('E33_ARCHIVED_LOGS')
    if not arch:
        print('SKIP archived logs: set E33_ARCHIVED_LOGS to the folder that holds E33\\reports and '
              'e33_wardrobe\\reports')
    else:
        def arc(rel, **kw):
            res = mon.analyse(live=os.path.join(arch, rel), **kw)
            return {x['key']: x for x in res['problems']}
        k = arc(r'E33\reports\2026-10-14b_ue4ss1176_fix10-11_sessions1-6\5\live_log.txt', ended=True)
        p = k.get('watchdog-idle')
        check('archive 15 Oct 01:55 (the freeze session): froze, 141 s', p and p['level'] == 'error'
              and p['title'] == 'The game froze: 141 s or more without a response, then the session ended', p)
        check('  its 13 s load before it went on', k.get('watchdog-idle-went-on', {}).get('title')
              == 'The game paused for 13 s, then went on', list(k))
        k = arc(r'E33\reports\2026-10-14b_ue4ss1176_fix10-11_sessions1-6\6\live_log_previous.txt')
        check('  the same session as live_log_previous.txt: froze without being told',
              'froze' in k.get('watchdog-idle', {}).get('title', ''), list(k))
        k = arc(r'E33\reports\2026-10-14b_ue4ss1176_fix10-11_sessions1-6\5\live_log.txt', ended=False)
        check('  read as a live log: a stall still going',
              k.get('watchdog-idle', {}).get('title') == 'The game stopped responding for 141 s', list(k))
        k = arc(r'e33_wardrobe\reports\2026-10-17_1452_crash\live_log.txt', ended=True)
        p = k.get('watchdog-work')
        check('archive 17 Oct 14:52: froze while the menu worked, with its call',
              p and p['title'].startswith('The game froze: 6 s or more')
              and 'components: property Face' in p['detail'], p)
        k = arc(r'e33_wardrobe\reports\2026-10-17_1615_crash\live_log.txt', ended=True)
        check('archive 17 Oct 16:15: froze, 353 s', k.get('watchdog-idle', {}).get('title', '').startswith(
            'The game froze: 353 s or more'), list(k))
        k = arc(r'e33_wardrobe\reports\2026-10-17_2156_crash\live_log.txt', ended=True)
        check('archive 17 Oct 21:56 (no stall at the end): nothing froze',
              not any('froze' in x['title'] for x in k.values()), [x['title'] for x in k.values()])
        k = arc(r'E33\reports\2026-10-14a_ue4ss1125_fix9\1\live_log.txt', ended=True)
        check('archive 14 Oct 21:51 (1.3.0, no "ran again"; hitch, stats and pass lines after its last stall): '
              'no freeze',
              not any('froze' in x['title'] or 'session ended' in x['title'] for x in k.values()),
              [x['title'] for x in k.values()])
        p = k.get('hitch-game')
        check('archive 14 Oct 21:51: its 36 hitch lines are one item of 36',
              p and p['count'] == 36 and not any(x.startswith(('hitch-mod', 'hitch-own')) for x in k), (p, list(k)))

    # ------------------------------------------------------------------ speed
    t = time.perf_counter()
    for _ in range(1000):
        m.poll_once()
    took = time.perf_counter() - t
    check(f'1000 polls with nothing new: {took * 1000:.0f} ms (< 1 s)', took < 1.0, took)

    # ------------------------------------------------------------------ the thread
    m3 = mon.Monitor(g.paths, process_check=lambda: False, crash_dir=None)
    m3.start()
    first = m3._thread
    m3.start()
    check('start() is idempotent', m3._thread is first and first.is_alive())
    time.sleep(1.3)
    s = m3.snapshot()
    check('the thread polls: watching, session known', s['watching'] and s['since'] == hms(528), s['since'])
    m3.stop()
    check('stop() ends it', not m3.snapshot()['watching'])
    m3.start()
    check('start() after stop() runs again', m3.snapshot()['watching'])
    m3.stop()

    m4 = mon.Monitor(lambda: {'game_root': None, 'paks': None, 'ue4ss_dir': None, 'menu_dir': None},
                     process_check=None, crash_dir=None)
    m4.poll_once()
    check('no paths: empty monitor, "No problems" text', 'No problems seen this session.' in m4.problems_text()
          and m4.snapshot()['problems'] == [])
    for ready, want in (('1.4.0 ready (6 policy hook(s), build 0123456789ab) - press DEL for the menu. x',
                         'in-game menu: started (1.4.0, build 0123456789ab)'),
                        ('1.4.0 ready (6 policy hook(s), build unknown) - press DEL for the menu.',
                         'in-game menu: started (1.4.0, build unknown)'),
                        ('1.1.0 ready (6 policy hook(s)) - press DEL for the menu.', 'in-game menu: started (1.1.0)')):
        m6 = mon.Monitor(lambda: {'game_root': None, 'paks': None, 'ue4ss_dir': None, 'menu_dir': None},
                         process_check=None, crash_dir=None)
        m6._mod_msg(ready, 'live', None)
        check(f'(D18) problems_text: the running menu\'s build from its ready line: "{want}"',
              m6.problems_text().splitlines()[1].endswith(want) and m6.snapshot()['menu_active'],
              m6.problems_text().splitlines()[:2])
finally:
    shutil.rmtree(tmp, ignore_errors=True)


def main():
    print(f'\n{fails} failure(s)')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
