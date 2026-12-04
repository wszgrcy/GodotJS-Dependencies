# GodotJS-Dependencies
Workflows to build all dependencies of GodotJS (node and libwebsockets). V8 is not
built here on its own: it comes inside the Node package, so a release carries no
standalone V8 archive.


- https://github.com/actions/runner-images
- https://github.com/actions/checkout
- https://github.com/actions/create-release


## One version input: `node_version`

`build_all.yml` asks for a Node version and nothing else. There is no V8 version to
choose and no separate V8 package: Node carries V8 inside its own source tree, so the
Node bundle already holds the V8 headers and libraries an engine build links against.
What ships with a release is whichever V8 the chosen Node embeds (Node 26.13.1 ->
V8 14.6.202.34); `tools/node_v8_version.sh` prints that number, read out of Node's own
tag, for anyone who needs it without building anything.

| Platform | `node_<ver>_<platform>.<arch>.zip`, 36 archives + headers |
|---|---|
| Android | arm64 and x86_64, cross-built with NDK r29 (`SKIP_ANDROID=true` turns them off); arm32 needs a 32-bit ARM build machine (V8 refuses that cross build), see `node.android_arm32.configure.txt` |
| iOS | `arm64` against the iPhoneOS SDK, plus `x86_64` for the iPhone simulator: Godot builds the simulator as `arch=x86_64 simulator=yes`, so the bundle carries that name even though no iOS device has an x86 CPU (`SKIP_IOS=true` turns both off). The simulator bundle has no Temporal API: Rust publishes no standard library for `x86_64-apple-ios-sim`, so there is no compiler for it. The wrapper compilers come from `tools/apple_toolchain.sh`, and `tools/test_apple_toolchain.sh` checks them on any machine against a stand-in SDK. iOS forbids executable memory, so an embedder must start Node with JIT disabled |
| Linux, macOS, Windows | Linux x86_64 and arm64, macOS arm64 plus x86_64 (cross-built on the arm64 runner), Windows x86_64 and arm64 (GitHub's arm64 Windows runner); `SKIP_WINDOWS=true` / `SKIP_APPLE=true` turn them off |
| Web export | not needed: GodotJS's web bridge (`impl/web`) runs inside the browser's own JavaScript engine |

`vars.SKIP_WINDOWS`, `vars.SKIP_APPLE`, `vars.SKIP_ANDROID` and `vars.SKIP_IOS` switch
those platform groups off.

The Node Linux jobs pin `CC=gcc-13` / `CXX=g++-13` and check the standard library
version before compiling. Node 26 needs GCC >= 13.2 *or* Clang >= 19.1, and its V8
uses C++20 library pieces that libstdc++ 12 carries only in incomplete form
(`std::atomic_ref` with class template argument deduction, which `cppgc` relies
on). A newer clang paired with libstdc++ 12 headers therefore fails deep inside
`src/heap/cppgc`, half an hour into the build - so the pair is fixed and asserted
instead of left to whatever the image happens to resolve.

The eleven `lws_*` jobs always build. libwebsockets is not a JS
runtime: GodotJS uses it as the WebSocket transport for the debugger connection,
because Godot's own `modules/websocket` cannot finish the handshake with Chrome
DevTools (see the `JSB_WITH_LWS` note in GodotJS's `SCsub`). The engine turns that
define on only when it finds the library under `lws/<platform>_<arch>_release/`, and
the name it looks for is built out of its own platform and architecture, so a stage
directory named any other way leaves an engine build without the debugger transport
and does not fail it.


## V8 versions

The V8 in a release is the one the selected Node embeds: 14.6.202.34 for Node 26.13.1.
Nothing here is built from the V8 repository on its own, so there is no V8 version to
pick and no V8 archive to download.

What a build here costs the embedder depends on the V8 version:

| V8 | Minimum C++ standard for the embedder |
|---|---|
| up to `12.6.228.49` | C++17 |
| from `12.7.224.1` | C++20 |

`12.7.224.1` added `#error "C++20 or later required."` to
`include/v8config.h`, and Godot compiles its modules with `-std=gnu++17`, so
anything from 12.7 up forces the module onto C++20 - and every V8 that ships in a
Node bundle here is well past that mark.


## Node versions

The default is **26.13.1** (Active LTS). Node embeds V8 itself, so the Node bundle is
where an engine build gets V8: Node 26.13.1 ships V8 14.6.202.34.

Node is desktop-first in upstream's eyes: `BUILDING.md` says
Android is unsupported and does not cover iOS. That is about upstream's CI - shipped
third-party plugins do run Node on both - so this repo cross-builds both mobile
targets too, with the toolchain handed over as wrapper compilers and a link-only
bundle check because there is no device to run on (`docs/node-26.md` section 6).
Neither has been compiled here yet, so both jobs stay off by default. One Node
release is also far bigger: about 67 MB compressed per platform, 36 archives,
six of which must be linked with `--whole-archive`. To keep the download
per engine build reasonable, Node is released as **one asset per platform**
(`node_<version>_<platform>.<arch>.zip`) instead of one bundle with every
platform inside.

See [docs/node-26.md](docs/node-26.md) for what has to be changed in Node's
source before building, what the bundle layout is, the order an embedder has to
initialise and shut down Node in, and what has not been verified.


## Bundle contents

`node_<version>_<platform>.<arch>.zip` contains `node/include/` (Node's own header
install: `node.h`, `v8.h`, `uv.h`, `cppgc/`, `openssl/`) plus one
`node/<platform>.<arch>.release/` directory with the archives, `link.txt` (which
archives, in which order, which ones whole-archive) and `manifest.json`.

The ICU language data is compiled into the ICU archives, so a bundle carries no
`icudtl.dat` and the engine loads no data file at startup; `manifest.json` says
`"icu_data": "compiled-in"`. `Intl.*` and `Date.prototype.toLocaleDateString` work
out of the box.

No bundle carries C++ debug information. Node's build asks for it on Windows (`/Z7`
from `common.gypi`, and nasm for OpenSSL's assembly), on macOS and iOS (gyp reads
`GCC_GENERATE_DEBUGGING_SYMBOLS` with a default of on, so every object is compiled with
`-gdwarf-2`) and - for libuv and c-ares - on Linux too. `prepare_node_build.sh` takes
all of those out of Node's build files and `tools/check_no_debug_info.py` re-reads the
generated ninja files to confirm nothing asks for it any more. Debug information is
only what a debugger reads to map machine code back to source: nothing reads it when
linking these archives or running them, and it costs more than the code does - with it,
one platform's bundle is tens of times too big to be a GitHub release asset at all. An
internal build that really wants it sets `NODE_KEEP_DEBUG_INFO=1`.


## Windows Toolset

Different Visual C++ Compilers are involved in different prebuilt GodotJS dependency releases:

| Package | Workflow Runners | Libraries | Toolset | Platforms/Architectures |
|---|---|---|---|---|
|[v8_r7](https://github.com/ialex32x/GodotJS-Dependencies/releases/download/v8_r7/v8_r7.zip)| windows-latest(2022)<br/>ubuntu-latest(22.04) |v8(12.4.254.20)| MSVC v143(14.40.33807)| Windows(x86_64)<br/>Linux(x86_64)<br/>MacOS(ARM64) |
|[v8_r9](https://github.com/ialex32x/GodotJS-Dependencies/releases/download/v8_r9/v8_r9.zip)| windows-latest(2022)<br/>ubuntu-latest(22.04) |v8(12.4.254.20)| VS2022(17.11.3)<br/> MSVC v143(14.41.34120)| Windows(x86_64)<br/>Linux(x86_64)<br/>MacOS(ARM64)<br/>Android(ARM64-v8a)<br/>iOS(ARM64) |
|[v8_r10](https://github.com/ialex32x/GodotJS-Dependencies/releases/download/v8_r10/v8_r10.zip)| windows-2019<br/>ubuntu-22.04 |v8(12.4.254.21)| MSVC v142(14.29.30133) | Windows(x86_64)<br/>Linux(x86_64)<br/>MacOS(ARM64)<br/>Android(ARM64-v8a)<br/>iOS(ARM64) |

> [!NOTE]
> Install specific VS 2022 MSVC toolset for different pacakge you used to avoid linkage errors.

-----

Why **windows_x86_64_release** does not follow the same naming rules?
> godot 4.3.1 generates `ActiveProjectItemList_` variable name with the path name (see methods.py)
> it'll fail if the path contains '.' or any other characters invalid as variable name
> detect and rename them for better compatibility


## Windows on ARM

Two things on the arm64 Windows runner behaved differently from every other platform,
and neither failed loudly:

- **The shell reports the wrong architecture.** `uname -m` on the Windows-on-ARM
  runner says `x86_64` while the machine is arm64, so a native build looks like a
  cross build. Two decisions depend on that: the workflow's choice of whether
  clang-cl may be handed over, and `prepare_node_build.sh`'s decision about Temporal,
  which is refused in a Windows cross build because `deps/crates/crates.gyp` names
  the Rust archive after the target architecture and a host build would collide with
  it. Both ask Visual Studio instead: `VSCMD_ARG_HOST_ARCH`, published by the Visual
  Studio step for the whole job, spells the answer `x64` or `arm64`. `uname -m` stays
  as a fallback and says out loud when it is used, and `NODE_HOST_CPU` overrides both.
- **libffi's assembly never reached a link.** Windows/arm64 assembles
  `src/aarch64/win64_armasm.S` into a standalone object and names it in the libffi
  target's own `libraries` - but libffi is a static library, so that link line is
  never used, and `node_mksnapshot.exe` stopped with three unresolved symbols
  (`ffi_call_SYSV` and the two closure entry points). Other platforms get those
  symbols inside the archive, because there `sysv.S` is one of libffi's sources.
  `patches/godotjs-node-libffi-win-arm64-link-obj.patch` repeats the entry under
  `link_settings`, the block gyp hands to the link of everything that depends on
  libffi, and moves the object to the generated-sources directory: a path handed over
  through `link_settings` is resolved in the depending target's own directories, so
  with `INTERMEDIATE_DIR` the linker asked for
  `obj/node_mksnapshot.gen/win64_armasm.obj`, where nothing is ever written.
  `SHARED_INTERMEDIATE_DIR` is `PRODUCT_DIR/gen` for the whole build
  (`tools/gyp/pylib/gyp/generator/ninja.py`), so the action's output, libffi's own entry
  and the `link_settings` entry all name the same file.

## iOS: why the C++ standard has to come from the compiler wrapper

`--dest-os=ios` gives gyp the `ios` flavour, and gyp's ninja generator only turns
`xcode_settings` into compiler flags for the `mac` flavour
(`tools/gyp/pylib/gyp/generator/ninja.py`, the line `if self.flavor == "mac"`). Node
puts its C++ standard and its exception setting in exactly those settings
(`common.gypi`: `CLANG_CXX_LANGUAGE_STANDARD = gnu++20`,
`GCC_ENABLE_CPP_EXCEPTIONS = NO`), so an iOS build reaches the compiler with no `-std=`
at all and the first C++ file ends at `deps/v8/include/v8config.h`:
`"C++20 or later required."` - on the host toolset too, because those settings belong
to the target rather than to a toolset. `tools/apple_toolchain.sh` therefore bakes
`-std=gnu++20 -fno-exceptions` into the C++ wrappers it writes for iOS: one for the
target and a `host_cxx` for the build-time programs, which have to stay macOS binaries.
`tools/test_apple_toolchain.sh` checks all of it on any machine, without Xcode.

Links needed the same treatment. abseil calls CoreFoundation (`CFTimeZoneCopyDefault`
and friends from its time-zone lookup) and the `node_js2c` host tool needs
CoreFoundation and Security, and both were named only where gyp reads flags for a
mac-flavour build - so the first binary to link abseil, the host tool `torque`,
stopped with "Undefined symbols for architecture arm64". `patches/
godotjs-node-abseil-ios-corefoundation.patch` and
`patches/godotjs-node-js2c-ios-frameworks.patch` name those frameworks under
`libraries` for `OS=="ios"` only, so macOS command lines are untouched. Whether that
also covers the build-time programs was read off the generated build rather than
guessed: after `./configure --dest-os=ios`, the files
`out/Release/obj.host/tools/v8_gypfiles/torque.ninja` and `mksnapshot.ninja` say
`libs = -framework CoreFoundation`, so an iOS build's host tools report `OS=="ios"` too,
and `node_js2c` gets `-framework CoreFoundation -framework Security`.

OpenSSL on iOS has to be built without its hand-written assembly (`--openssl-no-asm`, in
both iOS argument files). `deps/openssl/config/archs/` carries configurations for linux,
darwin, BSD and Windows only - there is no iOS one - and `deps/openssl/openssl_asm.gypi`
walks a condition list keyed on `OS` and `target_arch` with nothing matching
`OS=="ios"`, so the final branch wins. It is commented "Other architectures don't use
assembly" and then includes `config/archs/linux-x86_64`, which is why an iOS build died
inside Linux `.s` files with "unknown directive" and "invalid alignment value" instead
of saying anything about OpenSSL. Generating the iOS build with `--openssl-no-asm` leaves
no assembly rules behind and takes its headers from `archs/linux-x86_64/no-asm/`; the
Android builds have used that configuration on arm64 all along, so the portable-C crypto
it produces is a known quantity. The cost is real: iOS and Android get no
AES-NI-style acceleration, and changing that means adding an OpenSSL configuration for
the platform, not flipping a flag.

A cross-built bundle check also has to know where ninja writes archives: not next to
the executable. `libnode.a` lands in `out/Release/obj/libnode.a` and
`libv8_base_without_compiler.a` under `out/Release/obj/tools/v8_gypfiles/`, so a check
naming `out/Release/libnode.a` reports a missing archive after a complete build. The
workflow now looks them up by name under `out/Release`, the way `package_node.sh`
already does.

Shell scripts that run on the Apple runners have a trap of their own: an empty array
expansion (`"${args[@]}"` when nothing was appended) under `set -u` counts as an
unbound variable in bash 3.2 and stops the step. `install_node_headers.sh` builds
`install_args` with no element on anything but Windows, and that stopped both iOS
entries - while the macOS entries got through the same line, so the two runner images
cannot be assumed to hand the same bash to a script. Writing the expansion as
`${args[@]+"${args[@]}"}` is correct on both, which is why every array expansion in
this repository's scripts now reads that way.

Two smaller facts from the same run, so nobody rediscovers them: `rustup target add
x86_64-apple-ios-sim` must not be attempted at all, because stable Rust publishes no
standard library for that triple (neither the 1.99.1 nor the 1.100.0 manifest has
one; `aarch64-apple-ios-sim` does exist) - the job skips it and sets `NODE_TEMPORAL=off`
instead, and the device bundle keeps Temporal. And the build job checks this
repository out under `Scripts/`, so the wrapper script is `Scripts/tools/
apple_toolchain.sh` there; only the `pick` job uses the default path.

## Rust and Temporal: which version, and what it costs on Windows

Node 26 turned V8's Temporal support on, and that implementation is Rust
(`deps/crates`), so every platform now carries a `node_crates` static library
compiled by cargo and then handed to the platform linker like any other archive.

**Version.** Node only sets a floor: rustc and cargo >= 1.86, LLVM >= 19
(`BUILDING.md`, "Building Node.js with Temporal support"), and
`deps/crates/Cargo.toml` repeats it as `rust-version = "1.86"`. There is no
`rust-toolchain` file in Node, so nothing in the source asks for a particular
release. Node's own Windows workflow declares `RUSTC_VERSION: '1.88'`, but as the
author of nodejs/node#67589 notes that `rustup override set` has been failing
quietly for a long time, so upstream has really been building against whatever
stable the runner image carries. This repository does the same: the runner's Rust
is used, and the repository variable `NODE_RUST_TOOLCHAIN` can name a version (for
example `1.88`, to match what Node declares) if you ever need to reproduce a build.

**What a newer Rust costs on Windows.** Because the archive is linked by
`link.exe` and not by rustc, every symbol the Rust standard library references has
to be findable through an import library. `WaitOnAddress`, `WakeByAddressSingle`
and `WakeByAddressAll` - what std waits on an address with - live in
`Synchronization.lib` (MSDN: header `synchapi.h`, served by
`API-MS-Win-Core-Synch-l1-2-0.dll`), and Node never named it. Up to Rust 1.99 std
declared them through a raw-dylib link attribute, which needs no import library,
so nothing was missing; newer Rust declares them as ordinary imports, and every
link of `node_crates.lib` then fails - `mksnapshot.exe` is the first, and the
message is

```text
error LNK2019: unresolved external symbol __imp_WakeByAddressSingle
    referenced in file node_crates.lib(std-*.rcgu.o)
```

The fix is to name the library, not to hold the compiler back:
`patches/godotjs-node-crates-win-synchronization.patch` adds `-lsynchronization`
to the Windows `link_settings` of `deps/crates/crates.gyp`, which is also what
nodejs/node#67590 does for nodejs/node#67589. Delete the patch once that upstream
change is in a release.

**One platform without Temporal.** The iOS simulator builds with
`NODE_TEMPORAL=off`, because Rust publishes no standard library for
`x86_64-apple-ios-sim` - the 1.99.1 and 1.100.0 dist manifests list the arm64
simulator but not that triple - so there is no rustc that can compile Temporal for
it. The device bundle keeps Temporal; only the simulator bundle lacks that one JS
API.

-----

# Local Builds (with act)

This repository supports running our GitHub Actions locally with [act](https://github.com/nektos/act).

Important:
- Always pass: `--var HOST_MACOS=true` when running with act. It is required for macOS/iOS jobs and harmless for others.
- On Apple Silicon, add `--container-architecture linux/amd64` for Linux/Android jobs.
- Map macOS runners to your host: `-P macos-latest=-self-hosted`.
- Use `workflow_dispatch` on each workflow file directly (do not use build_all.yml for local runs).

Common arguments you can reuse:
- Docker images for Ubuntu:
  `-P ubuntu-latest=catthehacker/ubuntu:act-22.04 -P ubuntu-22.04=catthehacker/ubuntu:act-22.04`
- Artifact server path (optional): `--artifact-server-path ./artifacts`

Examples below use `--var HOST_MACOS=true` in all commands (safe across platforms).

## macOS Host (run on your Mac)

- LWS macOS x86_64
```sh
act workflow_dispatch \
  -W .github/workflows/build_lws_macos_x86_64.yml \
  -P macos-latest=-self-hosted \
  --var HOST_MACOS=true \
  -j build
```

- LWS macOS arm64
```sh
act workflow_dispatch \
  -W .github/workflows/build_lws_macos_arm64.yml \
  -P macos-latest=-self-hosted \
  --var HOST_MACOS=true \
  -j build
```

- LWS iOS device (arm64)
```sh
act workflow_dispatch \
  -W .github/workflows/build_lws_ios_arm64.yml \
  -P macos-latest=-self-hosted \
  --var HOST_MACOS=true \
  -j build
```

- LWS iOS simulator (x86_64)
```sh
act workflow_dispatch \
  -W .github/workflows/build_lws_ios_x86_64.yml \
  -P macos-latest=-self-hosted \
  --var HOST_MACOS=true \
  -j build
```

## Linux/Android (run in Docker)

Add these flags on Apple Silicon: `--container-architecture linux/amd64`.

- LWS Linux x86_64
```sh
act workflow_dispatch \
  -W .github/workflows/build_lws_linux_x86_64.yml \
  --artifact-server-path ./artifacts \
  -P ubuntu-latest=catthehacker/ubuntu:act-22.04 \
  -P ubuntu-22.04=catthehacker/ubuntu:act-22.04 \
  --var HOST_MACOS=true \
  -j build
```

- LWS Linux arm64 (cross)
```sh
act workflow_dispatch \
  -W .github/workflows/build_lws_linux_arm64.yml \
  --artifact-server-path ./artifacts \
  -P ubuntu-latest=catthehacker/ubuntu:act-22.04 \
  -P ubuntu-22.04=catthehacker/ubuntu:act-22.04 \
  --var HOST_MACOS=true \
  -j build
```

- LWS Linux arm32 (cross)
```sh
act workflow_dispatch \
  -W .github/workflows/build_lws_linux_arm32.yml \
  --artifact-server-path ./artifacts \
  -P ubuntu-latest=catthehacker/ubuntu:act-22.04 \
  -P ubuntu-22.04=catthehacker/ubuntu:act-22.04 \
  --var HOST_MACOS=true \
  -j build
```

- LWS Android arm64
```sh
act workflow_dispatch \
  -W .github/workflows/build_lws_android_arm64.yml \
  --artifact-server-path ./artifacts \
  -P ubuntu-latest=catthehacker/ubuntu:act-22.04 \
  -P ubuntu-22.04=catthehacker/ubuntu:act-22.04 \
  --var HOST_MACOS=true \
  -j build
```

- LWS Android arm32
```sh
act workflow_dispatch \
  -W .github/workflows/build_lws_android_arm32.yml \
  --artifact-server-path ./artifacts \
  -P ubuntu-latest=catthehacker/ubuntu:act-22.04 \
  -P ubuntu-22.04=catthehacker/ubuntu:act-22.04 \
  --var HOST_MACOS=true \
  -j build
```

- LWS Android x86_64
```sh
act workflow_dispatch \
  -W .github/workflows/build_lws_android_x86_64.yml \
  --artifact-server-path ./artifacts \
  -P ubuntu-latest=catthehacker/ubuntu:act-22.04 \
  -P ubuntu-22.04=catthehacker/ubuntu:act-22.04 \
  --var HOST_MACOS=true \
  -j build
```
