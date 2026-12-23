"""Print the build ids of E33 Wardrobe's code, to match a log, a report or the app to its sources.

    python scripts/build_id.py [WHERE] [--git REV]

WHERE: a folder (this repository, an unpacked release, an installed mod folder or its Scripts
folder, the app's folder) or a .zip (a release archive). Default: this repository's working tree.
--git REV: the files of that commit instead, read with "git show" (changes nothing), e.g. HEAD~2.

Prints what it finds, in the words the logs use:
  in-game menu  build <id>   main.lua's ready line, report.txt and dump.txt (tools/e33common.py lua_build_id)
  app           build <id>   the app's window title and backend.log (app_fingerprint; stamped in a built app)
  relocator     code <id>    relocate_console.txt and --version (code_fingerprint; stamped in a built app)
Exit code 1 when none of them is found.
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import e33common  # noqa: E402


def listing(where, rev):
    """(every file's path with "/", a function that reads one) for a folder, a .zip or a commit."""
    if rev:
        def git(*args):
            return subprocess.run(['git', *args], cwd=where, capture_output=True, check=True).stdout
        names = git('ls-tree', '-r', '--name-only', rev).decode('utf-8', 'replace').splitlines()
        return names, lambda n: git('show', f'{rev}:{n}')
    if os.path.isfile(where) and zipfile.is_zipfile(where):
        zf = zipfile.ZipFile(where)
        return [n for n in zf.namelist() if not n.endswith('/')], zf.read
    names = []
    for dp, ds, fs in os.walk(where):
        ds[:] = [d for d in ds if d not in ('.git', '__pycache__')]
        names += [os.path.relpath(os.path.join(dp, f), where).replace(os.sep, '/') for f in fs]

    def read(n):
        with open(os.path.join(where, *n.split('/')), 'rb') as f:
            return f.read()
    return names, read


def find(names, suffix, also=()):
    """The shortest path that is suffix or ends in /suffix (any case) and whose folder holds also."""
    have = {n.lower() for n in names}
    hits = []
    for n in names:
        low = n.lower()
        if low == suffix or low.endswith('/' + suffix):
            base = n[:len(n) - len(suffix)]
            if all((base + a).lower() in have for a in also):
                hits.append(n)
    return min(hits, key=len) if hits else None


def copy_out(names, read, base, rels, dest):
    """Write base + each of rels that exists to dest/rel."""
    have = set(names)
    for rel in rels:
        if base + rel in have:
            out = os.path.join(dest, *rel.split('/'))
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, 'wb') as f:
                f.write(read(base + rel))


def ids(where, rev=None):
    """[(what, id text, where it was found)] for the in-game menu, the app and the relocator."""
    names, read = listing(where, rev)
    out = []
    tmp = tempfile.mkdtemp(prefix='e33buildid_')
    try:
        main = find(names, 'scripts/main.lua') or ('main.lua' if 'main.lua' in names else None)   # or a Scripts folder
        if main:
            base = main[:-len('main.lua')]
            copy_out(names, read, base, e33common.LUA_BUILD_FILES, os.path.join(tmp, 'lua'))
            bid = e33common.lua_build_id(os.path.join(tmp, 'lua'))
            out.append(('in-game menu', f'build {bid or "unknown"}', base.rstrip('/') or '.'))
        app = find(names, 'app/e33app.py')
        if app:
            base = app[:-len('app/e33app.py')]
            rels = [n[len(base):] for n in names if n.startswith(base) and '/__pycache__/' not in n
                    and any(n[len(base):] == s or n[len(base):].startswith(s + '/') for s in e33common.APP_SOURCES)]
            rels += [f'tools/{f}' for f in e33common.FINGERPRINT_FILES]
            copy_out(names, read, base, rels, os.path.join(tmp, 'app'))
            out.append(('app', f'build {e33common.app_fingerprint(os.path.join(tmp, "app"))}',
                        (base + 'app/ + ' + base + 'tools/')))
        else:
            stamp = find(names, 'app_fingerprint.txt')
            if stamp:
                out.append(('app', f'build {read(stamp).decode("utf-8", "replace").strip()}', stamp + ' (stamped)'))
        tools = find(names, 'e33common.py', also=('e33_relocate.py',))
        if tools:
            base = tools[:-len('e33common.py')]
            copy_out(names, read, base, e33common.FINGERPRINT_FILES, os.path.join(tmp, 'tools'))
            out.append(('relocator', f'code {e33common.code_fingerprint(os.path.join(tmp, "tools"))}',
                        base.rstrip('/') or '.'))
        else:
            stamp = find(names, 'build_fingerprint.txt')
            if stamp:
                out.append(('relocator', f'code {read(stamp).decode("utf-8", "replace").strip()}', stamp + ' (stamped)'))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description='Print the build ids of E33 Wardrobe\'s code (see the top of this file).')
    ap.add_argument('where', nargs='?', default=ROOT, help='a folder or a .zip (default: this repository)')
    ap.add_argument('--git', metavar='REV', help='read the files of this commit (git show) instead')
    a = ap.parse_args(argv)
    if not a.git and not os.path.exists(a.where):
        print(f'No such file or folder: {a.where}')
        return 1
    try:
        found = ids(os.path.abspath(a.where), a.git)
    except subprocess.CalledProcessError as e:
        print(f'git could not read {a.git}: {(e.stderr or b"").decode("utf-8", "replace").strip()}')
        return 1
    for what, text, at in found:
        print(f'{what:<13} {text:<19} {at}')
    if not found:
        print('No main.lua, app or tools found there.')
    return 0 if found else 1


if __name__ == '__main__':
    sys.exit(main())
