# Cutver Plugin Registry

This registry is a declarative index of Cutver plugins regardless of source
language. It supports both `runtime = "wasm"` entries (default, backward
compatible with existing Cutver clients) and `runtime = "process"` entries
invoked via a local command.

The registry holds metadata only. Plugin source code lives in the author's own
repository; official plugins live in `cutver/plugins`. Nothing here is a build
input, so a plugin can ship without this repository changing its code.

## Who it is for

| Reader | Why they are here |
| --- | --- |
| Cutver users | Discover plugins and install or configure them consistently. |
| Plugin authors | Index plugins written in Rust, TypeScript, Python, Go, or any language implementing the Cutver plugin contract. |
| Maintainers | Review one small, uniform file per plugin. |

## The entry format

One TOML file per plugin at `plugins/<name>.toml`. The file stem must equal
`name`, so `plugins/github-releases.toml` declares `name = "github-releases"`.

### WASM entry (default)

```toml
name = "github-releases"
description = "Generates release notes grouped by change type with contributors and changelog links."
author = "cutver"
tier = "official"
repository = "https://github.com/cutver/plugins"
capabilities = ["changelog.v1"]

[[release]]
version = "0.1.0"
url = "https://github.com/cutver/plugins/releases/download/github-releases-v0.1.0/github-releases.wasm"
sha256 = "0000000000000000000000000000000000000000000000000000000000000000"
```

### Process entry

```toml
name = "my-plugin"
description = "Generates release notes using any executable."
author = "example"
tier = "community"
runtime = "process"
repository = "https://github.com/example/cutver-my-plugin"
capabilities = ["changelog.v1"]
command = ["npx", "-y", "@example/cutver-my-plugin"]
install = "npm install -g @example/cutver-my-plugin"

[[release]]
version = "0.1.0"
url = "https://github.com/example/cutver-my-plugin/releases/tag/v0.1.0"
```

Top-level fields:

| Field | Rule |
| --- | --- |
| `name` | Non-empty; ASCII letters, digits, hyphens and underscores; equals the file name. |
| `description` | Non-empty one-line summary. |
| `author` | Non-empty publisher name. |
| `repository` | Non-empty `https://` URL for the source. |
| `tier` | One of `official`, `verified`, `community`. |
| `runtime` | Optional. One of `wasm` (default) or `process`. |
| `capabilities` | One or more values from the closed set below. |
| `command` | Required when `runtime = "process"`: non-empty list of non-empty strings. |
| `install` | Optional when `runtime = "process"`: non-empty install command hint. |
| `release` | Required (at least one `[[release]]`) for `wasm`; optional for `process`. |

`capabilities` draws from the closed Cutver set:

| Capability | Operation | Purpose |
| --- | --- | --- |
| `changelog.v1` | `render` | Format release notes from the request Cutver supplies. |
| `manifest.v1` | `read`, `write` | Read or update a project manifest format. |
| `lifecycle.v1` | hooks | Run transactional work around bump and release. |
| `versioning.v1` | `compute` | Derive a version with a custom scheme. |
| `forge.v1` | `sync_notes` | Update published release notes without moving tags. |

Each `[[release]]` table describes one published build:

| Field | Rule |
| --- | --- |
| `version` | Semver, for example `0.1.0` or `0.2.0-rc.1`. Unique within the entry. |
| `url` | `https://` URL. Must end in `.wasm` when `runtime = "wasm"`. |
| `sha256` | Required for `wasm`, optional for `process`. Exactly 64 lowercase hexadecimal characters. |

## What the tiers mean

| Tier | Meaning |
| --- | --- |
| `official` | Maintained in `cutver/plugins` by the Cutver maintainers. |
| `verified` | Third-party. A maintainer has reviewed the source and the published artifacts. |
| `community` | Third-party. Indexed as-is, with no review or endorsement. |

`community` is not a warning label, it is a statement of what happened: nothing
was reviewed. Read the source before installing or running a plugin.

## Submit an entry

1. Fork this repository.
2. Add `plugins/<name>.toml` matching the schema above.
3. Open a pull request.
4. CI validates the fixture suite and all entries; fix anything it reports.
5. A maintainer reviews and merges.

Before opening the pull request, run the same checks locally:

```sh
bash scripts/test_validate.sh
python3 scripts/validate.py --index plugins/index.json plugins/*.toml
```

Contributor checklist:

- [ ] The file name equals the `name` field.
- [ ] `tier`, `runtime` (when set), and every `capabilities` value come from the allowed sets.
- [ ] For `wasm`, every release `url` ends in `.wasm` and includes a 64-char lowercase `sha256`.
- [ ] For `process`, `command` is a non-empty list of non-empty strings.
- [ ] No two releases in the entry share a `version`.

## Repository layout

| Path | Contents |
| --- | --- |
| `plugins/` | One entry file per plugin plus `index.json`. |
| `scripts/` | The validator and its fixture test. |
| `tests/fixtures/` | Known-valid and known-invalid entries. |
| `.github/workflows/` | CI that runs the validator. |

## License

MIT. See the license file for the full text.
