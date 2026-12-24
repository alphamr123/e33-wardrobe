"""scripts/collect_crash.py on a fake game folder: the newest dump is moved, the logs copied, the mod's
last steps shown (no game, no retoc; the dump reading itself is tested by hand on real dumps, except a
tiny made-up dump that checks what reaches analysis.txt)."""
import importlib.util
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


CONTEXT_SIZE = 0x4D0                                       # x64 CONTEXT; Rip at 0xF8


def fake_dump(path, modules=True, threads=None, cpu=False, stamp=0, mods=(), exception=None, memory=()):
    """A minimal minidump: SystemInfo (x64, Windows build 19045), one thread (tid 1234) whose TEB is not in
    the dump, and empty module and memory lists. The minidump package then fails to read the process's PEB
    the way it does on the game's small dumps ("not in process memory space") and logs that with a
    traceback. modules=False leaves the module list out, and analyze_dump.py then crashes the way it did on
    the unfinished 21:51 full dump (book ch 20: "'NoneType' object has no attribute 'modules'").
    threads=[(tid, rip, CPU seconds)] instead gives those threads a context holding only Rip, and cpu=True
    adds the ThreadInfoList stream with their CPU times, as ProcDump writes it (scripts/dump_threads.py);
    stamp is the header's time (seconds). mods=[(name, base, size, timestamp, CodeView GUID bytes, age)] fills
    the module list, each with an RSDS CodeView record; exception=(tid, code, address, [parameters], rip,
    rsp) adds the Exception stream UE4SS's crash dumps have, with the registers at the fault.
    memory=[(address, bytes)] fills the memory list (e.g. the code of an ntdll system-call stub)."""
    types = [7, 3] + ([4] if modules else []) + [5] + ([17] if cpu else []) + ([6] if exception else [])
    body = bytearray()
    base = 32 + 12 * len(types)

    def add(data):                                         # a block after the directory: its RVA
        body.extend(data)
        return base + len(body) - len(data)

    def context(rip, rsp=0):
        ctx = bytearray(CONTEXT_SIZE)
        struct.pack_into('<Q', ctx, 0x98, rsp)
        struct.pack_into('<Q', ctx, 0xF8, rip)
        return add(bytes(ctx))
    csd = add(struct.pack('<I', 0))                        # SystemInfo's CSDVersion string: empty
    data = {7: struct.pack('<HHHBBIIIIIHH', 9, 6, 0, 8, 1, 10, 0, 19045, 2, csd, 0, 0) + b'\0' * 24}
    if threads is None:
        data[3] = struct.pack('<I', 1) + struct.pack('<IIIIQQIIII', 1234, 0, 0, 0, 0x7ff000000000, 0, 0, 0, 0, 0)
    else:
        data[3] = struct.pack('<I', len(threads)) + b''.join(
            struct.pack('<IIIIQQIIII', tid, 1, 0, 0, 0x7ff000000000, 0, 0, 0, CONTEXT_SIZE, context(rip))
            for tid, rip, _ in threads)
    entries = b''
    for name, mbase, size, ts, guid, age in mods:
        u = name.encode('utf-16-le')
        nrva = add(struct.pack('<I', len(u)) + u + b'\0\0')
        cv = b'RSDS' + guid + struct.pack('<I', age) + name.rsplit('.', 1)[0].encode() + b'.pdb\0'
        cvrva = add(cv)
        entries += (struct.pack('<QIIII', mbase, size, 0, ts, nrva) + b'\0' * 52
                    + struct.pack('<IIIIQQ', len(cv), cvrva, 0, 0, 0, 0))
    data[4] = struct.pack('<I', len(mods)) + entries
    data[5] = struct.pack('<I', len(memory)) + b''.join(
        struct.pack('<QII', addr, len(blob), add(blob)) for addr, blob in memory)
    if cpu:                                                # MINIDUMP_THREAD_INFO: KernelTime 0, UserTime
        data[17] = struct.pack('<III', 12, 64, len(threads)) + b''.join(
            struct.pack('<IIIIQQQQQQ', tid, 0, 0, 0, 1, 0, 0, round(s * 1e7), 0, 1) for tid, _, s in threads)
    if exception:
        tid, code, addr, params, rip, rsp = exception
        ctx = context(rip, rsp)
        data[6] = (struct.pack('<IIIIQQII', tid, 0, code, 0, 0, addr, len(params), 0)
                   + struct.pack('<15Q', *(list(params) + [0] * (15 - len(params))))
                   + struct.pack('<II', CONTEXT_SIZE, ctx))
    dirs = b''
    for typ in types:
        dirs += struct.pack('<III', typ, len(data[typ]), add(data[typ]))
    with open(path, 'wb') as f:
        f.write(struct.pack('<4sHHIIIIQ', b'MDMP', 0xA793, 0, len(types), 32, 0, stamp, 0) + dirs + bytes(body))


def fake_pe(path, timestamp, guid, age, pe32=False):
    """A file with just enough of a 64-bit PE (pe32=True: 32-bit) for analyze_dump.py's identity check: the
    header's timestamp and one debug directory entry (type 2, CodeView) pointing at an RSDS record (GUID,
    age, PDB name). The two optional headers differ in size and in where the data directories start."""
    pe = bytearray(0x600)
    pe[0:2] = b'MZ'
    struct.pack_into('<I', pe, 0x3c, 0x80)
    size, dirs = (224, 96) if pe32 else (240, 112)
    struct.pack_into('<4sHHIIIHH', pe, 0x80, b'PE\0\0', 0x14c if pe32 else 0x8664, 1, timestamp, 0, 0, size, 0x22)
    opt = 0x98
    struct.pack_into('<H', pe, opt, 0x10b if pe32 else 0x20b)
    struct.pack_into('<I', pe, opt + dirs - 4, 16)         # NumberOfRvaAndSizes
    struct.pack_into('<II', pe, opt + dirs + 6 * 8, 0x1000, 28)         # data directory 6: debug
    struct.pack_into('<8sIIII', pe, opt + size, b'.rdata', 0x200, 0x1000, 0x200, 0x400)
    cv = b'RSDS' + guid + struct.pack('<I', age) + b'UE4SS.pdb\0'
    struct.pack_into('<IIHHIIII', pe, 0x400, 0, timestamp, 0, 0, 2, len(cv), 0x1040, 0x440)
    pe[0x440:0x440 + len(cv)] = cv
    with open(path, 'wb') as f:
        f.write(bytes(pe))


def mark_of(out, tid):
    """dump_threads.py's mark on the line of thread tid ('' for none), or None when the thread isn't listed."""
    import re
    for x in out.splitlines():
        m = re.match(r'^(\S+ )?\s*\d+ tid +' + str(tid) + ' ', x)
        if m:
            return (m.group(1) or '').strip()
    return None


# collect_crash's notes when the live log looks like a crash dump was being written (audit-p6a 3.3, C39)
LATE_NOTE = 'probably because every thread was held'
NONE_NOTE = 'though there is a crash dump made after this session started'
LATER_NOTE = 'the log is from a later session'
# 2026-10-17_1615_crash\live_log.txt #1 and #2561-#2604, shortened: the watchdog wrote first at 338 s
LATE_LOG = ['15:25:27 #1 session start 2026-10-17 15:25:27',
            '16:09:37 #2561   change BP_Character_Lune [Lune].Body: mesh a -> b',
            '16:15:15 #2562 WATCHDOG: the game thread has not run for 338 s; mod state: idle (since 16:09:37)',
            '16:15:15 #2563 WATCHDOG: last mod step: skin class check',
            '16:15:15 #2603   step     -1 ms: skin class check (x120)',
            '16:15:30 #2604 WATCHDOG: the game thread has not run for 353 s; mod state: idle (since 16:09:37)']
D1609 = 'crash_2026_10_17_16_09_37.6.dmp'
D2151 = 'crash_2026_10_17_21_51_10.1.dmp'
# 2026-11-02_2305_crash (review S1): the dump is from 23:05:43, live_log.txt from the session of 3 Nov 01:08:23
D2305 = 'crash_2026_11_02_23_05_43.1.dmp'
LATER_LOG = ['01:08:23 #1 session start 2026-11-03 01:08:23', '01:08:23 #2 report: start',
             '01:20:00 #3 change BP_Character_Camp_Lune [Lune].Body: mesh a -> b']
# its live_log_previous.txt: also later than the dump (review r2 Q2)
PREV_LATER = ['23:07:16 #1 session start 2026-11-02 23:07:16', '23:07:16 #2 report: start']


def dump_sign_checks(check, tmp, cc, long_stall, went_on):
    """collect_crash.dump_sign (book ch 20, Exercise 5's closing remark): a first WATCHDOG line minutes late
    (338 s at 16:09) or none at all though there is a crash dump of the same session (21:51) looks like a crash
    dump being written. The summary printed the block without saying so. Both notes are guesses and say so.
    Review S1: a log from a later session than the dump (2026-11-02_2305_crash) says nothing about the crash."""
    sign = getattr(cc, 'dump_sign', None)                  # (before the fix there was none)
    s = sign(LATE_LOG, D1609) if sign else None
    check('crash dump note: a first WATCHDOG line 338 s late, probably a crash dump being written (said as a guess)',
          s is not None and LATE_NOTE in s and '338 s' in s and 'probably' in s and LATER_NOTE not in s, s)
    s = sign(LATE_LOG, None) if sign else None
    check('  also when no dump was found (the late line is the sign itself)', s is not None and LATE_NOTE in s, s)
    edge = {}
    for n in (59, 60):
        log = list(LATE_LOG[:5])
        log[2] = log[2].replace('338', str(n))
        edge[n] = sign(log, D1609) if sign else 'x'
    check('  from 60 s on: 59 s gives no note, 60 s does', edge[59] is None and edge[60] is not None, edge)
    s = sign(long_stall, D1609) if sign else 'x'
    check('  a stall whose first line came on time (6 s) gets none, though its repeats say 23-83 s', s is None, s)
    s = sign(went_on, D2151) if sign else None
    check('  a crash dump made after the log\'s session start and a log that doesn\'t end in a stall (21:51): '
          'said, as a guess',
          s is not None and NONE_NOTE in s and 'probably' in s and 'If the game looked frozen' in s
          and LATER_NOTE not in s, s)
    s = sign(went_on, None) if sign else 'x'
    check('  no stall at the end and no dump: no note', s is None, s)
    # review S1: the dump and the log must be of one session, by the crash time in the dump's name and the log's
    # "session start" line; when either is missing, no claim either way
    s = sign(LATER_LOG, D2305) if sign else None
    check('  a dump older than the log\'s session start (23:05 vs 3 Nov 01:08): no dump-writing note, the log is '
          'said to be from a later session',
          s is not None and LATER_NOTE in s and NONE_NOTE not in s and '2026-11-02 23:05:43' in s
          and '2026-11-03 01:08:23' in s, s)
    # review r2 Q2: live_log_previous.txt is named only when it was collected, and never as the crash's session
    # when it is later than the dump too
    check('  with no live_log_previous.txt collected, the line doesn\'t name it',
          s is not None and 'live_log_previous' not in s, s)
    s = sign(LATER_LOG, D2305, PREV_LATER) if sign else None
    check('  live_log_previous.txt later than the dump too (23:05): neither collected log is the crash\'s session',
          s is not None and 'neither collected log' in s and 'is the session before it' not in s, s)
    s = sign(LATER_LOG, D2305, ['22:00:00 #1 session start 2026-11-02 22:00:00']) if sign else None
    check('  live_log_previous.txt from before the dump: named as the session before it, no "neither"',
          s is not None and 'live_log_previous.txt, collected too, is the session before it' in s
          and 'neither' not in s, s)
    s = sign(went_on[1:], D2151) if sign else 'x'
    check('  a log with no "session start" line: no claim (no note)', s is None, s)
    s = sign(went_on, os.path.join('Saved', 'Crashes', 'UE-x', 'UEMinidump.dmp')) if sign else 'x'
    check('  a dump with no time in its name (the engine\'s UEMinidump.dmp): no claim (no note)', s is None, s)
    edge = {t: sign(went_on, f'crash_2026_10_17_20_25_{t}.1.dmp') if sign else 'x' for t in ('20', '21')}
    check('  a dump one second before the session start is older; one in its first second is of this session',
          edge['20'] is not None and LATER_NOTE in edge['20'] and edge['21'] is not None and NONE_NOTE in edge['21'],
          edge)
    s = sign(LATE_LOG, 'crash_2026_10_17_15_00_00.1.dmp') if sign else None
    check('  a later session\'s log that ends in a late stall keeps the late note (it reads the log only), and '
          'says the log is from a later session than the dump',
          s is not None and LATE_NOTE in s and LATER_NOTE in s, s)
    # wired into main(): collect_crash on a game folder with no dump, then with one, then with an older dump
    win64 = os.path.join(tmp, 'Win64b')
    mod = os.path.join(win64, 'ue4ss', 'Mods', 'E33Wardrobe')
    os.makedirs(mod)

    def log(lines):
        with open(os.path.join(mod, 'live_log.txt'), 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')

    def run():
        return subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'collect_crash.py'), '--win64', win64,
                               '--out', os.path.join(tmp, 'reports_b'), '--no-analyze'],
                              capture_output=True, text=True, encoding='utf-8')
    log(went_on)
    p = run()
    check('  collect_crash with no dump and no stall at the end: no note',
          p.returncode == 0 and 'no crash dump found' in p.stdout and NONE_NOTE not in p.stdout
          and LATE_NOTE not in p.stdout and LATER_NOTE not in p.stdout,
          (p.returncode, p.stdout[-400:], p.stderr[-300:]))
    open(os.path.join(win64, 'ue4ss', D2151), 'wb').write(b'MDMP')
    p = run()
    check('  with a crash dump of this session (moved): the no-watchdog note after the log\'s last lines',
          p.returncode == 0 and NONE_NOTE in p.stdout
          and p.stdout.index(NONE_NOTE) > p.stdout.index('change camp 9'), (p.returncode, p.stdout[-500:]))
    log(LATER_LOG)
    open(os.path.join(win64, 'ue4ss', D2305), 'wb').write(b'MDMP')
    p = run()
    check('  with the 23:05 dump and a log of 3 Nov 01:08: the later-session line, no dump-writing note',
          p.returncode == 0 and LATER_NOTE in p.stdout and NONE_NOTE not in p.stdout
          and 'live_log_previous' not in p.stdout, (p.returncode, p.stdout[-500:]))
    with open(os.path.join(mod, 'live_log_previous.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(PREV_LATER) + '\n')
    open(os.path.join(win64, 'ue4ss', D2305), 'wb').write(b'MDMP')
    p = run()
    check('  and with a collected live_log_previous.txt later than the dump too: neither log is the crash\'s',
          p.returncode == 0 and 'neither collected log' in p.stdout and NONE_NOTE not in p.stdout,
          (p.returncode, p.stdout[-500:]))
    # review P5: only a dump still open by the game is said already; a move that fails otherwise (a full disk)
    # says nothing about a dump being written, so the note stays
    import contextlib
    import io
    log(went_on)
    open(os.path.join(win64, 'ue4ss', D2151), 'wb').write(b'MDMP')

    def full(src, dst):
        raise OSError(28, 'No space left on device')
    move, shutil.move = shutil.move, full
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            rc = cc.main(['--win64', win64, '--out', os.path.join(tmp, 'reports_c'), '--no-analyze'])
    finally:
        shutil.move = move
    out = buf.getvalue()
    check('  a move that fails for another reason (a full disk): exit 3, and the no-watchdog note is still given',
          rc == 3 and 'could not move the crash dump' in out and NONE_NOTE in out, (rc, out[-500:]))


def main():
    fails = 0

    def check(name, cond, extra=''):
        nonlocal fails
        print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'   -> {extra}'))
        fails += (not cond)

    tmp = tempfile.mkdtemp(prefix='e33crash_')
    win64 = os.path.join(tmp, 'Win64')
    mod = os.path.join(win64, 'ue4ss', 'Mods', 'E33Wardrobe')
    os.makedirs(mod)
    old = os.path.join(win64, 'ue4ss', 'crash_2026_10_17_14_00_00.1.dmp')
    new = os.path.join(win64, 'ue4ss', 'crash_2026_10_17_14_52_26.5.dmp')
    open(old, 'wb').write(b'MDMP old')
    open(new, 'wb').write(b'MDMP new')
    t = time.time()
    os.utime(old, (t - 600, t - 600))
    open(os.path.join(win64, 'ue4ss', 'UE4SS.log'), 'w').write('UE4SS - v3.0.1\n')
    open(os.path.join(win64, 'ReShade.log'), 'w').write('reshade\n')
    open(os.path.join(mod, 'settings.txt'), 'w').write('b_swap = param\n')
    open(os.path.join(mod, 'live_log.txt'), 'w', encoding='utf-8').write(
        '14:52:26 #1 look BP_Character_Camp_Maelle_Relationship_Lvl2_C\n'
        '14:52:32 #2 WATCHDOG: the game thread has not run for 6 s; mod state: apply pass\n'
        '14:52:32 #3   step     -1 ms: components: property Face\n')
    out = os.path.join(tmp, 'reports')
    p = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'collect_crash.py'), '--win64', win64,
                        '--out', out, '--no-analyze'], capture_output=True, text=True, encoding='utf-8')
    folders = os.listdir(out) if os.path.isdir(out) else []
    got = os.listdir(os.path.join(out, folders[0])) if folders else []
    check('the newest dump is moved into a dated crash folder, the older one stays',
          p.returncode == 0 and folders and folders[0].endswith('_crash') and 'crash_2026_10_17_14_52_26.5.dmp' in got
          and not os.path.exists(new) and os.path.exists(old), (p.stdout[-300:], p.stderr[-300:], folders, got))
    check('  the folder is named by the crash time in the dump\'s name, not by the file\'s time',
          folders == ['2026-10-17_1452_crash'], folders)
    check('  the logs are copied (UE4SS.log, the mod\'s live log and settings, ReShade.log)',
          {'UE4SS.log', 'live_log.txt', 'settings.txt', 'ReShade.log'} <= set(got), got)
    check('  and the stall the log ends in is shown, with the mod\'s last steps after the WATCHDOG line',
          'components: property Face' in p.stdout and 'WATCHDOG' in p.stdout, p.stdout[-400:])
    check('  its first WATCHDOG line came on time (6 s): no crash-dump note',
          LATE_NOTE not in p.stdout and NONE_NOTE not in p.stdout, p.stdout[-400:])
    # book ch 20: the excerpt was the region around the last WATCHDOG line, wherever it was
    sys.path.insert(0, os.path.join(ROOT, 'scripts'))
    import collect_crash as cc
    steps = [f'16:09:43 #{100 + k}   step   -{40 - k} ms: look {k}' for k in range(40)]
    long_stall = (['16:09:30 #90 change BP_A [Lune].Body: mesh a -> b',
                   '16:09:43 #99 WATCHDOG: the game thread has not run for 6 s; mod state: idle (since 16:09:37)',
                   '16:09:43 #100 WATCHDOG: last mod step: idle'] + steps
                  + [f'16:{10 + k}:00 #{200 + k} WATCHDOG: the game thread has not run for {23 + 15 * k} s; mod state: '
                     'idle (since 16:09:37)' for k in range(5)])
    what, block = cc.end_of_log(long_stall)
    check('end of log, a long stall: its first WATCHDOG line, all its steps, and the last repeat',
          block[0].endswith('(since 16:09:37)') and '6 s' in block[0] and sum(' step ' in x for x in block) == 40
          and block[-1] == long_stall[-1] and len(block) == 43, (what, block[:3], block[-2:], len(block)))
    went_on = ['20:25:21 #1 session start 2026-10-17 20:25:21',
               '21:11:10 #50 WATCHDOG: the game thread has not run for 7 s; mod state: idle (since 21:11:03)',
               '21:11:10 #51 WATCHDOG: last mod step: idle',
               '21:11:12 #52 WATCHDOG: the game thread ran again after 9 s',
               '21:11:13 #53 stats (60 s): 2 looks'] + [f'21:51:{k:02d} #{60 + k} change camp {k}' for k in range(10)]
    what, block = cc.end_of_log(went_on)
    check('  a crash with no watchdog line at the end: the last lines, not an older stall that went on',
          'does not end in a stall' in what and block == went_on[-8:] and not any('WATCHDOG' in x for x in block),
          (what, block))
    loop_after = ['22:32:35 #2250 WATCHDOG: the game thread has not run for 6 s; mod state: idle (since 22:32:29)',
                  '22:32:37 #2260 hitch: a frame took 7100 ms']
    check('  a stall the loop wrote after (an older build with no "ran again"): not the end',
          'does not end in a stall' in cc.end_of_log(loop_after)[0], cc.end_of_log(loop_after))
    # PC 17 Oct: UE4SS still writing a full dump holds it open without sharing; the script crashed
    if os.name == 'nt':
        import ctypes
        busy = os.path.join(win64, 'ue4ss', 'crash_2026_10_17_16_09_37.6.dmp')
        open(busy, 'wb').write(b'MDMP busy')
        with open(os.path.join(mod, 'live_log.txt'), 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(LATE_LOG) + '\n')                # 16:09: the watchdog wrote first at 338 s
        k32 = ctypes.WinDLL('kernel32', use_last_error=True)
        k32.CreateFileW.restype = ctypes.c_void_p
        h = k32.CreateFileW(busy, 0x80000000, 0, None, 3, 0x80, None)   # GENERIC_READ, no sharing, OPEN_EXISTING
        try:
            p = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'collect_crash.py'), '--win64', win64,
                                '--out', out, '--no-analyze'], capture_output=True, text=True, encoding='utf-8')
        finally:
            k32.CloseHandle(ctypes.c_void_p(h))
        check('a dump the game still holds open: no traceback, the logs are collected, run again later',
              p.returncode == 3 and 'Traceback' not in p.stderr and 'still open by the game' in p.stdout
              and 'run this again once the game has closed' in p.stdout and os.path.exists(busy),
              (p.returncode, p.stdout[-300:], p.stderr[-300:]))
        check('  with a late first WATCHDOG line too: no second note, "still open by the game" says it',
              LATE_NOTE not in p.stdout and NONE_NOTE not in p.stdout, p.stdout[-400:])
        # PC 17 Oct 16:09: the dump grew for minutes, so its file time moved, and the second run made a
        # second folder (16:15) beside the first one (16:10). The crash time in its name doesn't move.
        before = set(os.listdir(out))
        later = time.time() + 300
        os.utime(busy, (later, later))
        p = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'collect_crash.py'), '--win64', win64,
                            '--out', out, '--no-analyze'], capture_output=True, text=True, encoding='utf-8')
        made = set(os.listdir(out)) - before
        one = os.path.join(out, '2026-10-17_1609_crash')
        check('  run again after the dump grew: the dump joins the first run\'s folder, no second folder',
              p.returncode == 0 and not made and os.path.isfile(os.path.join(one, os.path.basename(busy)))
              and os.path.isfile(os.path.join(one, 'UE4SS.log')), (p.returncode, sorted(os.listdir(out)), made))
        check('  and the dump moved, the late first WATCHDOG line (338 s) is said to be a crash dump being written',
              LATE_NOTE in p.stdout and '338 s' in p.stdout, p.stdout[-500:])
    else:
        print('SKIP locked dump check: Windows only')
    # privacy (book ch 20): the minidump package logs a traceback when it can't read a dump's PEB, which
    # it can't on the game's small dumps. The traceback names the reader's install path, usually under
    # the user's home folder, and collect_crash wrote it into every analysis.txt.
    import logging
    sys.path.insert(0, os.path.join(ROOT, 'scripts'))
    import analyze_dump as ad
    quiet = ad._NoPebTraceback()
    rec = lambda msg: logging.LogRecord('root', logging.ERROR, __file__, 1, msg, None, None)  # noqa: E731
    check('the dump reader drops only the PEB record, not other errors',
          not quiet.filter(rec('PEB parsing error!')) and quiet.filter(rec('Memory address 0x10 is not readable')))
    if importlib.util.find_spec('minidump') is None:
        print('SKIP dump reading checks: minidump is not installed (pip install minidump)')
    else:
        scripts = os.path.join(ROOT, 'scripts')
        win2 = os.path.join(tmp, 'Win64b')
        os.makedirs(os.path.join(win2, 'ue4ss'))
        dmp = os.path.join(win2, 'ue4ss', 'crash_2026_11_02_23_05_43.1.dmp')
        fake_dump(dmp)
        p = subprocess.run([sys.executable, os.path.join(scripts, 'analyze_dump.py'), dmp],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        check('a dump whose PEB the reader can\'t read: analyze_dump.py still reads it',
              p.returncode == 0 and 'tid 1234' in p.stdout, (p.returncode, p.stdout[-300:], p.stderr[-300:]))
        check('  and writes no traceback to stderr', 'Traceback' not in p.stderr and 'PEB' not in p.stderr,
              p.stderr[-400:])
        out2 = os.path.join(tmp, 'reports2')
        p = subprocess.run([sys.executable, os.path.join(scripts, 'collect_crash.py'), '--win64', win2, '--out', out2],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        folders = os.listdir(out2) if os.path.isdir(out2) else []
        an = os.path.join(out2, folders[0], 'analysis.txt') if folders else ''
        text = open(an, encoding='utf-8').read() if an and os.path.isfile(an) else ''
        check('collect_crash: analysis.txt holds the reading, with no traceback and no home folder',
              'tid 1234' in text and 'Traceback' not in text and os.path.expanduser('~').lower() not in text.lower(),
              (p.returncode, text[-400:]))
        code = ('import logging, sys; sys.path.insert(0, sys.argv[1]); import analyze_dump as ad; '
                'ad.load(sys.argv[2]); logging.error("after the parse"); '
                'print("filters left:", len(logging.getLogger().filters))')
        p = subprocess.run([sys.executable, '-c', code, scripts, os.path.join(out2, folders[0], os.path.basename(dmp))
                            if folders else dmp], capture_output=True, text=True, encoding='utf-8', errors='replace')
        check('  only during the parse: no filter is left on the root logger, and the next error prints',
              'filters left: 0' in p.stdout and 'after the parse' in p.stderr and 'PEB' not in p.stderr,
              (p.stdout[-200:], p.stderr[-400:]))
        # a real crash of the analysis (the 21:51 dump had no module list): its traceback stays in
        # analysis.txt, but the paths in it lose the user's folder name
        win3 = os.path.join(tmp, 'Win64c')
        os.makedirs(os.path.join(win3, 'ue4ss'))
        fake_dump(os.path.join(win3, 'ue4ss', 'crash_2026_10_17_21_51_10.1.dmp'), modules=False)
        out3 = os.path.join(tmp, 'reports3')
        p = subprocess.run([sys.executable, os.path.join(scripts, 'collect_crash.py'), '--win64', win3, '--out', out3],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        folders = os.listdir(out3) if os.path.isdir(out3) else []
        an = os.path.join(out3, folders[0], 'analysis.txt') if folders else ''
        text = open(an, encoding='utf-8').read() if an and os.path.isfile(an) else ''
        home = os.path.basename(os.path.expanduser('~'))
        check('a crashed analysis: analysis.txt keeps the traceback and its error',
              'Traceback' in text and "has no attribute 'modules'" in text, (p.returncode, text[-400:]))
        check('  with the user folder name in its paths replaced by <user>',
              home.lower() not in text.lower() and ('<user>' in text or 'users' not in ROOT.lower()), text[-600:])
        # the console showed a blank summary when the analysis crashed (it printed only ACCESS_VIOLATION,
        # "exception" and game-thread lines): the failure has to show there too, masked the same way
        shown = p.stdout[p.stdout.find('the analysis failed'):] if 'the analysis failed' in p.stdout else ''
        check('  the console says the analysis failed and shows its error',
              "has no attribute 'modules'" in shown and 'analysis.txt' in shown, p.stdout[-600:])
        check('  masked like analysis.txt', home.lower() not in shown.lower()
              and ('<user>' in shown or 'users' not in ROOT.lower()), shown[-600:])
    # the masking itself (as main.lua does for report.txt): the Windows user name where it is a whole
    # folder name, and whatever follows Users\ (also Users\\ as Python prints it in a repr, and Users/)
    cases = {
        r'  File "C:\Users\Some.Name\repo\scripts\analyze_dump.py", line 9':
            r'  File "C:\Users\<user>\repo\scripts\analyze_dump.py", line 9',
        r"'C:\\Users\\Some.Name\\x.dmp'": r"'C:\\Users\\<user>\\x.dmp'",
        'C:/Users/Some.Name/x.py': 'C:/Users/<user>/x.py',
        r'C:\Users\SOMENA~1\AppData\Local\Temp': r'C:\Users\<user>\AppData\Local\Temp',
        r'D:\Some.Name\Games\x.py and d:\some.name\y': r'D:\<user>\Games\x.py and d:\<user>\y',
        'Some.Name ran it; 3 users: fine': 'Some.Name ran it; 3 users: fine',
        r'D:\Projects\Some.Name2\x and D:\Projects\Some.Name.old\x':      # only a whole folder name
            r'D:\Projects\Some.Name2\x and D:\Projects\Some.Name.old\x',
    }
    redact = getattr(cc, 'redact', lambda text, user=None: text)        # (before the fix there was none)
    got = {k: redact(k, user='Some.Name') for k in cases}
    check('redact: user folders become <user> in all four spellings, the name alone stays',
          got == cases, {k: v for k, v in got.items() if v != cases[k]})
    check('  a user name that is also a game folder name (ue4ss) is not replaced outside Users\\',
          redact(r'C:\Games\Win64\ue4ss\Mods', user='ue4ss') == r'C:\Games\Win64\ue4ss\Mods')
    check('  a one-letter user name is not replaced outside Users\\ (it would hit every one-letter folder)',
          redact(r'C:\a\b\c.py', user='a') == r'C:\a\b\c.py')
    dump_sign_checks(check, tmp, cc, long_stall, went_on)
    dump_threads_checks(check, tmp)
    analyze_dump_checks(check, tmp)
    shutil.rmtree(tmp, ignore_errors=True)
    print(f'\n{fails} failure(s)')
    return 1 if fails else 0


def analyze_dump_checks(check, tmp):
    """scripts/analyze_dump.py (book ch 20, "analyze_dump.py"): it ignored the Exception stream UE4SS's crash
    dumps have (the faulting thread and its registers), and it accepted a UE4SS.dll by its timestamp alone,
    where the dump's module record also holds the CodeView GUID and age the PDB must match."""
    sys.path.insert(0, os.path.join(ROOT, 'scripts'))
    import analyze_dump as ad
    script = os.path.join(ROOT, 'scripts', 'analyze_dump.py')
    d = os.path.join(tmp, 'analyze')
    guid, other = bytes(range(16)), bytes(range(1, 17))
    guid_text = '{03020100-0504-0706-0809-0a0b0c0d0e0f}'
    folders = {}
    for key, ts, g, age in (('same', 0x6acf3f1e, guid, 22), ('guid', 0x6acf3f1e, other, 22),
                            ('age', 0x6acf3f1e, guid, 23), ('time', 0x6acf3f1f, guid, 22)):
        folders[key] = os.path.join(d, key)
        os.makedirs(folders[key])
        fake_pe(os.path.join(folders[key], 'UE4SS.dll'), ts, g, age)
    codeview = getattr(ad, 'dll_codeview', None)           # (before the fix there was none)
    got = codeview(os.path.join(folders['same'], 'UE4SS.dll')) if codeview else None
    check('analyze_dump: the CodeView GUID and age of a DLL file are read from its debug directory',
          got == (guid_text, 22), got)
    pe32 = os.path.join(d, 'pe32.dll')
    fake_pe(pe32, 0x6acf3f1e, other, 7, pe32=True)
    got = codeview(pe32) if codeview else None
    check('  and from a 32-bit PE, whose data directories start 16 bytes earlier',
          got == ('{04030201-0605-0807-090a-0b0c0d0e0f10}', 7), got)
    if importlib.util.find_spec('minidump') is None:
        print('SKIP analyze_dump dump checks: minidump is not installed (pip install minidump)')
        return
    mods = [('C:\\Windows\\System32\\ntdll.dll', 0x7ffa00000000, 0x200000, 1, other, 1),   # not first: the
            ('C:\\Game\\Win64\\ue4ss\\UE4SS.dll', 0x180000000, 0x100000, 0x6acf3f1e, guid, 22)]   # entry size counts
    crash = os.path.join(d, 'crash.dmp')
    fake_dump(crash, threads=[(777, 0x180001000, 0), (778, 0x180002000, 0)], mods=mods,
              exception=(778, 0xC0000005, 0x180003000, [0, 0x10], 0x180003000, 0x5000))
    hang = os.path.join(d, 'procdump.dmp')
    fake_dump(hang, threads=[(777, 0x180001000, 0), (778, 0x180002000, 0)], mods=mods)

    def run(dmp, *more):
        p = subprocess.run([sys.executable, script, dmp] + list(more), capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
        return p.returncode, p.stdout + p.stderr
    rc, out = run(crash)
    check('a crash dump with an Exception stream: the faulting thread, the record and where it faulted',
          rc == 0 and '(thread 1, tid 778): ACCESS_VIOLATION at UE4SS.dll+0x3000 (read of 0x10)' in out
          and 'the Exception stream' in out, out[-900:])
    check('  and the registers at the fault from the stream', 'rip UE4SS.dll+0x3000' in out and 'rsp 0x5000' in out,
          out[-900:])
    check('  the faulting thread is shown (not "no exception record on any thread")',
          '--- the exception is on another thread' in out and 'thread (thread 1, tid 778): at' in out
          and 'no exception record on any thread' not in out, out[-900:])
    check('  the Windows build is printed with a note that system-call numbers are per build',
          'Windows build 19045' in out and 'per Windows build' in out, out[-900:])
    check('  and UE4SS.dll\'s CodeView GUID and age from the dump', f'CodeView {guid_text} age 22' in out, out[-900:])
    check('  a dump that names no map: nothing is said about one', 'maps named' not in out, out[-900:])
    travel = os.path.join(d, 'travel.dmp')
    shutil.copy(crash, travel)
    with open(travel, 'ab') as f:                          # 25 Dec: what lay in that dump's memory
        zone = '/Game/Levels/SmallLevels/AncientSanctuary/SmallLevel_AS_Zone_01'
        for s in ('/Game/Levels/WorldMap/Level_WorldMap_Main_V2', zone, zone + '?Name=Player', '/Game/DmgModLoader/DMG'):
            f.write(b'\0\0' + s.encode('utf-16-le') + b'\0\0')
    rc, out = run(travel)
    check('a crash while a map was being opened: the map is named, the most frequent first, without its options',
          rc == 0 and f'maps named in the dump' in out and f': {zone} (2x), /Game/Levels/WorldMap/Level_WorldMap_Main_V2 (1x)\n'
          in out and 'DmgModLoader' not in out, out[:900])
    rc, out = run(hang)
    check('a dump without an Exception stream (ProcDump of a running game): the old scan, and it says why',
          rc == 0 and 'no Exception stream' in out and 'no exception record on any thread' in out, out[-900:])
    for key, ok in (('same', True), ('guid', False), ('age', False), ('time', False)):
        rc, out = run(crash, '--ue4ss', folders[key])
        refused = 'names would be wrong; not used' in out
        check(f'--ue4ss with a UE4SS.dll whose {"timestamp, GUID and age all match" if ok else key + " differs"}: '
              f'{"used" if ok else "refused"}', rc == 0 and refused != ok, out[-900:])
    # the archived UE4SS crash dumps of book ch 20 (by path; E33_FREEZE_DUMPS lists their folders too)
    folders = [x for x in os.environ.get('E33_FREEZE_DUMPS', '').split(os.pathsep) if x]
    found = 0
    for name, want in (('crash_2026_10_17_14_52_26.5273393.dmp',
                        ('GameThread (thread 0, tid 9584): ACCESS_VIOLATION at UE4SS.dll+0x3f1981 (read of '
                         '0x1600000000)', 'CodeView {21ad178d-4639-470e-971e-f115b4924854} age 22')),
                       ('crash_2026_11_02_23_05_43.8182712.dmp',
                        ('GameThread (thread 0, tid 13756): ACCESS_VIOLATION at UE4SS.dll+0x3f1981 (read of '
                         '0x100000001)', 'CodeView {21ad178d-4639-470e-971e-f115b4924854} age 22'))):
        path = next((os.path.join(f, name) for f in folders if os.path.isfile(os.path.join(f, name))), None)
        if not path:
            continue
        found += 1
        rc, out = run(path)
        check(f'archived crash dump {name[6:22]}: the Exception stream\'s record, and UE4SS.dll\'s CodeView',
              rc == 0 and all(w in out for w in want) and 'the Exception stream' in out, out[:1200])
    if not found:
        print('SKIP archived crash dumps: set E33_FREEZE_DUMPS to the folders that hold them')


# the archived ProcDump pairs of book ch 20, by the first dump's name: what CPU times showed in each
FREEZE_PAIRS = {
    'SandFall-Win64-Shipping.exe_261017_161108.dmp': ('SandFall-Win64-Shipping.exe_261017_161114.dmp', 1,
                                                       {2756: 'HELD', 4144: 'BUSY'}),
    'SandFall-Win64-Shipping.exe_261017_215619.dmp': ('SandFall-Win64-Shipping.exe_261017_215627.dmp', 1,
                                                       {6136: 'HELD', 14592: 'HELD', 16956: 'BUSY'}),
    'SandFall-Win64-Shipping.exe_261015_015734.dmp': ('SandFall-Win64-Shipping.exe_261015_015741.dmp', 19,
                                                       {6752: 'SPINNING', 9840: 'BUSY'}),
    'SandFall-Win64-Shipping.exe_261015_005828.dmp': ('SandFall-Win64-Shipping.exe_261015_005834.dmp', 10,
                                                       {11964: 'SPINNING'}),
}


def dump_threads_checks(check, tmp):
    """scripts/dump_threads.py (book ch 20): with two dumps it marked any thread outside a system call at
    the same address in both as SPINNING. In the 16:11 pair thread 2756 got that mark with no CPU time used
    between the dumps: the process was held while a crash dump was written. CPU times tell."""
    sys.path.insert(0, os.path.join(ROOT, 'scripts'))
    import dump_threads as dt
    script = os.path.join(ROOT, 'scripts', 'dump_threads.py')
    # tid -> (index, where, system call, frames, add-ons, CPU seconds or None)
    a = {1: (0, 'X+0x10', None, [], [], 5.0), 2: (1, 'X+0x20', None, [], [], 1.0),
         3: (2, 'ntdll.dll+0x14', 52, [], [], 0.0), 4: (3, 'X+0x30', None, [], [], 2.0),
         5: (4, 'X+0x40', None, [], [], 0.0), 7: (5, 'X+0x60', None, [], [], 5.0),
         8: (6, 'X+0x70', None, [], [], 0.0)}
    b = {1: (0, 'X+0x10', None, [], [], 5.0), 2: (1, 'X+0x20', None, [], [], 7.0),
         3: (2, 'ntdll.dll+0x14', 52, [], [], 6.0), 4: (3, 'X+0x31', None, [], [], 2.0),
         6: (4, 'X+0x50', None, [], [], 0.0), 7: (5, 'X+0x60', None, [], [], 1.0),
         8: (6, 'X+0x70', None, [], [], 0.016)}
    classify = getattr(dt, 'classify', None)               # (before the fix there was none)
    got = classify(a, b, 6) if classify else None
    check('dump_threads: same place outside a system call with no CPU used is HELD, not SPINNING; with CPU '
          'used, SPINNING; CPU used elsewhere (a sleep call too), BUSY',
          got is not None and got[0] == {1: 'HELD', 2: 'SPINNING', 3: 'BUSY', 4: '', 5: '', 7: 'SPINNING?',
                                         8: 'BUSY'}
          and {k: round(v, 3) for k, v in got[1].items()} == {2: 6.0, 3: 6.0, 8: 0.016}, got)
    check('  one clock tick of CPU (0.016 s) at one place counts as CPU used, but is BUSY, not a busy loop',
          got is not None and got[0].get(8) == 'BUSY' and 8 in got[1], got)
    half = {9: (0, 'X+0x90', None, [], [], 0.0), 10: (1, 'X+0xa0', None, [], [], 0.0)}
    gh = classify(half, {9: half[9][:5] + (4.0,), 10: half[10][:5] + (2.0,)}, 6) if classify else None
    check('  at one place, SPINNING from half the time between the dumps: 4 s of 6 is, 2 s of 6 is BUSY',
          gh is not None and gh[0] == {9: 'SPINNING', 10: 'BUSY'}, gh)
    check('  a thread whose CPU time went down (its id went to a new thread) is not called HELD',
          got is not None and got[0].get(7) == 'SPINNING?' and 7 not in got[1], got)
    # audit-p6a 3.2 (C33 b): at 01:57 (15 Oct) the game thread, waiting in sc=0x4 in both dumps, was BUSY for
    # one clock tick. Windows charges thread time in whole ticks of 1/64 s (every CPU time in the four pairs)
    wa = {30: (0, 'ntdll.dll+0x14', 52, [], [], 1.0), 31: (1, 'ntdll.dll+0x14', 52, [], [], 1.0),
          32: (2, 'ntdll.dll+0x24', 4, [], [], 1.0), 33: (3, 'ntdll.dll+0x14', 52, [], [], 1.0),
          34: (4, 'X+0x90', None, [], [], 1.0)}
    wb = {30: (0, 'ntdll.dll+0x14', 52, [], [], 1.015625), 31: (1, 'ntdll.dll+0x14', 52, [], [], 1.03125),
          32: (2, 'ntdll.dll+0x34', 6, [], [], 1.015625), 33: (3, 'X+0x80', None, [], [], 1.015625),
          34: (4, 'ntdll.dll+0x14', 52, [], [], 1.015625)}
    gw = classify(wa, wb, 6) if classify else None
    check('  in a system call in both dumps, one clock tick gives no mark (a wake-up, not work); two ticks are '
          'BUSY, and so is a tick outside a system call in either dump; the CPU is still counted',
          gw is not None and gw[0] == {30: '', 31: 'BUSY', 32: '', 33: 'BUSY', 34: 'BUSY'}
          and set(gw[1]) == {30, 31, 32, 33, 34},
          gw)
    nocpu = lambda d: {k: v[:5] + (None,) for k, v in d.items()}   # noqa: E731
    got = classify(nocpu(a), nocpu(b), 6) if classify else None
    check('  dumps without CPU times: the position rule stays, marked as a guess (SPINNING?)',
          got is not None and got[0] == {1: 'SPINNING?', 2: 'SPINNING?', 3: '', 4: '', 5: '', 7: 'SPINNING?',
                                         8: 'SPINNING?'} and got[1] == {}, got)
    got = classify(a, None) if classify else None
    check('  one dump: no marks', got is not None and not any(got[0].values()) and got[1] == {}, got)
    if importlib.util.find_spec('minidump') is None:
        print('SKIP dump_threads dump checks: minidump is not installed (pip install minidump)')
        return
    d = os.path.join(tmp, 'freeze')
    os.makedirs(d)
    one = [(10, 0x1000, 0.0), (11, 0x2000, 1.0), (12, 0x3000, 2.0), (13, 0x4000, 0.5), (14, 0x5000, 0.0),
           (15, 0x6000, 0.0)]
    two = [(10, 0x1000, 0.0), (11, 0x2000, 7.0), (12, 0x3100, 3.5), (13, 0x4100, 0.5), (15, 0x6000, 0.016)]
    # only one thread used CPU: in wrt it moved (the dump writer), in spn it spun; in non none did
    wrt = [(10, 0x1000, 0.0), (11, 0x2000, 1.0), (12, 0x3100, 8.0), (13, 0x4100, 0.5), (15, 0x6000, 0.0)]
    spn = [(10, 0x1000, 0.0), (11, 0x2000, 7.0), (12, 0x3100, 2.0), (13, 0x4100, 0.5), (15, 0x6000, 0.0)]
    non = [(10, 0x1000, 0.0), (11, 0x2000, 1.0), (12, 0x3100, 2.0), (13, 0x4100, 0.5), (15, 0x6000, 0.0)]
    for name, ts, info, stamp in (('a', one, True, 1000), ('b', two, True, 1006), ('w', wrt, True, 1006),
                                  ('s', spn, True, 1006), ('z', non, True, 1006),
                                  ('an', one, False, 1000), ('bn', two, False, 1006), ('be', two, True, 1000),
                                  ('b0', two, True, 0)):
        fake_dump(os.path.join(d, name + '.dmp'), threads=ts, cpu=info, stamp=stamp)

    def run(*names):
        p = subprocess.run([sys.executable, script] + [os.path.join(d, n + '.dmp') for n in names],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        return p.returncode, p.stdout + p.stderr
    rc, out = run('a', 'b')
    marks = {t: mark_of(out, t) for t in (10, 11, 12, 13, 14, 15)}
    check('two dumps with CPU times: the held thread is HELD, the one at one place using CPU SPINNING, '
          'the moving one using CPU BUSY, the one at one place using a clock tick BUSY',
          rc == 0 and marks == {10: 'HELD', 11: 'SPINNING', 12: 'BUSY', 13: '', 14: '', 15: 'BUSY'},
          (marks, out[-900:]))
    check('  says which threads used CPU between the dumps (a clock tick too), how much, and how far apart the '
          'dumps are',
          '3 of 5 threads' in out and 'cpu +6.000 s' in out and 'cpu +1.500 s' in out and 'cpu +0.016 s' in out
          and '6 s apart' in out and 'only one thread used CPU' not in out, out[-900:])
    check('  and the thread only in the first dump', 'only in the first dump: 1' in out, out[-900:])
    # audit-p0-1 3.1 (C33 a): the later dump first made every CPU delta negative, and the verdict was "the whole
    # process was held (suspended)". By the header times the earlier dump is read as the first, and it says so
    rc2, out2 = run('b', 'a')
    marks2 = {t: mark_of(out2, t) for t in (10, 11, 12, 13, 14, 15)}
    check('two dumps given later one first: read in time order, said, the same marks and counts as in order',
          rc2 == 0 and marks2 == marks and 'reading them in time order, a.dmp first' in out2
          and '3 of 5 threads' in out2
          and '6 s apart' in out2 and 'only in the first dump: 1' in out2 and 'no thread used CPU' not in out2,
          (marks2, out2[-900:]))
    check('  in order, no such line', 'reading them in time order' not in out, out[-300:])
    # review P1: with equal header times (be: the same second as a) nothing can be swapped. Later one first,
    # every CPU time goes down: not "the whole process was held". In order, the half-of-gap rule has no gap
    rc3, out3 = run('be', 'a')
    check('equal header times, later dump first: CPU times went down, said, not "the whole process was held"',
          rc3 == 0 and 'went down for 3 of 5 threads' in out3 and 'wrong order' in out3
          and 'whole process was held' not in out3 and 'same header time' in out3, out3[-700:])
    rc3, out3 = run('a', 'be')
    check('  in order: the same header time is said, and a thread at one place that used CPU is SPINNING? (a '
          'guess: no time to judge it against), not SPINNING',
          rc3 == 0 and 'same header time' in out3 and mark_of(out3, 11) == 'SPINNING?' and mark_of(out3, 10) == 'HELD'
          and mark_of(out3, 12) == 'BUSY' and 'went down' not in out3, out3[-900:])
    check('  dumps seconds apart: neither line', 'same header time' not in out and 'went down' not in out, out[-300:])
    rc4, out4 = run('b0', 'a')
    check('  a header time of 0 on the first dump: not swapped either, the same line (review r2 Q3)',
          rc4 == 0 and 'reading them in time order' not in out4 and 'no header time' in out4, out4[-900:])
    rc3, out3 = run('a', 'b0')
    check('  a header time of 0 (none): not swapped the wrong way, treated as unknown like equal times',
          rc3 == 0 and 'reading them in time order' not in out3 and 'no header time' in out3
          and mark_of(out3, 11) == 'SPINNING?' and mark_of(out3, 10) == 'HELD', out3[-900:])
    rc, out = run('a', 'w')
    check('only one thread used CPU: said to be a dump being written',
          rc == 0 and 'only one thread used CPU (tid 12)' in out and 'dump being written' in out
          and mark_of(out, 10) == 'HELD' and mark_of(out, 12) == 'BUSY', out[-900:])
    rc, out = run('a', 's')
    check('  unless that one thread is SPINNING: then it is named as a busy loop, not a dump being written',
          rc == 0 and 'only one thread used CPU: tid 11, SPINNING' in out and 'dump being written' not in out,
          out[-900:])
    rc, out = run('a', 'z')
    check('no thread used CPU: the whole process was held, and no one-thread line',
          rc == 0 and '0 of 5 threads' in out and 'no thread used CPU' in out
          and 'only one thread used CPU' not in out and mark_of(out, 11) == 'HELD', out[-900:])
    rc, out = run('an', 'bn')
    check('two dumps without CPU times: SPINNING? and a note that it is a guess from the position',
          rc == 0 and mark_of(out, 10) == 'SPINNING?' and mark_of(out, 11) == 'SPINNING?'
          and 'guess' in out and 'no CPU times' in out, out[-900:])
    rc, out = run('a')
    check('one dump: no marks, and it says plainly that spinning is a guess from the stack there',
          rc == 0 and mark_of(out, 10) == '' and 'one dump: no marks' in out and 'a guess from the stack' in out,
          out[-900:])
    # ledger 20-P12: dump_threads.py printed system calls in decimal (sc=52), analyze_dump.py in hex
    # (system call 0x34), and Ch 20 and the ntdll stubs ("mov eax, 34h") use hex
    nt = 0x7ffa00000000
    stub = lambda n: bytes.fromhex('4c8bd1b8') + struct.pack('<I', n) + bytes(0x20)   # noqa: E731
    sc = os.path.join(d, 'sc.dmp')
    fake_dump(sc, threads=[(20, nt + 0x1014, 0), (21, nt + 0x2014, 0), (22, 0x5000, 0)],   # 22: outside ntdll
              mods=[('C:\\Windows\\System32\\ntdll.dll', nt, 0x200000, 1, bytes(16), 1)],
              memory=[(nt + 0x1000, stub(0x34)), (nt + 0x2000, stub(0x1e6))])
    rc, out = run('sc')
    check('system calls in hex, as analyze_dump.py and Ch 20 print them: sc=0x34, sc=0x1e6',
          rc == 0 and 'tid     20 ntdll.dll+0x1014 sc=0x34 ' in out and 'tid     21 ntdll.dll+0x2014 sc=0x1e6 ' in out
          and 'sc=52' not in out and 'sc=486' not in out, out[-900:])
    check('  a thread outside a system call still prints sc=None (not sc=0x0), as the one-dump note says',
          'tid     22 None+0x5000 sc=None ' in out and 'sc=0x0 ' not in out, out[-900:])
    p = subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'analyze_dump.py'), sc], capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    check('  and analyze_dump.py prints the same number the same way', 'system call 0x34' in p.stdout,
          (p.stdout + p.stderr)[-600:])
    # the real pairs (ProcDump -n 2 -s 5 on the game PC), by path; E33_FREEZE_DUMPS lists their folders
    folders = [x for x in os.environ.get('E33_FREEZE_DUMPS', '').split(os.pathsep) if x]
    found = 0
    for first, (second, n_used, want) in FREEZE_PAIRS.items():
        pair = [next((os.path.join(f, x) for f in folders if os.path.isfile(os.path.join(f, x))), None)
                for x in (first, second)]
        if None in pair:
            continue
        found += 1
        p = subprocess.run([sys.executable, script] + pair, capture_output=True, text=True, encoding='utf-8',
                           errors='replace')
        out = p.stdout + p.stderr
        marks = {t: mark_of(out, t) for t in want}
        check(f'archived pair {first[-17:-4]}: marks {want}, {n_used} thread(s) used CPU',
              p.returncode == 0 and marks == want and f'{n_used} of ' in out
              and (('only one thread used CPU' in out) == (n_used == 1)), (marks, out[-700:]))
    if not found:
        print('SKIP archived freeze dump pairs: set E33_FREEZE_DUMPS to the folders that hold them')


if __name__ == '__main__':
    sys.exit(main())
