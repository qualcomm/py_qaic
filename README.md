# py_qaic

A prototype **QAIC IDL compiler** written in Python. It parses QAIC Interface
Definition Language (`.idl`) files and generates the C **header**, client
**stub**, and server **skeleton** sources used for FastRPC remoting on
Qualcomm® platforms.

This is a clean-room Python reimplementation of the subset of QAIC IDL exercised
by the bundled test suite. It is intended for experimentation, testing, and as a
readable reference for how QAIC IDL maps to generated C code — not as a drop-in
replacement for the production `qaic` toolchain.

## Branches

* `main`: Primary development branch. Contributors should base submissions on
  this branch and submit pull requests to it.

## Requirements

* Python 3.8 or newer (uses `from __future__ import annotations` and dataclasses).
* No third-party runtime dependencies — the compiler uses only the Python
  standard library.
* [`pytest`](https://pytest.org) is optional and only needed to run the test
  suite (the tests also run under the built-in `unittest` runner).

## Installation Instructions

No installation step is required. Clone the repository and run `qaic.py`
directly:

```sh
git clone <repo-url>
cd py_qaic
python3 qaic.py --version
```

## Usage

Compile one or more IDL files:

```sh
python3 qaic.py [options] file.idl [file2.idl ...]
```

For each interface defined in an input file, the compiler emits up to three
files into the output directory:

* `<interface>.h` — the C header
* `<interface>_stub.c` — the client-side stub
* `<interface>_skel.c` — the server-side skeleton

### Options

| Option | Description |
| --- | --- |
| `-o PATH`, `--output-path PATH` | Output directory (default: `.`) |
| `-I PATH`, `--include-path PATH` | Add an include search path (repeatable) |
| `-D SYM`, `--define SYM` | Predefine a preprocessor symbol |
| `--header-only`, `-ho` | Only emit the header |
| `--remoting-only`, `-ro` | Only emit the stub/skeleton |
| `--standard-types`, `-st` | Use `stdint.h` types instead of `AEEStdDef.h` |
| `--parse-only`, `-s` | Parse and check only; emit nothing |
| `--version`, `-v` | Print the compiler version |

The shared `remote.idl` lives in [`inc/`](inc/) and is added to the include
search path automatically, along with each input file's own directory and any
sibling `inc/` directory.

### Example

```sh
python3 qaic.py -o build testcases/calculator/inc/calculator.idl
```

Given `calculator.idl`:

```idl
#include "remote.idl"

const string IDL_VERSION = "1.2.3";

interface calculator : remote_handle64 {
   long sum(in sequence<long> vec, rout long long res);
};
```

this produces `build/calculator.h`, `build/calculator_stub.c`, and
`build/calculator_skel.c`.

## Development

The compiler is a single module, [`qaic.py`](qaic.py), structured as a
lexer → parser → symbol table → code generator pipeline.

The [`testcases/`](testcases/) directory holds IDL fixtures covering arrays,
sequences, structs, strings/wstrings, buffer arguments, includes, and
multi-method interfaces. Run the test suite with:

```sh
python3 -m pytest test_qaic.py -v
# or, without pytest installed:
python3 test_qaic.py
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidelines.

## Building the testcases

Each testcase in [`testcases/`](testcases/) imports the corresponding
QAIC testcase (IDL + C implementation + test driver) and links it into a
`libX_skel.so` (Hexagon), `libX_stub.so` (aarch64), and `X_test` binary
(aarch64) via a GNU Autotools build.

The build always invokes this repo's Python compiler through
[`bin/qaic`](bin/qaic): `configure` binds the `QAIC` variable to the
absolute path of that shim, so whatever `qaic` may sit on your `$PATH`
is ignored.

### Prerequisites

* LLVM/Clang with `hexagon` and `aarch64` targets (`clang --print-targets`)
* GNU Autotools (autoconf, automake, libtool)
* FastRPC headers (default `/usr/local/include/fastrpc/`) and
  `libcdsprpc.so`
* `libbsd` aarch64 headers (default `/usr/include/aarch64-linux-gnu/bsd/`)

Paths and cross-compile flags are set in [`testcases/configure.ac`](
testcases/configure.ac); adjust `SYSTEM_CFLAGS` / `ARCHINC` there if
your layout differs.

### Build

```sh
cd testcases
autoreconf -fi         # one-time, regenerates configure and Makefile.in
./configure            # one-time; also rerun after configure.ac changes
make                   # build all 14 testcases
# or a single testcase:
make -C calculator
```

Each testcase leaves its artifacts in its own directory:
`testcases/<mod>/lib<mod>_skel.so`, `lib<mod>_stub.so`, `<mod>_test`.

### Clean

```sh
make clean             # remove qaic-generated .h/.c, .o, .so, test binary
make distclean         # also remove configure output (Makefile, etc.)
git clean -fdx testcases/    # nuke everything not tracked in git
```

## Getting in Contact

* [Report an Issue on GitHub](../../issues)
* [Open a Discussion on GitHub](../../discussions)

## License

py_qaic is licensed under the
[BSD-3-Clause License](https://spdx.org/licenses/BSD-3-Clause.html).
See [LICENSE.txt](LICENSE.txt) for the full license text.
