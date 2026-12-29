# ShadowCover

`ps5-py-shadowcover`

Namen, Cover und `param.json` installierter Spiele auf einer jailbroken PS5 im Browser am PC bearbeiten.

Das Tool liest die Spieleliste über die [ShadowMountPlus](https://github.com/drakmor/ShadowMountPlus)-API und schreibt die Dateien per FTP. Es lädt keine Spiele und keine Paketquellen herunter.

English: [README.md](README.md)

## Funktionen

- Spieleliste mit Icons, Suche, Filter und Sortierung
- Umbenennen für alle Sprachen oder einzeln über `localizedParameters`
- `param.json`-Editor mit geschützten Feldern, Prüfung und Diff vor dem Speichern
- Bild-Assistent: Drag-and-drop, Formatprüfung, Zuschnitt auf PS5-Größen, Vorschau der Kachel
- Automatisches Backup jeder Datei, die das Tool anfasst, Verlauf und Wiederherstellung pro Spiel oder für alle Spiele
- CSV-Stapelumbenennung, Backup-ZIP, teilbare Titel-/Cover-Pakete
- Verbindungsprofile, LAN-Suche und Warnung, wenn FTP oder ShadowMountPlus fehlt
- Optionale SteamGridDB-Suche mit eigenem API-Schlüssel (lokale Bilder gehen immer)
- Dunkles/helles Design und mobile Ansicht
- Mock-Modus ohne Konsole

## Voraussetzungen

- Jailbroken PS5 mit ShadowMountPlus (LAN-API Port 10101) und FTP-Payload (Standardport 2121, oft über etaHEN)
- PC mit Python 3.9 oder neuer
- [Pillow](https://pypi.org/project/pillow/): `pip install -r requirements.txt`
- Nur für BC7-DDS: [`texconv.exe`](https://github.com/microsoft/DirectXTex/releases) neben das Tool legen (Windows)

Die Firmware-Version der PS5 kann das Tool nicht auslesen. Wenn API und FTP erreichbar sind, gilt dasselbe Dateilayout auch auf aktuellen Jailbreaks inklusive 14.xx.

## Verwendung

```bash
pip install -r requirements.txt
python -m shadowcover <PS5-IP> [FTP-Port]
```

Die Web-Oberfläche öffnet sich unter `http://127.0.0.1:8765`.

1. Verbinden oder ein Profil wählen
2. Ein Spiel anklicken
3. Name, Bilder oder Felder ändern und den Diff prüfen
4. **Save to PS5** bestätigen
5. Wenn der Startbildschirm noch den alten Namen zeigt: Spiel schließen oder Konsole neu starten. **Request library rescan** startet nur einen ShadowMountPlus-Scan, keinen Neustart.

Ohne PS5:

```bash
python -m shadowcover --mock ./mock-ps5
```

## Bildgrößen

| Bild | Datei | Größe |
| --- | --- | --- |
| Icon | `icon0.png/.dds` | 512 × 512 |
| Hintergrund | `pic0.png/.dds` | 3840 × 2160 |
| Startbild | `pic1.png/.dds` | 3840 × 2160 |

## Backups

Originale und Verlauf liegen in `backup/`. Diesen Ordner behalten und nicht auf GitHub hochladen.

Vor jedem Schreiben wird der aktuelle Stand gesichert. Schlägt das Backup fehl, wird die Konsole nicht verändert.

## Hinweis

Nutzung auf eigene Gefahr. Dieses Projekt steht in keiner Verbindung zu Sony oder ShadowMountPlus.

## Autor

[@Akut_oO on X](https://x.com/Akut_oO)
