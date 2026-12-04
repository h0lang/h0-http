# h0-http

**A 40.9 KB zero-dependency native HTTP/1.1 static file + REST JSON API server written in pure [H0](https://github.com/h0lang/h0) — non-blocking 256-peer event loop, MIME auto-detection, Path Traversal defense, built-in `/api/kv` REST CRUD, `/api/health`, and `/api/metrics` in a single static binary.**

[![h0-http CI](https://github.com/h0lang/h0-http/actions/workflows/ci.yml/badge.svg)](https://github.com/h0lang/h0-http/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/h0lang/h0-http?label=release)](https://github.com/h0lang/h0-http/releases/latest)
[![Built with H0](https://img.shields.io/badge/built%20with-H0%20Tape-ff4e7f)](https://h0lang.com)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)

`h0-http` compiles 2 pure-H0 modules (`src/h0-http.h0` + `src/http-core.h0`) into a single **40.9 KB static Linux ELF64 (PIE)** or **56.8 KB Windows PE64** executable with **zero external dependencies** (no nginx, no Node.js, no Python, no libc).

> Prebuilt Linux x64 and Windows x64 binaries are attached to [GitHub Releases](https://github.com/h0lang/h0-http/releases/latest).

## Install with Homebrew (Linux x86_64)

```sh
brew install h0lang/h0/h0-http
brew test h0lang/h0/h0-http
```

The project-owned [Homebrew tap](https://github.com/h0lang/homebrew-h0) downloads the released v0.1.0 Linux x64 executable and verifies its pinned SHA256. Homebrew and its runtime are separate from the downloaded executable.

The [published-tap installation check](https://github.com/h0lang/homebrew-h0/actions/runs/47411946562) installed and strictly audited the formula, then passed seven exact health, static-file and REST response checks in a pinned official Homebrew Linux amd64 container. `brew test` starts one temporary test server.

---

## Features

- **Non-Blocking Event Loop**: `poll` (Linux) / `WSAPoll` (Windows), up to 256 simultaneous connections, 60 s idle Slowloris timeout, 256 KiB request body cap
- **Static File Server (`--root DIR`)**: Automatic `index.html`, MIME type detection (`.html`, `.css`, `.js`, `.json`, `.svg`, `.png`, `.wasm`, `.txt`, `.h0`), strict Path Traversal blocking (`..`, `\`, NUL, `%2e%2e`, `%2f`, `%5c`)
- **Built-in REST JSON API**:
  - `GET /api/health` → `{"status":"ok","engine":"h0-http","version":"0.1.0"}`
  - `GET /api/metrics` → `{"requests":N,"kv_keys":K,"uptime_ms":T}`
  - `GET / PUT / POST / DELETE /api/kv/<key>` → in-memory REST KV store
- **Security Headers**: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` on every response

## Build & Run

```sh
git clone https://github.com/h0lang/h0.git
git clone https://github.com/h0lang/h0-http.git
cd h0-http

# Linux x64 (40.9 KB static PIE ELF64)
../h0/h0 build "$PWD/src/h0-http.h0" --with "$PWD/src/http-core.h0" -o h0-http

# Serve a directory + REST API on port 8080 (or omit port for ephemeral)
./h0-http 8080 --root ./public

# Run live HTTP + concurrency + security test suite
python3 -B tests/test-http.py ./h0-http
```

## License

Apache 2.0 — part of the [Project H0](https://h0lang.com) native ecosystem.
