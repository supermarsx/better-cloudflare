# Contributing to Better Cloudflare

Start with the [development guide](docs/development.md) for the toolchain, local desktop build and test commands. Small, focused changes are easiest to review. Open an issue before a large redesign so nobody spends a weekend building the wrong thing.

- **Report a bug:** include your app version, platform, expected result and the smallest repeatable example. Use a reserved domain such as `example.test` and synthetic record values. Never post account IDs, tokens, zone exports, provider keys or screenshots of private DNS.
- **Change behavior:** add a regression test that fails before the fix. For changes to bulk edits, previews or imports, check cancellation and confirm unrelated records remain untouched. Don't use a production zone for tests.
- **Change the UI:** update the affected [screen guide](docs/screens.md) with the documented demo-data screenshot harness.
- **Before opening a PR:** run `npm run check` and the relevant tests from the development guide. Say which platform and paths you tested and which you couldn't. Review the [code of conduct](code_of_conduct.md).
