# ShadowCover 🎨

`ps5-py-shadowcover`

Edit the names and artwork of your PS5 games right in your browser.

The tool runs on your PC, gets the game list from the [ShadowMountPlus](https://github.com/drakmor/ShadowMountPlus) API and writes the files to the console via FTP.

## Features

- Game list with icons in your browser
- Rename games, for all languages or individually
- Edit all `param.json` values in a prefilled form (critical fields are locked)
- Replace icon, background and start image
- Regular images are cropped automatically
- Ready-made `.dds` files are uploaded unchanged
- Automatic backup of original files and one-click restore
- Back up artwork and `param.json` of all games with one click (no saves or game data)
- Export and import backups as a ZIP file (after importing, select a game and click **Restore original**)

## Requirements

- Jailbroken PS5 with ShadowMountPlus (LAN access enabled) and an FTP server
- PC with Python 3.9 or newer
- [Pillow](https://pypi.org/project/pillow/) for DDS files: `pip install -U pillow`
- Only for converting to BC7: put [`texconv.exe`](https://github.com/microsoft/DirectXTex/releases) next to the script (Windows)

## Usage

```bash
python ps5_py_shadowcover.py <PS5-IP> [FTP-Port]
```

The default FTP port is `2121`. The web UI opens at `http://127.0.0.1:8765`.

1. Click a game
2. Edit the name or fields and/or pick images
3. Click **Save to PS5**
4. Reboot the PS5 if the change does not show up

## Image sizes

| Image       | File             | Size        |
| ----------- | ---------------- | ----------- |
| Icon        | `icon0.png/.dds` | 512 × 512   |
| Background  | `pic0.png/.dds`  | 3840 × 2160 |
| Start image | `pic1.png/.dds`  | 3840 × 2160 |

## Good to know

- Originals are stored in the `backup/` folder. Keep it and do not upload it to GitHub.
- Restore does not remove files that did not exist before.
- The PS5 system database is not modified, so the old name may still appear in some places.
- For game images (`.ffpkg`, `.exfat` etc.) only `/user/appmeta` is changed, not the image itself.

## Disclaimer

Use at your own risk. This project is not affiliated with Sony, Nintendo or ShadowMountPlus. All trademarks belong to their owners. Please do not upload copyrighted artwork to the repository.

## Author

[@Akut_oO on X](https://x.com/Akut_oO)
