# PROJECT.md – E-Ink-Fotorahmen „Analog“
 
> Überblick für einen Coding-Agenten. Stand: 19.12.2026. **Harte Deadline: 23.12.2026 abends.**
 
## Worum es geht
 
Gebaut wird ein Bilderrahmen mit farbigem E-Ink-Display für jemanden, der viel analog fotografiert (pro Reise etwa 300 Bilder, alle schon digitalisiert). Der Rahmen zeigt die Fotos an und wechselt das Bild von selbst. Bilder werden über eine einfache Weboberfläche hochgeladen, die direkt auf dem Rahmen läuft.
 
Ziele:
- Es soll aussehen wie ein matter Fotoabzug: kein Leuchten, kein sichtbares Kabelgewirr.
- Der Nutzer ist **kein Bastler**. Bedienung und Betrieb müssen ohne Wartung laufen. Er soll nie per SSH auf das Gerät müssen.
- Das Gerät soll **unabhängig von anderer Infrastruktur** laufen, also ohne eigenen Server, ohne Cloud und ohne Abo.
 
## Hardware (bestellt am 16.12. bei BerryBase)
 
| Teil | Details |
|---|---|
| Waveshare 7.3inch e-Paper HAT (E) | E Ink Spectra 6, 800 × 480 px, 6 Farben, SPI, Treiber-HAT im Pi-Format, sichtbare Fläche 160 × 96 mm |
| Raspberry Pi Zero 2 WH | Stiftleiste schon verlötet, das HAT wird direkt aufgesteckt |
| microSD, Class 10 / UHS-I | Raspberry Pi OS Lite (64-bit) |
| Netzteil | Micro-USB, 5 V (ein altes Handy-Ladegerät reicht) |
| Rahmen | tiefer IKEA-Rahmen (SANNAHED o. ä.) mit selbst geschnittenem Passepartout, Ausschnitt ca. 15,5 × 9 cm |
 
Ein ESP32 war früher im Plan, ist aber **verworfen**. Es gibt keinen ESP-Code.
 
### Display-Fakten, die das Design bestimmen
- Ein **voller Bildwechsel dauert ca. 12–20 s** und flackert dabei sichtbar. Teilweise Aktualisierung gibt es nicht.
- Die Farben auf dem Display sind deutlich matter als auf einem Monitor. Die Palette: Schwarz, Weiß, Gelb, Rot, Blau, Grün. Fotos müssen gedithert werden.
- Waveshare gibt Mindestabstände zwischen zwei Refreshes vor (ca. 180 s) und empfiehlt, das Display nach dem Zeichnen in den Sleep zu schicken. **Im Waveshare-Wiki prüfen und einhalten:** https://www.waveshare.com/wiki/7.3inch_e-Paper_HAT_(E)
- Das Bild bleibt auch ohne Strom stehen.
 
### GPIO (Standard-Belegung des HAT, laut Wiki noch einmal prüfen)
SPI0: DIN = MOSI (GPIO10), CLK = SCLK (GPIO11), CS = CE0 (GPIO8). Dazu DC = GPIO25, RST = GPIO17, BUSY = GPIO24 und bei neueren HAT-Revisionen PWR = GPIO18. SPI muss aktiviert sein (`raspi-config` oder `dtparam=spi=on`).
 
## Verhalten (Anforderungen)
 
1. **Bildwechsel alle 2 Stunden**, nur tagsüber. **Ruhezeit ca. 22–8 Uhr** (konfigurierbar). In der Ruhezeit bleibt das letzte Bild stehen und es gibt kein Flackern.
2. Reihenfolge: zufällig, aber ohne Wiederholung, bis jedes Bild einmal dran war (Shuffle-Bag). Neu hochgeladene Bilder kommen bevorzugt als Nächstes.
3. **Upload-Weboberfläche** im lokalen WLAN, gut am Handy bedienbar:
   - mehrere Bilder auf einmal hochladen (JPEG, PNG, HEIC wäre schön)
   - Galerie mit Vorschau, wie das Bild **auf dem E-Ink** aussieht (gedithert)
   - Bilder löschen, „jetzt anzeigen“, Bildausschnitt wählen (mindestens oben/mitte/unten)
   - Einstellungen: Intervall und Ruhezeit
   - Schutz: einfaches Passwort oder Token, kein offenes Netz-Tool
4. **Robust:** startet nach Stromausfall von selbst und zeigt dann wieder ein Bild. Das Dateisystem soll Stromausfälle überleben (wenig schreiben, eventuell overlayfs oder Logs in RAM). Es dürfen keine Daten verloren gehen.
5. **Ohne Bilder** zeigt das Display einen Startbildschirm mit der Upload-Adresse (z. B. `http://rahmen.local`) und am besten einem QR-Code.
 
## Bildverarbeitung
 
- EXIF-Rotation anwenden und das Bild auf 800 × 480 (5:3) zuschneiden. Analoge Scans sind meist 3:2, also wird leicht beschnitten. Hochformat-Bilder: **offene Entscheidung**, siehe unten.
- Vor dem Dithern etwas Kontrast und Sättigung anheben, weil das Panel blass ist.
- **Floyd–Steinberg-Dithering** auf die 6 Farben. Dabei mit *gemessenen* Display-Farben quantisieren, nicht mit reinem RGB, sonst wirkt das Ergebnis falsch. Der Fehler wird pro Pixel geklammert, damit keine Farbbänder entstehen. Die Ausgabe ist ein Bild mit Palette in den *Treiber*-Farben, wie `epd7in3e` sie erwartet.
- Die Vorverarbeitung passiert **beim Upload, nicht beim Anzeigen**. Gespeichert wird das Original (verkleinert auf max. ca. 2000 px), das fertig geditherte Bild und eine Vorschau. Der Zero 2 ist langsam, das Dithern in reinem Python dauert zu lange: numpy, Pillow (`quantize` mit eigener Palette und Dithering) oder eine kleine C-Erweiterung nehmen.
 
## Vorgeschlagener Software-Aufbau
 
- **Python 3**, eine kleine Web-App (Flask oder FastAPI) und ein Anzeige-Job. Keine schweren Abhängigkeiten, kein Docker (der Zero hat 512 MB RAM).
- Display-Treiber: Waveshares `waveshare_epd` (`epd7in3e.py`) aus `waveshare/e-Paper`, oder ein schlanker eigener Treiber mit `spidev` und `gpiozero`/`lgpio`. Nach jedem Zeichnen `epd.sleep()` aufrufen.
- Ablauf: Ein **systemd-Timer** (z. B. jede volle Stunde) startet `show_next`. Das Skript prüft Intervall und Ruhezeit selbst. Die Web-App läuft als eigener systemd-Service. Damit Timer und „jetzt anzeigen“ nicht gleichzeitig zeichnen, gibt es einen Lock (`flock`).
- Daten unter `/var/lib/rahmen/` (oder `~/rahmen/data`): `originals/`, `display/` (fertige 800×480-Bilder), `previews/` und `state.json` (Shuffle-Bag, zuletzt gezeigt, Einstellungen).
- mDNS über avahi, damit `rahmen.local` funktioniert.
 
Mögliche Repo-Struktur:
```
rahmen/
  app/            # Web-App (Routen, Templates, statische Dateien)
  rahmen/
    imaging.py    # Zuschnitt, Farbanpassung, Dithering, Vorschau
    display.py    # Display-Ansteuerung, Lock, Sleep
    scheduler.py  # Intervall, Ruhezeit, Shuffle-Bag
    store.py      # Dateien und state.json
  bin/show_next   # Einstiegspunkt für den Timer
  deploy/         # systemd-Units, install.sh
  tests/          # vor allem imaging und scheduler, lauffähig ohne Hardware
```
**Wichtig:** Alles bis auf `display.py` muss sich ohne Display auf einem normalen Rechner testen lassen. Dafür gibt es ein Fake-Display, das PNG-Dateien schreibt.
 
## Netzwerk
 
- Der Rahmen kommt in ein WLAN, dessen Zugangsdaten beim Einrichten der Software nicht bekannt sind. Gebraucht wird deshalb eine **WLAN-Einrichtung ohne Tastatur**: Findet der Zero kein bekanntes WLAN, macht er einen eigenen Hotspot mit Captive Portal auf (z. B. *comitup* oder *balena wifi-connect*). Das Display zeigt dabei eine Anleitung und den Hotspot-Namen. → Lösung auswählen.
- **Optional:** Tailscale auf dem Zero, für Hilfe aus der Ferne. Hat keine Priorität und nur, wenn der Nutzer einverstanden ist.
 
## Meilensteine
 
1. **Hardware läuft:** OS installiert, SPI an, Waveshare-Beispiel zeigt ein Testbild. *(Sa 19.12.)*
2. **Pipeline:** Bild rein, Ergebnis auf dem Display, Dithern sieht gut aus. Vorschau stimmt mit dem Display überein.
3. **Web-App:** Upload, Galerie, Löschen, „jetzt anzeigen“, Passwort.
4. **Automatik:** Timer, Ruhezeit, Shuffle, Autostart, Startbildschirm mit QR-Code.
5. **Einsatzbereit:** WLAN-Einrichtung per Hotspot, Test mit Stromausfall, `install.sh` richtet alles auf einer frischen SD-Karte ein. *(bis 22.12.)*
6. Rahmen bauen, Dauertest. *(23.12.)*
 
## Offene Entscheidungen
 
- **Hochformat-Bilder:** zuschneiden, zwei Bilder nebeneinander oder mit Rand (weiß oder unscharf erweitert)?
- WLAN-Einrichtung: comitup oder wifi-connect.
- Nur Querformat beim Aufhängen oder auch hochkant (dann das Bild drehen)?
- Später: IR-Fernbedienung für „nächstes Bild“ (die GPIOs sind unter dem HAT verdeckt, also über ein Kabel anschließen oder von unten anlöten).
 
## Was du (Agent) nicht tun sollst
 
- Keine Cloud-Dienste, keine Konten, keine Telemetrie.
- Das Display nicht öfter refreshen als nötig und den Mindestabstand von Waveshare einhalten.
- Keine Funktionen, die regelmäßig gepflegt werden müssen. Lieber weniger Funktionen, die dafür zuverlässig laufen.
 
