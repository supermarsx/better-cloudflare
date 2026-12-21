# Better Cloudflare

[![CI](https://img.shields.io/github/actions/workflow/status/supermarsx/better-cloudflare/ci.yml?branch=main&label=CI&logo=githubactions&logoColor=white)](https://github.com/supermarsx/better-cloudflare/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/supermarsx/better-cloudflare?sort=date&display_name=tag&label=release&logo=github&color=e05d44)](https://github.com/supermarsx/better-cloudflare/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue?logo=opensourceinitiative&logoColor=white)](license.md)
[![Docs](https://img.shields.io/badge/docs-read%20the%20guides-8A63D2?logo=markdown&logoColor=white)](https://supermarsx.github.io/better-cloudflare/)

Manage DNS records across Cloudflare zones from a desktop app for Windows, macOS and Linux. Preview imports, copy records between zones, and apply bulk changes without switching between dashboard tabs.

![The DNS records table for a zone, showing per-record type badges, inline content, comments, TTL and proxy toggles, with workspace tabs across the top](docs/screenshots/dark/dns-records-table.png)

## Quick start

1. [Download a release](https://github.com/supermarsx/better-cloudflare/releases/latest) for your OS and architecture. Windows offers Setup, MSI and a portable executable; macOS uses a DMG; Linux offers AppImage, DEB, RPM and Flatpak.
2. Open the app and choose **Add new key** from the API Key menu. Use a Cloudflare token scoped to the zones and permissions you actually need.
3. Open a zone to inspect its records. Export a backup and review the selection before making changes: **bulk actions write to live DNS**.

Downloads are not code-signed or notarized. [Verify your download](.github/release_security.md). The portable Windows executable needs WebView2; the app does not update itself.

## Explore

- [Screens and features](https://supermarsx.github.io/better-cloudflare/screens.html): illustrated walkthroughs of record editing, import/export, zone comparison and more.
- [Security model](https://supermarsx.github.io/better-cloudflare/security.html): credential storage, passkeys and platform limits. The optional AI assistant is experimental; grant write tools only when needed.
- [Full documentation](https://supermarsx.github.io/better-cloudflare/) · [Build and test](docs/development.md)

## Community

[Contributing](contributing.md) · [Code of conduct](code_of_conduct.md) · [MIT license](license.md)
