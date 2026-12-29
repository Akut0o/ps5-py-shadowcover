# ShadowCover

`ps5-py-shadowcover`

Edit the names, cover art and `param.json` of games installed on a jailbroken PS5, from a browser on your PC.

The tool reads the game list from the [ShadowMountPlus](https://github.com/drakmor/ShadowMountPlus) API and writes files over FTP. It does not download games or game packages.

Deutsche Anleitung: [README.de.md](README.de.md)

## Features

- Game list with icons, search, filter and sort
- Rename in every language, or edit `localizedParameters` per language and default language
- `param.json` editor with protected fields, validation, and a diff preview before save
- Image assistant: drag and drop, format checks, crop/resize to PS5 sizes, home-screen tile preview
- Automatic backup of every file the tool touches, write history, and restore per snapshot, per game, or for all games
- CSV batch rename, backup ZIP export/import, shareable title/cover packs
- Connection profiles, LAN scan, and warnings when FTP or ShadowMountPlus is missing
- Optional SteamGridDB lookup with your own API key (local images always work)
- Dark/light theme and a mobile layout
- Mock mode for trying the UI without a console

## Screenshots

The UI is a local web page. After `python -m shadowcover --mock ./mock-ps5` you should see:

1. Connection card with payload status
2. Game grid with icons
3. Editor with home-screen preview, language fields, artwork drop zones and history

![Game list](docs/screenshots/game-list.png)

![Editor with home-screen preview](docs/screenshots/editor.png)

![Mobile layout](docs/screenshots/mobile.png)

## Requirements

- Jailbroken PS5 with ShadowMountPlus (LAN API on port 10101) and an FTP payload (default port 2121, often from etaHEN)
- PC with Python 3.9 or newer
- [Pillow](https://pypi.org/project/pillow/): `pip install -r requirements.txt`
- BC7 DDS conversion only: put [`texconv.exe`](https://github.com/microsoft/DirectXTex/releases) next to the tool (Windows)

The tool cannot read the PS5 firmware version. If ShadowMountPlus and FTP are reachable, the same file layout is used on current jailbreaks, including firmware 14.xx.

## Usage

```bash
pip install -r requirements.txt
python -m shadowcover <PS5-IP> [FTP-Port]
```

The old launcher still works:

```bash
python ps5_py_shadowcover.py <PS5-IP> [FTP-Port]
```

You can also start with no address and connect from the UI.

The web UI opens at `http://127.0.0.1:8765`.

1. Connect, or pick a saved profile
2. Click a game
3. Edit names, artwork or fields and check the diff
4. Confirm **Save to PS5**
5. If the home screen still shows the old name or art, close the game or reboot the console. **Request library rescan** only asks ShadowMountPlus to rescan; it does not reboot the PS5.

### Try it without a PS5

```bash
python -m shadowcover --mock ./mock-ps5
```

This creates a local file tree and a fake ShadowMountPlus API.

## Image sizes

These are the sizes used by `sce_sys` / `/user/appmeta` and by this tool:

| Image | File | Size |
| --- | --- | --- |
| Icon | `icon0.png/.dds` | 512 × 512 |
| Background | `pic0.png/.dds` | 3840 × 2160 |
| Start image | `pic1.png/.dds` | 3840 × 2160 |

1920×1080 uploads are accepted and cropped/resized to 3840×2160.

## Backups

Originals and history live in `backup/`. Keep that folder. Do not upload it, or any copyrighted artwork, to GitHub.

Every save, restore and batch write snapshots the current console files first. If that backup fails, the console is not changed.

Restore writes the stored files back. It does not delete a file that did not exist in the original snapshot.

## Windows executable

```powershell
pip install -r requirements.txt pyinstaller
python scripts/build_windows.py
```

The build is written to `dist/ShadowCover.exe`. GitHub Actions can also produce it (see `.github/workflows/release.yml`).

## Docker

```bash
docker build -t shadowcover .
docker run --rm -p 127.0.0.1:8765:8765 shadowcover --mock /data/mock --bind 0.0.0.0 --no-browser
```

For a real console, pass the PS5 address and publish the UI only on localhost.

## Tests

```bash
pip install -r requirements.txt pytest
python -m pytest
```

Tests use a mocked PS5 file tree. They do not talk to a console.

## Good to know

- Folder installs update both `/user/appmeta/<id>` and `<game>/sce_sys`. Image installs (`.ffpkg`, `.exfat`, …) update `/user/appmeta` only.
- The PS5 system database is not modified, so the old name may still appear in some places until the console reloads metadata.
- Title names longer than 127 UTF-8 bytes are rejected.
- SteamGridDB is optional. The tool never ships game files or download sources.

## Disclaimer

Use at your own risk. This project is not affiliated with Sony or ShadowMountPlus. All trademarks belong to their owners.

## Author

[@Akut_oO on X](https://x.com/Akut_oO)
