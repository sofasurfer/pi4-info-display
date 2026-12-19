# pi4-info-display

Info-Display für den Raspberry Pi 4: ein OLED mit SH1106 (128x128, I2C, Adresse `0x3C`) zeigt im Wechsel mehrere Seiten, je 10 Sekunden.

| Seite | Inhalt |
|---|---|
| `draw_info` | IP-Adresse, Takt, CPU, RAM, Disk, Temperatur |
| `draw_graphs` | CPU-Kurve, RAM- und Disk-Balken |
| `draw_clock` | Uhr gross, auf zwei Zeilen |
| `draw_biel` | Aussentemperatur in Biel, von [Open-Meteo](https://open-meteo.com) |
| `draw_cpu_temp` | CPU-Temperatur gross |
| `draw_cpu_usage` | CPU-Auslastung gross |

Welche Seiten laufen und in welcher Reihenfolge, steht in der Liste `PAGES` in `piinfo.py`. Mit `#` am Zeilenanfang ist eine Seite ausgeschaltet.

## Installation

1. I2C einschalten: `sudo raspi-config` → Interface Options → I2C
2. Pakete aus `requirements.txt` installieren
3. Schrift `FreePixel.ttf` aus [luma.examples](https://github.com/rm-hull/luma.examples) holen und `font_path` in `piinfo.py` anpassen
4. `piinfo.py` nach `/home/pi/scripts` und `piinfo.service` nach `/etc/systemd/system` kopieren
5. `sudo systemctl daemon-reload && sudo systemctl enable --now piinfo`

## Display aus, wenn niemand zu Hause ist

`phones.example.txt` als `phones.txt` neben `piinfo.py` kopieren und die WLAN-Adresse des Handys eintragen. Ist keines der Handys 15 Minuten lang im Netz zu finden, geht das Display aus. Auf dem iPhone muss «Private WLAN-Adresse» auf «Fest» stehen. Ohne `phones.txt` bleibt das Display immer an.

## Lüfter

`fancontrol.py` schaltet den Lüfter an GPIO 21 ab 40 °C ein und unter 36 °C wieder aus. Dazwischen bleibt er, wie er ist. Dazu gehört `fancontrol.service`.

## Stresstest

`stresstest_cpu.py` lastet die CPU aus und zeigt Temperatur, Takt und Drosselung. Ab 80 °C bricht es ab.

```
./stresstest_cpu.py          # 2 Minuten, alle Kerne
./stresstest_cpu.py 300      # 5 Minuten
./stresstest_cpu.py 60 -k 2  # 1 Minute, nur 2 Kerne
```
