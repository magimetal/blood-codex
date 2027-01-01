# Contributing

Source: [`magimetal/magi-code-blood`](https://github.com/magimetal/magi-code-blood/tree/ebb6f186cf7ff0f80e9e42911f5c6db4228b3d3f) at `ebb6f186cf7ff0f80e9e42911f5c6db4228b3d3f`: `packages/codex`, `scripts/openssl-cc`, `tests/secure-readiness.c` and `tests/secure-unavailable.c`. See the [Magi reusable package catalog](https://github.com/magimetal/magi-code-blood#reusable-blood-packages).

Use Blood 0.0.30, Python 3, Apple command line tools and Homebrew OpenSSL on Apple silicon macOS. Work on a branch from `origin/main` and run the commands from the repository root. Commit your changes before checking the branch range. Comparing `main` with itself checks nothing.

On macOS arm64, use Apple Clang 17+ or upstream Clang 18+. On Linux arm64, use Clang 18+ and set `BLOOD_CC` if it is not the default compiler. On Debian 12 arm64, use `clang-19` and `lld-19`. Targets other than non-Windows arm64 retain the Clang 16+ floor.

```sh
export BLOOD_TOOLCHAIN=0.0.30 BLOOD_TOOLCHAIN_AUTO=0
export BLOOD_CC="$PWD/scripts/openssl-cc"
test -f package.lock
git ls-files --error-unmatch package.lock
blood pkg fetch
blood check --frozen
blood pkg lock
blood lint
blood test .
BLOOD_NO_VERDICT_CACHE=1 blood test . --release --guard
python3 -B scripts/check-openssl.py
python3 -B scripts/check-readme.py --local
git diff --exit-code HEAD -- package.lock
git diff --check
git diff --cached --check
git diff --check origin/main...HEAD
```

Keep `package.lock` tracked. If dependencies change, regenerate it with `blood pkg lock` and review and commit the diff. Keep the existing HTTP, scheduling and TLS approvals exact. The [README example](README.md#example) requires explicit Codex FFI opt-in. The compiler wrapper honors an absolute `OPENSSL_PREFIX` pointing to an installed OpenSSL SDK. The native probes and Blood TLS lifecycle tests use temporary certificates and never change the trust store. The Blood tests start a Python peer on an ephemeral IPv4 loopback port.

After pushing, run `python3 -B scripts/check-readme.py --public` from a clean checkout of the candidate. It runs the committed example in an independent project with a fresh package cache, an exact HTTPS pin and no URL remap. This verifies the candidate, not a release. Keep app integration in a disposable clone and report the exact library revision and both frozen build results.

The package tests check retry classification, retry counts for oversized Responses bodies, and cancellation before submission. The broader retry and active cancellation cases use the app’s offline [HTTPS harness](https://github.com/magimetal/magi-code-blood/blob/ebb6f186cf7ff0f80e9e42911f5c6db4228b3d3f/scripts/check-https.py), which scripts replies and coordinates cancellation with the client. Neither suite verifies the retry delay length or its doubling. Run only the cases named below; other cases bind port 1455:

- `test_mixed_retries` checks the four-attempt limit across mixed transient errors, with one extra replay after a 401 and token refresh.
- `test_replay` retries an interrupted stream and checks that only the accepted tool call takes effect, once.
- `test_stop_models` stops a stalled model fetch, checks that the connection closes, then fetches models again.
- `test_cancel` stops a stalled Responses request and checks that the connection closes. `test_backoff_stop` stops during a prolonged retry delay and checks that no second connection was opened before the stop.

Use synthetic fixtures only. Do not sign in, call the provider, or bind port 1455. Keep app policy out of this library and preserve its [Apache-2.0 license](LICENSE). Report skipped or refused checks in the PR.
