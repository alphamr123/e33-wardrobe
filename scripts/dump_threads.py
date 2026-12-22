"""Every thread of a freeze dump: where it is, its system call, the first modules on its stack, and
which add-ons (UE4SS, ReShade/relimiter, frame generation, ...) are on it (developer tool).

    pip install minidump
    python scripts/dump_threads.py <file.dmp> [<second.dmp>]

With two dumps of one freeze (ProcDump -n 2 -s 5), the threads' CPU times in both dumps (ProcDump
writes them: the ThreadInfoList stream) say which threads ran between them, and each thread of the
first dump gets a mark:
  SPINNING  not in a system call, at the same address in both, and it used CPU for at least half the
            time between them: a busy loop (15 Oct 2026: the relimiter add-on at relimiter.addon64+0x10d1f
            in both UE4SS 1176 freezes, 6.0 s of 6 s);
  HELD      the same position, but no CPU used: suspended or stopped, not a loop;
  BUSY      used CPU between them, but less than that, or it moved, or it sits in a system call;
  (none)    in a system call in both dumps with one clock tick of CPU (1/64 s, cpu +0.016 s): Windows
            charges thread time in whole ticks, to whichever thread runs when the clock ticks, so one tick
            is a wake-up, not work (01:57, 15 Oct: the game thread waiting in sc=0x4 was BUSY for it).
            Two ticks or more are BUSY. The tick is still counted as CPU used.
The dumps can be given in either order: the earlier one by their header times is read as the first.
With equal header times (or none) the time between them is unknown: a thread at one place that used CPU is
SPINNING? (not judged), and when no CPU time went up and some went down, the dumps look swapped.
A held thread looks like a spinning one by position alone: in the 16:11 pair (17 Oct) thread 2756 was
marked SPINNING with no CPU used, while only one thread ran, the one writing a crash dump (book ch 20).
Dumps without CPU times get the position rule only, marked "SPINNING?" (a guess). One dump gets no marks.
sc= is the system call a thread waits in, in hex as analyze_dump.py prints it (0x34 = NtDelayExecution on
the user's PC; the numbers are per Windows build), or None outside one.
scripts/analyze_dump.py names UE4SS's functions on the game thread.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze_dump as ad  # noqa: E402

SYS = ('ntdll.dll', 'KERNELBASE.dll', 'kernel32.dll', 'win32u.dll', 'USER32.dll')
WATCH = ('UE4SS.dll', 'relimiter.addon64', 'dxgi.dll', 'renodx-clairobscur_expedition33.addon64', 'dsound.dll',
         'ClairObscurFix.asi', 'RTSSHooks64.dll', 'amd_fidelityfx_framegeneration_dx12.dll',
         'amd_fidelityfx_upscaler_dx12.dll', 'sl.interposer.dll', 'libxell.dll', 'main.dll')
# Windows' clock tick: thread CPU times are whole ticks (every CPU time in the four archived pairs of book ch 20)
TICK = 1 / 64


def threads(path):
    """{tid: (index, where, system call, first frames, add-ons, CPU seconds or None)}. CPU seconds: kernel
    plus user time from the dump's ThreadInfoList (100 ns units), None when the dump has none."""
    mf = ad.load(path)
    mods = ad.modules(mf)
    info = getattr(mf, 'thread_info', None)
    cpu = {x.ThreadId: (x.KernelTime + x.UserTime) / 1e7 for x in info.infos} if info and info.infos else {}
    out = {}
    for i, t in enumerate(mf.threads.threads):
        rip = t.ContextObject.Rip
        n, off = ad.where(mods, rip)
        sc = ad.syscall_number(mf, mods, rip) if n == 'ntdll.dll' else None
        data = ad.stack(mf, t, 0x6000)
        frames, flags = [], set()
        for k in range(0, len(data) - 7, 8):
            a = struct.unpack_from('<Q', data, k)[0]
            m, o = ad.where(mods, a)
            if m and m not in SYS and o > 0x1000:
                if m in WATCH:
                    flags.add(m)
                if len(frames) < 4:
                    frames.append(f'{m}+{o:#x}')
        out[t.ThreadId] = (i, f'{n}+{off:#x}', sc, frames, sorted(flags), cpu.get(t.ThreadId))
    return out


def dump_time(path):
    """The header's TimeDateStamp (seconds), read directly: minidump 0.0.24's header.TimeDateStamp
    gave the same wrong time for every dump."""
    with open(path, 'rb') as f:
        return struct.unpack_from('<I', f.read(24), 20)[0]


def classify(a, b, gap=0):
    """(marks, used) for the threads of dump a, given dump b of the same freeze (None: one dump) taken gap
    seconds later. used: {tid: CPU seconds used between the dumps} for the threads that used any, a clock
    tick too; marks: {tid: 'SPINNING', 'HELD', 'BUSY', 'SPINNING?' (no CPU times, or gap 0: position only)
    or ''}.
    SPINNING needs half of gap or more: a thread caught twice at one place after a tick of CPU is BUSY,
    except in a system call in both dumps, where one tick gives no mark (TICK)."""
    marks, used = {tid: '' for tid in a}, {}
    if b is None:
        return marks, used
    for tid, (_, where, sc, _, _, cpu) in a.items():
        if tid not in b:
            continue
        same = sc is None and b[tid][2] is None and b[tid][1] == where
        d = b[tid][5] - cpu if cpu is not None and b[tid][5] is not None else None
        if d is None or d < 0:                         # no CPU times (or the id went to a new thread)
            marks[tid] = 'SPINNING?' if same else ''
            continue
        if d > 0:
            used[tid] = d
        if not d:
            marks[tid] = 'HELD' if same else ''
        elif sc is not None and b[tid][2] is not None and d < 1.5 * TICK:
            marks[tid] = ''                            # one tick while waiting: a wake-up, not work
        elif same and gap <= 0:
            marks[tid] = 'SPINNING?'                   # no time between the dumps to judge the CPU against
        else:
            marks[tid] = 'SPINNING' if same and d >= 0.5 * gap else 'BUSY'
    return marks, used


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help'):
        print(__doc__)
        return 0 if len(sys.argv) > 1 else 2
    first, second = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else None)
    times = [dump_time(x) for x in (first, second) if x]
    gap = times[1] - times[0] if second and 0 not in times else 0     # 0: no header time, order unknown
    if gap < 0:
        # the later dump first: every CPU time would go down, and no thread would seem to have run
        first, second, gap = second, first, -gap
        print(f'the second dump is the earlier one by their header times: reading them in time order, '
              f'{os.path.basename(first)} first\n')
    elif second and gap == 0:
        print('the dumps have the same header time (or no header time): how long passed between them is '
              'unknown, so a thread at one place that used CPU is SPINNING? (not judged)\n')
    a = threads(first)
    b = threads(second) if second else None
    marks, used = classify(a, b, gap)
    for tid, (i, where, sc, frames, flags, _) in sorted(a.items(), key=lambda kv: kv[1][0]):
        mark = marks[tid] + ' ' if marks[tid] else ''
        cpu = f' | cpu +{used[tid]:.3f} s' if tid in used else ''
        sc = hex(sc) if sc is not None else None       # hex, as analyze_dump.py and the stub's "mov eax"
        print(f'{mark}{i:3} tid {tid:6} {where} sc={sc} | {" ".join(frames)} | {",".join(flags)}{cpu}')
    print()
    if b is None:
        print('one dump: no marks. Whether a thread is spinning can\'t be told from one dump: a thread outside a '
              'system call (sc=None) may be running or held, so calling it spinning is a guess from the stack. '
              'Take two dumps of the same freeze (ProcDump -n 2 -s 5) and give both.')
        return 0
    both = [tid for tid in a if tid in b]
    timed = [tid for tid in both if a[tid][5] is not None and b[tid][5] is not None]
    print(f'threads only in the first dump: {len(a) - len(both)}, only in the second: {len(b) - len(both)} '
          f'(ended or started between the dumps)')
    if not timed:
        print('these dumps have no CPU times (ThreadInfoList): SPINNING? = outside a system call at the same '
              'address in both, a guess from the position only; a held (suspended) thread looks the same.')
        return 0
    print(f'{len(used)} of {len(timed)} threads used CPU between the dumps (the dumps are {gap} s apart by '
          f'their header times):')
    for tid in sorted(used, key=used.get, reverse=True)[:8]:
        print(f'  tid {tid:6} (thread {a[tid][0]}): +{used[tid]:.3f} s  {marks[tid] or "-"}')
    down = [tid for tid in timed if b[tid][5] < a[tid][5]]
    one = next(iter(used)) if len(used) == 1 else None
    if one is not None and marks[one] == 'SPINNING':
        print(f'only one thread used CPU: tid {one}, SPINNING: a busy loop while every other thread was idle.')
    elif one is not None:
        print(f'only one thread used CPU (tid {one}): the pattern of a crash dump being written (that thread '
              'writes it, the others are held meanwhile; book ch 20: dbgcore.dll on its stack), not of a freeze. '
              'HELD threads are not spinning.')
    elif not used and down:
        # review P1: equal or wrong header times leave a swapped pair unswapped; it is not a held process
        print(f'no CPU time went up, and it went down for {len(down)} of {len(timed)} threads: the dumps look '
              f'given in the wrong order, or their header times are wrong. Give the earlier dump first.')
    elif not used:
        print('no thread used CPU: the whole process was held (suspended) between the dumps.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
