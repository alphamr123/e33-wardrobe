"""Small pure functions of the relocator (no game files, no retoc)."""
import io
import json
import os
import shutil
import struct
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import e33_relocate  # noqa: E402
import e33fixes  # noqa: E402


def main():
    fails = 0

    def check(name, cond, extra=''):
        nonlocal fails
        print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'   -> {extra}'))
        fails += (not cond)

    # FName number split, as the engine does it: up to 10 digits, no leading zero, below 2^31-1
    import e33legacy
    sn = e33legacy.split_number
    cases = {'T_Body_1': ('T_Body', 2), 'Face_0': ('Face', 1), 'T_04': ('T_04', 0), 'Body': ('Body', 0),
             'Groom_2147322598': ('Groom', 2147322599), 'Groom_2147483647': ('Groom_2147483647', 0),
             'Groom_12345678901': ('Groom_12345678901', 0), 'T_²': ('T_²', 0), 'T_': ('T_', 0)}
    got = {k: sn(k) for k in cases}
    check('split_number: ten-digit numbers below 2147483647 split; leading zeros, too big, non-ASCII digits do not',
          got == cases, {k: v for k, v in got.items() if v != cases[k]})

    # book ch 12: a new path was checked against this run's and the registry's paths, never the game's
    pkgs = ['/Game/Mods/OutfitFolder/T_Top', '/Game/Mods/OutfitFolder/SK_Top']
    first = e33legacy.plan_relocation(pkgs, 'Mod/opt')
    taken = {first[pkgs[0]].lower()}                         # as if the game had a package there
    again = e33legacy.plan_relocation(pkgs, 'Mod/opt', avoid=taken)
    check('plan_relocation: a path the game already has is not used (same length, still deterministic)',
          again[pkgs[0]].lower() not in taken and len(again[pkgs[0]]) == len(pkgs[0])
          and again[pkgs[1]] == first[pkgs[1]] and again == e33legacy.plan_relocation(pkgs, 'Mod/opt', avoid=taken),
          (first, again))

    # PC 2026-10-11: two mods by one author both ship /Game/chic_MyMod (a PrimaryAssetLabel)
    label = {'/Game/chic_MyMod': {'class': 'PrimaryAssetLabel', 'object': 'chic_MyMod'}}
    tex = {'/Game/Characters/Lune/Bikini/T_Shared': {'class': 'Texture2D', 'object': 'T_Shared'}}
    reg = [
        {'name': 'Mod A', 'shared': ['/game/chic_mymod', '/game/characters/lune/bikini/t_shared'],
         'slots': [{'variants': [{'classes': {**label, **tex}}]}]},
        {'name': 'Mod B', 'shared': ['/game/chic_mymod'], 'slots': [{'variants': [{'classes': dict(label)}]}]},
    ]
    check('a label asset in two mods\' shared paks is not a clash', e33_relocate.shared_clashes(reg) == {},
          e33_relocate.shared_clashes(reg))
    reg[1]['shared'].append('/game/characters/lune/bikini/t_shared')
    check('a texture in both still is', e33_relocate.shared_clashes(reg)
          == {'/game/characters/lune/bikini/t_shared': ['Mod A', 'Mod B']}, e33_relocate.shared_clashes(reg))
    # PC 2026-10-11: colour-only options (textures that replace the game's) showed no sizes: the
    # full texture read failed and nothing was recorded. The header alone still gives the size.
    tmp = tempfile.mkdtemp(prefix='e33units_')
    base = os.path.join(tmp, 'T_Colour')
    with open(base + '.uexp', 'wb') as f:          # platform data header only, no mips to follow
        f.write(struct.pack('<iiI', 2048, 1024, 0) + struct.pack('<i', 7) + b'PF_BC7\0' + b'\xff' * 8)
    entry, cands = {'object': 'T_Colour'}, []
    e33_relocate.texture_info(base, entry, cands)
    check('a texture the full read fails on still gets its size and format from the header',
          (entry.get('width'), entry.get('height'), entry.get('format')) == (2048, 1024, 'PF_BC7'), entry)
    check('  and the reason the full read failed is recorded', bool(entry.get('tex_error')), entry)
    shutil.rmtree(tmp, ignore_errors=True)
    # fixes.json applied to the wardrobe (Edit rows, hide, rules, disable)
    def v(vid, label):
        return {'id': vid, 'label': label, 'map': {'/Game/A/T_' + label: '/Game/ZWX/A/T_' + label},
                'classes': {'/Game/A/T_' + label: {'class': 'Texture2D', 'object': 'T_' + label, 'override': True}}}
    reg = [{'name': 'Herald', 'slots': [{'id': 'Herald/Potato', 'label': 'Herald: Potato', 'character': 'Lune',
                                          'variants': [v('Herald/Potato/A', 'Herald'), v('Herald/Potato/B', 'Ash'),
                                                       v('Herald/Potato/C', 'Cape')]}]},
           {'name': 'Other', 'slots': [{'id': 'Other/Main', 'label': 'Other: Main', 'variants': [v('Other/Main/A', 'On')]}]}]
    fx = {'version': 1, 'mods': {'herald': {           # mod names compare case-insensitively
        'rows': {'Herald/Potato': {'label': 'Herald coat'}},
        'new_rows': [{'id': 'Herald/+1', 'label': 'Herald extras', 'character': 'Lune'}],
        'options': {'Herald/Potato/B': {'hidden': True}, 'Herald/Potato/C': {'row': 'Herald/+1', 'label': 'Cape only'},
                    'Herald/Potato/A': {'label': 'Herald, full'}},
        'textures': {'Herald/Potato/A': {'/Game/Chars/MI_Body|Color_MAIN': '/Game/A/T_Herald'}},
        'materials': {'Herald/Potato/A': {'/Game/Chars/SK_Mesh|1': 'hide'}}},
        'Other': {'disabled': True}}}
    out = e33fixes.apply(reg, fx)
    sl = {s['id']: s for m in out for s in m['slots']}
    check('apply: a disabled mod is left out of the menu', [m['name'] for m in out] == ['Herald'], [m['name'] for m in out])
    check('  rows renamed, a new row with the moved option (renamed), a hidden option left out',
          sl['Herald/Potato']['label'] == 'Herald coat' and [x['label'] for x in sl['Herald/Potato']['variants']] == ['Herald, full']
          and [x['label'] for x in sl['Herald/+1']['variants']] == ['Cape only'] and sl['Herald/+1']['character'] == 'Lune', sl)
    check('  rules are attached to their variant with lower-case paths (parameter names keep their case)',
          sl['Herald/Potato']['variants'][0].get('fix') == {'tex': {'/game/chars/mi_body|Color_MAIN': '/Game/A/T_Herald'},
                                                          'mat': {'/game/chars/sk_mesh|1': 'hide'}}, sl['Herald/Potato']['variants'][0].get('fix'))
    check('  the registry itself is not changed', reg[0]['slots'][0]['label'] == 'Herald: Potato'
          and len(reg[0]['slots'][0]['variants']) == 3)
    tmp = tempfile.mkdtemp(prefix='e33units_')
    vpath = os.path.join(tmp, 'variants.lua')
    e33_relocate.write_variants_lua(vpath, out)
    try:
        from lupa import lua54
        L = lua54.LuaRuntime()
        data = L.execute(open(vpath, encoding='utf-8').read())
        rule = data[1].slots[1].variants[1].fix.mat['/game/chars/sk_mesh|1']
        check('variants.lua with rules loads in Lua and carries them', rule == 'hide' and data[1].slots[2].label == 'Herald extras', rule)
    except ImportError:
        print('SKIP variants.lua load check: lupa is not installed')
    shutil.rmtree(tmp, ignore_errors=True)
    # safety (audit 1.3.0): moves are all or nothing, an unreadable fixes.json is never wiped,
    # remove_bundle deletes only inside bundles\, names can't break variants.lua
    tmp = tempfile.mkdtemp(prefix='e33units_')
    src, dst, side = os.path.join(tmp, 'mods', 'M'), os.path.join(tmp, 'off', 'M'), os.path.join(tmp, 'off')
    os.makedirs(src)
    os.makedirs(dst)
    open(os.path.join(src, 'new.utoc'), 'w').close()
    open(os.path.join(dst, 'old.utoc'), 'w').close()
    real_rename, calls = os.rename, []

    def failing_rename(a_, b_):                     # the second rename (src -> dst) fails: a locked file
        calls.append((a_, b_))
        if len(calls) == 2:
            raise PermissionError('locked')
        return real_rename(a_, b_)
    os.rename = failing_rename
    try:
        e33fixes.move_dir(src, dst, aside=side)
        moved = True
    except OSError:
        moved = False
    finally:
        os.rename = real_rename
    check('move_dir: a failed move raises and leaves both folders as they were (old copy put back)',
          not moved and os.listdir(src) == ['new.utoc'] and os.listdir(dst) == ['old.utoc']
          and not [f for f in os.listdir(side) if f.startswith('.old-')], (os.listdir(src), os.listdir(dst), os.listdir(side)))
    e33fixes.move_dir(src, dst, aside=side)
    check('  a move that works replaces the old copy and leaves nothing aside', not os.path.exists(src)
          and os.listdir(dst) == ['new.utoc'] and not [f for f in os.listdir(side) if f.startswith('.old-')], os.listdir(side))
    lua = os.path.join(tmp, 'lua')
    os.makedirs(lua)
    with open(os.path.join(lua, 'fixes.json'), 'w', encoding='utf-8') as f:
        f.write('{"mods": {"A": {"disabled": true}')       # cut short
    try:
        with e33fixes.edit(lua) as data:
            data['mods']['B'] = {'disabled': True}
        refused = False
    except e33fixes.FixError:
        refused = True
    check('an unreadable fixes.json is not overwritten by an edit; a copy is kept',
          refused and open(os.path.join(lua, 'fixes.json'), encoding='utf-8').read().endswith('true}')
          and any(f.startswith('fixes.json.bad-') for f in os.listdir(lua)), os.listdir(lua))
    with open(os.path.join(lua, 'fixes.json'), 'w', encoding='utf-8') as f:
        json.dump({'version': 1, 'mods': {'A': {'bundles': [{'id': 'b1', 'utoc': 'x.utoc'},
                                                            {'id': 'b2', 'utoc': '../../evil/b2/x.utoc'}]}}}, f)
    open(os.path.join(lua, 'main.lua'), 'w').close()
    os.makedirs(os.path.join(tmp, 'evil', 'b2'))
    e33fixes.remove_bundle(lua, 'A', 'b1')
    e33fixes.remove_bundle(lua, 'A', 'b2')
    check('remove_bundle never deletes outside the bundles folder (the menu folder, ../)',
          os.path.isfile(os.path.join(lua, 'main.lua')) and os.path.isdir(os.path.join(tmp, 'evil', 'b2')), os.listdir(lua))
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        from lupa import lua54
        q = e33_relocate.lua_quote('a\rb\x01c"\\\n')
        check('lua_quote: control characters can\'t end the string', lua54.LuaRuntime().execute('return ' + q) == 'a\rb\x01c"\\\n', q)
    except ImportError:
        pass
    # zen headers: imported package names whose letter case differs from the real package (PC
    # 2026-10-16, Cheekier Chic: SK_Sciel_Chic_Skin vs the mod's SK_Sciel_Chic_skin)
    import e33utoc

    def batch(names, wide=()):
        strs = [n.encode('utf-16-le') if n in wide else n.encode('latin-1') for n in names]
        heads = b''.join(struct.pack('>H', (0x8000 if n in wide else 0) | len(n)) for n in names)
        return (struct.pack('<II', len(names), sum(map(len, strs))) + b'\0' * 8 + b'\x11' * 8 * len(names)
                + heads + b''.join(strs))

    def zen_header(own, imports, wide=(), ipn=None):
        """A UE5.4 zen package header: summary (own name = name map entry 0), name map, imported
        package names (a name batch, then an int32 FName number per name), 16 bytes of export map."""
        names = batch([own[0]])
        imp = batch([b for b, _n in imports], wide) + b''.join(struct.pack('<i', n) for _b, n in imports)
        ipn_off = 52 + len(names)
        size = ipn_off + len(imp) + 16
        summary = struct.pack('<IIII', 0, size, 0, own[1]) + b'\0' * 32 + struct.pack('<i', ipn if ipn is not None else ipn_off)
        return summary + names + imp + b'\xee' * 16

    imports = [('/Game/Sciel/SK_Sciel_Chic_Skin', 0), ('/Game/Bikini/MI_Body', 0), ('/Game/W/MI_Wide', 0),
               ('/Game/Mod/T_Skin', 3), ('/Game/Mod/SK_Foo', 3)]
    hdr = zen_header(('/Game/Mod/BP_Skin', 0), imports, wide={'/Game/W/MI_Wide'})
    real = {'/game/sciel/sk_sciel_chic_skin': '/Game/Sciel/SK_Sciel_Chic_skin', '/game/bikini/mi_body': '/Game/Bikini/MI_Body',
            '/game/w/mi_wide': '/Game/W/MI_wide',
            '/game/mod/t_skin': '/Game/Mod/T_skin', '/game/mod/t_skin_2': '/Game/Mod/T_Skin_2',   # T_Skin_2 is right as it is
            '/game/mod/sk_foo_2': '/Game/Mod/SK_foo_2'}
    new, ch = e33utoc.fix_import_case(hdr, real)
    got = [e33utoc.with_number(b, n) for _o, _s, _w, b, n in e33utoc.zen_imported_packages(new)]
    check('fix_import_case: the names that differ in case get the real spelling, numbers included',
          ch == [('/Game/Sciel/SK_Sciel_Chic_Skin', '/Game/Sciel/SK_Sciel_Chic_skin'), ('/Game/Mod/SK_Foo_2', '/Game/Mod/SK_foo_2')]
          and got[0] == '/Game/Sciel/SK_Sciel_Chic_skin' and got[4] == '/Game/Mod/SK_foo_2', (ch, got))
    check('  an import with an FName number is compared whole (T_Skin_2 is not respelled after T_skin)',
          got[3] == '/Game/Mod/T_Skin_2', got)
    check('  same length, only those two bytes changed (UTF-16 names are left alone)', len(new) == len(hdr)
          and sum(a != b for a, b in zip(new, hdr)) == 2, sum(a != b for a, b in zip(new, hdr)))
    check('  a name with no package of that spelling is not touched', e33utoc.fix_import_case(hdr, {})[1] == [])
    check('zen_package_name: the name the package gives itself, with its number',
          e33utoc.zen_package_name(hdr) == '/Game/Mod/BP_Skin'
          and e33utoc.zen_package_name(zen_header(('/Game/Mod/BP_Skin', 2), imports)) == '/Game/Mod/BP_Skin_1')

    ipn0 = struct.unpack_from('<i', hdr, 48)[0]

    def refused(buf):
        try:
            e33utoc.fix_import_case(buf, real)
            e33utoc.zen_package_name(buf)
            return False
        except e33utoc.UtocError:
            return True
        except Exception:                           # struct.error etc.: the relocator wouldn't skip it
            return False
    check('  not a zen package header, no imported names (offset out of range), or cut short: refused, '
          'never a struct.error (the relocator skips such chunks)',
          refused(b'\x00' * 40) and refused(zen_header(('/Game/Mod/BP_Skin', 0), imports, ipn=10 ** 6))
          and refused(hdr[:4] + struct.pack('<I', len(hdr) + 999) + hdr[8:])
          and refused(hdr[:ipn0] + struct.pack('<I', 1000) + hdr[ipn0 + 4:]),      # more names than bytes
          [refused(b'\x00' * 40), refused(zen_header(('/Game/Mod/BP_Skin', 0), imports, ipn=10 ** 6))])
    # 17 Oct audit: a UTF-16 name with a lone surrogate raised UnicodeDecodeError, and the whole
    # container's links went unread; it is read as it is, and the other names are still fixed
    lone = zen_header(('/Game/Mod/BP_Skin', 0), imports[:1] + [('/Game/W/MI_Wide', 0)], wide={'/Game/W/MI_Wide'})
    ws = lone.find('/Game/W/MI_Wide'.encode('utf-16-le'))
    lone = lone[:ws] + b'\x00\xd8' + lone[ws + 2:]                # first UTF-16 unit: an unpaired surrogate
    try:
        ch_lone = e33utoc.fix_import_case(lone, real)[1]
    except Exception as e:
        ch_lone = repr(e)
    check('  a UTF-16 name with an unpaired surrogate: no error, the other links are still fixed',
          ch_lone == [('/Game/Sciel/SK_Sciel_Chic_Skin', '/Game/Sciel/SK_Sciel_Chic_skin')], ch_lone)
    # C38 (audit-p2 3.1): the strings of a .utoc's directory index (UE FString: a negative length is
    # UTF-16) are read like the name batches: a lone surrogate in one file name must not make
    # read_utoc raise UnicodeDecodeError (callers expect UtocError) or lose the container's files
    from make_fake_library import tiny_utoc

    def wide_names(files, wide):
        """tiny_utoc(files) with each index string in `wide` ({plain: UTF-16 text}) stored as UTF-16."""
        u = tiny_utoc(files)
        grow = 0
        for plain, text in wide.items():
            old = struct.pack('<i', len(plain) + 1) + plain.encode('ascii') + b'\0'
            units = text.encode('utf-16-le', 'surrogatepass') + b'\0\0'
            new = struct.pack('<i', -(len(units) // 2)) + units
            assert u.count(old) == 1, plain
            u = u.replace(old, new)
            grow += len(new) - len(old)
        return u[:48] + struct.pack('<I', struct.unpack_from('<I', u, 48)[0] + grow) + u[52:]   # directory index size
    tmp38 = tempfile.mkdtemp(prefix='e33t38_')
    try:
        p38 = os.path.join(tmp38, 'Wide_P.utoc')
        open(p38, 'wb').write(wide_names(['Sandfall/Content/Mod/T_A.uasset', 'Sandfall/Content/Mod/T_B.uasset'],
                                         {'T_A.uasset': 'T_Caf\u00e9.uasset', 'T_B.uasset': 'T_B\ud800.uasset'}))
        try:
            got38 = sorted(e33utoc.read_utoc(p38)['files'])
        except Exception as e:
            got38 = repr(e)
    finally:
        shutil.rmtree(tmp38, ignore_errors=True)
    check('read_utoc: UTF-16 file names in the directory index, one with a lone surrogate: read, no error (C38)',
          got38 == ['Sandfall/Content/Mod/T_B\ud800.uasset', 'Sandfall/Content/Mod/T_Caf\u00e9.uasset'], ascii(got38))
    # the spellings the repair uses: the mod packages' own names only (PC 17 Oct audit: the game's
    # file index says Civil/Textures, its package is Civil/textures, and the mod links to the latter)
    names = e33_relocate.real_names([['/Game/A/SK_Body_skin', '/Game/B/MI_X'], ['/Game/B/mi_x', '/Game/C/T_Y']])
    check('real_names: the mod packages\' own names; a name spelled two ways is left out',
          names == {'/game/a/sk_body_skin': '/Game/A/SK_Body_skin', '/game/c/t_y': '/Game/C/T_Y'}, names)
    check('  needs_case_repair: only imports that differ in case from one of them',
          e33_relocate.needs_case_repair({'/Game/A/SK_Body_Skin', '/Game/C/T_Y', '/Game/Characters/Maelle/Civil/Textures/MI_Top'},
                                         names) == ['/Game/A/SK_Body_Skin'])
    # C9: a placeholder (/Engine/UnknownPackage) has more than one cause, and the notes must not claim
    # one they didn't check. The names a package imports in its shipped (zen) header, minus the ones
    # its converted header still names, are the links retoc lost. Lost name in neither the game nor the
    # mod: a real gap. Lost name that exists: retoc rejected the spelling or the object isn't there
    # (PC 11 Oct: all 11 Cheekier notes were case mismatches, not gaps). Unmatched: not checked.
    known = {'/game/a/t_known', '/game/mod/sk_mesh_skin'}
    classify = getattr(e33_relocate, 'classify_unresolved', None)
    kinds = classify(3, ['/Game/Keep/MI_Ok'] + ['/Engine/UnknownPackage'] * 3,
                     ['/Game/Keep/MI_Ok', '/Game/A/T_Known', '/Game/Gone/lambert1'], known) if classify else None
    check('unresolved imports split by cause: in neither / the package exists / not matched to a name',
          kinds == {'nowhere': 1, 'exists': 1, 'unchecked': 1}, kinds)
    check('  a link that differs from a mod package only in case counts as "the package exists"',
          bool(classify) and classify(1, ['/Engine/UnknownPackage'], ['/Game/Mod/SK_Mesh_Skin'], known)
          == {'nowhere': 0, 'exists': 1, 'unchecked': 0})
    check('  without the shipped import list nothing is claimed',
          bool(classify) and classify(2, [], None, known) == {'nowhere': 0, 'exists': 0, 'unchecked': 2})
    # ... and relocate_variant reports it that way (its --from-legacy path, with the steps that need
    # retoc stubbed): the report keeps 'unresolved' as {package: count} for the app, adds the split,
    # and the note, the --strict-imports refusal and the run's summary say which kind each link is
    tmpv = tempfile.mkdtemp(prefix='e33c9_')
    L = e33_relocate.e33legacy
    saved = (L.read_package_info, L.relocate_tree, e33_relocate.publish)
    try:
        leg = os.path.join(tmpv, 'legacy_in', 'Sandfall', 'Content', 'ModFolder')
        os.makedirs(leg)
        open(os.path.join(leg, 'BP_Skin.uasset'), 'wb').close()
        opt = os.path.join(tmpv, 'lib', 'Mod', 'Opt')
        os.makedirs(opt)
        utoc = os.path.join(opt, 'Opt_P.utoc')
        open(utoc, 'wb').close()
        L.read_package_info = lambda ua: {'main_class': 'BlueprintGeneratedClass', 'main_name': 'BP_Skin_C',
                                          'imported_packages': ['/Game/Keep/MI_Ok'] + ['/Engine/UnknownPackage'] * 3}
        L.relocate_tree = lambda src, dst, mapping: {'rewrites': 0, 'appended_names': 0}
        e33_relocate.publish = lambda retoc, legacy, work, out_dir, stem, log: os.path.join(out_dir, stem + '.utoc')

        def variant(strict):
            ctx = {'used': set(), 'game_pkgs': {'/game/a/t_known'}, 'game_version': None, 'skeletons': 'original',
                   'physics': 'mod', 'chunks': set(), 'stems': {}, 'strict_imports': strict, 'known': known,
                   'zen_imports': {os.path.normcase(utoc): {'/game/modfolder/bp_skin': [
                       '/Game/Keep/MI_Ok', '/Game/A/T_Known', '/Game/Gone/lambert1']}}}
            return e33_relocate.relocate_variant('retoc', None, os.path.join(tmpv, 'lib', 'Mod'), 'Opt',
                                                 tempfile.mkdtemp(dir=tmpv), os.path.join(tmpv, 'out'), 'Mod/Opt',
                                                 io.StringIO(), ctx, from_legacy=os.path.join(tmpv, 'legacy_in'))
        res, err = variant(False)
        res = res or {}
        notes = res.get('notes', [])
        nowhere = [n for n in notes if 'in neither the game nor this mod' in n]
        exists = [n for n in notes if 'although the package exists' in n]
        unchecked = [n for n in notes if 'was not checked' in n]
        check('  relocate_variant: the report keeps {package: count} and adds the split',
              err is None and res.get('unresolved') == {'/Game/ModFolder/BP_Skin': 3}
              and res.get('unresolved_kinds') == {'/Game/ModFolder/BP_Skin': {'nowhere': 1, 'exists': 1, 'unchecked': 1}},
              (err, res.get('unresolved'), res.get('unresolved_kinds')))
        check('  one note per kind, each with its own count; none says the game would load the link',
              len(nowhere) == 1 and 'BP_Skin (1): 1 reference' in nowhere[0]
              and len(exists) == 1 and 'BP_Skin (1): 1 reference' in exists[0]
              and len(unchecked) == 1 and 'BP_Skin (1): 1 reference' in unchecked[0]
              and not any('would load' in n or 'game loads' in n for n in notes), notes)
        res2, err2 = variant(True)
        check('  --strict-imports refuses with the counts of each kind',
              res2 is None and bool(err2) and '3 import(s) could not be resolved' in err2
              and '1 to assets in neither the game nor this mod' in err2
              and '1 to packages that exist' in err2 and '1 not checked' in err2, err2)
    except Exception as e:
        check('  relocate_variant runs with the stubs', False, repr(e))
    finally:
        L.read_package_info, L.relocate_tree, e33_relocate.publish = saved
        shutil.rmtree(tmpv, ignore_errors=True)
    summary = getattr(e33_relocate, 'unresolved_summary', None)
    line = summary({'a': {'unresolved': {'p': 1}, 'unresolved_kinds': {'p': {'nowhere': 1, 'exists': 0, 'unchecked': 0}}},
                    'b': {'unresolved': {'q': 2}, 'unresolved_kinds': {'q': {'nowhere': 0, 'exists': 2, 'unchecked': 0}}},
                    'c': {'unresolved': {'r': 1}},                     # an entry from before the split
                    'd': {}, 'e': {'error': 'x'}}) if summary else None
    check('  the run\'s last line counts each kind separately (an old entry without the split: not checked)',
          line == '; 1 with references to assets that exist nowhere, 1 with references to packages that exist '
                  'but retoc could not resolve, 1 with references not checked (see the notes above)'
          and summary({'d': {}}) == '', line)
    # C9 round 2 (review): the help text, case_scan's per-package lists, _main's inputs, paths whose
    # mount the code only guesses, more lost names than placeholders, and a third cause in the note
    import contextlib
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            e33_relocate.main(['--help'])
    except SystemExit:
        pass
    helptext = ' '.join(out.getvalue().split())
    at = helptext.find('--strict-imports refuse')
    check("--strict-imports help: no claim that such references are in neither the game nor the mod",
          at >= 0 and 'neither in the game nor in the mod' not in helptext
          and "couldn't resolve" in helptext[at:at + 300], helptext[at:at + 300])
    zen_a = zen_header(('/Game/Mod/MI_A', 0), [('/Game/T/T_One', 0)])
    zen_b = zen_header(('/Game/Mod/MI_B', 0), [('/Game/T/T_Two', 0), ('/Game/T/T_Three', 0)])

    def fake_unpack(cmd, log):                     # what retoc unpack-raw would write: two package chunks
        chunks = os.path.join(cmd[3], 'chunks')    # and a container header
        os.makedirs(chunks)
        for cid, data in (('aaaa00000000000000000001', zen_a), ('bbbb00000000000000000001', zen_b),
                          ('cccc00000000000000000006', b'container header')):
            with open(os.path.join(chunks, cid), 'wb') as f:
                f.write(data)
    saved_run, tmps = e33_relocate.run, tempfile.mkdtemp(prefix='e33c9scan_')
    e33_relocate.run = fake_unpack
    try:
        scan = e33_relocate.case_scan('retoc', os.path.join(tmps, 'X_P.utoc'), tmps, io.StringIO())
    except Exception as e:
        scan = repr(e)
    finally:
        e33_relocate.run = saved_run
        shutil.rmtree(tmps, ignore_errors=True)
    check("case_scan keeps each package's own imports (a container's packages are not merged)",
          isinstance(scan, tuple) and len(scan) == 3 and sorted(scan[0]) == ['/Game/Mod/MI_A', '/Game/Mod/MI_B']
          and scan[2] == {'/game/mod/mi_a': ['/Game/T/T_One'], '/game/mod/mi_b': ['/Game/T/T_Two', '/Game/T/T_Three']},
          scan)
    inputs, ckey = getattr(e33_relocate, 'unresolved_inputs', None), getattr(e33_relocate, 'container_key', None)
    cont = os.path.join(tempfile.gettempdir(), 'Lib', 'Mod', 'Opt', 'A_P.utoc')
    zen_in, known_in = inputs({cont: (['/Game/M/X'], set(), {'/game/m/x': ['/Game/G/Y']})}, {'/game/g/y'},
                              ['/Game/M/Z']) if inputs and ckey else (None, None)
    check("_main's inputs: each container's per-package lists, and the game's and the mod's packages as known",
          bool(ckey) and zen_in == {ckey(cont): {'/game/m/x': ['/Game/G/Y']}}
          and known_in == {'/game/g/y', '/game/m/x', '/game/m/z'}, (zen_in, known_in))
    check('  _main and relocate_variant find a container under one key, whatever the case and separators',
          bool(ckey) and (os.name != 'nt' or ckey(cont.upper().replace('\\', '/')) == ckey(cont)), cont)
    check('  a lost name on a path whose mount the code only guesses (a plugin) is not called "in neither"',
          bool(classify) and classify(1, ['/Engine/UnknownPackage'], ['/SomePlugin/Sub/X'], known)
          == {'nowhere': 0, 'exists': 0, 'unchecked': 1})
    check('  more lost names than placeholders, of both kinds: the overlap is not checked; of one kind: that kind',
          bool(classify) and classify(1, ['/Engine/UnknownPackage'], ['/Game/Gone/lambert1', '/Game/A/T_Known'], known)
          == {'nowhere': 0, 'exists': 0, 'unchecked': 1}
          and classify(2, ['/Engine/UnknownPackage'] * 2, ['/Game/Gone/l1', '/Game/Gone/l2', '/Game/Gone/l3'], known)
          == {'nowhere': 2, 'exists': 0, 'unchecked': 0})
    exists_text = dict(getattr(e33_relocate, 'UNRESOLVED_NOTES', ())).get('exists', '')
    counts = getattr(e33_relocate, 'unresolved_counts', lambda k: '')({'p': {'nowhere': 0, 'exists': 1, 'unchecked': 0}})
    check('  the "package exists" note and refusal also name a container left out of lookups',
          'left out of lookups' in exists_text and 'left out of lookups' in counts, (exists_text, counts))
    # C9 review r2: the file-index names _main gathers, for a container whose scan failed
    names_of = getattr(e33_relocate, 'index_names_of', None)

    def fake_index(u):
        if 'bad' in u:
            raise ValueError('unreadable container')
        return ['/Game/A/X', '/Game/A/Y'], set(), set(), {}
    check('index_names_of: the /Game packages of every readable container; an unreadable one is skipped',
          bool(names_of) and names_of(['good_P.utoc', 'bad_P.utoc'], read=fake_index) == ['/Game/A/X', '/Game/A/Y'])

    # C10: a bundle is case-repaired like the mod's own containers (its file can link to a game path the
    # mod overrides with a package spelled another way), and the composite gets the repaired copy
    repair_all, siblings_of = getattr(e33_relocate, 'repair_cases', None), getattr(e33_relocate, 'sibling_containers', None)
    lib_root = os.path.join(tempfile.gettempdir(), 'Lib', 'Mod')
    mod_u = os.path.join(lib_root, 'Opt', 'Mat_P.utoc')
    bun_u = os.path.join(tempfile.gettempdir(), 'menu', 'bundles', 'k', 'b1', 'Bk_t_P.utoc')
    scans10 = {mod_u: (['/Game/Materials/MI_blueCube'], set(), {}),
               bun_u: (['/Game/Environmen2/SM_BlueCube'], {'/Game/Materials/MI_BlueCube'}, {})}
    names10 = e33_relocate.real_names(s[0] for s in scans10.values())
    calls, fixed10, out10 = [], {}, io.StringIO()
    saved_rc = e33_relocate.repair_case

    def fake_repair(retoc, utoc, names, work, log):
        calls.append(utoc)
        return utoc + '.fixed', [('/Game/Materials/MI_BlueCube', '/Game/Materials/MI_blueCube')]
    e33_relocate.repair_case = fake_repair
    try:
        if repair_all:
            with contextlib.redirect_stdout(out10):
                repair_all('retoc', [mod_u, bun_u], scans10, names10, fixed10, 'work', io.StringIO(), lib_root)
    except Exception as e:
        calls.append(repr(e))
    finally:
        e33_relocate.repair_case = saved_rc
    check("C10: a bundle's link that differs in case from the mod's own package is repaired (and nothing else)",
          calls == [bun_u] and fixed10 == {os.path.normcase(bun_u): bun_u + '.fixed'}
          and 'fixed the letter case of 1 link(s) in bundle Bk_t_P.utoc' in out10.getvalue(),
          (calls, fixed10, out10.getvalue()))
    check('  the composite gets the repaired copy of a bundle, and of a repaired mod container',
          bool(siblings_of)
          and siblings_of([mod_u], [bun_u], {os.path.normcase(bun_u): bun_u + '.fixed'}) == [mod_u, bun_u + '.fixed']
          and siblings_of([mod_u], [bun_u], {os.path.normcase(mod_u): mod_u + '.fixed'}) == [mod_u + '.fixed', bun_u])
    # C10 review: the flat-then-case chain. A container whose file index was repaired first (flat) is
    # case-repaired from that copy, so both repairs are kept (all 11 of Cheekier Chic's were both)
    flat_u = os.path.join(lib_root, 'Opt', 'Flat_P.utoc')
    scans_f = {flat_u: (['/Game/Mod/BP_X'], {'/Game/Materials/MI_BlueCube'}, {})}
    calls_f, fixed_f = [], {os.path.normcase(flat_u): flat_u + '.flat'}

    def fake_repair_f(retoc, utoc, names, work, log):
        calls_f.append(utoc)
        return utoc + '.case', [('/Game/Materials/MI_BlueCube', '/Game/Materials/MI_blueCube')]
    e33_relocate.repair_case = fake_repair_f
    try:
        if repair_all:
            with contextlib.redirect_stdout(io.StringIO()):
                repair_all('retoc', [flat_u], scans_f, names10, fixed_f, 'work', io.StringIO(), lib_root)
    except Exception as e:
        calls_f.append(repr(e))
    finally:
        e33_relocate.repair_case = saved_rc
    check('  repair_cases starts from the flat-repaired copy, so both repairs are kept',
          calls_f == [flat_u + '.flat'] and fixed_f == {os.path.normcase(flat_u): flat_u + '.flat.case'}, (calls_f, fixed_f))

    # C11: a name the mod spells two ways is not case-repaired (one repaired copy of a container serves
    # both its option's conversion, where the option's own copy at 999 answers, and the shared pak, where
    # a tie among the siblings answers), but the run says so: once per mod in the console, in the notes
    # of an option that lost such a link, and in a --strict-imports refusal
    two_ways = getattr(e33_relocate, 'spelled_two_ways', None)
    tw = two_ways([['/Game/A/T_x', '/Game/B/MI_Y'], ['/Game/A/t_X', '/Game/B/MI_Y']]) if two_ways else None
    check('C11: spelled_two_ways lists each name the mod spells two ways, with its spellings',
          tw == {'/game/a/t_x': ['/Game/A/T_x', '/Game/A/t_X']}, tw)
    check('  real_names still leaves such a name out',
          '/game/a/t_x' not in e33_relocate.real_names([['/Game/A/T_x'], ['/Game/A/t_X']]))
    two_note = getattr(e33_relocate, 'two_way_note', None)
    line = two_note(tw) if two_note and tw else ''
    check('  the console note names both spellings and says such links are not case-repaired',
          '/Game/A/T_x' in line and '/Game/A/t_X' in line and 'not case-repaired' in line, line)
    check('  (review C11 polish 1) its reason is the shared pak, not "which copy it finds"',
          'shared pak' in line and 'which copy it finds' not in line, line)
    tmp11 = tempfile.mkdtemp(prefix='e33c11_')
    saved11 = (L.read_package_info, L.relocate_tree, e33_relocate.publish)
    try:
        leg11 = os.path.join(tmp11, 'legacy_in', 'Sandfall', 'Content', 'ModFolder')
        os.makedirs(leg11)
        open(os.path.join(leg11, 'SM_Two.uasset'), 'wb').close()
        opt11 = os.path.join(tmp11, 'lib', 'Mod', 'Opt')
        os.makedirs(opt11)
        utoc11 = os.path.join(opt11, 'Opt_P.utoc')
        open(utoc11, 'wb').close()
        L.read_package_info = lambda ua: {'main_class': 'StaticMesh', 'main_name': 'SM_Two',
                                          'imported_packages': ['/Engine/UnknownPackage']}
        L.relocate_tree = lambda src, dst, mapping: {'rewrites': 0, 'appended_names': 0}
        e33_relocate.publish = lambda retoc, legacy, work, out_dir, stem, log: os.path.join(out_dir, stem + '.utoc')
        ctx11 = {'used': set(), 'game_pkgs': set(), 'game_version': None, 'skeletons': 'original', 'physics': 'mod',
                 'chunks': set(), 'stems': {}, 'strict_imports': False, 'known': {'/game/a/t_twocube'},
                 'twice': {'/game/a/t_twocube': ['/Game/A/T_TwoCube', '/Game/A/T_twoCube']},
                 'zen_imports': {os.path.normcase(utoc11): {'/game/modfolder/sm_two': ['/Game/A/T_twoCube']}}}
        res11, err11 = e33_relocate.relocate_variant('retoc', None, os.path.join(tmp11, 'lib', 'Mod'), 'Opt',
                                                     tempfile.mkdtemp(dir=tmp11), os.path.join(tmp11, 'out'), 'Mod/Opt',
                                                     io.StringIO(), ctx11, from_legacy=os.path.join(tmp11, 'legacy_in'))
        notes11 = (res11 or {}).get('notes', [])
        check("  an option that lost a link to such a name says so in its notes (and so in relocate_report.json)",
              err11 is None and any('spells two ways' in n and '/Game/A/T_TwoCube' in n and '/Game/A/T_twoCube' in n
                                    and 'SM_Two (1)' in n for n in notes11), notes11)
        check("  (review C11 polish 1) the option note doesn't give the spelling as the loss's cause",
              any('spells two ways' in n and "doesn't case-repair" in n and 'because' not in n for n in notes11), notes11)
        ctx11s = dict(ctx11, used=set(), stems={}, strict_imports=True)
        res11s, err11s = e33_relocate.relocate_variant('retoc', None, os.path.join(tmp11, 'lib', 'Mod'), 'Opt',
                                                       tempfile.mkdtemp(dir=tmp11), os.path.join(tmp11, 'out'),
                                                       'Mod/Opt', io.StringIO(), ctx11s,
                                                       from_legacy=os.path.join(tmp11, 'legacy_in'))
        check('  (review C11 polish 2) a --strict-imports refusal names the two-way name too',
              res11s is None and bool(err11s) and 'spells two ways' in err11s and '/Game/A/T_TwoCube' in err11s
              and '/Game/A/T_twoCube' in err11s and 'exist' in err11s, err11s)
    except Exception as e:
        check('  relocate_variant runs with the stubs (C11)', False, repr(e))
    finally:
        L.read_package_info, L.relocate_tree, e33_relocate.publish = saved11
        shutil.rmtree(tmp11, ignore_errors=True)

    # C7: relocate_variant hands plan_relocation the game's package names (avoid=ctx['game_pkgs']), so a
    # relocated path is never one the game already has. Run one option twice with the same `used` state:
    # first with no game packages, then with a game that has exactly the path the first run chose. The
    # second run must pick another path (and the game's packages and the run's used set stay apart).
    tmp7 = tempfile.mkdtemp(prefix='e33c7_')
    saved7 = (L.read_package_info, L.relocate_tree, e33_relocate.publish)
    try:
        leg7 = os.path.join(tmp7, 'legacy_in', 'Sandfall', 'Content', 'ModFolder')
        os.makedirs(leg7)
        open(os.path.join(leg7, 'SM_Seven.uasset'), 'wb').close()
        os.makedirs(os.path.join(tmp7, 'lib', 'Mod', 'Opt'))
        L.read_package_info = lambda ua: {'main_class': 'StaticMesh', 'main_name': 'SM_Seven',
                                          'imported_packages': ['/Game/ModFolder/T_Seven']}
        L.relocate_tree = lambda src, dst, mapping: {'rewrites': 0, 'appended_names': 0}
        e33_relocate.publish = lambda retoc, legacy, work, out_dir, stem, log: os.path.join(out_dir, stem + '.utoc')

        def run7(game_pkgs):
            ctx7 = {'used': set(), 'game_pkgs': game_pkgs, 'game_version': None, 'skeletons': 'original',
                    'physics': 'mod', 'chunks': set(), 'stems': {}, 'strict_imports': False}
            res, err = e33_relocate.relocate_variant('retoc', None, os.path.join(tmp7, 'lib', 'Mod'), 'Opt',
                                                     tempfile.mkdtemp(dir=tmp7), os.path.join(tmp7, 'out'), 'Mod/Opt',
                                                     io.StringIO(), ctx7, from_legacy=os.path.join(tmp7, 'legacy_in'))
            return ((res or {}).get('map') or {}).get('/Game/ModFolder/SM_Seven'), err, ctx7
        first7, err7a, _c = run7(set())
        game7 = {first7.lower()} if first7 else set()
        second7, err7b, ctx7b = run7(set(game7))
        check("C7: relocate_variant avoids the game's packages: a path the game has is not chosen (same length)",
              err7a is None and err7b is None and bool(first7) and bool(second7) and second7 != first7
              and second7.lower() not in game7 and len(second7) == len(first7), (first7, second7, err7a, err7b))
        check("  and the game's package set is read only (the chosen path goes into `used`, not into it)",
              ctx7b['game_pkgs'] == game7 and second7 is not None and second7.lower() in ctx7b['used'],
              (ctx7b['game_pkgs'], ctx7b['used']))
    except Exception as e:
        check('  relocate_variant runs with the stubs (C7)', False, repr(e))
    finally:
        L.read_package_info, L.relocate_tree, e33_relocate.publish = saved7
        shutil.rmtree(tmp7, ignore_errors=True)
    # C7 review: game_packages, the source of avoid= and of C9's `known`. Lower-cased names from the game's
    # containers; the composite's own links (zz*) and an unreadable container are skipped.
    gp_dir = tempfile.mkdtemp(prefix='e33gp_')
    saved_pi = e33_relocate.e33utoc.packages_in
    try:
        for f in ('pakchunk0-Windows.utoc', 'pakchunk1-Windows.UTOC', 'ZZZ_variant_0_Opt_999_P.utoc',
                  'pakchunk2-Windows.utoc', 'pakchunk0-Windows.ucas', 'readme.txt'):
            open(os.path.join(gp_dir, f), 'wb').close()
        fake_pk = {'pakchunk0-windows.utoc': ['/Game/A/T_Body', '/Engine/X/M_Y'],
                   'pakchunk1-windows.utoc': ['/Game/B/SK_Mesh'], 'zzz_variant_0_opt_999_p.utoc': ['/Game/Mod/SM_Own']}

        def fake_packages_in(path):
            k = os.path.basename(path).lower()
            if k not in fake_pk:
                raise ValueError('encrypted')
            return fake_pk[k], {}
        e33_relocate.e33utoc.packages_in = fake_packages_in
        gp = e33_relocate.game_packages(gp_dir)
    except Exception as e:
        gp = repr(e)
    finally:
        e33_relocate.e33utoc.packages_in = saved_pi
        shutil.rmtree(gp_dir, ignore_errors=True)
    check("C7 review: game_packages lower-cases the game's names and skips zz* links and unreadable containers",
          gp == {'/game/a/t_body', '/engine/x/m_y', '/game/b/sk_mesh'}, gp)

    # C22a: the relocator's core promise (Ch 12, ledger 12-P8). New paths have the same length, so every
    # relocated file keeps its size: a header only has the old path's bytes replaced by the new path's,
    # export data (.uexp) and bulk data (.ubulk) come out byte for byte. Built on a synthetic UE5.4
    # package (unversioned summary, editor-only filtered, as retoc to-legacy writes them).
    def legacy_uasset(names, imports, export, serial_size):
        """names[0] is the package path. imports: (class_package, class_name, outer, object) name
        indexes; export: (class import index, object name index)."""
        def fs(s):
            b = s.encode('ascii') + b'\0'
            return struct.pack('<i', len(b)) + b

        def summary(v):
            return (struct.pack('<IiiiiIi', 0x9E2A83C1, -8, 864, 0, 0, 0, 0) + struct.pack('<i', v['total'])
                    + fs(names[0]) + struct.pack('<I', 0x80000000)
                    + struct.pack('<15i', len(names), v['name_off'], 0, 0, 0, 0, 1, v['export_off'], len(imports),
                                  v['import_off'], v['depends_off'], 0, 0, 0, 0)
                    + b'\0' * 16 + struct.pack('<i', 0) + (b'\0' * 10 + fs('')) * 2
                    + struct.pack('<Iiii', 0, 0, 0, 0)
                    + struct.pack('<iqii', v['depends_off'], v['total'] + serial_size, 0, 0)
                    + struct.pack('<iii', 0, 0, len(names)) + struct.pack('<qi', -1, 0))
        nm = b''.join(fs(n) + b'\0\0\0\0' for n in names)
        im = b''.join(struct.pack('<iiiiiiii', cp, 0, cn, 0, outer, obj, 0, 0) for cp, cn, outer, obj in imports)
        v = {'total': 0, 'name_off': 0, 'export_off': 0, 'import_off': 0, 'depends_off': 0}
        v['name_off'] = len(summary(v))
        v['import_off'] = v['name_off'] + len(nm)
        v['export_off'] = v['import_off'] + len(im)
        v['depends_off'] = v['export_off'] + 96
        v['total'] = v['depends_off'] + 4
        ex = bytearray(96)
        struct.pack_into('<iiiiii', ex, 0, export[0], 0, 0, 0, export[1], 0)
        struct.pack_into('<Iqq', ex, 24, 0x1, serial_size, v['total'])
        struct.pack_into('<i', ex, 68, 1)
        return summary(v) + nm + im + bytes(ex) + struct.pack('<i', 0)

    SM22, TX22 = '/Game/ModFolder/SM_Size', '/Game/ModFolder/T_Size'
    # the mesh imports the game's engine and the mod's own texture (relocated with it)
    sm22 = legacy_uasset([SM22, '/Script/CoreUObject', '/Script/Engine', 'Package', 'Class', 'StaticMesh', TX22,
                          'Texture2D', 'T_Size', 'SM_Size', 'None'],
                         [(1, 3, 0, 2), (1, 4, -1, 5), (1, 3, 0, 6), (2, 7, -3, 8)], (-2, 9), 1028)
    tx22 = legacy_uasset([TX22, '/Script/CoreUObject', '/Script/Engine', 'Package', 'Class', 'Texture2D', 'T_Size',
                          'None'], [(1, 3, 0, 2), (1, 4, -1, 5)], (-2, 6), 516)
    tag22 = b'\xc1\x83\x2a\x9e'
    files22 = {'SM_Size.uasset': sm22, 'SM_Size.uexp': bytes(range(256)) * 4 + tag22,
               'T_Size.uasset': tx22, 'T_Size.uexp': bytes(range(255, -1, -1)) * 2 + tag22,
               # bulk data is copied as it is, even where its bytes happen to spell a relocated path
               'T_Size.ubulk': b'\x10' * 64 + TX22.encode('ascii') + b'\x20' * 64}

    def tree22(top):
        d = os.path.join(top, 'Sandfall', 'Content', 'ModFolder')
        os.makedirs(d)
        for f, data in files22.items():
            open(os.path.join(d, f), 'wb').write(data)

    def same_length_problems(mapping, out_root):
        """What breaks the promise in out_root, the relocated copy of files22 ([] = nothing)."""
        bad = []
        for f, old in files22.items():
            stem, ext = f.split('.', 1)
            pkg = '/Game/ModFolder/' + stem
            dst = os.path.join(out_root, *L.package_to_rel(mapping.get(pkg, pkg)).split('/')) + '.' + ext
            if not os.path.isfile(dst):
                bad.append(f'{f}: no relocated copy')
                continue
            new = open(dst, 'rb').read()
            if len(new) != len(old):
                bad.append(f'{f}: {len(old)} -> {len(new)} bytes')
            elif ext != 'uasset':
                if new != old:
                    bad.append(f'{f}: {sum(a != b for a, b in zip(old, new))} byte(s) changed')
            else:
                # only the bytes of each old path change, and each becomes its new path
                spans, at = [], {}
                for o, n in mapping.items():
                    i = old.find(o.encode('ascii'))
                    while i >= 0:
                        spans.append((i, i + len(o)))
                        at[i] = n.encode('ascii')
                        i = old.find(o.encode('ascii'), i + 1)
                outside = [i for i in range(len(old)) if old[i] != new[i] and not any(a <= i < b for a, b in spans)]
                if outside:
                    bad.append(f'{f}: {len(outside)} byte(s) changed outside the paths, first at {outside[0]}')
                if not spans or any(new[i:i + len(n)] != n for i, n in at.items()):
                    bad.append(f'{f}: an old path was not replaced by its new path')
        return bad

    tmp22 = tempfile.mkdtemp(prefix='e33c22_')
    try:
        tree22(os.path.join(tmp22, 'src'))
        map22 = L.plan_relocation([SM22, TX22], 'Mod/Opt')
        rep22 = L.relocate_tree(os.path.join(tmp22, 'src'), os.path.join(tmp22, 'dst'), map22)
        bad22 = same_length_problems(map22, os.path.join(tmp22, 'dst'))
        check('C22a: relocate_tree keeps every file\'s size; headers change only in the relocated paths, '
              '.uexp and .ubulk byte for byte', not bad22 and rep22['appended_names'] == 0 and rep22['files'] == 5,
              (bad22, rep22))
        # export data that does spell a relocated path (a guard: no library mod's .uexp does) keeps its
        # size too: the bounded rewrite replaces the path, ASCII and UTF-16, and nothing else
        ux = b'\x01' * 16 + TX22.encode('ascii') + b'.T_Size\x00' + b'\x02' * 16 + TX22.encode('utf-16-le') + b'\x00\x00'
        ux2, n22 = L._replace_paths(ux, map22)
        want = ux.replace(TX22.encode('ascii'), map22[TX22].encode('ascii')).replace(
            TX22.encode('utf-16-le'), map22[TX22].encode('utf-16-le'))
        check('  export data that spells a relocated path keeps its size; only the path is rewritten',
              n22 == 2 and len(ux2) == len(ux) and ux2 == want, (n22, len(ux), len(ux2)))
        # the same through relocate_variant (the real read_package_info and relocate_tree; publish stubbed)
        saved22 = e33_relocate.publish
        e33_relocate.publish = lambda retoc, legacy, work, out_dir, stem, log: os.path.join(out_dir, stem + '.utoc')
        try:
            tree22(os.path.join(tmp22, 'legacy_in'))
            os.makedirs(os.path.join(tmp22, 'lib', 'Mod', 'Opt'))
            work22 = tempfile.mkdtemp(dir=tmp22)
            ctx22 = {'used': set(), 'game_pkgs': set(), 'game_version': None, 'skeletons': 'original',
                     'physics': 'mod', 'chunks': set(), 'stems': {}, 'strict_imports': False}
            res22, err22 = e33_relocate.relocate_variant('retoc', None, os.path.join(tmp22, 'lib', 'Mod'), 'Opt', work22,
                                                         os.path.join(tmp22, 'out'), 'Mod/Opt', io.StringIO(), ctx22,
                                                         from_legacy=os.path.join(tmp22, 'legacy_in'))
            vmap = (res22 or {}).get('map') or {}
            vbad = same_length_problems(vmap, os.path.join(work22, 'renamed')) if res22 else [err22]
        finally:
            e33_relocate.publish = saved22
        check('  the same through relocate_variant: the packed tree keeps every size, and .uexp/.ubulk bytes',
              err22 is None and sorted(vmap) == [SM22, TX22] and not vbad, (err22, sorted(vmap), vbad))
    except Exception as e:
        check('  the synthetic package relocates (C22a)', False, repr(e))
    finally:
        shutil.rmtree(tmp22, ignore_errors=True)
    # C26b: VERSION changes only at a release, so fix builds between releases print the release's
    # number (12-P7: a 1.3.1 case-repair run said 1.3.0). The header and --version also name the code
    # that ran: a fingerprint of the tools' sources, or in the app the one stamped in at build time.
    import re as _re26
    import e33common
    tools_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools')
    fp_of = getattr(e33common, 'code_fingerprint', None)
    fp_files = getattr(e33common, 'FINGERPRINT_FILES', ())
    tmp26 = tempfile.mkdtemp(prefix='e33c26_')
    try:
        fp = fp_of() if fp_of else None
        check('C26b: code_fingerprint is 12 lower-case hex digits and the same on a second call',
              bool(fp) and _re26.fullmatch(r'[0-9a-f]{12}', fp) is not None and fp_of() == fp, fp)
        check('  it covers the relocator and every tools module it imports',
              set(fp_files) == {'e33_relocate.py', 'e33legacy.py', 'e33utoc.py', 'e33common.py', 'e33fixes.py',
                                'e33tex.py', 'e33rules.py'}, fp_files)
        cp26 = os.path.join(tmp26, 'tools')
        os.makedirs(cp26)
        for f in fp_files:
            shutil.copy(os.path.join(tools_dir, f), cp26)
        open(os.path.join(cp26, 'unlisted.py'), 'wb').write(b'x = 1\n')
        same_copy = fp_of(cp26) if fp_of else None
        changed, crlf_ok = [], True
        for f in fp_files:
            p = os.path.join(cp26, f)
            orig = open(p, 'rb').read()
            try:
                open(p, 'wb').write(orig[:-1] + bytes([orig[-1] ^ 1]))
                if fp_of(cp26) == fp:
                    changed.append(f)
                open(p, 'wb').write(orig.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n'))
                crlf_ok = crlf_ok and fp_of(cp26) == fp
            finally:
                open(p, 'wb').write(orig)
        check('  a copy of the same files elsewhere (plus an unlisted file) has the same fingerprint', same_copy == fp,
              (same_copy, fp))
        check('  one changed byte in any listed file changes it', bool(fp_files) and not changed, changed)
        check('  CRLF line endings (a Windows git checkout) do not change it', bool(fp_files) and crlf_ok)
        # each file is framed by its name and length: the same bytes split differently between two
        # files (a line moved from the end of one to the start of the next) give another fingerprint
        moved = None
        if len(fp_files) >= 2:
            pa, pb = (os.path.join(cp26, f) for f in fp_files[:2])
            oa, ob = open(pa, 'rb').read(), open(pb, 'rb').read()
            body, _nl, last = oa.rstrip(b'\n').rpartition(b'\n')
            na, nb = body + b'\n', last + b'\n' + ob
            try:
                open(pa, 'wb').write(na)
                open(pb, 'wb').write(nb)
                moved = fp_of(cp26) if na + nb == oa + ob else 'not a move'
            finally:
                open(pa, 'wb').write(oa)
                open(pb, 'wb').write(ob)
        check('  (review r2) a line moved from one listed file to the next changes it (name and length framing)',
              moved is not None and moved != fp and moved != 'not a move', (moved, fp))
        if fp_files:
            os.remove(os.path.join(cp26, fp_files[-1]))
        check('  a missing file changes it (a partial copy shows)', bool(fp_files) and fp_of(cp26) != fp)

        def header26(frozen=None, meipass=None):
            p = os.path.join(tmp26, 'console.txt')
            if os.path.exists(p):
                os.remove(p)
            had = (hasattr(sys, 'frozen'), getattr(sys, 'frozen', None), hasattr(sys, '_MEIPASS'),
                   getattr(sys, '_MEIPASS', None))
            if frozen:
                sys.frozen, sys._MEIPASS = True, meipass
            tee = e33_relocate.ConsoleTee()
            try:
                tee.start(p, ['--mod', 'Some Mod'])
            finally:
                tee.stop()
                if frozen:
                    for name, (has, val) in (('frozen', had[:2]), ('_MEIPASS', had[2:])):
                        if has:
                            setattr(sys, name, val)
                        else:
                            delattr(sys, name)
            return open(p, encoding='utf-8').read()
        h26 = header26()
        check('  the console header: "e33_relocate.py <VERSION> (code <fingerprint>) <args>"',
              f'e33_relocate.py {e33common.VERSION} (code {fp}) --mod "Some Mod"' in h26, h26)
        mp = os.path.join(tmp26, 'meipass')
        os.makedirs(mp)
        open(os.path.join(mp, 'build_fingerprint.txt'), 'w', encoding='utf-8').write('abcdef123456\n')
        hf = header26(True, mp)
        check('  in the app (frozen): the fingerprint stamped in at build time',
              f'e33_relocate.py {e33common.VERSION} (code abcdef123456) --mod' in hf, hf)
        open(os.path.join(mp, 'build_fingerprint.txt'), 'w', encoding='utf-8').write('not a hash\n')
        hb = header26(True, mp)
        check('  (review r2) a stamp that is not a 12-digit hex fingerprint is not shown: "code unknown"',
              f'e33_relocate.py {e33common.VERSION} (app build, code unknown) --mod' in hb, hb)
        os.remove(os.path.join(mp, 'build_fingerprint.txt'))
        hn = header26(True, mp)
        check('  in an app without the stamp: "(app build, code unknown)", no claim the version is exact',
              f'e33_relocate.py {e33common.VERSION} (app build, code unknown) --mod' in hn, hn)
        out26 = io.StringIO()
        try:
            with contextlib.redirect_stdout(out26):
                e33_relocate._main(['--version'], None)
        except SystemExit:
            pass
        check('  --version names the code too', f'{e33common.VERSION} (code {fp})' in out26.getvalue(), out26.getvalue())
        # the app's build stamp: app/e33wardrobe.spec, run with stand-ins for PyInstaller's classes
        spec = os.path.join(os.path.dirname(tools_dir), 'app', 'e33wardrobe.spec')
        got = {}

        class _Rec:
            def __init__(self, *a, **k):
                got.setdefault(type(self).__name__, k)
        ns = {'SPECPATH': os.path.dirname(spec), 'workpath': os.path.join(tmp26, 'build'), '__file__': spec,
              'Analysis': type('Analysis', (_Rec,), {'binaries': [], 'datas': [], 'scripts': [], 'pure': []}),
              'PYZ': type('PYZ', (_Rec,), {}), 'EXE': type('EXE', (_Rec,), {}), 'COLLECT': type('COLLECT', (_Rec,), {})}
        try:
            exec(compile(open(spec, encoding='utf-8').read(), spec, 'exec'), ns)
            stamp = [s for s, d in got.get('Analysis', {}).get('datas', []) if os.path.basename(s) == 'build_fingerprint.txt'
                     and d == '.']
            stamped = open(stamp[0], encoding='utf-8').read().strip() if stamp else None
        except Exception as e:
            stamped = repr(e)
        check("  the app's build (e33wardrobe.spec) stamps the tools' fingerprint as build_fingerprint.txt",
              stamped == fp_of(tools_dir) if fp_of else False, stamped)
        # C40 (audit-p6b 3.4): the spec run on its own (no PyInstaller, so no workpath) wrote its stamp
        # to a new e33stamp_* folder in TEMP and left it there; now the folder goes when the process ends
        import subprocess
        drv = os.path.join(tmp26, 'run_spec.py')
        open(drv, 'w', encoding='utf-8').write(
            'import os, sys\n'
            'spec = sys.argv[1]\n'
            "ns = {'SPECPATH': os.path.dirname(spec), '__file__': spec}\n"
            "for n in ('Analysis', 'PYZ', 'EXE', 'COLLECT'):\n"
            "    ns[n] = type(n, (), {'__init__': lambda self, *a, **k: None, 'binaries': [], 'datas': [],\n"
            "                         'scripts': [], 'pure': []})\n"
            "if len(sys.argv) > 2:\n"
            "    ns['workpath'] = sys.argv[2]\n"
            "exec(compile(open(spec, encoding='utf-8').read(), spec, 'exec'), ns)\n"
            "print(ns['STAMP'])\n"
            "print(open(ns['STAMP'], encoding='utf-8').read().strip())\n")
        # the child gets a TEMP folder of its own (review r2 polish b): another run's e33stamp_* folder in the
        # shared TEMP can't make these checks fail, and the one the spec makes must be in this folder
        tmp40 = os.path.join(tmp26, 'temp40')
        os.makedirs(tmp40)
        env40 = dict(os.environ, TEMP=tmp40, TMP=tmp40, TMPDIR=tmp40)
        stamps = lambda: sorted(d for d in os.listdir(tmp40) if d.startswith('e33stamp_'))   # noqa: E731
        run40 = subprocess.run([sys.executable, '-I', drv, spec], capture_output=True, text=True, timeout=120, env=env40)
        out40 = run40.stdout.splitlines()
        work40 = os.path.dirname(os.path.dirname(out40[0])) if out40 else ''
        left40 = bool(work40) and os.path.exists(work40)
        check("  (C40) the spec run without PyInstaller's workpath: the stamp is written in an e33stamp_* folder in the "
              "child's TEMP, and the folder is gone when the process ends", run40.returncode == 0 and len(out40) == 2
              and out40[1] == fp_of(tools_dir) and os.path.basename(work40).startswith('e33stamp_')
              and os.path.normcase(os.path.dirname(work40)) == os.path.normcase(tmp40) and not left40 and not stamps(),
              (run40.returncode, out40, left40, stamps(), run40.stderr[-400:]))
        if left40:
            shutil.rmtree(work40, ignore_errors=True)
        # review r1 P3: with PyInstaller's workpath the stamp goes there, and nothing is removed at exit
        wp40 = os.path.join(tmp26, 'workpath40')
        os.makedirs(wp40)
        run40w = subprocess.run([sys.executable, '-I', drv, spec, wp40], capture_output=True, text=True, timeout=120,
                                env=env40)
        out40w = run40w.stdout.splitlines()
        new40 = stamps()
        check("  (C40) with PyInstaller's workpath: the stamp is written there, the folder is kept after the process "
              'ends, and no e33stamp_* folder is made', run40w.returncode == 0 and len(out40w) == 2
              and os.path.normcase(out40w[0]) == os.path.normcase(os.path.join(wp40, 'stamp', 'build_fingerprint.txt'))
              and out40w[1] == fp_of(tools_dir) and os.path.isfile(out40w[0]) and not new40,
              (run40w.returncode, out40w, sorted(new40), run40w.stderr[-400:]))
    except Exception as e:
        check('  the fingerprint checks run (C26b)', False, repr(e))
    finally:
        shutil.rmtree(tmp26, ignore_errors=True)
    # the Tools zip holds every module the relocator imports (1.2.0/1.2.1 shipped without e33tex.py)
    import re as _re
    tools = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools')
    need, todo = set(), ['e33_relocate']
    while todo:
        m = todo.pop()
        if m in need:
            continue
        need.add(m)
        src = open(os.path.join(tools, m + '.py'), encoding='utf-8').read()
        todo += [x for x in _re.findall(r'^\s*(?:import|from) (e33\w+)', src, _re.M) if x not in need]
    spec = __import__('importlib.util').util.spec_from_file_location(
        'build_release', os.path.join(os.path.dirname(tools), 'scripts', 'build_release.py'))
    br = __import__('importlib.util').util.module_from_spec(spec)
    spec.loader.exec_module(br)
    missing = sorted(m + '.py' for m in need if m + '.py' not in br.TOOL_FILES)
    check('the Tools zip lists every module the relocator imports', not missing, missing)
    # the zip ships a list of docs (the maintainer's notes stay out): every listed doc exists, every
    # tracked player doc is listed, and no shipped doc links to one left out
    docs = os.path.join(os.path.dirname(tools), 'docs')
    left_out = {'README.md', 'index.md', 'runbook.md'}
    on_disk = {f for f in os.listdir(docs) if f.endswith('.md')}
    gone = [f for f in br.DOC_FILES if f not in on_disk]
    unlisted = sorted(on_disk - set(br.DOC_FILES) - left_out)
    dead = sorted(f'{f} -> {t}' for f in br.DOC_FILES if f in on_disk
                  for t in _re.findall(r'\]\((?:\./)?([\w.-]+\.md)', open(os.path.join(docs, f), encoding='utf-8').read())
                  if t not in br.DOC_FILES)
    check('the Tools zip docs: all listed exist, none forgotten, no link to a doc left out',
          not gone and not unlisted and not dead, (gone, unlisted, dead))
    # C41: a file name with a lone UTF-16 surrogate (read_utoc keeps one since C38) must not stop the run
    # where it is written. relocate_console.txt and relocate_log.txt escape it (backslashreplace, as the
    # console does: safe_console); variants.lua writes it as Lua's \u{D800} (Lua reads "\ud800" as a
    # syntax error, which would lose the whole menu); the JSON files escape it already (ensure_ascii)
    odd = 'Mod/T_B\ud800'
    tmp41 = tempfile.mkdtemp(prefix='e33t41_')
    saved41 = sys.stdout, sys.stderr
    try:
        sys.stdout = sys.stderr = io.StringIO()          # stands in for the console
        tee41 = e33_relocate.ConsoleTee()
        try:
            tee41.start(os.path.join(tmp41, 'relocate_console.txt'), ['--mod', odd])
            print('package', odd)
            tee41.file_only('note ' + odd)
            con41 = 'ok'
        except Exception as e:
            con41 = repr(e)
        finally:
            tee41.stop()
            sys.stdout, sys.stderr = saved41
        raw_con = open(os.path.join(tmp41, 'relocate_console.txt'), 'rb').read()
        check('C41: relocate_console.txt: a name with a lone surrogate is written escaped (header, print, file_only), '
              'the run goes on', con41 == 'ok' and raw_con.count(b'Mod/T_B\\ud800') == 3, ascii((con41, raw_con[-200:])))
        rl41 = e33_relocate.RunLog()
        try:
            rl41.start(os.path.join(tmp41, 'relocate_log.txt'))
            rl41.write('> retoc unpack ' + odd + '\n')
            log41 = 'ok'
        except Exception as e:
            log41 = repr(e)
        finally:
            rl41.close()
        raw_log = open(os.path.join(tmp41, 'relocate_log.txt'), 'rb').read()
        check('  relocate_log.txt (the retoc commands) too', log41 == 'ok' and b'Mod/T_B\\ud800' in raw_log,
              ascii((log41, raw_log)))
        q41 = e33_relocate.lua_quote('a\ud800b"\\\n')
        check('  lua_quote: a lone surrogate as \\u{D800}, after the other escapes', q41 == '"a\\u{D800}b\\"\\\\\\n"',
              ascii(q41))
        vl41 = os.path.join(tmp41, 'variants.lua')
        try:
            e33_relocate.write_variants_lua(vl41, [{'name': 'Odd', 'slots': [{'id': odd, 'label': 'T_B\ud800', 'variants': [
                {'id': odd + '/v', 'label': 'v', 'map': {'/Game/A/T_B\ud800': '/Game/B/T_B\ud800'},
                 'classes': {}}]}]}])
            src41 = open(vl41, 'rb').read().decode('utf-8')          # a valid UTF-8 file
            var41 = 'ok'
        except Exception as e:
            src41, var41 = '', repr(e)
        check('  variants.lua: written as valid UTF-8, the name as \\u{D800}', var41 == 'ok' and src41.count('T_B\\u{D800}') == 6,
              ascii((var41, src41[-300:])))
        try:
            from lupa import lua54
            t41 = lua54.LuaRuntime(encoding=None).execute(src41)
            lua41 = t41[1][b'slots'][1][b'label'] == 'T_B\ud800'.encode('utf-8', 'surrogatepass')
        except ImportError:
            lua41 = None
        except Exception as e:
            lua41 = repr(e)
        if lua41 is not None:
            check("  ... and Lua reads it: the label's bytes are what Python's utf-8 'surrogatepass' gives",
                  lua41 is True, ascii(lua41))
        e33_relocate.write_json(os.path.join(tmp41, 'r.json'), {odd: 1})
        check('  relocate_report.json and the registry (write_json, json.dump): escaped, read back the same',
              json.load(open(os.path.join(tmp41, 'r.json'), encoding='utf-8')) == {odd: 1})
    finally:
        sys.stdout, sys.stderr = saved41
        shutil.rmtree(tmp41, ignore_errors=True)
    # FIX3 r2 (group D's open question 4): a piped run outside UTF-8 mode, in a code page without the
    # mod name's characters, must not crash printing it (e33common.safe_console escapes it). run_suites
    # starts the suites in UTF-8 mode, so the child gets cp1252 explicitly, on any runner.
    import subprocess
    if e33common.game_running(fresh=True):          # --remove refuses while the game runs (review P3)
        print('SKIP piped run outside UTF-8 mode: the game is running (--remove refuses)')
    else:
        tmpP = tempfile.mkdtemp(prefix='e33tpipe_')
        try:
            os.makedirs(os.path.join(tmpP, 'Paks'))
            os.makedirs(os.path.join(tmpP, 'lua'))
            open(os.path.join(tmpP, 'Paks', 'global.utoc'), 'wb').close()        # makes it a Paks folder
            envP = {k: v for k, v in os.environ.items() if k not in ('PYTHONUTF8', 'PYTHONIOENCODING')}
            envP.update(PYTHONUTF8='0', PYTHONIOENCODING='cp1252')
            runP = subprocess.run([sys.executable, os.path.join(tools, 'e33_relocate.py'), '--paks',
                                   os.path.join(tmpP, 'Paks'), '--lua-dir', os.path.join(tmpP, 'lua'),
                                   '--remove', 'Mod\u2192\u03a9'], capture_output=True, timeout=120, env=envP,
                                  stdin=subprocess.DEVNULL)
            outP = (runP.stdout + runP.stderr).decode('cp1252', 'replace')
        finally:
            shutil.rmtree(tmpP, ignore_errors=True)
        check('piped run outside UTF-8 mode (cp1252): --remove of a name it cannot show says "not in the wardrobe"',
              runP.returncode == 1 and '"Mod\\u2192\\u03a9" is not in the wardrobe' in outP
              and 'Traceback' not in outP, ascii((runP.returncode, outP[-400:])))
    # FIX3 r3 (review P2): fixes.json keeps names as UTF-8 (ensure_ascii=False). A lone surrogate in a mod
    # name is written as JSON's own \ud800 escape, so saving (--remove of a disabled mod, the app's fix
    # editor) doesn't stop on it, and it reads back the same
    tmpF = tempfile.mkdtemp(prefix='e33tfix_')
    try:
        try:
            e33fixes.save(tmpF, {'mods': {'M\ud800\u03a9': {'disabled': True}}})
            fxF = e33fixes.load(tmpF, strict=True).get('mods')
        except Exception as e:
            fxF = repr(e)
        rawF = open(e33fixes.fixes_path(tmpF), 'rb').read() if os.path.isfile(e33fixes.fixes_path(tmpF)) else b''
    finally:
        shutil.rmtree(tmpF, ignore_errors=True)
    check('fixes.json: a mod name with a lone surrogate is saved (as \\ud800) and read back; other names stay UTF-8',
          fxF == {'M\ud800\u03a9': {'disabled': True}} and b'"M\\ud800\xce\xa9"' in rawF, ascii((fxF, rawF[-120:])))
    menu_kept(check)
    print(f'\n{fails} failure(s)')
    return 1 if fails else 0


def menu_kept(check):
    """install_lua: a menu that isn't older than the template is never replaced unless told to."""
    import e33common
    state = getattr(e33common, 'menu_state', lambda t, d: 'no menu_state')
    tmp = tempfile.mkdtemp(prefix='e33menu_')
    here = lambda *p: os.path.join(tmp, *p)

    def put(d, version, body='', menu='-- menu\n'):
        shutil.rmtree(here(d), ignore_errors=True)
        os.makedirs(here(d, 'Scripts'))
        for f, t in (('main.lua', (f'local VERSION = "{version}"\n' if version else '') + body), ('menu.lua', menu)):
            if t is not None:
                with open(here(d, 'Scripts', f), 'w', encoding='utf-8', newline='\n') as h:
                    h.write(t)

    def files(d):
        return {f: open(here(d, 'Scripts', f), 'rb').read() for f in ('main.lua', 'menu.lua') if os.path.isfile(here(d, 'Scripts', f))}

    def install(**k):
        try:
            return e33_relocate.install_lua(here('app'), here('game'), **k)
        except TypeError:
            return 'no replace argument'
    try:
        put('app', '1.4.0', '-- the app\'s\n', '-- the app\'s menu\n')
        open(here('app', 'enabled.txt'), 'w').close()
        # what is installed, the state, replaced?
        for name, args, want, replaced in (
                ('an older version', ('1.3.1', '-- old\n'), 'older', True),
                ('1.10.0 (newer than 1.4.0, though it sorts before it as text)', ('1.10.0',), 'newer', False),
                ('1.4 with other text (the same version as 1.4.0)', ('1.4', '-- x\n'), 'other', False),
                ('a newer version', ('1.4.1', '-- new\n'), 'newer', False),
                ('a newer version whose menu.lua is gone', ('1.4.1', '', None), 'newer', False),
                ('the same version, main.lua changed', ('1.4.0', '-- a fix\n', '-- the app\'s menu\n'), 'other', False),
                ('the same version, only menu.lua changed', ('1.4.0', '-- the app\'s\n', '-- a fix\n'), 'other', False),
                ('the same version, menu.lua gone', ('1.4.0', '-- the app\'s\n', None), 'incomplete', True),
                ('a main.lua from before versions', (None, '-- very old\n'), 'older', True)):
            put('game', *args)
            was, st, n = files('game'), state(here('app'), here('game')), install()
            now = files('game')
            check(f'menu installed: {name}: {want}, ' + ('replaced' if replaced else 'kept, nothing written'),
                  st == want and (now == files('app') if replaced else now == was and n == 0
                                  and sorted(os.listdir(here('game'))) == ['Scripts']), (st, n, now))
        put('game', '1.4.1', '-- new\n')
        install(replace=True)
        check('  replace=True (the player said yes) puts the app\'s in', files('game') == files('app'), files('game'))
        check('  then it is the same', state(here('app'), here('game')) == 'same', state(here('app'), here('game')))
        with open(here('game', 'Scripts', 'main.lua'), 'wb') as h:
            h.write(files('app')['main.lua'].replace(b'\n', b'\r\n'))
        check('  also with CRLF line ends', state(here('app'), here('game')) == 'same', state(here('app'), here('game')))
        shutil.rmtree(here('game'))
        check('no menu: missing, and it is installed', state(here('app'), here('game')) == 'missing'
              and install() == 3 and files('game') == files('app'), files('game') if os.path.isdir(here('game')) else None)
        # a copy that stops half way (the game or an editor holds a file): the next run finishes it
        for stuck in ('menu.lua', 'main.lua'):
            put('game', '1.3.1', '-- old\n', '-- old menu\n')
            real = os.replace, os.remove

            def held(path, *a):
                if str(path).endswith(stuck) or a and str(a[0]).endswith(stuck):
                    raise PermissionError(13, 'in use', path)
                return real[0](path, *a) if a else real[1](path)
            os.replace = os.remove = held
            try:
                install()
                stopped = False
            except OSError:
                stopped = True
            finally:
                os.replace, os.remove = real
            half, left = files('game'), [f for f in os.listdir(here('game', 'Scripts')) if f.endswith('.new')]
            install()
            check(f'  {stuck} in use while updating: an error, no file lost, and the next run finishes the update',
                  stopped and len(half) == 2 and not left and files('game') == files('app')
                  and sorted(os.listdir(here('game', 'Scripts'))) == ['main.lua', 'menu.lua'], (stopped, left, half, files('game')))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
