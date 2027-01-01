# blood-codex

Sign in with a ChatGPT subscription, list models, and stream Codex replies from Blood. The caller owns the conversation, supplies the HTTP services, and chooses where to store tokens. This package uses the ChatGPT Codex backend, not the public OpenAI API-key client.

> Experimental. OpenSSL verifies live TLS and computes PKCE. Integration and Blood dependencies are unaudited. Do not use for production. No fallback to Blood TLS.

Source: [`magimetal/magi-code-blood`](https://github.com/magimetal/magi-code-blood/tree/ebb6f186cf7ff0f80e9e42911f5c6db4228b3d3f) at `ebb6f186cf7ff0f80e9e42911f5c6db4228b3d3f`: `packages/codex`, `scripts/openssl-cc`, `tests/secure-readiness.c` and `tests/secure-unavailable.c`. See the [Magi reusable package catalog](https://github.com/magimetal/magi-code-blood#reusable-blood-packages).

## Install

This package supports Blood 0.0.30. For a standalone demo, save this as `package.blood` in an empty directory outside a workspace. Replace `FULL_COMMIT_SHA` with the full commit ID of the `blood-codex` revision you want to install. The example pins a commit, not a branch or tag. Run `blood pkg lock`. For an existing project, copy the dependency and grants into its configuration. In a workspace, put the grants in `workspace.blood`.

```blood
Package {
    name: "demo"
    entry: "demo.main"
    toolchain: "0.0.30"
    caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler]
    deps: [Dep { name: "codex", source: .Git {
        url: "https://github.com/magimetal/blood-codex.git"
        rev: "FULL_COMMIT_SHA"
    }, allow_ffi: true, caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }]
    grants: [
        Grant { source: .Blood, via: ["codex", "http"], caps: [.Clock, .Fs, .Net, .Process, .Random, .Scheduler] }
        Grant { source: .Blood, via: ["codex", "http", "schedule"], caps: [.Clock] }
        Grant { source: .Blood, via: ["codex", "http", "tls"], caps: [.Fs] }
        Grant { source: .Blood, via: ["codex", "http", "tls.io"], caps: [.Fs, .Net] }
    ]
}
```

The client needs a clock and scheduler for retries and cancellation, filesystem access for credentials, randomness for login and network access for requests. Blood's HTTP stack also requires `.Process`. Codex starts no process. Keep the transitive grants for HTTP, scheduling and TLS even for the offline example.

Review [secure.c](secure.c) before granting `allow_ffi`. The native `codex_ssl_*` bindings use OpenSSL and macOS DNS-SD. Live connections require IPv4 and use `/etc/ssl/cert.pem`, not personal Keychain certificates.

On Apple silicon macOS, install Apple command line tools and run `brew install openssl`. The OpenSSL wrapper requires Apple Clang 17 or newer at `/usr/bin/clang`. Clone the library outside your consumer project. Use the same `FULL_COMMIT_SHA` as in `package.blood`. Review the source and wrapper at that commit before building.

```sh
git clone https://github.com/magimetal/blood-codex.git &&
git -C blood-codex checkout --detach FULL_COMMIT_SHA &&
export BLOOD_CC="$PWD/blood-codex/scripts/openssl-cc"
```

Return to your consumer directory in the same shell. The wrapper uses Homebrew’s OpenSSL prefix unless you set `OPENSSL_PREFIX` to an absolute path to an installed SDK. The native adapter accepts OpenSSL 3 or 4. The standalone checks were exercised on macOS 27.0.1 arm64 with OpenSSL 4.1.1. Other OpenSSL versions, Intel macOS, Linux, Windows and clean-host setup are unverified. Without the wrapper, local builds use an unavailable stub and this example exits 2.

Use an installed SDK for Git dependencies. Blood checks native header locations for external packages. It rejected OpenSSL headers copied under a temporary directory even though they worked for local workspace builds.

## Example

Save as `main.blood`. Run `blood check` and then `blood run --release --frozen`. The example checks backend readiness and builds a request locally. The executable needs no sign-in and makes no network calls.

```blood
namespace demo

pub fn main() -> u8 {
    provide { std.sys.Host, std.tasks.PoolTasks, codex.Secure, codex.Verified(codex.SYSTEM_CA) } {
        if !codex.live_ready() { return 2 }
        let request = codex.Request {
            model: "gpt-5.4"
            tier: codex.resolve_tier(.Fast, "gpt-5.4", [])
            instructions: "Answer briefly."
            thread: "example-thread"
            items: [.User { text: "Hello" }]
        }
        if !request.body().contains("priority") { return 1 }
        request.tier = .None
        if request.body().contains("service_tier") { 1 } else { 0 }
    }
}
```

## Public API

Use `Client` for login, discovery and replies. For offline work, pass catalog JSON to `parse_models`. Inspect `Model.name` and `Model.efforts`, or serialize input with `Item.wire()` and `Request.body()`. Supply valid JSON for `Request.tools` and preserve provider data in `.Raw`.

Helpers that call the network methods can declare `needs { codex.Web, std.sys.Fs }`. Install `Secure` and `Verified` at the executable root as shown above. Leave native handles and credential writes to the client. Never log `Tokens` or serialized credentials.

For a custom HTTPS request, call `codex.connect_https(mut req, cancel)` with `codex.Web` and the `Secure` and `Verified` providers shown above. Use an HTTPS URL with an ASCII DNS name (use Punycode for internationalized names) and no userinfo. The call rejects IP literals and names with an underscore or a trailing root dot. It refuses `localhost` by default. It returns `Failure.Unavailable` if the live backend is not ready. For tests only, pass `true` as the third argument (`allow_loopback`). This mode accepts only `https://localhost:<port>`, skips DNS and dials `127.0.0.1`. It still verifies the certificate chain and `localhost` name against the roots supplied to `Verified`.

The call checks cancellation during DNS, TCP and TLS. For live connects, it checks the full DNS batch before dialing and uses only global IPv4 addresses. The connect budget is 10 seconds or the shorter nonzero request connect or total timeout. The call deducts elapsed connect time from a nonzero total timeout. It sends no HTTP request and does not fall back to another transport.

Pass the same request, returned stream and cancel token to `http.HttpStream.open_tls_with_cancel` under the same TLS provider. The HTTP method consumes the TLS stream even on error and rejects a URL host that differs from the verified peer name. If you stop before handing off the stream, close it yourself with `http.Tls.close(move stream)`.

## Request a speed

Omit `Request.tier` for Standard. The offline example exercises the Fast compatibility rule for missing metadata. For a real request, read `client.identity()` first, require a bound login, then pass that identity to `client.models(cancel, identity)` and `Request.identity`. Use `codex.resolve_tier(speed, model, models)` with that catalog. Keep the original model on the request. Discard offers and reports when the login changes.

Fast uses the advertised ID or legacy `priority`. Only absent tier metadata allows the GPT 5.4+ fallback. Ultrafast requires the exact `ultrafast` ID. Both can cost more. The validated tier sets the Responses body and routing hint together. Read `Answer.reported` only after success. Missing, `default` and `auto` do not confirm a requested tier. No report guarantees faster service.

## Sign in and stream

1. Create a `codex.Client` with `store` set to a dedicated token file in a private directory. Create that directory first. Keep the file out of logs and version control.
2. Call `client.start_login()` and open the returned `Login.url` in a browser. Call `client.finish_login(move login, cancel)` to wait for the browser callback on port 1455, or pass the full redirect URL to `client.finish_pasted(move login, url, cancel)` when the browser is on another machine. Treat the redirect URL as a secret. Consume unused challenges with `codex.Login.discard(move login)`.
3. Get an available model with `client.models(cancel)`. Set `Request.model` from that list and keep `Request.thread` stable for the conversation.
4. Call `client.respond(request, cancel, on_update)`. Use the callback for streaming display. On `.Restart`, discard the partial display from the interrupted attempt. Append the final `Answer.items` to the conversation, including opaque `.Raw` items needed for the next request.

Only a completed answer authorizes a tool call. The client allows `MAX_ATTEMPTS` attempts (four) for transient faults such as server errors, rate limits and interrupted streams. A 401 can also trigger one token refresh and replay. Each attempt starts with an empty answer. Do not rerun earlier tools or send an extra continuation on `.Restart`.

Match `Failure.Stream { kind }` for a stream failure and use `Failure.text()` for display. The fixed `StreamFault` variants distinguish output limits, filtering, unfinished or invalid tool calls, malformed events, inconsistent completion and unclassified failures. Quota and full context retain their own errors. Never display or persist raw provider error fields.

Use the same providers as the example for network calls. Keep default service URLs, client ID, version and trust path. The fixture's allow_loopback setting is not a live option. Do not pass untrusted URLs, root files or environment overrides. A failed backend check means live requests are unavailable. Local state still works. See [transport decision](https://github.com/magimetal/magi-code-blood/blob/ebb6f186cf7ff0f80e9e42911f5c6db4228b3d3f/docs/secure-transport.md).

The package refreshes tokens when needed. Call `client.sign_out()` to remove its local token file. Login holds a nonblocking exclusive credential lock until completion or discard. Refresh waits up to 60 seconds for that lock. If sign-out reports storage busy, wait for the writer and check the current login before retrying. For deferred logout, capture the original identity and call `client.sign_out_if(identity)` instead. The client compares both account and login stamp under the removal lock. A replacement stays signed in. A matching stranded marker can be removed.

## Credential storage

Use one private local store and the same client version across processes. Each call pins its original account and login before any refresh wait. Treat `.AccountChanged` and `.Reauthenticate` as terminal. Review the account before explicitly sending a new request; never automatically resubmit prior input after login.

When you queue work, keep the original opaque identity. Call `client.confirm(identity, cancel)` before a later effect and pass the same identity to discovery and Responses. Confirmation waits for a Pending writer without starting a renewal. It doesn't reserve a login. Missing evidence never authorizes reuse. A legacy account without a stamp can use Standard, but cannot establish which explicit login created old history.

For a status display or deadline monitor use `client.observe()`. It returns an identity and state from one observation without waiting for another writer. Refreshing means a writer holds the lock. Check again later. Pending means the marker remained after acquiring the lock. Missing means signed out. Unavailable means the store or lock could not be verified. Neither a matching Pending identity nor a busy writer grants authority.

Use a trusted private directory (0700). New locks start at 0600. A regular, empty, single-link 0644 lock from the old release is narrowed to 0600 under exclusive lock on the same descriptor. Other unsafe modes and linked files fail closed.

The client retains Ready until it has verified the TLS connection and checked cancellation. It then atomically replaces credentials with a private pending record before handing that stream to HTTP. Concurrent callers wait for the writer. If no complete same-account replacement appears, start a new login. `client.sign_in_state()` distinguishes pending from missing. `client.is_signed_in()` returns false for both. Pending can also mean another process is still refreshing. Login replaces this record and sign-out removes it. Never restore an older file to retry refresh.

An unreadable or corrupt record reports Unavailable. Storage failures identify the failed operation without printing a path. If a directory sync fails, the replacement or removal may already be visible. Check current state after fixing storage. Only failures before Pending publication preserve the old record by construction. See [recovery outcomes](https://github.com/magimetal/magi-code-blood/blob/ebb6f186cf7ff0f80e9e42911f5c6db4228b3d3f/docs/secure-transport.md#credential-continuity-and-recovery).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for checks and review guidance.

## License

Copyright (C) 2026 magimetal and contributors. [Apache-2.0](LICENSE), unchanged from the source package.
