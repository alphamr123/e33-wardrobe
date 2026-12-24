"""Collect a game crash in one folder: the newest crash dump, the logs, and a first reading of it.

    python scripts/collect_crash.py [--win64 <game>\\Sandfall\\Binaries\\Win64] [--out <folder>] [--no-analyze]

The game folder: --win64, else the E33_WIN64 environment variable, else the install the relocator
finds (Steam, Game Pass).

Run it after a crash and BEFORE starting the game again (a new start replaces live_log.txt; the
old one becomes live_log_previous.txt, which is collected too). What it does:
  * the newest crash dump: UE4SS's ue4ss\\crash_*.dmp, or the engine's
    %LOCALAPPDATA%\\Sandfall\\Saved\\Crashes\\*\\UEMinidump.dmp; it is MOVED (full dumps are GBs);
  * copies UE4SS.log, the mod's live_log.txt / live_log_previous.txt / settings.txt /
    selection.txt / report.txt / dump.txt, and ReShade.log / ClairObscurFix.log from Win64;
  * runs scripts/analyze_dump.py on the dump (UE4SS frames named with UE4SS.pdb) into analysis.txt,
    with Windows user names in paths replaced by <user> as in report.txt, and prints the exception
    (or how a failed analysis ended) and the stall the mod's log ends in: the WATCHDOG line and the
    mod's last steps after it (or the log's last lines when it doesn't end in a stall), and a note when
    the log looks like a crash dump was being written: a first WATCHDOG line a minute or more late, or
    none though the dump was made after the log's session started; or says the log is from a later
    session than the dump.
Default --out: handoff/reports in this repository (git-ignored, never pushed). The folder is named
after the crash time in the dump's name, so running again while a full dump is still written
reuses it.
"""
import glob
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOD_FILES = ('live_log.txt', 'live_log_previous.txt', 'settings.txt', 'selection.txt', 'report.txt', 'dump.txt',
             'scenes.txt', 'selftest.txt')


def default_win64():
    """E33_WIN64, else the game the relocator finds (Steam, Game Pass), else None."""
    if os.environ.get('E33_WIN64'):
        return os.environ['E33_WIN64']
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    try:
        import e33common
        paks = e33common.detect_paks_dir()
    except Exception:
        paks = None
    return os.path.normpath(os.path.join(paks, '..', '..', 'Binaries', 'Win64')) if paks else None


def newest_dump(win64):
    cands = glob.glob(os.path.join(win64, 'ue4ss', 'crash_*.dmp'))
    local = os.environ.get('LOCALAPPDATA')
    if local:
        cands += glob.glob(os.path.join(local, 'Sandfall', 'Saved', 'Crashes', '*', '*.dmp'))
    return max(cands, key=os.path.getmtime) if cands else None


# lines only the mod's game-thread loop writes: one after a WATCHDOG line means the game went on
_LOOP = re.compile(r'^\S+ #\d+ (WATCHDOG: the game thread ran again|hitch: |stats \(|pass \(|key )')
_SINCE = re.compile(r'\(since ([^)]*)\)')

# analysis.txt is shared like report.txt, so it gets main.lua's rule: Windows user names become <user>.
# A crashed analysis writes a traceback whose paths run through the user's folder (book ch 20, 21:51).
_NOT_A_USER = {'game', 'content', 'script', 'engine', 'mods', 'paks', 'sandfall', 'binaries', 'win64', 'ue4ss'}
_AFTER_USERS = re.compile(r'(users[\\/]+)[^\\/\r\n"\']+', re.I)


def redact(text, user=None):
    """The user name where it is a whole folder name, then whatever follows Users\\ (also Users\\\\ as
    a Python repr prints it, and Users/), become <user>. Case-insensitive, as Windows paths are."""
    user = os.environ.get('USERNAME', '') if user is None else user
    if len(user) >= 2 and user.lower() not in _NOT_A_USER:
        text = re.sub(r'([\\/])' + re.escape(user) + r'(?=[\\/])', r'\1<user>', text, flags=re.I)
    return _AFTER_USERS.sub(r'\1<user>', text)


# UE4SS names a dump after the crash (crash_2026_10_17_16_09_37.6900913.dmp). The file's own time moves
# while a full dump is written: on PC 17 Oct a rerun made a 16:15 folder beside the 16:10 one.
_CRASH_TIME = re.compile(r'crash_(\d{4})_(\d\d)_(\d\d)_(\d\d)_(\d\d)_(\d\d)', re.I)


def folder_stamp(dmp):
    """YYYY-MM-DD_HHMM: the crash time in a UE4SS dump's name, else the dump's file time (the engine's
    UEMinidump.dmp has no time in its name), else now (no dump)."""
    m = _CRASH_TIME.search(os.path.basename(dmp)) if dmp else None
    if m:
        return '{}-{}-{}_{}{}'.format(*m.groups()[:5])
    return time.strftime('%Y-%m-%d_%H%M', time.localtime(os.path.getmtime(dmp) if dmp else time.time()))


STALL = 'the stall the log ends in (watchdog)'


def end_of_log(lines):
    """(what, lines): the stall the live log ends in, from its first WATCHDOG line with the mod's last
    steps after it (and the log's last line), or the last lines when the log doesn't end in a stall.

    Book ch 20: this showed the region around the last WATCHDOG line, wherever it was, so a crash with
    no watchdog line got an older stall that went on, and a long stall got its repeats, not the steps.
    """
    wd = [i for i, x in enumerate(lines) if 'WATCHDOG: the game thread has not run' in x]
    if wd and not any(_LOOP.match(x) for x in lines[wd[-1] + 1:]):
        m = _SINCE.search(lines[wd[-1]])
        same = [i for i in wd if m and m.group(0) in lines[i]] if m else []
        i = same[0] if same else wd[-1]
        j = i + 1
        while j < len(lines) and re.match(r'^\S+ #\d+ (WATCHDOG: last mod step|\s*step )', lines[j]):
            j += 1
        block = lines[i:j][:50] + (lines[-1:] if j < len(lines) else [])
        return STALL, block
    return 'the log does not end in a stall; its last lines', lines[-8:]


# The watchdog checks every second and writes 6 s into a stall, so on time its first line says 6 or 7 s.
# Minutes later it could not run (book ch 20: 338 s at 16:09, while a crash dump was written).
LATE = 60
_RAN_FOR = re.compile(r'WATCHDOG: the game thread has not run for (\d+) s')
# main.lua's first line of every session (live_log.txt is replaced at each game start)
_SESSION = re.compile(r'^\S+ #\d+ session start (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)')


def crash_time(dmp):
    """'YYYY-MM-DD HH:MM:SS' from a UE4SS dump's name, else None (no dump, or the engine's UEMinidump.dmp)."""
    m = _CRASH_TIME.search(os.path.basename(dmp)) if dmp else None
    return '{}-{}-{} {}:{}:{}'.format(*m.groups()) if m else None


def session_start(lines):
    """'YYYY-MM-DD HH:MM:SS' from a live log's "session start" line, else None."""
    return next((m.group(1) for m in map(_SESSION.match, reversed(lines)) if m), None)


def dump_sign(lines, dump, previous=None):
    """Notes when the live log looks like a crash dump was being written (book ch 20), else None. dump: the
    crash dump's path, or None; previous: live_log_previous.txt's lines when it was collected, else None.
      * The stall the log ends in has a first WATCHDOG line LATE s or more late (16:09: 338 s). This reads
        the log only, so it needs no dump.
      * The log doesn't end in a stall, and the dump was made after its session started (21:51: the
        watchdog never wrote): the crash time in the dump's name is not before the log's "session start".
        Without either time, no claim.
      * A dump older than the session start: the log is from a later session (review S1: in
        2026-11-02_2305_crash the dump is from 23:05:43, live_log.txt from 3 Nov 01:08:23). It names
        live_log_previous.txt only when collected, and says when that one is later than the dump too.
    main() leaves it out when the dump is still open by the game: that message says it already."""
    what, block = end_of_log(lines)
    crash = crash_time(dump)
    start = session_start(lines)
    later = crash is not None and start is not None and crash < start
    notes = []
    if what == STALL:
        m = _RAN_FOR.search(block[0])
        if m and int(m.group(1)) >= LATE:
            notes.append(f'the watchdog\'s first line came at {m.group(1)} s, not at 6 s: it could not write '
                         f'before then, probably because every thread was held, as while UE4SS writes a crash dump '
                         f'(book ch 20: 338 s at 16:09)')
    elif crash is not None and start is not None and not later:
        notes.append('no WATCHDOG line at the end, though there is a crash dump made after this session '
                     'started: the watchdog writes 6 s into a stall unless every thread is held (as while '
                     'UE4SS writes a crash dump) or something holds the Lua lock. If the game looked frozen '
                     'before it closed, that was probably the dump being written (book ch 20: 21:51)')
    if later:
        prev = session_start(previous) if previous is not None else None
        if previous is None:
            also = ''
        elif prev is not None and crash < prev:
            also = (f' (live_log_previous.txt, session start {prev}, is later than the dump too: neither '
                    f'collected log is from the crash\'s session)')
        else:
            also = ' (live_log_previous.txt, collected too, is the session before it)'
        notes.append(f'the crash dump ({crash}) is older than this live log (session start {start}): the log is '
                     f'from a later session and says nothing about the crash{also}')
    return '\n'.join(notes) or None


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)

    def opt(flag, default):
        if flag in args:
            i = args.index(flag)
            v = args[i + 1]
            del args[i:i + 2]
            return v
        return default
    win64 = opt('--win64', None) or default_win64()
    out_root = opt('--out', os.path.join(ROOT, 'handoff', 'reports'))
    analyze = '--no-analyze' not in args
    if not win64 or not os.path.isdir(win64):
        print(f'no game folder at {win64} (use --win64 <game>\\Sandfall\\Binaries\\Win64, or set E33_WIN64)')
        return 2
    dmp = newest_dump(win64)
    out = os.path.join(out_root, folder_stamp(dmp) + '_crash')
    os.makedirs(out, exist_ok=True)
    got, locked, held = [], False, False
    if dmp:
        dst = os.path.join(out, os.path.basename(dmp))
        try:
            shutil.move(dmp, dst)
            got.append(os.path.basename(dmp) + ' (moved)')
            dmp = dst
        except OSError as e:
            # PC 17 Oct: UE4SS was still writing a 16 GB full dump; the game looked frozen meanwhile.
            # Across drives the move is a copy: a full disk fails too.
            locked = True
            if os.path.exists(dst):
                try:
                    os.remove(dst)                  # a partial copy
                except OSError:
                    pass
            if isinstance(e, PermissionError):
                held = True
                print(f'the crash dump is still open by the game (UE4SS may still be writing it, a full dump '
                      f'takes minutes): {dmp}\n  collecting the logs now; run this again once the game has '
                      f'closed (end it in Task Manager if it stays frozen) to move and read the dump')
            else:
                print(f'could not move the crash dump {dmp}: {e}\n  it stays where it is; collecting the logs now')
    else:
        print('no crash dump found (ue4ss\\crash_*.dmp or Saved\\Crashes): collecting the logs only')
    mod = os.path.join(win64, 'ue4ss', 'Mods', 'E33Wardrobe')
    for src in ([os.path.join(win64, 'ue4ss', 'UE4SS.log')] + [os.path.join(mod, f) for f in MOD_FILES]
                + [os.path.join(win64, f) for f in ('ReShade.log', 'ClairObscurFix.log')]):
        if os.path.isfile(src):
            try:
                with open(src, 'rb') as f:              # shared read: the game may still hold it open
                    data = f.read()
                with open(os.path.join(out, os.path.basename(src)), 'wb') as f:
                    f.write(data)
                got.append(os.path.basename(src))
            except OSError as e:
                print(f'  could not copy {src}: {e}')
    print(f'collected into {out}:\n  ' + '\n  '.join(got))
    if dmp and analyze and not locked:
        p = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'analyze_dump.py'), dmp,
                            '--ue4ss', os.path.join(win64, 'ue4ss')], capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        with open(os.path.join(out, 'analysis.txt'), 'w', encoding='utf-8') as f:
            f.write(redact(p.stdout + p.stderr))
        # analyze_dump labels the game thread "GameThread (thread 0, ...)"
        # (book ch 20: "game thread" matched nothing)
        summary = '\n'.join(x for x in p.stdout.splitlines() if 'ACCESS_VIOLATION' in x
                            or 'exception' in x.lower()
                            or x.startswith(('GameThread', 'game thread')))[:2000]
        if p.returncode:
            # a crashed analysis printed none of those lines: show how it ended
            tail = (p.stdout + p.stderr).splitlines()[-6:]
            summary += (('\n' if summary else '')
                        + f'the analysis failed (exit {p.returncode}); the end of analysis.txt:\n  '
                        + '\n  '.join(tail))
        print('\n' + redact(summary))
    live = os.path.join(out, 'live_log.txt')
    if os.path.isfile(live):
        with open(live, encoding='utf-8', errors='replace') as f:
            lines = f.read().splitlines()
        what, tail = end_of_log(lines)
        print(f'\nthe mod\'s log at the end: {what}:\n  ' + '\n  '.join(x[:200] for x in tail))
        previous = None
        if 'live_log_previous.txt' in got:                 # collected in this run
            with open(os.path.join(out, 'live_log_previous.txt'), encoding='utf-8', errors='replace') as f:
                previous = f.read().splitlines()
        note = None if held else dump_sign(lines, dmp, previous)
        if note:
            print(f'\n{note}')
    return 3 if locked else 0


if __name__ == '__main__':
    sys.exit(main())
