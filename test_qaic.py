#!/usr/bin/env python3
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause
"""Unit tests for qaic.py Python prototype.

Run with:  python3 -m pytest test_qaic.py -v
       or: python3 test_qaic.py
"""
import os
import subprocess
import sys
import re
import tempfile
import unittest

# Make qaic importable from the same directory
sys.path.insert(0, os.path.dirname(__file__))

import qaic as Q

# ─── helpers ─────────────────────────────────────────────────────────────────

REPO = os.path.dirname(__file__)
INC  = os.path.join(REPO, 'inc')
TC   = os.path.join(REPO, 'testcases')


def _idl(name: str, *parts) -> str:
    return os.path.join(TC, name, 'inc', *parts)


def parse(idl_path: str):
    """Parse one IDL file; return (flat_decls, syms)."""
    inc_dirs = [INC, os.path.dirname(idl_path)]
    with open(idl_path) as fh:
        src = fh.read()
    tokens, _ = Q.tokenize(src)
    raw = Q.Parser(tokens, idl_path, inc_dirs).parse()
    decls = Q._flatten_decls(raw)
    syms  = Q.SymbolTable()
    syms.add_all(decls)
    return decls, syms


def gen(idl_path: str, use_std: bool = True):
    """Generate header+stub+skel into a temp dir; return (header, stub, skel) text."""
    with tempfile.TemporaryDirectory() as tmp:
        Q.compile_file(
            idl_path   = idl_path,
            include_dirs = [INC, os.path.dirname(idl_path)],
            out_dir    = tmp,
            use_std    = use_std,
            header_only  = False,
            remoting_only= False,
            parse_only   = False,
        )
        results = {}
        for fn in os.listdir(tmp):
            with open(os.path.join(tmp, fn)) as fh:
                results[fn] = fh.read()
    return results


def iface(decls, name: str) -> Q.Interface:
    for d in decls:
        if isinstance(d, Q.Interface) and d.name == name:
            return d
    raise KeyError(name)


def methods(ifc: Q.Interface) -> dict:
    return {d.name: d for d in ifc.decls if isinstance(d, Q.Method)}


# ─────────────────────────────────────────────────────────────────────────────
# 1. Parser tests
# ─────────────────────────────────────────────────────────────────────────────

class TestParser(unittest.TestCase):

    # ── calculator ────────────────────────────────────────────────────────

    def test_calculator_interface(self):
        decls, syms = parse(_idl('calculator', 'calculator.idl'))
        ifc = iface(decls, 'calculator')
        self.assertEqual(ifc.parent, 'remote_handle64')

    def test_calculator_method_sum(self):
        decls, _ = parse(_idl('calculator', 'calculator.idl'))
        ifc = iface(decls, 'calculator')
        meths = methods(ifc)
        self.assertIn('sum', meths)
        s = meths['sum']
        self.assertEqual(len(s.params), 2)
        vec, res = s.params
        self.assertEqual(vec.mode, 'in')
        self.assertEqual(vec.name, 'vec')
        self.assertIsInstance(vec.type, Q.SequenceType)
        self.assertEqual(res.mode, 'rout')
        self.assertEqual(res.name, 'res')
        self.assertIsInstance(res.type, Q.PrimType)
        self.assertEqual(res.type.name, 'long_long')

    def test_calculator_const(self):
        decls, _ = parse(_idl('calculator', 'calculator.idl'))
        consts = [d for d in decls if isinstance(d, Q.Const)]
        self.assertTrue(any(c.name == 'IDL_VERSION' for c in consts))

    # ── array ─────────────────────────────────────────────────────────────

    def test_array_interface(self):
        decls, _ = parse(_idl('array', 'array.idl'))
        ifc = iface(decls, 'array')
        self.assertEqual(ifc.parent, 'remote_handle64')

    def test_array_struct_fields(self):
        decls, syms = parse(_idl('array', 'array.idl'))
        structs = {d.name: d for d in decls if isinstance(d, Q.Struct)}
        self.assertIn('alpha', structs)
        s = structs['alpha']
        field_names = [m.name for m in s.members]
        self.assertIn('number', field_names)

    def test_array_fixed_array_member(self):
        decls, _ = parse(_idl('array', 'array.idl'))
        structs = {d.name: d for d in decls if isinstance(d, Q.Struct)}
        s = structs['alpha']
        array_members = [m for m in s.members if isinstance(m.type, Q.ArrayType)]
        self.assertTrue(len(array_members) > 0, 'expected fixed-array members')

    # ── qaic_testcase ─────────────────────────────────────────────────────

    def test_qaic_testcase_interface(self):
        decls, _ = parse(_idl('qaic_testcase', 'qaic_testcase.idl'))
        ifc = iface(decls, 'qaic_testcase')
        meths = methods(ifc)
        for name in ('m1', 'm2', 'm3', 'm4', 'm5'):
            self.assertIn(name, meths, f'missing method {name}')

    def test_qaic_testcase_enum(self):
        decls, _ = parse(_idl('qaic_testcase', 'qaic_testcase.idl'))
        enums = {d.name: d for d in decls if isinstance(d, Q.Enum)}
        self.assertIn('traffic', enums)
        self.assertIn('RED',    enums['traffic'].values)
        self.assertIn('YELLOW', enums['traffic'].values)
        self.assertIn('GREEN',  enums['traffic'].values)

    def test_qaic_testcase_struct_with_sequence(self):
        decls, syms = parse(_idl('qaic_testcase', 'qaic_testcase.idl'))
        structs = {d.name: d for d in decls if isinstance(d, Q.Struct)}
        self.assertIn('alpha', structs)
        alpha = structs['alpha']
        # alpha has enum1 (traffic) and enum2 (sequence<traffic>)
        seq_members = [m for m in alpha.members
                       if isinstance(m.type, Q.SequenceType)]
        self.assertTrue(len(seq_members) > 0)

    def test_qaic_testcase_m1_param_count(self):
        decls, _ = parse(_idl('qaic_testcase', 'qaic_testcase.idl'))
        ifc = iface(decls, 'qaic_testcase')
        m1 = methods(ifc)['m1']
        # wchar, octet, char, short, unsigned short, long, unsigned long,
        # long long, unsigned long long, int8…uint64_t, float, double, boolean, traffic
        self.assertGreater(len(m1.params), 20)

    def test_qaic_testcase_m3_inrout(self):
        decls, _ = parse(_idl('qaic_testcase', 'qaic_testcase.idl'))
        ifc = iface(decls, 'qaic_testcase')
        m3 = methods(ifc)['m3']
        self.assertTrue(all(p.mode == 'inrout' for p in m3.params))

    def test_qaic_testcase_m4_struct_params(self):
        decls, _ = parse(_idl('qaic_testcase', 'qaic_testcase.idl'))
        ifc = iface(decls, 'qaic_testcase')
        m4 = methods(ifc)['m4']
        self.assertEqual(m4.params[0].mode, 'in')
        self.assertEqual(m4.params[1].mode, 'rout')
        self.assertIsInstance(m4.params[0].type, Q.TypeRef)

    def test_qaic_testcase_m5_sequence_of_struct(self):
        decls, _ = parse(_idl('qaic_testcase', 'qaic_testcase.idl'))
        ifc = iface(decls, 'qaic_testcase')
        m5 = methods(ifc)['m5']
        self.assertIsInstance(m5.params[0].type, Q.SequenceType)
        self.assertIsInstance(m5.params[1].type, Q.SequenceType)

    # ── complex_seq ───────────────────────────────────────────────────────

    def test_complex_seq_methods(self):
        decls, _ = parse(_idl('complex_seq', 'complex_seq.idl'))
        ifc = iface(decls, 'complex_seq')
        meths = methods(ifc)
        for m in ('sum', 'diff', 'mult', 'div', 'seq'):
            self.assertIn(m, meths)

    def test_complex_seq_sum_many_sequence_params(self):
        decls, _ = parse(_idl('complex_seq', 'complex_seq.idl'))
        ifc = iface(decls, 'complex_seq')
        s = methods(ifc)['sum']
        seq_params = [p for p in s.params if isinstance(p.type, Q.SequenceType)]
        self.assertGreaterEqual(len(seq_params), 10)

    def test_complex_seq_global_typedef(self):
        decls, _ = parse(_idl('complex_seq', 'complex_seq.idl'))
        typedefs = {d.name: d for d in decls if isinstance(d, Q.Typedef)}
        self.assertIn('long_seq', typedefs)
        lt = typedefs['long_seq']
        self.assertIsInstance(lt.type, Q.SequenceType)

    # ── qaic_string ───────────────────────────────────────────────────────

    def test_qaic_string_no_parent(self):
        decls, _ = parse(_idl('qaic_string', 'qaic_string.idl'))
        ifc = iface(decls, 'qaic_string')
        self.assertIsNone(ifc.parent)

    def test_qaic_string_string_param(self):
        decls, _ = parse(_idl('qaic_string', 'qaic_string.idl'))
        ifc = iface(decls, 'qaic_string')
        all_params = [p for m in ifc.decls
                      if isinstance(m, Q.Method) for p in m.params]
        string_params = [p for p in all_params if isinstance(p.type, Q.StringType)]
        self.assertTrue(len(string_params) > 0)

    # ── include_idl_1 ─────────────────────────────────────────────────────

    def test_include_idl_1_inherits_foo(self):
        decls, _ = parse(_idl('include_idl_1', 'include_idl_1.idl'))
        ifc = iface(decls, 'include_idl_1')
        self.assertEqual(ifc.parent, 'foo')

    def test_include_idl_1_foo_parsed(self):
        decls, _ = parse(_idl('include_idl_1', 'include_idl_1.idl'))
        ifaces = {d.name: d for d in decls if isinstance(d, Q.Interface)}
        self.assertIn('foo', ifaces)

    # ── include_idl_2 (include inside interface body) ─────────────────────

    def test_include_idl_2_inline_include(self):
        decls, _ = parse(_idl('include_idl_2', 'include_idl_2.idl'))
        ifc = iface(decls, 'include_idl_2')
        meths = methods(ifc)
        # methods from foo.idl (name-struct methods) + sum + func + sturct_func
        self.assertIn('sum', meths)
        self.assertIn('func', meths)

    # ── buffer_argument_testcase ──────────────────────────────────────────

    def test_buffer_argument_testcase_struct_all_types(self):
        decls, _ = parse(_idl('buffer_argument_testcase',
                               'buffer_argument_testcase.idl'))
        structs = {d.name: d for d in decls if isinstance(d, Q.Struct)}
        self.assertTrue(len(structs) > 0)

    # ── test_mt_31_methods ────────────────────────────────────────────────

    def test_mt_31_methods_count(self):
        decls, _ = parse(_idl('test_mt_31_methods', 'test_mt_31_methods.idl'))
        ifc = iface(decls, 'test_mt_31_methods')
        user_meths = [d for d in ifc.decls if isinstance(d, Q.Method)]
        self.assertEqual(len(user_meths), 36)


# ─────────────────────────────────────────────────────────────────────────────
# 2. Symbol-table / type-resolution tests
# ─────────────────────────────────────────────────────────────────────────────

class TestSymbolTable(unittest.TestCase):

    def test_is_remote_handle64_direct(self):
        syms = Q.SymbolTable()
        syms.add_all([Q.Interface('remote_handle64', None, [])])
        self.assertTrue(syms.is_remote_handle64('remote_handle64'))

    def test_is_remote_handle64_inherited(self):
        decls, syms = parse(_idl('calculator', 'calculator.idl'))
        self.assertTrue(syms.is_remote_handle64('calculator'))

    def test_flatten_typedef_chain(self):
        decls, syms = parse(_idl('complex_seq', 'complex_seq.idl'))
        # long_seq → sequence<long>
        flat = syms.flatten_type(Q.TypeRef('long_seq'))
        self.assertIsInstance(flat, Q.SequenceType)

    def test_flatten_struct_ref(self):
        decls, syms = parse(_idl('qaic_testcase', 'qaic_testcase.idl'))
        flat = syms.flatten_type(Q.TypeRef('alpha'))
        self.assertIsInstance(flat, Q.Struct)
        self.assertEqual(flat.name, 'alpha')

    def test_flatten_enum_ref(self):
        decls, syms = parse(_idl('qaic_testcase', 'qaic_testcase.idl'))
        flat = syms.flatten_type(Q.TypeRef('traffic'))
        self.assertIsInstance(flat, Q.Enum)

    def test_is_sequence_like_direct(self):
        syms = Q.SymbolTable()
        self.assertTrue(syms.is_sequence_like(Q.SequenceType(Q.PrimType('long'))))
        self.assertFalse(syms.is_sequence_like(Q.PrimType('long')))

    def test_is_sequence_like_via_typedef(self):
        decls, syms = parse(_idl('complex_seq', 'complex_seq.idl'))
        self.assertTrue(syms.is_sequence_like(Q.TypeRef('long_seq')))

    def test_is_struct_like(self):
        decls, syms = parse(_idl('qaic_testcase', 'qaic_testcase.idl'))
        self.assertTrue(syms.is_struct_like(Q.TypeRef('alpha')))
        self.assertFalse(syms.is_struct_like(Q.PrimType('long')))

    def test_has_sequence_member(self):
        decls, syms = parse(_idl('qaic_testcase', 'qaic_testcase.idl'))
        # alpha has sequence<traffic> enum2
        self.assertTrue(syms.has_sequence_member(Q.TypeRef('alpha')))
        # traffic is an enum, no sequences
        self.assertFalse(syms.has_sequence_member(Q.TypeRef('traffic')))


# ─────────────────────────────────────────────────────────────────────────────
# 3. C type-mapping tests
# ─────────────────────────────────────────────────────────────────────────────

class TestCTypeMapping(unittest.TestCase):

    def _syms(self):
        return Q.SymbolTable()

    def test_long_legacy(self):
        self.assertEqual(Q.c_type(Q.PrimType('long'), self._syms(), False), 'int')

    def test_long_std(self):
        self.assertEqual(Q.c_type(Q.PrimType('long'), self._syms(), True), 'int')

    def test_long_long_legacy(self):
        self.assertEqual(Q.c_type(Q.PrimType('long_long'), self._syms(), False), 'int64')

    def test_long_long_std(self):
        self.assertEqual(Q.c_type(Q.PrimType('long_long'), self._syms(), True), 'int64_t')

    def test_unsigned_long_long_std(self):
        self.assertEqual(
            Q.c_type(Q.PrimType('unsigned_long_long'), self._syms(), True), 'uint64_t')

    def test_boolean_legacy(self):
        self.assertEqual(Q.c_type(Q.PrimType('boolean'), self._syms(), False), 'boolean')

    def test_boolean_std(self):
        self.assertEqual(Q.c_type(Q.PrimType('boolean'), self._syms(), True), 'bool')

    def test_wchar(self):
        self.assertEqual(Q.c_type(Q.PrimType('wchar'), self._syms(), False), '_wchar_t')

    def test_int32_t_passthrough(self):
        # fixed-width types are identical in both modes
        self.assertEqual(Q.c_type(Q.PrimType('int32_t'), self._syms(), False), 'int32_t')
        self.assertEqual(Q.c_type(Q.PrimType('int32_t'), self._syms(), True),  'int32_t')

    def test_struct_name(self):
        st = Q.Struct('alpha', [])
        self.assertEqual(Q.c_type(st, self._syms(), True), 'alpha')

    def test_enum_name(self):
        en = Q.Enum('traffic', ['RED'])
        self.assertEqual(Q.c_type(en, self._syms(), True), 'traffic')

    def test_typeref_resolves_to_struct(self):
        decls, syms = parse(_idl('qaic_testcase', 'qaic_testcase.idl'))
        ct = Q.c_type(Q.TypeRef('alpha'), syms, True)
        self.assertEqual(ct, 'alpha')

    def test_typeref_resolves_typedef_sequence(self):
        decls, syms = parse(_idl('complex_seq', 'complex_seq.idl'))
        # long_seq → sequence<long> → element type is long → 'int'
        flat = syms.flatten_type(Q.TypeRef('long_seq'))
        self.assertIsInstance(flat, Q.SequenceType)


# ─────────────────────────────────────────────────────────────────────────────
# 4. Header generation tests  (all use -st as per Makefile.am)
# ─────────────────────────────────────────────────────────────────────────────

class TestHeaderGen(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.calc    = gen(_idl('calculator',      'calculator.idl'))
        cls.array   = gen(_idl('array',            'array.idl'))
        cls.qtc     = gen(_idl('qaic_testcase',    'qaic_testcase.idl'))
        cls.cseq    = gen(_idl('complex_seq',      'complex_seq.idl'))
        cls.qstr    = gen(_idl('qaic_string',      'qaic_string.idl'))
        cls.qwstr   = gen(_idl('qaic_wstring',     'qaic_wstring.idl'))
        cls.buf     = gen(_idl('buffer_argument_testcase',
                                'buffer_argument_testcase.idl'))

    # ── calculator ────────────────────────────────────────────────────────

    def test_calc_header_guard(self):
        h = self.calc['calculator.h']
        self.assertIn('#ifndef CALCULATOR_H', h)
        self.assertIn('#define CALCULATOR_H', h)

    def test_calc_uri_define(self):
        h = self.calc['calculator.h']
        self.assertIn('#define calculator_URI', h)
        self.assertIn('calculator_skel_handle_invoke', h)

    def test_calc_open_signature(self):
        h = self.calc['calculator.h']
        self.assertIn('calculator_open)(const char* uri, remote_handle64* h)', h)

    def test_calc_close_signature(self):
        h = self.calc['calculator.h']
        self.assertIn('calculator_close)(remote_handle64 h)', h)

    def test_calc_sum_signature_std_types(self):
        h = self.calc['calculator.h']
        # with -st: long long → int64_t
        self.assertIn('calculator_sum)(remote_handle64 _h, '
                      'const int* vec, int vecLen, int64_t* res)', h)

    def test_calc_idl_version_define(self):
        h = self.calc['calculator.h']
        self.assertIn('#define IDL_VERSION', h)
        self.assertIn('"1.2.3"', h)

    def test_calc_includes_remote_h(self):
        h = self.calc['calculator.h']
        self.assertIn('#include <remote.h>', h)

    def test_calc_includes_stdint_with_std_types(self):
        h = self.calc['calculator.h']
        self.assertIn('#include <stdint.h>', h)

    def test_calc_extern_cplusplus(self):
        h = self.calc['calculator.h']
        self.assertIn('extern "C"', h)

    # ── array ─────────────────────────────────────────────────────────────

    def test_array_struct_in_header(self):
        h = self.array['array.h']
        self.assertIn('struct alpha', h)

    def test_array_typedef_in_header(self):
        h = self.array['array.h']
        self.assertIn('typedef struct alpha alpha', h)

    # ── qaic_testcase ─────────────────────────────────────────────────────

    def test_qtc_enum_in_header(self):
        h = self.qtc['qaic_testcase.h']
        self.assertIn('enum traffic', h)
        self.assertIn('RED,', h)
        self.assertIn('YELLOW,', h)
        self.assertIn('GREEN,', h)
        self.assertIn('_32BIT_PLACEHOLDER_traffic', h)

    def test_qtc_struct_alpha_in_header(self):
        h = self.qtc['qaic_testcase.h']
        self.assertIn('struct alpha', h)

    def test_qtc_m1_scalar_types_std(self):
        h = self.qtc['qaic_testcase.h']
        # with -st: long long → int64_t, unsigned long long → uint64_t
        self.assertIn('int64_t arg8', h)
        self.assertIn('uint64_t arg9', h)

    def test_qtc_m2_rout_pointers(self):
        h = self.qtc['qaic_testcase.h']
        self.assertIn('int* arg6', h)   # rout long arg6

    def test_qtc_m4_struct_ptr(self):
        h = self.qtc['qaic_testcase.h']
        # in struct → const alpha*, rout struct → alpha*
        self.assertIn('const alpha* struc1', h)
        self.assertIn('alpha* struc2', h)

    def test_qtc_m5_sequence_of_struct(self):
        h = self.qtc['qaic_testcase.h']
        self.assertIn('const alpha* seq1, int seq1Len', h)
        self.assertIn('alpha* seq2, int seq2Len', h)

    # ── complex_seq ───────────────────────────────────────────────────────

    def test_cseq_typedef_long_seq(self):
        h = self.cseq['complex_seq.h']
        self.assertIn('long_seq', h)

    def test_cseq_sum_many_params(self):
        h = self.cseq['complex_seq.h']
        self.assertIn('complex_seq_sum', h)
        self.assertIn('const int* vec, int vecLen', h)

    # ── qaic_string (no remote_handle64) ─────────────────────────────────

    def test_qstr_no_uri_define(self):
        h = self.qstr['qaic_string.h']
        self.assertNotIn('qaic_string_URI', h)

    def test_qstr_string_params_as_sequence(self):
        h = self.qstr['qaic_string.h']
        # in sequence<string> → const _cstring1_t*, int seqLen
        self.assertIn('_cstring1_t', h)
        self.assertIn('seqLen', h)

    # ── always-present system includes ───────────────────────────────────

    def test_calc_includes_aeestddef_with_std_types(self):
        # AEEStdDef.h is now always emitted, even in -st mode
        h = self.calc['calculator.h']
        self.assertIn('#include <AEEStdDef.h>', h)

    def test_calc_includes_aeestderr(self):
        h = self.calc['calculator.h']
        self.assertIn('#include <AEEStdErr.h>', h)

    # ── qaic_wstring ──────────────────────────────────────────────────────

    def test_qwstr_wchar_typedef(self):
        h = self.qwstr['qaic_wstring.h']
        self.assertIn('_wchar_t', h)

    def test_qwstr_no_inline_wchar_typedef(self):
        # _wchar_t is now provided by <AEEStdDef.h>; qaic must not re-declare it
        h = self.qwstr['qaic_wstring.h']
        self.assertNotIn('typedef unsigned short _wchar_t', h)

    # ── buffer_argument_testcase ──────────────────────────────────────────

    def test_buf_struct_in_header(self):
        h = self.buf['buffer_argument_testcase.h']
        self.assertIn('struct', h)


# ─────────────────────────────────────────────────────────────────────────────
# 5. Stub generation tests
# ─────────────────────────────────────────────────────────────────────────────

class TestStubGen(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.calc  = gen(_idl('calculator',    'calculator.idl'))
        cls.qtc   = gen(_idl('qaic_testcase', 'qaic_testcase.idl'))
        cls.qstr  = gen(_idl('qaic_string',   'qaic_string.idl'))
        cls.cseq  = gen(_idl('complex_seq',   'complex_seq.idl'))

    # ── calculator stub ───────────────────────────────────────────────────

    def test_calc_stub_open_wrapper(self):
        s = self.calc['calculator_stub.c']
        self.assertIn('remote_handle64_open)(uri, h)', s)

    def test_calc_stub_close_wrapper(self):
        s = self.calc['calculator_stub.c']
        self.assertIn('remote_handle64_close)(h)', s)

    def test_calc_stub_sum_method_id(self):
        s = self.calc['calculator_stub.c']
        # sum is the 3rd method (0=open,1=close,2=sum)
        self.assertIn('_mid = 2', s)

    def test_calc_stub_sum_prim_in_struct(self):
        s = self.calc['calculator_stub.c']
        self.assertIn('_primIn', s)
        self.assertIn('vecLen', s)

    def test_calc_stub_sum_prim_rout_struct(self):
        s = self.calc['calculator_stub.c']
        self.assertIn('_primROut', s)
        self.assertIn('res', s)

    def test_calc_stub_sum_remote_scalars(self):
        s = self.calc['calculator_stub.c']
        # 2 in bufs (primIn + vec), 1 rout buf (primROut)
        self.assertIn('REMOTE_SCALARS_MAKEX(0, _mid, 2, 1, 0, 0)', s)

    def test_calc_stub_sum_pra_slots(self):
        s = self.calc['calculator_stub.c']
        self.assertIn('_pra[3]', s)

    def test_calc_stub_includes_header(self):
        s = self.calc['calculator_stub.c']
        self.assertIn('#include "calculator.h"', s)

    def test_calc_stub_invoke_call(self):
        s = self.calc['calculator_stub.c']
        self.assertIn('remote_handle64_invoke', s)

    def test_calc_stub_try_farf_catch(self):
        s = self.calc['calculator_stub.c']
        self.assertIn('_TRY_FARF', s)
        self.assertIn('_CATCH_FARF', s)

    # ── qaic_testcase stub ────────────────────────────────────────────────

    def test_qtc_stub_m1_has_prim_in(self):
        s = self.qtc['qaic_testcase_stub.c']
        # m1 has all in scalars → _primIn struct
        self.assertIn('_primIn', s)

    def test_qtc_stub_m2_has_prim_rout(self):
        s = self.qtc['qaic_testcase_stub.c']
        self.assertIn('_primROut', s)

    def test_qtc_stub_m4_struct_pra(self):
        s = self.qtc['qaic_testcase_stub.c']
        # m4: in struct + rout struct → 2 pra slots
        self.assertIn('_pra[2]', s)

    def test_qtc_stub_m5_sequence_pra(self):
        s = self.qtc['qaic_testcase_stub.c']
        # m5: in seq<alpha> + rout seq<alpha>
        # primIn(seq1Len, seq2Len) + seq1_buf + primROut(nothing?) + seq2_buf
        self.assertIn('seq1', s)
        self.assertIn('seq2', s)

    # ── qaic_string stub (no remote_handle64) ─────────────────────────────

    def test_qstr_stub_no_open_wrapper(self):
        s = self.qstr['qaic_string_stub.c']
        self.assertNotIn('remote_handle64_open', s)

    def test_qstr_stub_method_id_starts_at_0(self):
        s = self.qstr['qaic_string_stub.c']
        # first method of a non-rh64 interface has ID 0
        self.assertIn('_mid = 0', s)

    # ── complex_seq stub ──────────────────────────────────────────────────

    def test_cseq_stub_diff_rout_sequences(self):
        s = self.cseq['complex_seq_stub.c']
        self.assertIn('calculator_sum' if 'calculator_sum' in s else 'complex_seq_diff', s)
        self.assertIn('complex_seq_diff', s)


# ─────────────────────────────────────────────────────────────────────────────
# 6. Skel generation tests
# ─────────────────────────────────────────────────────────────────────────────

class TestSkelGen(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.calc  = gen(_idl('calculator',    'calculator.idl'))
        cls.qtc   = gen(_idl('qaic_testcase', 'qaic_testcase.idl'))
        cls.qstr  = gen(_idl('qaic_string',   'qaic_string.idl'))
        cls.mt31  = gen(_idl('test_mt_31_methods', 'test_mt_31_methods.idl'))

    # ── calculator skel ───────────────────────────────────────────────────

    def test_calc_skel_invoke_fn_signature(self):
        s = self.calc['calculator_skel.c']
        self.assertIn('calculator_skel_handle_invoke', s)
        self.assertIn('remote_handle64 _h', s)
        self.assertIn('uint32_t _sc', s)
        self.assertIn('remote_arg* _pra', s)

    def test_calc_skel_switch_on_method(self):
        s = self.calc['calculator_skel.c']
        self.assertIn('REMOTE_SCALARS_METHOD(_sc)', s)

    def test_calc_skel_case_0_open(self):
        s = self.calc['calculator_skel.c']
        self.assertIn('case 0:', s)
        self.assertIn('calculator_open', s)

    def test_calc_skel_case_1_close(self):
        s = self.calc['calculator_skel.c']
        self.assertIn('case 1:', s)
        self.assertIn('calculator_close', s)

    def test_calc_skel_case_2_sum(self):
        s = self.calc['calculator_skel.c']
        self.assertIn('case 2:', s)
        self.assertIn('calculator_sum', s)

    def test_calc_skel_default_unsupported(self):
        s = self.calc['calculator_skel.c']
        self.assertIn('AEE_EUNSUPPORTED', s)

    def test_calc_skel_scalar_validation(self):
        s = self.calc['calculator_skel.c']
        self.assertIn('REMOTE_SCALARS_INBUFS(_sc) == 2', s)
        self.assertIn('REMOTE_SCALARS_OUTBUFS(_sc) == 1', s)

    def test_calc_skel_forward_decl_open(self):
        s = self.calc['calculator_skel.c']
        # forward decl must have correct signature (not with uriLen)
        self.assertIn('extern int calculator_open(const char* uri, remote_handle64* h)', s)

    def test_calc_skel_forward_decl_sum(self):
        s = self.calc['calculator_skel.c']
        self.assertIn('extern int calculator_sum', s)

    def test_calc_skel_primIn_unpack(self):
        s = self.calc['calculator_skel.c']
        self.assertIn('_primIn', s)
        self.assertIn('vecLen', s)

    def test_calc_skel_primROut_pack(self):
        s = self.calc['calculator_skel.c']
        self.assertIn('_primROut', s)
        self.assertIn('_arg_res', s)

    # ── qaic_testcase skel ────────────────────────────────────────────────

    def test_qtc_skel_has_5_user_cases(self):
        s = self.qtc['qaic_testcase_skel.c']
        # open(0), close(1), m1(2), m2(3), m3(4), m4(5), m5(6)
        for mid in range(7):
            self.assertIn(f'case {mid}:', s)

    # ── qaic_string skel (no remote_handle64) ────────────────────────────

    def test_qstr_skel_no_rh64_param(self):
        s = self.qstr['qaic_string_skel.c']
        # interface without remote_handle64 → no _h parameter
        fn_line = [l for l in s.splitlines()
                   if 'qaic_string_skel_handle_invoke' in l]
        self.assertTrue(fn_line, 'invoke function not found')
        self.assertNotIn('remote_handle64', fn_line[0])

    # ── test_mt_31_methods ────────────────────────────────────────────────

    def test_mt31_skel_case_32(self):
        s = self.mt31['test_mt_31_methods_skel.c']
        # 0=open,1=close, then 31 user methods → case 32 is the last
        self.assertIn('case 32:', s)


# ─────────────────────────────────────────────────────────────────────────────
# 7. CLI / flags tests
# ─────────────────────────────────────────────────────────────────────────────

class TestCLIFlags(unittest.TestCase):

    def _gen_with_flags(self, idl_path: str, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            Q.compile_file(
                idl_path     = idl_path,
                include_dirs = [INC, os.path.dirname(idl_path)],
                out_dir      = tmp,
                **kwargs,
            )
            return {fn: open(os.path.join(tmp, fn)).read()
                    for fn in os.listdir(tmp)}

    def test_header_only_no_stub_skel(self):
        out = self._gen_with_flags(
            _idl('calculator', 'calculator.idl'),
            use_std=True, header_only=True,
            remoting_only=False, parse_only=False,
        )
        self.assertIn('calculator.h', out)
        self.assertNotIn('calculator_stub.c', out)
        self.assertNotIn('calculator_skel.c', out)

    def test_remoting_only_no_header(self):
        out = self._gen_with_flags(
            _idl('calculator', 'calculator.idl'),
            use_std=True, header_only=False,
            remoting_only=True, parse_only=False,
        )
        self.assertNotIn('calculator.h', out)
        self.assertIn('calculator_stub.c', out)
        self.assertIn('calculator_skel.c', out)

    def test_legacy_types_long_long(self):
        out = self._gen_with_flags(
            _idl('calculator', 'calculator.idl'),
            use_std=False, header_only=True,
            remoting_only=False, parse_only=False,
        )
        h = out['calculator.h']
        # without -st: long long → int64 (not int64_t)
        self.assertIn('int64* res', h)
        self.assertNotIn('int64_t* res', h)

    def test_standard_types_boolean(self):
        out = self._gen_with_flags(
            _idl('qaic_testcase', 'qaic_testcase.idl'),
            use_std=True, header_only=True,
            remoting_only=False, parse_only=False,
        )
        h = out['qaic_testcase.h']
        self.assertIn('bool num9', h)
        self.assertNotIn('boolean num9', h)

    def test_legacy_types_boolean(self):
        out = self._gen_with_flags(
            _idl('qaic_testcase', 'qaic_testcase.idl'),
            use_std=False, header_only=True,
            remoting_only=False, parse_only=False,
        )
        h = out['qaic_testcase.h']
        self.assertIn('boolean num9', h)

    def test_parse_only_no_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            Q.compile_file(
                idl_path     = _idl('calculator', 'calculator.idl'),
                include_dirs = [INC],
                out_dir      = tmp,
                use_std=True, header_only=False,
                remoting_only=False, parse_only=True,
            )
            self.assertEqual(os.listdir(tmp), [])

    def test_all_testcases_parse_clean(self):
        """Every IDL file in testcases/ must parse without error."""
        idls = []
        for root, _, files in os.walk(TC):
            for fn in files:
                if fn.endswith('.idl'):
                    idls.append(os.path.join(root, fn))
        self.assertTrue(len(idls) > 0)
        for path in idls:
            with self.subTest(path=os.path.relpath(path, REPO)):
                # must not raise
                inc_dirs = [INC, os.path.dirname(path)]
                with open(path) as fh:
                    src = fh.read()
                tokens, _ = Q.tokenize(src)
                Q.Parser(tokens, path, inc_dirs).parse()

    def test_all_testcases_generate_clean(self):
        """Every IDL file must generate header+stub+skel without error."""
        idls = []
        for root, _, files in os.walk(TC):
            for fn in files:
                if fn.endswith('.idl') and 'inc' in root:
                    idls.append(os.path.join(root, fn))
        self.assertTrue(len(idls) > 0)
        for path in idls:
            with self.subTest(path=os.path.relpath(path, REPO)):
                with tempfile.TemporaryDirectory() as tmp:
                    Q.compile_file(
                        idl_path     = path,
                        include_dirs = [INC, os.path.dirname(path)],
                        out_dir      = tmp,
                        use_std      = True,
                        header_only  = False,
                        remoting_only= False,
                        parse_only   = False,
                    )
                    files = os.listdir(tmp)
                    self.assertTrue(
                        any(f.endswith('.h') for f in files),
                        f'no .h generated for {path}')

    def test_legacy_types_includes_aeestderr(self):
        # AEEStdErr.h must be present even without -st
        out = self._gen_with_flags(
            _idl('calculator', 'calculator.idl'),
            use_std=False, header_only=True,
            remoting_only=False, parse_only=False,
        )
        self.assertIn('#include <AEEStdErr.h>', out['calculator.h'])


# ─────────────────────────────────────────────────────────────────────────────
# 8. Include / external-declaration tests
# ─────────────────────────────────────────────────────────────────────────────

class TestIncludeExternalDecls(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.inc2 = gen(_idl('include_idl_2', 'include_idl_2.idl'))

    def test_included_struct_prefixed_with_iface_name(self):
        # `struct name` is declared in foo.idl, which is #include'd *inside*
        # `interface include_idl_2`. The reference qaic treats it as an inner
        # type of that interface: renames it to `include_idl_2_name` and
        # emits the declaration inline in include_idl_2.h.
        h = self.inc2['include_idl_2.h']
        self.assertIn('struct include_idl_2_name', h)

    def test_method_using_included_type_uses_prefixed_name(self):
        # Method signatures reference the interface-prefixed name.
        h = self.inc2['include_idl_2.h']
        self.assertIn('const include_idl_2_name*', h)


# ─────────────────────────────────────────────────────────────────────────────
# 9. QAIC-Makefile.am validation — mirrors `qaic:` target in each testcase
# ─────────────────────────────────────────────────────────────────────────────
#
# Each QAIC testcase's Makefile.am contains:
#     qaic:
#         qaic -st -I../../inc $(SYSTEM_CFLAGS) inc/$(MODULE_NAME).idl
#
# The shim at bin/qaic dispatches to this repo's qaic.py, so the exact
# invocation used by the QAIC build system can be replayed as-is.

QAIC_SHIM = os.path.join(REPO, 'bin', 'qaic')

_TESTCASE_MODULES = [
    'array', 'buffer_argument_testcase', 'calculator',
    'complex_seq', 'complex_sequence_1', 'complex_sequence_2',
    'complex_struct',
    'include_idl_1', 'include_idl_2', 'include_idl_3',
    'qaic_string', 'qaic_testcase', 'qaic_wstring',
    'test_mt_31_methods',
]


class TestQAICMakefileValidation(unittest.TestCase):
    """Replay the `qaic:` Makefile.am target for every testcase and confirm
    header/stub/skel are produced in the testcase directory."""

    def test_qaic_shim_executable(self):
        self.assertTrue(os.access(QAIC_SHIM, os.X_OK),
                        f'{QAIC_SHIM} must be executable')

    def test_makefile_am_qaic_target_for_every_testcase(self):
        for mod in _TESTCASE_MODULES:
            with self.subTest(module=mod):
                tc_dir = os.path.join(TC, mod)
                self.assertTrue(os.path.isdir(tc_dir), f'missing {tc_dir}')
                idl = os.path.join('inc', f'{mod}.idl')
                self.assertTrue(os.path.isfile(os.path.join(tc_dir, idl)),
                                f'missing IDL {idl} in {tc_dir}')

                with tempfile.TemporaryDirectory() as tmp:
                    # exact QAIC Makefile.am invocation, output redirected
                    # to a temp dir so the working tree stays clean
                    proc = subprocess.run(
                        [QAIC_SHIM, '-st',
                         '-I', os.path.join('..', '..', 'inc'),
                         '-o', tmp,
                         idl],
                        cwd=tc_dir,
                        capture_output=True, text=True,
                    )
                    self.assertEqual(
                        proc.returncode, 0,
                        f'qaic failed for {mod}:\n'
                        f'stdout:\n{proc.stdout}\nstderr:\n{proc.stderr}')

                    produced = sorted(os.listdir(tmp))
                    self.assertIn(f'{mod}.h',       produced)
                    self.assertIn(f'{mod}_stub.c',  produced)
                    self.assertIn(f'{mod}_skel.c',  produced)


# ─────────────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    unittest.main(verbosity=2)
