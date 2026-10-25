# Changelog

All notable changes to py_qaic are documented here.

## [Unreleased]

### Added
- `external: bool` field on `Struct`, `Enum`, `Typedef`, and `Const` dataclasses.
  Declarations parsed from `#include`'d IDL files are tagged external by the new
  `_mark_external()` helper so that the code generator can distinguish
  locally-defined types from types that live in a hand-written system header.
- `_mark_external()` function that walks a parsed declaration tree and sets
  `external = True` on every emittable type originating from an included file.

### Changed
- `gen_header` and `_gen_types_header` now always emit `#include <AEEStdDef.h>`
  and `#include <AEEStdErr.h>`, regardless of whether `--standard-types` is
  active. Previously `<AEEStdDef.h>` was only included in legacy mode and
  `<AEEStdErr.h>` was absent entirely.
- Type declarations (`struct`, `enum`, `typedef`, `const`) from `#include`'d
  IDL files are no longer re-emitted in the generated header for the including
  IDL. The consuming code is expected to include the corresponding C system
  header directly (e.g. `<AEEStdDef.h>`).
- Removed the qaic-generated `_wchar_t` typedef (`typedef unsigned short
  _wchar_t`). The type is now provided by `<AEEStdDef.h>`, which is always
  included. The `_wstring1_t` helper struct that wraps `_wchar_t*` continues
  to be emitted as before.

### Tests
- Added `test_calc_includes_aeestddef_with_std_types` — verifies `<AEEStdDef.h>`
  is included even when `--standard-types` is in use.
- Added `test_calc_includes_aeestderr` — verifies `<AEEStdErr.h>` is present in
  generated headers.
- Added `test_qwstr_no_inline_wchar_typedef` — verifies qaic no longer emits
  `typedef unsigned short _wchar_t`.
- Added `test_legacy_types_includes_aeestderr` — verifies `<AEEStdErr.h>` is
  present in legacy (non-`-st`) mode too.
- Added `TestIncludeExternalDecls` test class covering the external-type
  suppression behaviour: types defined in an included IDL are not re-declared in
  the including IDL's generated header, but methods that reference those types
  still appear with correct signatures.
