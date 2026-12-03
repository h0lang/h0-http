# Insomnia CLI replay for the native H0 HTTP fixture

This Windows x64 example runs the official Inso CLI 13.5.0 against the released h0-http 0.1.0 executable. It uses current after-response scripts with `inso run collection`, rather than legacy unit test suites.

The nine-request scenario covers health, a missing key, create/read/update/delete, a deleted key and a static HTML file. It checks status codes, exact application bodies and a security header. A direct pass makes nine requests to the native server and passes 27 assertions. A separate diagnostic pass repeats the scenario through a Python relay and passes the same 27 assertions. Finally, an intentionally wrong expected status of 599 fails against the native health response of 200; Inso exits with code 1.

The replay needs Python 3.10 or later and the official Inso executable. The server itself is a 56,832-byte native executable. Inso and Python are separate client and test dependencies. No account, API key, model or Docker is required for this local replay.

## Prepare the released programs

Download the [h0-http Windows executable](https://github.com/h0lang/h0-http/releases/download/v0.1.0/h0-http-windows-x64.exe) and the official [Inso 13.5.0 Windows ZIP](https://github.com/Kong/insomnia/releases/download/core%4013.5.0/inso-windows-13.5.0.zip). Extract `inso.exe` from the ZIP. Keep the downloads in a directory you own.

Check SHA-256 with PowerShell `Get-FileHash -Algorithm SHA256`:

| File | SHA-256 |
| --- | --- |
| h0-http-windows-x64.exe | `e6e9e5945d595dd8f78587b7f34910518b5a1fd69a154e80ef8221650c5d2e66` |
| inso-windows-13.5.0.zip | `74e090c3b9b18106e2e78f4e09e87391f2ffa6887ce0bebfeed454786b782b3d` |
| extracted inso.exe | `9901f8f78901487e23703dd8ca8760e16cc1cdd4dc1b74f3de82f445b17ab410` |

From this example directory, pass the two executable paths and a short existing output parent:

```powershell
python -B .\run-trial.py D:\tools\h0-http-windows-x64.exe D:\tools\inso.exe D:\tmp
```

Create `D:\tmp` first if necessary. Substitute paths on your own machine. A short output path matters: Inso's packaged native library extraction can exceed Windows path limits under a deep directory. This replay creates a fresh `inso-<unique-id>` directory, prints its location, and retains it for inspection. It does not change your installed Insomnia application data.

## Inspect the evidence

The run directory contains the generated Insomnia export collections, direct and relayed JSON reports, stdout and stderr, relay application records, `verified.json` and `cleanup.json`. The harness exits successfully only when both positive passes succeed, all 54 positive assertions pass, the wrong-status control fails and the relayed application records match the fixture. It then stops and reaps its own server process. Python optimization does not remove these checks.

The relay records ten application request/response pairs, including the failed-expectation control. These are not raw packet captures: the relay normalizes Host, connection framing and hop-by-hop headers, and its header dictionary collapses duplicate header names. Direct compatibility is checked separately without that relay. The fixture only exercises local unencrypted HTTP; this result does not establish TLS, authentication, proxy compatibility, concurrency, performance or complete Insomnia conformance.

Child process temporary files, application data and packaged-library cache are routed into the fresh output directory. Inso analytics are disabled with its supported `INSO_TELEMETRY_DISABLED` environment variable. The code supplies its own export and configuration paths and does not read a user's existing Insomnia database. Executable hashes identify the programs at startup; this is a functional replay for files you control, not a defense against a hostile local process replacing files during execution.

Tested on Windows x64 with Inso 13.5.0. The repository's regular build CI does not run this optional third-party-client replay. No Linux or desktop Insomnia compatibility is claimed by this example.

Prepared with AI assistance. This example follows the repository's Apache-2.0 license. Insomnia and its dependencies retain their own licenses.

Official references: [run collection](https://developer.konghq.com/inso-cli/reference/run_collection/), [configuration](https://developer.konghq.com/inso-cli/configuration/), and [after-response testing](https://developer.konghq.com/insomnia/test/).

To check owned-process cleanup when either startup thread fails, run:

```powershell
python -B .\test_startup_cleanup.py D:\tools\h0-http-windows-x64.exe D:\tools\inso.exe D:\tmp
```

This fault injection launches real owned server processes, forces each startup thread to fail in turn, and checks that the child is reaped, both child pipes are closed and any relay socket is closed. The supervisor creates and retains each real native process before releasing it to the replay worker. After launch, each injected case has an eight-second deadline; the supervisor reaps its owned process even if replay cleanup blocks. Late worker launch requests are cancelled without creating a child. It does not run the client collections.
