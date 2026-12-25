"""Shared by the E33 Wardrobe tools: version, "is the game running?", console set-up."""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import time

VERSION = '1.4.0'
# VERSION changes only at a release; fix builds between releases keep it. The code fingerprint tells
# them apart: a short hash of the tools' sources, printed in the relocator's header and --version.
FINGERPRINT_FILES = ('e33_relocate.py', 'e33legacy.py', 'e33utoc.py', 'e33common.py', 'e33fixes.py',
                     'e33tex.py', 'e33rules.py')
GAME_EXES = ('SandFall-Win64-Shipping.exe', 'SandFall-WinGDK-Shipping.exe')   # Steam, Game Pass

_RUNNING = {'t': 0.0, 'v': False}


def code_fingerprint(folder=None, files=FINGERPRINT_FILES):
    """First 12 hex digits of SHA-256 over the tools' sources: each file's name and its bytes, in this
    fixed order, with CRLF read as LF (a Windows git checkout and a fix zip of the same files agree).
    A missing file is hashed as missing, so a partial copy shows."""
    folder = folder or os.path.dirname(os.path.abspath(__file__))
    h = hashlib.sha256()
    for name in files:
        try:
            with open(os.path.join(folder, name), 'rb') as f:
                data = f.read().replace(b'\r\n', b'\n')
            h.update(f'{name}\0{len(data)}\0'.encode('utf-8') + data)
        except OSError:
            h.update(f'{name}\0missing\0'.encode('utf-8'))
    return h.hexdigest()[:12]


def code_id():
    """'code <fingerprint>' of the running tools. The app (frozen) has no source files: it reads the
    fingerprint its build stamped in (app/e33wardrobe.spec), else says the code is unknown."""
    if getattr(sys, 'frozen', False):
        try:
            with open(os.path.join(getattr(sys, '_MEIPASS', ''), 'build_fingerprint.txt'), encoding='utf-8') as f:
                fp = f.read().strip()
            if re.fullmatch(r'[0-9a-f]{12}', fp):
                return f'code {fp}'
        except OSError:
            pass
        return 'app build, code unknown'
    return f'code {code_fingerprint()}'


def safe_console():
    """Never crash on a mod name the console code page can't show (redirected or piped output)."""
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(errors='backslashreplace')
        except (AttributeError, ValueError):
            pass


def game_running(fresh=False, probe=(), lp=lambda p: p):
    """True if E33 is running: process list (Steam/Game Pass exe) or, failing that, one of the
    `probe` files is locked (the engine opens paks without write sharing). Windows only."""
    if sys.platform != 'win32':
        return False
    now = time.time()
    if not fresh and not probe and now - _RUNNING['t'] < 2:
        return _RUNNING['v']
    running = False
    try:
        out = subprocess.run(['tasklist', '/NH', '/FO', 'CSV'], capture_output=True, timeout=10,
                             creationflags=0x08000000).stdout
        text = out.decode('ascii', errors='replace').lower()     # exe names are ASCII
        running = any(f'"{exe.lower()}"' in text for exe in GAME_EXES)
    except Exception:          # tasklist missing, timed out or odd output: fall back to the lock probe
        pass
    if not running:
        for f in probe:
            try:
                with open(lp(f), 'r+b'):
                    pass
            except PermissionError as e:
                if getattr(e, 'winerror', None) in (32, 33):   # sharing / lock violation only
                    running = True
                    break
            except OSError:
                pass
    _RUNNING.update(t=now, v=running)
    return running


def is_paks_dir(path):
    """The game's Content\\Paks folder (it holds global.utoc)."""
    return bool(path) and os.path.isfile(os.path.join(path, 'global.utoc'))


WORK_PREFIXES = ('_e33wardrobe_work_', '_e33mixer_swatch_')


def clean_stale_work(parent):
    """Work folders left by a run that was killed (console closed): they hold hard links to the
    game's containers, so they would keep old game data alive after an update. A folder whose
    run is still alive keeps its .lock open, which Windows won't let us delete."""
    try:
        names = os.listdir(parent)
    except OSError:
        return
    for n in names:
        p = os.path.join(parent, n)
        if not n.startswith(WORK_PREFIXES) or not os.path.isdir(p):
            continue
        try:
            if time.time() - os.path.getmtime(p) < 120:
                continue
            lock = os.path.join(p, '.lock')
            if os.path.exists(lock):
                os.remove(lock)
        except OSError:
            continue
        shutil.rmtree(p, ignore_errors=True)
        print(f'removed a work folder left by an interrupted run: {n}')


STEAM_APPID = '1903340'


def steam_libraries():
    roots = []
    if sys.platform == 'win32':
        try:
            import winreg
            for hive, key in ((winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam'),
                              (winreg.HKEY_LOCAL_MACHINE, r'SOFTWARE\WOW6432Node\Valve\Steam')):
                try:
                    with winreg.OpenKey(hive, key) as k:
                        for val in ('SteamPath', 'InstallPath'):
                            try:
                                roots.append(winreg.QueryValueEx(k, val)[0])
                            except OSError:
                                pass
                except OSError:
                    pass
        except ImportError:
            pass
        roots += [r'C:\Program Files (x86)\Steam', r'C:\Program Files\Steam']
    else:
        roots += [os.path.expanduser('~/.steam/steam'), os.path.expanduser('~/.local/share/Steam')]
    libs = []
    for r in roots:
        vdf = os.path.join(r, 'steamapps', 'libraryfolders.vdf')
        libs.append(r)
        if os.path.isfile(vdf):
            for m in re.finditer(r'"path"\s+"([^"]+)"', open(vdf, encoding='utf-8', errors='replace').read()):
                libs.append(m.group(1).replace('\\\\', '\\'))
    seen, out = set(), []
    for lib in libs:
        k = os.path.normcase(os.path.normpath(lib))
        if k not in seen:
            seen.add(k)
            out.append(lib)
    return out


def detect_paks_dir():
    """The game's Sandfall\\Content\\Paks folder: Steam libraries, then the default Game Pass folder."""
    cands = []
    for lib in steam_libraries():
        acf = os.path.join(lib, 'steamapps', f'appmanifest_{STEAM_APPID}.acf')
        installdir = 'Expedition 33'
        if os.path.isfile(acf):
            m = re.search(r'"installdir"\s+"([^"]+)"', open(acf, encoding='utf-8', errors='replace').read())
            if m:
                installdir = m.group(1)
        cands.append(os.path.join(lib, 'steamapps', 'common', installdir, 'Sandfall', 'Content', 'Paks'))
    if sys.platform == 'win32':
        import string
        for drive in string.ascii_uppercase:
            cands.append(rf'{drive}:\XboxGames\Clair Obscur- Expedition 33\Content\Sandfall\Content\Paks')
    for c in cands:
        if os.path.isfile(os.path.join(c, 'global.utoc')):
            return c
    return None


# ------------------------------------------------------------------------------ build ids (D18)
# VERSION is the same for every fix build between releases. The in-game menu prints "build <id>" in
# its ready line, report.txt and dump.txt (main.lua works it out from its own files at start); the
# app shows "build <id>" in its window title and backend.log. scripts/build_id.py prints both, and
# the relocator's "code <fingerprint>" above, for a folder, a zip or a git commit.
LUA_BUILD_FILES = ('main.lua', 'menu.lua')     # the code that runs: never variants.lua or config.lua
APP_SOURCES = ('app/e33app.py', 'app/backend', 'app/ui')


def lua_build_id(scripts):
    """The id main.lua prints as "build <id>" for the Lua files in the folder scripts (...\\Scripts).
    FNV-1a 64 over each of LUA_BUILD_FILES in this order: its name, NUL, its length in decimal, NUL
    and its bytes, with CRLF read as LF (a missing menu.lua: its name, NUL, "missing", NUL); then the
    first 12 of the 16 hex digits. None when main.lua can't be read (the mod says "build unknown").
    main.lua does the same in plain Lua; tests/test_lua_mock.py checks that the two agree."""
    h = 0xcbf29ce484222325
    for name in LUA_BUILD_FILES:
        try:
            with open(os.path.join(scripts, name), 'rb') as f:
                data = f.read().replace(b'\r\n', b'\n')
            part = name.encode() + b'\0' + str(len(data)).encode() + b'\0' + data
        except OSError:
            if name == LUA_BUILD_FILES[0]:
                return None
            part = name.encode() + b'\0missing\0'
        for b in part:
            h = ((h ^ b) * 0x100000001b3) & 0xffffffffffffffff
    return f'{h:016x}'[:12]


def lua_version(main_lua):
    """VERSION of the in-game menu in this main.lua; None without one or when it can't be read."""
    try:
        with open(main_lua, encoding='utf-8', errors='replace') as f:
            m = re.search(r'^\s*local\s+VERSION\s*=\s*"([^"]+)"', f.read(20000), re.M)
        return m.group(1) if m else None
    except OSError:
        return None


def menu_state(template, lua_dir):
    """The in-game menu in lua_dir against the one in template (both E33Wardrobe folders):
      missing      no main.lua there
      incomplete   the same VERSION, and its menu.lua is gone: it can't run
      same         the same build
      older        a lower VERSION (or a main.lua without one, from before versions)
      newer        a higher VERSION
      other        the same VERSION, another build. Fix builds keep VERSION, so nothing says which of
                   the two is newer (file times don't: a zip, git and a copy each set their own)
    newer and other are never written over without asking: see e33_relocate.install_lua."""
    new, old = os.path.join(template, 'Scripts'), os.path.join(lua_dir, 'Scripts')
    if not os.path.isfile(os.path.join(old, 'main.lua')):
        return 'missing'
    build = lua_build_id(old)
    if build is None:
        return 'other'                      # can't be read now: no telling what it is
    if build == lua_build_id(new):
        return 'same'

    def numbers(scripts):
        n = [int(x) for x in re.findall(r'\d+', lua_version(os.path.join(scripts, 'main.lua')) or '')]
        while n and n[-1] == 0:             # 1.4 is 1.4.0
            n.pop()
        return n
    a, b = numbers(old), numbers(new)
    if a != b:
        return 'newer' if a > b else 'older'
    if os.path.isfile(os.path.join(new, 'menu.lua')) and not os.path.isfile(os.path.join(old, 'menu.lua')):
        return 'incomplete'
    return 'other'


def app_fingerprint(root):
    """The app's build id: the first 12 hex digits of SHA-256 over the tools' sources (tools/ and
    FINGERPRINT_FILES, as code_fingerprint) and the app's own (APP_SOURCES: every file but
    __pycache__), each as its path from root with "/", NUL, its length, NUL, its bytes (CRLF read as
    LF), sorted by path. None without app/e33app.py. The built app has bytecode only, so
    app/e33wardrobe.spec stamps this in as app_fingerprint.txt."""
    if not os.path.isfile(os.path.join(root, 'app', 'e33app.py')):
        return None
    rels = [f'tools/{n}' for n in FINGERPRINT_FILES]
    for src in APP_SOURCES:
        full = os.path.join(root, *src.split('/'))
        if os.path.isfile(full):
            rels.append(src)
        for dp, ds, fs in os.walk(full):
            ds[:] = [d for d in ds if d != '__pycache__']
            rels += [os.path.relpath(os.path.join(dp, f), root).replace(os.sep, '/') for f in fs]
    h = hashlib.sha256()
    for rel in sorted(set(rels)):
        try:
            with open(os.path.join(root, *rel.split('/')), 'rb') as f:
                data = f.read().replace(b'\r\n', b'\n')
            h.update(f'{rel}\0{len(data)}\0'.encode('utf-8') + data)
        except OSError:
            h.update(f'{rel}\0missing\0'.encode('utf-8'))
    return h.hexdigest()[:12]
