"""Read a minidump of a frozen or crashed game: where the game thread is, the access violation on
its stack if there is one, and the UE4SS / Lua functions on that stack (developer tool).

    pip install minidump            (a pure-Python minidump reader)
    python scripts/analyze_dump.py <file.dmp> [--ue4ss <folder with UE4SS.dll and UE4SS.pdb>]

Dumps: ProcDump on the user's PC, e.g.
    procdump64.exe -accepteula -mm -n 2 -s 5 SandFall-Win64-Shipping.exe <folder>
(two small dumps 5 s apart: if the game thread is in the same place in both, it is blocked).

Symbols: the "zDEV" zip of the user's exact UE4SS build has UE4SS.pdb. The experimental builds are
in the GitHub release "experimental" of UE4SS-RE/RE-UE4SS (zDEV-UE4SS_v3.0.1-<n>-g<sha>.zip). The
build string is at the top of UE4SS.log ("Git SHA #..."). This script checks that the DLL's
timestamp and its CodeView GUID and age (the identity its PDB must match) are the ones in the dump
before naming anything. Naming uses llvm-symbolizer if it is on PATH, else (Windows) the system's
dbghelp.dll with the UE4SS.pdb next to UE4SS.dll.

A crash dump UE4SS writes has an Exception stream: the faulting thread, the exception record and the
thread's registers at the fault. The script prints it first and shows that thread. A ProcDump of a
running process has none, so then it scans every thread's stack for a record.

Reading the result (from the freezes and crashes in 2026-10 and 11):
  * the game thread's instruction pointer in an ntdll system-call stub: the stub's "mov eax, N"
    is the call. The numbers are per Windows build (the script prints the dump's build); on the
    user's PC, build 26200: 8 = NtWriteFile, 4 = NtWaitForSingleObject, 0x34 = NtDelayExecution;
  * an ACCESS_VIOLATION record on the stack: the real cause; the frames under it are the call
    chain at the moment of the fault. Frames above it belong to the code that handled the exception:
    in our cases UE4SS's own crash dumper (RC::ExceptionHandler, CrashDumper.cpp) writing the dump
    through dbghelp/dbgcore, which for a full dump takes minutes and looks like a freeze (book ch 20);
  * Lua interpreter frames (luaV_execute, luaD_precall, ...) under the fault mean Lua code was
    running; none means the mod's Lua was not on the stack.
The stack is read by scanning for return addresses, so stale values appear too: trust the order
below the exception record, and confirm with the second dump.

Speed: stacks are read 8 bytes at a time through the minidump reader (stack()), each read searching
the dump's memory ranges. A run takes about half a second on a 35 MB UE4SS crash dump and from a few
seconds to ten on a ProcDump (no Exception stream: every thread's stack is scanned; measured on two PCs,
27 Nov 2026); on a full dump, with far more memory ranges, expect it to be slow.
"""
import logging
import mmap
import os
import re
import shutil
import struct
import subprocess
import sys

CODES = {0xC0000005: 'ACCESS_VIOLATION', 0xE06D7363: 'C++ exception', 0xC00000FD: 'STACK_OVERFLOW',
         0xC0000374: 'HEAP_CORRUPTION', 0xC0000409: 'STACK_BUFFER_OVERRUN', 0x80000003: 'BREAKPOINT'}


class _NoPebTraceback(logging.Filter):
    """Drops the one record the minidump package logs, with a full traceback, when it can't read the
    process's PEB. It can't on the game's small dumps, and nothing here uses the PEB. The traceback
    names the reader's install path (usually under the user's home folder), and collect_crash.py wrote
    it into every analysis.txt (book ch 20)."""

    def filter(self, record):
        return record.getMessage() != 'PEB parsing error!'


def load(path):
    try:
        from minidump.minidumpfile import MinidumpFile
    except ImportError:
        sys.exit('needs: pip install minidump')
    quiet = _NoPebTraceback()
    root = logging.getLogger()                     # the package logs with logging.exception, on the root
    root.addFilter(quiet)
    try:
        return MinidumpFile.parse(path)
    finally:
        root.removeFilter(quiet)


def modules(mf):
    return sorted((m.baseaddress, m.baseaddress + m.size, m.name.split('\\')[-1], m) for m in mf.modules.modules)


def where(mods, a):
    for b, e, n, _ in mods:
        if b <= a < e:
            return n, a - b
    return None, a


def stack(mf, thread, size=0x20000):
    r = mf.get_reader()
    rsp = thread.ContextObject.Rsp
    data = b''
    for k in range(0, size, 8):
        try:
            data += r.read(rsp + k, 8)
        except Exception:
            break
    return data


def syscall_number(mf, mods, rip):
    """The "mov eax, N" of the ntdll stub the thread is in (the stub starts 0x14 before the return)."""
    try:
        code = mf.get_reader().read(rip - 0x14, 8)
    except Exception:
        return None
    if code[:4] == bytes.fromhex('4c8bd1b8'):
        return struct.unpack_from('<I', code, 4)[0]
    return None


def dbghelp_namer(dll):
    """Windows without llvm: name UE4SS.dll offsets with the system's dbghelp.dll and the UE4SS.pdb
    next to the DLL (offline, no symbol server). Function name and source line, or None."""
    import ctypes
    import ctypes.wintypes as wt
    try:
        dbg = ctypes.WinDLL('dbghelp.dll')
    except (OSError, AttributeError):
        return None
    h = wt.HANDLE(0xE33)                                    # any unique value: no live process
    dbg.SymSetOptions(0x2 | 0x10 | 0x4)                     # UNDNAME | LOAD_LINES | DEFERRED_LOADS
    if not dbg.SymInitializeW(h, ctypes.c_wchar_p(os.path.dirname(dll)), False):
        return None
    base = 0x180000000
    dbg.SymLoadModuleExW.restype = ctypes.c_uint64
    dbg.SymLoadModuleExW.argtypes = [wt.HANDLE, wt.HANDLE, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint64,
                                     wt.DWORD, ctypes.c_void_p, wt.DWORD]
    if not dbg.SymLoadModuleExW(h, None, dll, None, base, os.path.getsize(dll), None, 0):
        return None

    class SYMBOL(ctypes.Structure):
        _fields_ = [('SizeOfStruct', wt.ULONG), ('TypeIndex', wt.ULONG), ('Reserved', ctypes.c_uint64 * 2),
                    ('Index', wt.ULONG), ('Size', wt.ULONG), ('ModBase', ctypes.c_uint64), ('Flags', wt.ULONG),
                    ('Value', ctypes.c_uint64), ('Address', ctypes.c_uint64), ('Register', wt.ULONG),
                    ('Scope', wt.ULONG), ('Tag', wt.ULONG), ('NameLen', wt.ULONG), ('MaxNameLen', wt.ULONG),
                    ('Name', ctypes.c_wchar * 512)]

    class LINE(ctypes.Structure):
        _fields_ = [('SizeOfStruct', wt.DWORD), ('Key', ctypes.c_void_p), ('LineNumber', wt.DWORD),
                    ('FileName', ctypes.c_wchar_p), ('Address', ctypes.c_uint64)]

    def name(rva):
        s = SYMBOL()
        s.SizeOfStruct, s.MaxNameLen = ctypes.sizeof(SYMBOL) - 512 * 2, 512
        disp = ctypes.c_uint64()
        if not dbg.SymFromAddrW(h, ctypes.c_uint64(base + rva), ctypes.byref(disp), ctypes.byref(s)):
            return ''
        ln, d2 = LINE(), wt.DWORD()
        ln.SizeOfStruct = ctypes.sizeof(LINE)
        at = ''
        if dbg.SymGetLineFromAddrW64(h, ctypes.c_uint64(base + rva), ctypes.byref(d2), ctypes.byref(ln)):
            at = f'  ({os.path.basename(ln.FileName or "")}:{ln.LineNumber})'
        return s.Name[:160] + at
    return name


def symbolizer(ue4ss_dir):
    if not ue4ss_dir:
        return None
    exe = shutil.which('llvm-symbolizer') or next((shutil.which(f'llvm-symbolizer-{v}') for v in range(20, 10, -1)
                                                   if shutil.which(f'llvm-symbolizer-{v}')), None)
    dll = os.path.join(ue4ss_dir, 'UE4SS.dll')
    if not exe:
        name = dbghelp_namer(dll) if os.name == 'nt' else None
        if name is None:
            print('(no llvm-symbolizer on PATH, no dbghelp: UE4SS frames stay as offsets)')
        return name

    def name(rva):
        p = subprocess.run([exe, f'--obj={dll}', '--relative-address', '--functions=short', '--demangle', hex(rva)],
                           capture_output=True, text=True)
        n = (p.stdout.splitlines() or ['?'])[0]
        return '' if n in ('??', '_tls_end') else n
    return name


def dll_timestamp(path):
    b = open(path, 'rb').read(4096)
    pe = struct.unpack_from('<I', b, 0x3c)[0]
    return struct.unpack_from('<I', b, pe + 8)[0]


def _rsds(data):
    """(GUID text, age) of an RSDS CodeView record, or None."""
    if len(data) < 24 or data[:4] != b'RSDS':
        return None
    d1, d2, d3 = struct.unpack_from('<IHH', data, 4)
    return '{%08x-%04x-%04x-%s-%s}' % (d1, d2, d3, data[12:14].hex(), data[14:20].hex()), \
        struct.unpack_from('<I', data, 20)[0]


def dll_codeview(path):
    """(GUID text, age) from a PE file's CodeView debug entry: the pair the matching PDB carries too. None
    when the file has none or can't be read."""
    try:
        with open(path, 'rb') as f:
            h = f.read(4096)
            pe = struct.unpack_from('<I', h, 0x3c)[0]
            nsec, optsize = struct.unpack_from('<H', h, pe + 6)[0], struct.unpack_from('<H', h, pe + 20)[0]
            opt = pe + 24
            dd = opt + (112 if struct.unpack_from('<H', h, opt)[0] == 0x20b else 96)   # PE32+ or PE32
            drva, dsize = struct.unpack_from('<II', h, dd + 6 * 8)                  # data directory 6: debug
            for k in range(nsec):
                _, vsize, va, rawsize, raw = struct.unpack_from('<8sIIII', h, opt + optsize + 40 * k)
                if va <= drva < va + max(vsize, rawsize):
                    f.seek(raw + drva - va)
                    dbg = f.read(dsize)
                    break
            else:
                return None
            for k in range(0, len(dbg) - 27, 28):               # IMAGE_DEBUG_DIRECTORY entries
                typ, size, _, ptr = struct.unpack_from('<IIII', dbg, k + 12)
                if typ == 2:                                     # CODEVIEW
                    f.seek(ptr)
                    return _rsds(f.read(size))
    except (OSError, struct.error):
        return None
    return None


def _streams(path):
    """{stream type: (size, rva)} from the dump's stream directory."""
    with open(path, 'rb') as f:
        n, rva = struct.unpack_from('<II', f.read(32), 8)
        f.seek(rva)
        dirs = f.read(12 * n)
    return {t: (s, r) for t, s, r in struct.iter_unpack('<III', dirs[:12 * (len(dirs) // 12)])}


def module_codeview(path):
    """{module file name, lower case: (GUID text, age)} from the CodeView records of the dump's module
    list (the minidump package doesn't keep them)."""
    out = {}
    try:
        size, rva = _streams(path).get(4, (0, 0))
        with open(path, 'rb') as f:
            f.seek(rva)
            data = f.read(size)
            for k in range(struct.unpack_from('<I', data)[0] if size else 0):
                e = 4 + 108 * k                                  # MINIDUMP_MODULE
                name_rva = struct.unpack_from('<I', data, e + 20)[0]
                cvsize, cvrva = struct.unpack_from('<II', data, e + 76)
                f.seek(name_rva)
                name = f.read(struct.unpack('<I', f.read(4))[0]).decode('utf-16-le', 'replace')
                f.seek(cvrva)
                cv = _rsds(f.read(cvsize)) if cvsize else None
                if cv:
                    out[name.split('\\')[-1].lower()] = cv
    except (OSError, struct.error):
        pass
    return out


def exception_stream(path):
    """The dump's Exception stream (UE4SS's crash dumps have one; a ProcDump of a running process doesn't):
    (thread id, code, address, [parameters], rip, rsp at the fault), or None."""
    try:
        size, rva = _streams(path).get(6, (0, 0))
        if size < 168:
            return None
        with open(path, 'rb') as f:
            f.seek(rva)
            data = f.read(168)                                   # MINIDUMP_EXCEPTION_STREAM
            tid, _, code, _, _, addr, n = struct.unpack_from('<IIIIQQI', data)
            params = list(struct.unpack_from(f'<{min(n, 15)}Q', data, 40))
            csize, crva = struct.unpack_from('<II', data, 160)
            rip = rsp = None
            if csize >= 0x100:                                   # x64 CONTEXT: Rsp at 0x98, Rip at 0xF8
                f.seek(crva)
                ctx = f.read(0x100)
                rsp, rip = struct.unpack_from('<Q', ctx, 0x98)[0], struct.unpack_from('<Q', ctx, 0xF8)[0]
        return tid, code, addr, params, rip, rsp
    except (OSError, struct.error):
        return None


def record_text(mods, code, addr, params, name=None):
    """'ACCESS_VIOLATION at UE4SS.dll+0x3f1981 (read of 0x1600000000)' (with the UE4SS function if named)."""
    m, a = where(mods, addr)
    what = ''
    if code == 0xC0000005 and len(params) >= 2:
        what = f" ({'write' if params[0] == 1 else 'read'} of {params[1]:#x})"
    fn = f'  [{name(a)}]' if name and m == 'UE4SS.dll' else ''
    return f'{CODES.get(code, hex(code))} at {f"{m}+{a:#x}" if m else hex(addr)}{what}{fn}'


def main():
    args = sys.argv[1:]
    if not args or args[0].startswith('-'):
        print(__doc__)
        return 2
    ue4ss_dir = None
    if '--ue4ss' in args:
        i = args.index('--ue4ss')
        ue4ss_dir = args[i + 1]
        del args[i:i + 2]
    mf = load(args[0])
    mods = modules(mf)
    build = getattr(mf.sysinfo, 'BuildNumber', None) if mf.sysinfo else None
    if build:
        print(f'Windows build {build} (system-call numbers are per Windows build)')
    ue = next((m for b, e, n, m in mods if n.lower() == 'ue4ss.dll'), None)
    name = None
    if ue is not None:
        cv = module_codeview(args[0]).get('ue4ss.dll')
        print(f'UE4SS.dll in the dump: timestamp {ue.timestamp:#x}, size {ue.size:#x}'
              + (f', CodeView {cv[0]} age {cv[1]}' if cv else ''))
        if ue4ss_dir:
            dll = os.path.join(ue4ss_dir, 'UE4SS.dll')
            ts, dcv = dll_timestamp(dll), dll_codeview(dll)
            differ = ([f'timestamp {ts:#x}'] if ts != ue.timestamp else []) + (
                [f'CodeView {dcv[0]} age {dcv[1]}' if dcv else 'no CodeView record'] if cv and dcv != cv else [])
            if differ:
                print(f'  the UE4SS.dll given has {", ".join(differ)}: another build, names would be wrong; not used')
            else:
                name = symbolizer(ue4ss_dir)
    others = [n for b, e, n, m in mods if '\\Windows\\' not in m.name and 'WinSxS' not in m.name]
    print('non-Windows modules:', ', '.join(others))

    names = thread_names(args[0])
    exc = exception_stream(args[0])
    tids = [t.ThreadId for t in mf.threads.threads]
    exc_ti = tids.index(exc[0]) if exc and exc[0] in tids else None
    if exc:
        tid, code, addr, params, rip, rsp = exc
        label = names.get(tid) or ('game thread' if exc_ti == 0 else 'thread')
        print(f'\nthe Exception stream: {label} (thread {exc_ti}, tid {tid}): '
              + record_text(mods, code, addr, params, name))
        if rip is not None:
            m, a = where(mods, rip)
            print(f'  registers at the fault: rip {f"{m}+{a:#x}" if m else hex(rip)}, rsp {rsp:#x}')
    maps = map_names(args[0])
    if maps:
        print('\nmaps named in the dump (in a crash while travelling: the one being opened): '
              + ', '.join(f'{n} ({c}x)' for n, c in maps[:5]))
    fault = show_thread(mf, mods, name, 0, names)
    if exc_ti not in (None, 0):
        # PC 17 Oct 16:09: the game crashed on a worker ("Foreground Worker #0"); the game thread only waited
        print('\n--- the exception is on another thread (the Exception stream names it):')
        show_thread(mf, mods, name, exc_ti, names)
    elif fault is None and exc_ti is None:
        if exc is None:
            print('\n(no Exception stream, as in a ProcDump of a running process: scanning every thread\'s stack '
                  'for a record)')
        for ti in range(1, len(mf.threads.threads)):
            if exception_records(mf, mods, name, ti, quiet=True):
                print('\n--- the exception is on another thread:')
                show_thread(mf, mods, name, ti, names)
                break
        else:
            print('\nno exception record on any thread\'s stack (a freeze, not a crash?)')
    return 0


def map_names(path):
    """[(map package, times)] named in the dump, the most frequent first: maps ("/Game/Levels/...") as the
    engine passes them around while it opens one. 25 Dec: a crash while a new region was opening; no log
    said which, the dump named it five times."""
    found = {}
    # mapped, not read: a full dump is several GB
    with open(path, 'rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for m in re.finditer('/Game/Levels/'.encode('utf-16-le') + rb'(?:[\x21-\x7e]\x00)+', data, re.S):
            name = re.split(r'[.:?]', m[0].decode('utf-16-le'))[0]
            found[name] = found.get(name, 0) + 1
    return sorted(found.items(), key=lambda x: (-x[1], x[0]))


def thread_names(path):
    """{thread id: name} from the dump's ThreadNameListStream (Windows 10+; Unreal names its threads)."""
    out = {}
    try:
        with open(path, 'rb') as f:
            head = f.read(32)
            n, rva = struct.unpack_from('<II', head, 8)
            f.seek(rva)
            dirs = f.read(12 * n)
            for i in range(n):
                typ, _size, r = struct.unpack_from('<III', dirs, 12 * i)
                if typ != 24:
                    continue
                f.seek(r)
                cnt = struct.unpack('<I', f.read(4))[0]
                entries = f.read(12 * cnt)
                for k in range(cnt):
                    tid, nrva = struct.unpack_from('<IQ', entries, 12 * k)
                    f.seek(nrva)
                    ln = struct.unpack('<I', f.read(4))[0]
                    out[tid] = f.read(ln).decode('utf-16-le', 'replace')
    except (OSError, struct.error):
        pass
    return out


def exception_records(mf, mods, name, ti, quiet=False):
    """Exception records found on thread ti's stack: [(stack offset, text)]."""
    data = stack(mf, mf.threads.threads[ti])
    found = []
    for o in range(0, len(data) - 0x98, 4):
        code = struct.unpack_from('<I', data, o)[0]
        if code in CODES and struct.unpack_from('<I', data, o + 4)[0] <= 0x100 \
                and struct.unpack_from('<I', data, o + 0x18)[0] <= 15:
            addr = struct.unpack_from('<Q', data, o + 0x10)[0]
            params = [struct.unpack_from('<Q', data, o + 0x20 + 8 * i)[0] for i in range(2)]
            if where(mods, addr)[0] is None:
                continue                                    # not an address in a module: not a record
            found.append((o, record_text(mods, code, addr, params, None if quiet else name)
                          + f'  (record at stack +{o:#x})'))
    return found


def show_thread(mf, mods, name, ti, names):
    t = mf.threads.threads[ti]
    data = stack(mf, t)
    mod, off = where(mods, t.ContextObject.Rip)
    sc = syscall_number(mf, mods, t.ContextObject.Rip) if mod == 'ntdll.dll' else None
    label = names.get(t.ThreadId) or ('game thread' if ti == 0 else 'thread')
    print(f'\n{label} (thread {ti}, tid {t.ThreadId}): at {mod}+{off:#x}'
          + (f', system call {sc:#x}' if sc is not None else ''))
    recs = exception_records(mf, mods, name, ti)
    for _o, text in recs:
        print(text)
    fault_at = recs[0][0] if recs else None
    if fault_at is None:
        print('no exception record on this thread\'s stack')
    print('\nreturn addresses below the exception record (the call chain at the fault), oldest last:' if recs
          else '\nreturn addresses on the stack, newest first:')
    lua = shown = 0
    for o in range(fault_at or 0, len(data) - 8, 8):
        v = struct.unpack_from('<Q', data, o)[0]
        m, a = where(mods, v)
        if not m or a == 0:
            continue
        fn = name(a) if name and m == 'UE4SS.dll' else ''
        if fn.startswith('lua') or 'Lua' in fn:
            lua += 1
        if shown < 60:
            print(f'  +{o:05x} {m}+{a:#x} {fn}')
            shown += 1
    if name:
        print(f'\nLua-related UE4SS frames on that part of the stack: {lua}')
    return fault_at


if __name__ == '__main__':
    sys.exit(main())
