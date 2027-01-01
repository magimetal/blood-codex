# Working on blood-codex

Source: [`magimetal/magi-code-blood`](https://github.com/magimetal/magi-code-blood/tree/ebb6f186cf7ff0f80e9e42911f5c6db4228b3d3f) at `ebb6f186cf7ff0f80e9e42911f5c6db4228b3d3f`: `packages/codex`, `scripts/openssl-cc`, `tests/secure-readiness.c` and `tests/secure-unavailable.c`. See the [Magi reusable package catalog](https://github.com/magimetal/magi-code-blood#reusable-blood-packages).

- Use Blood 0.0.30 and follow [CONTRIBUTING.md](CONTRIBUTING.md). Keep the standalone [README example](README.md#example) working at an exact commit. A package PR does not publish a release or switch the app.
- Preserve the experimental public API and [Apache-2.0 license](LICENSE). This library owns PKCE, credential storage, model discovery and streamed replies. Magi owns the account UI, route selection, session state and billing policy.
- Preserve the `.Blood` HTTP dependency and its exact approvals. The library grants `http → schedule` (.Clock), `http → tls` (.Fs) and `http → tls.io` (.Fs, .Net). The consumer grants those three plus HTTP itself through `codex → http` and explicitly opts in to Codex FFI. Preserve the `codex_ssl_*` declaration. Do not add dependencies, capabilities, FFI or callbacks without review.
- Use only private fixtures and synthetic credentials. Do not use a live account, change roots or open the browser callback port during package checks. Do not fall back from verified TLS. Test both app builds in a disposable copy and report them separately from the independent consumer.
