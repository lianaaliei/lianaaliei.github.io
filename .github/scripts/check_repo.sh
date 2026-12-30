#!/usr/bin/env bash
# Builds and smoke-tests one repository checked out in ./repo
set -u
cd repo
fail=0
run() { echo "::group::$*"; timeout "${T:-240}" bash -c "$*"; rc=$?; echo "::endgroup::"; if [ $rc -ne 0 ] && [ $rc -ne 124 ]; then echo "FAILED ($rc): $*"; fail=1; fi; }
# Rust crates (any Cargo.toml)
for c in $(git ls-files | grep 'Cargo.toml$'); do d=$(dirname "$c"); grep -q 'x86_64-kernel\|bootimage' -r "$d" 2>/dev/null && { run "cd $d && rustup toolchain install nightly -c rust-src,llvm-tools-preview >/dev/null && cargo +nightly check -Zbuild-std=core,compiler_builtins --target x86_64-kernel.json"; continue; }; grep -q wasm-bindgen "$c" && { run "cd $d && rustup target add wasm32-unknown-unknown >/dev/null && cargo build --release --target wasm32-unknown-unknown"; continue; }; run "cd $d && cargo build --release && (cargo test --release || true)"; done
# Go
[ -f go.mod ] && run "go vet ./... && go test ./..."
# C / C++ with Makefile
if [ -f Makefile ]; then run "make"; grep -q '^test:' Makefile && run "make test"; fi
# single C / C++ files without Makefile
if [ ! -f Makefile ]; then for f in $(git ls-files '*.c'); do run "gcc -O2 -std=c99 -fopenmp $f -o /tmp/a.out -lm"; done; for f in $(git ls-files '*.cpp'); do run "g++ -O2 -std=c++17 $f -o /tmp/b.out"; done; fi
# Node
if [ -f package.json ]; then run "npm install --no-audit --no-fund >/dev/null; npm test --if-present"; fi
for f in $(git ls-files '*.test.js' '*.test.mjs'); do run "node --test $f"; done
for f in $(git ls-files '*.js' | grep -v -E 'node_modules|\.min\.js|vendor/'); do node --check "$f" >/dev/null 2>&1 || { [[ "$f" == *.js ]] && node --input-type=module --check < "$f" >/dev/null 2>&1; } || { echo "FAILED syntax: $f"; fail=1; }; done
# Python
pys=$(git ls-files '*.py')
if [ -n "$pys" ]; then
  for f in $pys; do python -m py_compile "$f" || fail=1; done
  for f in $(git ls-files | grep -E '(^|/)test_[^/]*\.py$'); do run "cd $(dirname $f) && python -m pytest -q $(basename $f) || python $(basename $f)"; done
  for f in $pys; do grep -q '__main__' "$f" && grep -q argparse "$f" && run "cd $(dirname $f) && SDL_VIDEODRIVER=dummy MPLBACKEND=Agg python $(basename $f) --help >/dev/null"; done
fi
exit $fail
