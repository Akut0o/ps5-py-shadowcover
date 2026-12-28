# ShadowCover 🎨

`ps5-py-shadowcover`

Ändere Namen und Bilder deiner Spiele auf der PS5 bequem im Browser, zum Beispiel für einen eigenen Look.

Das Tool läuft auf dem PC, holt die Spieleliste über die API von [ShadowMountPlus](https://github.com/drakmor/ShadowMountPlus) und schreibt die Dateien per FTP auf die Konsole.

## Features

- Spieleliste mit Icons im Browser
- Spielnamen ändern, für alle Sprachen oder einzeln
- Alle Werte der `param.json` als vorausgefüllte Formularfelder (kritische Felder sind gesperrt)
- Icon, Hintergrund und Startbild austauschen
- Normale Bilder werden automatisch zugeschnitten
- Fertige `.dds`-Dateien werden unverändert übertragen
- Automatisches Backup der Originale und Wiederherstellung per Klick

## Voraussetzungen

- PS5 mit Jailbreak, ShadowMountPlus (LAN-Zugriff aktiviert) und FTP-Server
- PC mit Python 3.9 oder neuer
- [Pillow](https://pypi.org/project/pillow/) für DDS-Dateien: `pip install -U pillow`
- Nur zum Umwandeln nach BC7: [`texconv.exe`](https://github.com/microsoft/DirectXTex/releases) neben das Skript legen (Windows)

## Start

```bash
python ps5_py_shadowcover.py <PS5-IP> [FTP-Port]
```

Der FTP-Port ist standardmäßig `2121`. Die Oberfläche öffnet sich unter `http://127.0.0.1:8765`.

1. Spiel anklicken
2. Namen eingeben und/oder Bilder wählen
3. **Auf PS5 speichern**
4. Falls die Änderung nicht sichtbar ist, PS5 neu starten

## Bildgrößen

| Bild        | Datei             | Größe       |
| ----------- | ----------------- | ----------- |
| Icon        | `icon0.png/.dds`  | 512 × 512   |
| Hintergrund | `pic0.png/.dds`   | 3840 × 2160 |
| Startbild   | `pic1.png/.dds`   | 3840 × 2160 |

## Gut zu wissen

- Die Originale liegen im Ordner `backup/`. Lösche ihn nicht und lade ihn nicht mit auf GitHub hoch.
- Die System-Datenbank der PS5 wird nicht verändert, daher kann an manchen Stellen noch der alte Name stehen.
- Bei Spiel-Images (`.ffpkg`, `.exfat` usw.) wird nur `/user/appmeta` geändert, nicht das Image.

## Haftungsausschluss

Nutzung auf eigene Gefahr. Dieses Projekt steht in keiner Verbindung zu Sony, Nintendo oder ShadowMountPlus. Alle Marken gehören ihren Inhabern. Bitte lade keine urheberrechtlich geschützten Bilder in das Repository.

## Autor

[@Akut_oO auf X](https://x.com/Akut_oO)
