# Release security contract

Automated desktop releases retain the `YY.N` tag format and exactly thirty-two
downloadable assets: sixteen packages, each with one SHA-256 file, covering
Linux, macOS, and Windows on x64 and arm64.

| Platform | Per architecture                           |
| -------- | ------------------------------------------ |
| Linux    | `.AppImage`, `.deb`, `.rpm`, `.flatpak`    |
| macOS    | `.dmg`                                     |
| Windows  | NSIS `-setup.exe`, `.msi`, portable `.exe` |

Asset names carry the release tag: `better-cloudflare-<tag>-<platform>-<arch>`
plus the format's extension, as in
`better-cloudflare-26.11-windows-arm64-setup.exe`. The tag is only reserved
once every platform has built, so build jobs stage unversioned names into their
isolated artifact and the publish job renames them while aggregating. The
mapping between the two lives in one function, and the contract test pins the
complete thirty-two-name set at a representative tag.

Because the names now vary per release, a fixed
`/releases/latest/download/<name>` URL no longer resolves. Read the asset list
from the releases API rather than hard-coding a file name.

The Windows portable `.exe` is the unpackaged binary: it runs without
installation but, unlike the two installers, cannot install the Microsoft Edge
WebView2 runtime, which must already be present. The app checks for that
runtime before it builds its window and exits with a native error dialog
naming the download, rather than failing invisibly.

The `.deb` and `.rpm` declare their runtime libraries — WebKitGTK 4.1, GTK 3
and OpenSSL 3 — so a package manager refuses to install them somewhere they
could not run. Those packages deliberately rely on the system WebKitGTK, which
is why they are a fraction of the AppImage's size.

Before publication, the workflow:

- globally serializes the publication stage;
- requires the release commit to still be the remote `main` tip before tag
  allocation and immediately before publication;
- validates each platform artifact in an isolated directory;
- inspects the built application executable as ELF, Mach-O, or PE and rejects
  the wrong architecture;
- verifies every checksum, downloads the draft again, and compares every byte
  with the build output;
- creates GitHub/Sigstore build-provenance attestations and requires the exact
  source commit and reusable signer workflow without adding files to the
  thirty-two-asset release contract;
- pins release builds to Node 24.18.1 and Rust 1.97.1;
- refuses to overwrite release assets and safely removes a failed draft and
  newly reserved tag only when both still target the expected commit.

Consumers should verify both controls:

```sh
sha256sum --check better-cloudflare-PLATFORM-ARCH.EXT.sha256
gh attestation verify better-cloudflare-PLATFORM-ARCH.EXT \
  --repo supermarsx/better-cloudflare \
  --signer-workflow supermarsx/better-cloudflare/.github/workflows/autopublish.yml \
  --signer-digest EXPECTED_COMMIT_SHA \
  --source-digest EXPECTED_COMMIT_SHA \
  --source-ref refs/heads/main
```

## OSV lockfile gate

CI checks `package-lock.json` and `Cargo.lock` with OSV-Scanner v2.8.0. The image is pinned to the verified digest in the CI and security workflows. The policy validator rejects unlisted exceptions, stale package versions, expired waivers, and regressions below the recorded dependency floors. Release jobs depend on this check.

### OSV exception register

No advisory is ignored. The updated workspace no longer resolves the package versions in the retired exceptions. A valid policy is not proof of a clean scan: the scanner still evaluates both lockfiles.

## Secret scanning gate

GitHub's native secret scanning and push protection are enabled on this public
repository. Native scanning is an alert stream and a push-time block, not a
pull-request status check, its non-provider (generic) patterns are disabled, and
its partner pattern set does not cover Porkbun, Namecheap, Name.com or this
application's own MCP bearer tokens. The `secrets` job in
`.github/workflows/security.yml` therefore adds a merge-blocking check with a
repository-specific rule set rather than replacing the native control.

The job runs Gitleaks 8.30.1, fetched by version from the upstream release and
rejected unless the archive hashes to
`551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb`. Pull
requests scan only the commits the pull request adds
(`--log-opts="--no-merges $PR_BASE_SHA..$PR_HEAD_SHA"`); every other event
scans the full history. Neither invocation uses a baseline, a rule filter or a
softened exit code, and the job needs no repository secrets, so it behaves
identically for pull requests from forks.

Before scanning, `.github/scripts/validate-secret-policy.py` fails closed
unless:

- the policy lives at `.github/gitleaks.toml` and extends, rather than
  replaces, the upstream Gitleaks ruleset;
- the rule identifiers are exactly the reviewed set below, each with a
  description, a compiling regex and lowercase keywords;
- global allowlists suppress by path only, apart from the single reviewed
  value-scoped entry below, which is held to its exact anchored literal and may
  not carry a `paths` or `condition` key;
- the allowlist path set is exactly the reviewed set below and no entry matches
  any protected canary path under `src/`, `src-tauri/`, `test/`, `docs/`,
  `app/`, `scripts/`, `.github/workflows/` or a dotenv file;
- the register below still names its owner and its unexpired review date and
  documents every rule and every allowlist path, with the value-scoped entry
  **tabled** rather than merely mentioned in prose;
- no unreviewed `.gitleaksignore` sits at the repository root (see below);
- the workflow retains the pinned version, the pinned digest, the digest
  verification, the diff/history split, `--ignore-gitleaks-allow` on both scans
  and no `continue-on-error`.

### Suppression channels, and why only one is open

Gitleaks honours more than the policy file. Each of these was measured against
8.30.1 and then closed, so that `.github/gitleaks.toml` is the only way to
suppress a finding in this repository:

| Channel                                                                            | Status                                                                                                                                                                                                                                               |
| ---------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Repository-root `.gitleaksignore`                                                  | **Auto-read.** A fingerprint listed there suppresses the finding, and `--gitleaks-ignore-path` pointed at an empty file elsewhere does **not** override it. The validator therefore refuses to run while a root `.gitleaksignore` carries any entry. |
| `.gitleaksignore` in a subdirectory                                                | Not honoured by gitleaks; nothing to close.                                                                                                                                                                                                          |
| `gitleaks:allow` comment on the offending line                                     | **Was a bypass** — a planted Porkbun key with that comment went undetected. Both scan steps now pass `--ignore-gitleaks-allow`, and the validator requires it.                                                                                       |
| `[allowlist]` (singular), rule-level `allowlist` (singular), `[extend] path`/`url` | Rejected already: the validator allows only the exact top-level and rule key sets.                                                                                                                                                                   |
| `--baseline-path`, `--enable-rule`, `--exit-code`                                  | Rejected already: the validator forbids them on both scan steps.                                                                                                                                                                                     |

### Ref scope of the history scan

The `secrets` job checks out with `fetch-depth: 0`, which creates a
remote-tracking ref for every branch, and the history scan is deliberately not
range-limited. Measured: a commit reachable **only** from
`refs/remotes/origin/*` — not an ancestor of `HEAD`, on no local branch — is
still scanned. So the gate covers every pushed branch, not just `main`. That is
the safe direction (a secret pushed to a side branch is caught rather than
missed), but it has two consequences worth knowing: a leak on an abandoned
branch reds `main` until the branch is deleted and the object is gone, and the
failure will name a commit that is not in `main`'s history.

### Secret scanning rule register

Owner for every entry: Better Cloudflare security maintainers. Review and
expiry date for every entry: 2026-10-30.

The upstream Gitleaks ruleset already covers `cloudflare-api-key`,
`cloudflare-global-api-key`, `cloudflare-origin-ca-key`, `anthropic-api-key`,
`anthropic-admin-api-key`, `openai-api-key`, `gcp-api-key` and the generic
high-entropy rules. Each rule below closes a gap that ruleset leaves for the
credentials this application handles.

| Rule                           | Credential                                                                | Gap it closes                                                                                                       |
| ------------------------------ | ------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------- |
| `bc-cloudflare-api-token`      | Cloudflare scoped API token (40 URL-safe base64 characters)               | Upstream needs the literal word "cloudflare" beside the value, so `CF_API_TOKEN=` in a dotenv or CI file is missed. |
| `bc-cloudflare-global-api-key` | Cloudflare Global API key (37 lowercase hex characters)                   | Same keyword limitation; this rule keys on the `X-Auth-Key` header the registrar client actually sends.             |
| `bc-cloudflare-auth-email`     | Cloudflare account e-mail paired with a Global API key                    | The paired `X-Auth-Email` value is half of the credential and has no upstream rule at all.                          |
| `bc-porkbun-api-key`           | Porkbun `pk1_<64 hex>` API key and `sk1_<64 hex>` secret key              | No upstream Porkbun rule exists.                                                                                    |
| `bc-godaddy-sso-key`           | GoDaddy `sso-key <key>:<secret>` authorization pair                       | No upstream GoDaddy rule exists.                                                                                    |
| `bc-namecheap-api-key`         | Namecheap `ApiKey` (32 hex) presented with its `ApiUser`                  | No upstream Namecheap rule exists.                                                                                  |
| `bc-name-com-api-token`        | Name.com API token                                                        | No upstream Name.com rule exists.                                                                                   |
| `bc-mcp-bearer-token`          | Bearer token protecting this application's MCP server                     | An application-specific credential with no vendor rule anywhere.                                                    |
| `bc-ai-provider-api-key`       | Anthropic `sk-ant-<prefix>-` variants and legacy 48-character OpenAI keys | Upstream pins `api03`/`admin01` and the modern `T3BlbkFJ` shapes only.                                              |

`bc-cloudflare-auth-email` carries the only value-shaped allowlist in the
policy: addresses in the RFC 2606 / RFC 6761 reserved domains (`example.com`,
`example.net`, `example.org`, `.test`, `.invalid`, `.localhost`, `.local`)
cannot identify a real Cloudflare account.

### Secret scanning allowlist register

Owner for every entry: Better Cloudflare security maintainers. Review and
expiry date for every entry: 2026-10-30.

Every entry is path-scoped to a named file or to a git-ignored generated tree,
apart from the single value-scoped entry recorded below it. There is
deliberately no entry that suppresses "anything under `test/`" or "anything that
looks like a fixture": the repository's fixture credentials
(`e2e/auth-errors.spec.ts`, `e2e/login-key-management.spec.ts`, the Rust test
tokens and the documentation examples) are written as obviously fake strings
and are expected to survive a scan unsuppressed.

> **Before adding a `paths` entry for a source file: don't.** `paths` in a
> global allowlist is a _file filter_, not a qualifier. It does not mean "ignore
> the reviewed value in this file", it means "stop scanning this file" — in a
> `gitleaks dir` run the file is dropped before any rule executes, so every
> credential shape in it goes unseen, including ones added later.
> `condition = "AND"` does not contain it; AND constrains the git scan only.
> Measured with Gitleaks 8.30.1: with `import.rs` named in a `paths` entry, a
> Porkbun key planted in that file went **undetected** by `gitleaks dir` and the
> scan read exactly 46142 fewer bytes — the size of the file. The entries below
> are paths only where skipping the whole file is the intent. To silence one
> value in real source, scope it by value, as the value-scoped entry does.

| Path pattern                        | Class              | Rationale                                                                                                                                                                                                               |
| ----------------------------------- | ------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `(^\|/)node_modules/`               | generated          | Installed dependencies; git-ignored, so nothing here can reach a commit. Excluding it keeps a local `gitleaks dir` run equivalent to the CI git scan.                                                                   |
| `(^\|/)target/`                     | generated          | Cargo build output; git-ignored.                                                                                                                                                                                        |
| `^\.next/`                          | generated          | Next.js build cache; git-ignored.                                                                                                                                                                                       |
| `^out/`                             | generated          | Static export output; git-ignored.                                                                                                                                                                                      |
| `^dist(-ssr)?/`                     | generated          | Legacy bundler output; git-ignored.                                                                                                                                                                                     |
| `^test-results/`                    | generated          | Playwright evidence; git-ignored.                                                                                                                                                                                       |
| `^data/`                            | generated          | Local application state, which is the one place a real credential legitimately exists on a developer machine; git-ignored.                                                                                              |
| `^package-lock\.json$`              | integrity digest   | Every high-entropy string is a published npm integrity hash. Contents are fully determined by `package.json`.                                                                                                           |
| `^Cargo\.lock$`                     | integrity digest   | Every high-entropy string is a published crate checksum. Contents are fully determined by `Cargo.toml`.                                                                                                                 |
| `^e2e/fixtures/demo-workspace\.ts$` | screenshot fixture | Fictional by construction: RFC 2606 `.test` domains, RFC 5737/3849 documentation IP blocks, and literal placeholders (`demo-ciphertext`, `demo-token-not-a-real-credential`). Scoped to this exact file, not to `e2e/`. |
| `^e2e/fixtures/demo-panels\.ts$`    | screenshot fixture | Same harness, same construction. Scoped to this exact file.                                                                                                                                                             |
| `^\.github/gitleaks\.toml$`         | policy             | The policy necessarily spells out the credential shapes it detects.                                                                                                                                                     |

#### Value-scoped entry

Four entries are scoped to a literal value rather than to a path. Every regex
is anchored to the whole secret, so each suppresses exactly one string and
nothing that merely contains it. No rule is disabled and no file is excluded.

Three of the four are the planted credentials in
`test/diagnosticsReport.test.ts` — the test whose whole purpose is to prove the
diagnostics report never publishes one. Their values say so: one is literally
`mcp-bearer-token-MUST-NEVER-BE-PUBLISHED`. The test asserts over the entire
serialised payload that none of them appears, so deleting the fixtures would
delete the only evidence that a report is safe to paste into a public issue.

The dev-server identity fixture is tabled twice, as the base64 literal and as
its decoded form, because Gitleaks scans decoded content as well as the source
text: one fixture produces two findings, and both have to be named. Verified
with Gitleaks 8.30.1 against the full history: the scan reports exactly these
findings, and the four regexes clear all of them while every rule stays live.

| Value                                            | Class        | Rationale                                                                                                                                                                                                                                                                                                                                                                                       |
| ------------------------------------------------ | ------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `^mQINBGRhbmRvbUtleURhdGFGb3JUZXN0aW5nT25seQ==$` | test fixture | The OPENPGPKEY row of the `(record type, sample content)` table that drives the DNS record-type validation tests in `src-tauri/crates/bc-dns-tools/src/import.rs`, inside that file's `#[cfg(test)] mod tests`. Not a credential: it decodes to the OpenPGP public-key packet header `99 02 0d 04` followed by the ASCII text `dandomKeyDataForTestingOnly`, so it carries no key material.     |
| `^Zm9vYmFyYmF6cXV1eHdvbWJhdHNxdWlkb2N0bzEyMzQ1$` | test fixture | The dev-server identity fixture in `test/diagnosticsReport.test.ts`. Not a credential: 43 characters of base64url standing in for the per-launch token from `src/lib/dev-identity.ts`, present so the test can assert the report excludes a value no credential pattern can recognise. Suppressed, not rewritten: `gitleaks git` attributes the finding to the commit that introduced the line. |
| `^foobarbazquuxwombatsquidocto12345$`            | test fixture | The same fixture as the row above, decoded. Gitleaks scans base64-decoded content as well as the literal, so one fixture yields two findings and both must be named. Nonsense words by construction.                                                                                                                                                                                            |
| `^mcp-bearer-token-MUST-NEVER-BE-PUBLISHED$`     | test fixture | The MCP bearer-token fixture in `test/diagnosticsReport.test.ts`, planted in a field the report builder never reads so that structure, not filtering, is what removes it. The value names its own purpose. Suppressed, not rewritten, for the same history reason.                                                                                                                              |

The entry deliberately carries no `paths` filter, and the validator refuses one,
even though scoping it to `import.rs` reads as narrower. A `paths` filter in a
global allowlist is a file filter, not a qualifier: in a `gitleaks dir` scan it
drops the whole file before any rule runs. Measured with Gitleaks 8.30.1, a
Porkbun key planted in `import.rs` goes undetected by `gitleaks dir` once that
file is named in a `paths` entry, and the scan reads exactly the file's 46142
bytes less. `condition = "AND"` does not prevent it; it constrains the git scan
only. With the value-only entry, both `gitleaks git` and `gitleaks dir` still
flag the planted key while the fixture stays suppressed.

The value is suppressed rather than rewritten because the gate scans the full
history on every push to `main`. The finding is attributed to the commit that
introduced the line (`5972d00`, 2026-08-10), so editing the fixture today cannot
clear it. Measured with Gitleaks 8.30.1: replacing the value produces two
findings rather than none, because the historical one persists and a plainer
base64 stand-in trips the same entropy rule on its own.

Verified with Gitleaks 8.30.1 and this policy: the full commit history and the
working tree both report zero findings. Between 2026-08-10 and this entry the
history scan reported exactly one finding, the fixture above; the pull request
scan was unaffected because it only covers the commits in the pull request.

## Explicit residual controls

The generated executables are not Authenticode-signed, Apple Developer
ID-signed/notarized, or Linux package-signed. Build provenance authenticates the
repository workflow and commit, but it is not a substitute for platform code
signing. Those controls require separately protected signing identities and
secrets.

Repository administrators must still protect `main`, require the CI and
security checks, restrict bypasses, protect the `production-release`
environment, and enable Dependabot alerts. These are external repository
settings and are intentionally not changed by workflow code.

GitHub Pages must stay on the built-in Jekyll build, sourced from `main` at
`/docs`. It publishes the documentation site, not the application. Switching
the source to Actions would break it: there is no longer a workflow that
publishes a Pages artifact, and the previous one deployed the web application
export over the documentation on every push.

The former `PAGES_ADMIN_TOKEN` bootstrap path is no longer used. Remove that
repository secret if it still exists.
