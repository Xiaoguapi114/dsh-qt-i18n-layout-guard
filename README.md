# dsh-qt-i18n-layout-guard

English | [中文](README.zh.md)

A [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) (`dsh`) plugin that packages the **`qt-i18n-layout-guard`** agent skill for Qt Widgets projects that keep Simplified Chinese as the canonical translation key.

The skill drives one closed loop: extract Chinese UI keys, validate translations, review runtime language switching, fix text truncation and broken words in the layout, and keep the result under offscreen pixel-level regression checks.

![A fixed-width control cuts an English word at its right border with a red warning badge, while a flexible control wraps the same words completely on two lines inside the green border with a check badge](docs/preview.png)

## What it does

The plugin adds one skill to the skill catalog. It registers no tools, no commands and no UI, imports no other DSH package, and has no npm dependencies or build step: a single Host row mounts the package, and the provider reads the packaged `SKILL.md` to publish the skill.

The skill covers:

- **Key extraction** — scan `.ui`, `.cpp` and `.h` for Chinese UI keys; diff against an existing JSON dictionary or a Qt `.ts` file to list missing entries.
- **Translation validation** — placeholder consistency, empty or residual Chinese text, glossary conformance, and expansion-ratio triage for JSON dictionaries and `.ts` files (with an optional `.inc` sync check).
- **Runtime language switching** — cache the Chinese canonical key, re-render dynamic status text, cover combo boxes, tables, hidden pages, charts, calendars and persisted settings, and block business signals while switching.
- **Anti-truncation layout work** — remove fixed widths that cut words, wrap labels by whole words, step down font sizes within a touch-safe floor, and reserve `elidedText()` for user data only.
- **Offscreen fit checks** — a Qt smoke-test template that asserts no residual Chinese text, no text overflow, no broken words, no widget overlap and stable values across at least two language round-trips at a fixed render resolution (1024×600 touch baseline by default).

## Install

> Published on npm as **`dsh-qt-i18n-layout-guard`**. Install it by package name from the npm registry, or from this GitHub repository / a local checkout.

### DSH Desktop

1. Open **Plugins** → **Add plugin** (中文界面：**插件** → **添加插件**).
2. Paste the package name:

   ```text
   dsh-qt-i18n-layout-guard
   ```

   The GitHub repository URL works too: `https://github.com/Xiaoguapi114/dsh-qt-i18n-layout-guard`.
3. Confirm the source and choose **Install**.
4. If DSH asks for a restart, restart the app, then start a new session. The skill appears in that session's skill catalog.

### Command line

```sh
# npm package name (recommended)
dsh plugin --profile <profile> add dsh-qt-i18n-layout-guard

# GitHub shorthand
dsh plugin --profile <profile> add github:Xiaoguapi114/dsh-qt-i18n-layout-guard

# Full repository URL
dsh plugin --profile <profile> add https://github.com/Xiaoguapi114/dsh-qt-i18n-layout-guard
```

Replace `<profile>` with the profile your host boots (`desktop` for the Desktop app, `web` for `dsh web`, and so on).

### Local checkout

Point **Add plugin** at the absolute directory, or install it by path:

```sh
dsh plugin --profile <profile> add /absolute/path/to/dsh-qt-i18n-layout-guard
```

The installation only links the checkout into the profile; there is nothing to build.

## Use the skill

- Ask for a Qt translation, multi-language switching, truncation or layout-fit task: a model with the `skill` tool discovers and loads the skill on its own.
- Load it explicitly with the `skill` tool and the name `qt-i18n-layout-guard`.
- Invoke it from user input with `/qt-i18n-layout-guard`.

After loading, the skill reports `assets/qt-i18n-layout-guard` inside this package as its resource base, so the `references/`, `scripts/` and `examples/` paths in its instructions resolve from the installed plugin. The helper scripts need Python 3; the offscreen check needs a Qt/CMake build environment.

## What is inside

| Path | Purpose |
|---|---|
| `package.json` | Package manifest; declares `dsh.bundle.patch`, locale exports and the display icon. |
| `cordis.patch.yml` | Bundle layer: inserts one Host row, `id: qt-i18n-layout-guard`, whose `name` is this package. |
| `index.js` | Host plugin: registers a packaged skill provider; discovery reads `assets/qt-i18n-layout-guard/SKILL.md` frontmatter, loading reads the body and exposes the asset directory as the resource base. |
| `assets/qt-i18n-layout-guard/` | The skill itself: `SKILL.md`, `references/`, `scripts/`, `examples/`. |
| `locale/*.json` | Plugin Manager display metadata (English and Chinese). |
| `docs/` | Detail document, feature illustration and market icon. |

## How it works

`cordis.patch.yml` is a bundle layer, so selecting the bundle mounts this package as a Host plugin row. Its `apply` calls `ctx.skills.registerProvider` with a provider that ranks as a packaged skill: project-level and user-level skills with the same name override it, and it never collides with a differently named one. The catalog summary is read from the `description` in `SKILL.md` frontmatter; the full body is read on load. A missing or unreadable `SKILL.md` is logged once and omitted from the catalog instead of failing the profile, and transient read errors are retried on the next discovery.

## Requirements

- DSH `0.2.x` — developed and tested against `0.2.2-rc.5`. The plugin uses only `ctx.skills.registerProvider`, so it does not track individual DSH package versions.
- Python 3 for the three helper scripts under `assets/qt-i18n-layout-guard/scripts/`.
- A Qt/CMake build and test environment for `examples/ui_fit_smoke_template.cpp` and the offscreen checks it enables.

## Disable or uninstall

Switch the plugin off or remove the bundle from **Plugins**; the skill disappears from the catalog on the next session. Nothing in any project is changed by doing so, and no project files are touched by installing it.

## Development

There is no build step.

```sh
node --check index.js

# Install the local checkout into a profile and enable the bundle
dsh plugin --profile <profile> add "$(pwd)"
```

The skill body is plain Markdown under `assets/qt-i18n-layout-guard/`; review the frontmatter stays intact when editing. New sessions (or a plugin reload) pick up changes.

## Community catalog

The plugin is published on npm as `dsh-qt-i18n-layout-guard` and submitted to the [awesome-dsh-plugin](https://github.com/awesome-dsh-plugin/awesome-dsh-plugin) catalog in [PR #21510](https://github.com/awesome-dsh-plugin/awesome-dsh-plugin/pull/21510). After that PR is merged it appears on the catalog site, in the **Plugin Market** tab of [dsh-market](https://github.com/dsh-market/dsh-market), and in the format-1 community index that the DSH **Discover** tab and the `plugin_market` tool read; each listing installs the npm version.

## License

[MIT](LICENSE)
