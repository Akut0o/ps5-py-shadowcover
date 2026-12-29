# Changelog

## 0.3.0 — 2026-12-29

### Fixed
- Game list now reads ShadowMountPlus `title_name` (the old UI looked for `name`, so titles could be missing).
- The local UI accepts `localhost` as well as `127.0.0.1`.
- FTP permission errors are no longer treated as “file missing”.
- Remote paths are normalized and `..` is rejected before any FTP command.
- Title IDs and restore/import paths are validated so a crafted ZIP or backup folder cannot write outside the managed artwork files.
- `param.json` is decoded as UTF-8 (BOM allowed) and rewritten as UTF-8, including Japanese and German titles.
- The repository ignore file is now `.gitignore` (it was stored as `_.gitignore`).

### Added
- Backup history: every write snapshots the current console files first. Originals are kept separately. Restore per snapshot, per game, or for every backed-up game.
- Writes are refused unless the backup succeeds. Destructive actions require an explicit confirmation in the UI.
- Image assistant: format/size checks, cover-crop to 512×512 (`icon0`) and 3840×2160 (`pic0`/`pic1`), drag and drop, and a home-screen tile preview.
- `param.json` validation, protected-field warnings, and a diff preview before save.
- Per-language titles and default language, plus “same name for every language”.
- Search, filter and sort of the game list. Dark/light theme and a mobile layout.
- Connection profiles, LAN scan for port 10101, and clear warnings when the ShadowMountPlus API or FTP is missing.
- Firmware note: the tool cannot read the PS5 firmware; it reports payload reachability instead.
- After a write: hint that the home screen may need the game closed or a reboot. Optional ShadowMountPlus rescan. No remote reboot.
- CSV export/import and batch rename.
- Shareable cover/title packs (ZIP). Backup ZIP export/import remains.
- Optional SteamGridDB lookup with the user’s own API key. Local images always work.
- Mock mode (`--mock`) with a local PS5 file tree and a fake ShadowMountPlus API.
- Tests, Dockerfile, Windows build script, and GitHub Actions.

## 0.2.0 — 2026-12-28

- Full artwork backup of every game.
- Backup export and import as ZIP.

## 0.1.0 — 2026-12-28

- First release: browser UI, rename, artwork replace, param.json editor, original backup and restore.
