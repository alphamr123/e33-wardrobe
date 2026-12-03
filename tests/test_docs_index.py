"""docs/index.md is generated from the code (scripts/gen_index.py) and must be current; every
source file starts with a header line saying what it is (run: python tests/test_docs_index.py).

The check itself is tested too: in a copy of the repository, a file without a header and a stale
index must both make `gen_index.py --check` fail.
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
GEN = os.path.join('scripts', 'gen_index.py')


def check_run(root):
    p = subprocess.run([sys.executable, '-I', os.path.join(root, GEN), '--check'], cwd=root,
                       capture_output=True, text=True, encoding='utf-8')
    return p.returncode, p.stdout + p.stderr


def main():
    fails = 0

    def check(name, cond, extra=''):
        nonlocal fails
        print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'   -> {extra}'))
        fails += (not cond)

    rc, out = check_run(ROOT)
    check('docs/index.md is current and every file has a header (else: python scripts/gen_index.py)', rc == 0, out[-800:])

    # "Log lines the app reads" listed only monitor.py's Rule lines and the watchdog handlers, not the lines
    # the monitor reads for its state (PROBLEMS C24, ledger 19-P17): changing those in main.lua breaks the
    # Game log's session, pass and on-screen views just the same
    def log_section(path=None, text=None):
        text = open(path, encoding='utf-8').read() if path else text
        return text[text.find('## Log lines the app reads'):] if '## Log lines the app reads' in text else ''
    sys.path.insert(0, os.path.join(ROOT, 'scripts'))
    import gen_index
    section = log_section(text=gen_index.build())         # what gen_index writes now, not the file on disk
    state = ['session start ', 'on screen: ', 'pass (', 're-check after spawn:', 'map loaded: ', 'change ',
             'menu closed', 'UE4SS - ', '[E33Wardrobe] ']
    check('the index lists the state lines the monitor reads (session start, on screen, pass, map loaded, change, '
          '...)', all(f'`{x}`' in section for x in state), [x for x in state if f'`{x}`' not in section])
    import re
    rows = section[section.find('### Other lines the monitor reads'):].splitlines()
    rows = [x for x in rows if x.startswith('| ') and x != '| Line | Read in |']
    bad = [x for x in rows if len(re.split(r'(?<!\\)\|', x)) != 4]
    check('  one row per line, two cells each (a | in a pattern is escaped)', len(rows) > 20 and not bad, bad[:3])
    noise = [x for x in rows if any(f'`{m}`' in x for m in ('_hit', '_refresh_paths', '_on_exit'))]
    check('  only from the methods that read lines: not _hit\'s or _refresh_paths\' dictionary keys', not noise, noise)
    # review of round 1: the Fix-button tag is read through the module helper _fix_tag, '; worn (Wear)' is
    # looked for in a part of the line (m.group('rest')), and _ue_lua decides what a Lua error line is
    via = [x for x in rows if '{fix:' in x]
    check('  also what the line methods read through module helpers (the Fix-button tag {fix:...}, via _fix_tag)',
          len(via) == 1 and '`_read_events` via `_fix_tag`' in via[0], via)
    check('  also text looked for in a part of a line (\'; worn (Wear)\' in m.group(\'rest\'))',
          any('`; worn (Wear)`' in x and '`_on_screen_line`' in x for x in rows))
    check('  and _ue_lua\'s Lua error pattern (_LUA_ERR)', any('lua_pcall' in x and '`_ue_lua`' in x for x in rows),
          [x for x in rows if 'lua_pcall' in x])

    tmp = tempfile.mkdtemp(prefix='e33index_')
    try:
        copy = os.path.join(tmp, 'repo')
        sys.path.insert(0, os.path.join(ROOT, 'scripts'))
        import gen_index
        if shutil.which('git') and os.path.isdir(os.path.join(ROOT, '.git')):
            # on Windows a text-mode pipe sent CRLF and git matched nothing (handoff/ got indexed)
            got = gen_index.git_ignored(ROOT, ['handoff/a b.py', 'tools/e33common.py', 'handoff/x.py'])
            check('git-ignored files (handoff/, also with a space in the name) stay out of the index',
                  got == {'handoff/a b.py', 'handoff/x.py'}, got)
        local_only = {os.path.normcase(os.path.join(ROOT, *r.split('/')))
                      for r in gen_index.git_ignored(ROOT, gen_index.source_files_all(ROOT))}
        plain = shutil.ignore_patterns('.git', 'dist', 'release', 'bin', 'build_app', 'dist_app', '__pycache__', '*.zip')

        def skip(d, names):     # what git ignores stays out of the copy too (it has no .git)
            return set(plain(d, names)) | {n for n in names if os.path.normcase(os.path.join(d, n)) in local_only}
        shutil.copytree(ROOT, copy, ignore=skip)
        check('  (the copy passes the check before anything is changed)', check_run(copy)[0] == 0)

        with open(os.path.join(copy, 'tools', 'e33_new_helper.py'), 'w', encoding='utf-8') as f:
            f.write('import os\n\nX = 1\n')
        rc, out = check_run(copy)
        check('a new file without a header line fails the check, by name', rc == 1 and 'e33_new_helper.py' in out
              and 'NO HEADER' in out, out[-400:])

        with open(os.path.join(copy, 'tools', 'e33_new_helper.py'), 'w', encoding='utf-8') as f:
            f.write('"""A helper for the test."""\nX = 1\n')
        rc, out = check_run(copy)
        check('  with a header it still fails until the index is written again (stale index)',
              rc == 1 and 'out of date' in out, out[-400:])
        subprocess.run([sys.executable, '-I', os.path.join(copy, GEN)], cwd=copy, capture_output=True)
        rc, out = check_run(copy)
        check('  and passes after python scripts/gen_index.py', rc == 0, out[-400:])
        idx = open(os.path.join(copy, 'docs', 'index.md'), encoding='utf-8').read()
        check('  the index lists the file with its header line', '| `tools/e33_new_helper.py` | A helper for the test |' in idx)

        # a "header" with no words (PC review: main.lua's '--[[' alone on its line showed as "[[")
        with open(os.path.join(copy, 'tools', 'e33_new_helper.lua'), 'w', encoding='utf-8') as f:
            f.write('--[[\n]]\nreturn 1\n')
        rc, out = check_run(copy)
        check('a header without words ("--[[" alone) counts as no header', rc == 1 and 'e33_new_helper.lua' in out
              and 'NO HEADER' in out, out[-400:])
        with open(os.path.join(copy, 'tools', 'e33_new_helper.lua'), 'w', encoding='utf-8') as f:
            f.write('--[[\nA test helper for the index.\n]]\nreturn 1\n')
        subprocess.run([sys.executable, '-I', os.path.join(copy, GEN)], cwd=copy, capture_output=True)
        idx = open(os.path.join(copy, 'docs', 'index.md'), encoding='utf-8').read()
        check('  a --[[ block comment gives its first text line',
              '| `tools/e33_new_helper.lua` | A test helper for the index |' in idx)

        # the list comes from the code: a line the monitor starts reading shows up after gen_index
        mon = os.path.join(copy, 'app', 'backend', 'monitor.py')
        text = open(mon, encoding='utf-8').read()
        a1, a2 = "        if s.startswith('map loaded: '):\n", "_READY = re.compile(r'^(\\S+) ready \\(')\n"
        if a1 in text and a2 in text:
            text = text.replace(a1, "        if _PROBE.match(s) or s.startswith('probe line: '):\n"
                                    "            pass\n"
                                    "        if self._last_map.startswith('probe map'):   # state, not the line\n"
                                    "            pass\n"
                                    "        if _probe_helper(s) or 'probe key' in self.problems:   # a dict: not\n"
                                    "            pass\n" + a1)
            text = text.replace(a2, a2 + "_PROBE = re.compile(r'^probe (\\d+) item\\(s\\)')\n"
                                         "_PROBE2 = re.compile(r'probe helper (\\d+)')\n\n\n"
                                         "def _probe_inner(text):\n"
                                         "    return _PROBE2.search(text)\n\n\n"
                                         "def _probe_helper(text):              # delegates: two levels down\n"
                                         "    return _probe_inner(text)\n\n\n")
            open(mon, 'w', encoding='utf-8', newline='\n').write(text)
        subprocess.run([sys.executable, '-I', os.path.join(copy, GEN)], cwd=copy, capture_output=True)
        section = log_section(os.path.join(copy, 'docs', 'index.md'))
        helper = [x for x in section.splitlines() if 'probe helper' in x]
        check('a new module helper a line method calls is followed, also when it delegates (_probe_helper calls '
              '_probe_inner, which has the pattern): listed with the method and the helper that reads it',
              len(helper) == 1 and '`_live_line` via `_probe_inner`' in helper[0],
              helper)
        check('  but not text looked up in a dictionary there (\'probe key\' in self.problems)',
              'probe key' not in section, [x for x in section.splitlines() if 'probe key' in x])
        probe = [x for x in section.splitlines() if 'probe line' in x or '^probe (' in x]
        check('a new line the monitor reads (a startswith and a regular expression in _live_line) is listed '
              'after gen_index, with the method that reads it',
              a1 in open(mon, encoding='utf-8').read() and len(probe) == 2 and all('_live_line' in x for x in probe)
              and any('`probe line: `' in x for x in probe) and any('`^probe (\\d+) item\\(s\\)`' in x for x in probe),
              probe)
        check('  but not a startswith on something other than the line (self._last_map, there and in _on_exit)',
              'probe map' not in section and 'level_mainmenu' not in section,
              [x for x in section.splitlines() if 'probe map' in x or 'level_mainmenu' in x])

        # an app API method missing from app/API.md is a problem too
        api = os.path.join(copy, 'app', 'API.md')
        text = open(api, encoding='utf-8').read()
        open(api, 'w', encoding='utf-8').write(text.replace('reconcile', 'recon_cile'))
        subprocess.run([sys.executable, '-I', os.path.join(copy, GEN)], cwd=copy, capture_output=True)
        rc, out = check_run(copy)
        check('an API method missing from app/API.md fails the check', rc == 1 and 'reconcile' in out, out[-400:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f'\n{fails} failure(s)')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
