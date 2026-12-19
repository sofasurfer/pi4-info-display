#!/usr/bin/env python3
"""Stresstest für den Raspberry Pi: lastet die CPU-Kerne aus und zeigt dabei
Temperatur, Takt und Drosselung. Abbrechen mit Ctrl+C.

  stresstest_cpu.py          2 Minuten, alle Kerne
  stresstest_cpu.py 300      5 Minuten
  stresstest_cpu.py 60 -k 2  1 Minute, nur 2 Kerne
"""

import argparse
import hashlib
import multiprocessing
import os
import signal
import subprocess
import time

import psutil


def temperature():
    with open("/sys/class/thermal/thermal_zone0/temp") as f:
        return int(f.read()) / 1000


def clock_mhz():
    with open("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq") as f:
        return int(f.read()) // 1000


def throttle_flags():
    out = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True)
    return int(out.stdout.strip().split("=")[1], 16)


def throttle_text(flags):
    # Bits 0-3: gerade jetzt
    names = {0: "Unterspannung", 1: "Takt begrenzt", 2: "gedrosselt", 3: "Temperaturlimit"}
    return ", ".join(name for bit, name in names.items() if flags & 1 << bit) or "nein"


def work(end, parent):
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # um Ctrl+C kümmert sich main()
    os.nice(19)  # alles andere (z. B. Asterisk) hat Vorrang
    data = b"x" * 1_000_000
    # Endet auch von selbst, falls das Hauptprogramm abgeschossen wird
    while time.monotonic() < end and os.getppid() == parent:
        hashlib.sha256(data).digest()


def main():
    cores = os.cpu_count()
    parser = argparse.ArgumentParser(description="CPU-Stresstest für den Raspberry Pi")
    parser.add_argument("sekunden", nargs="?", type=int, default=120, help="Dauer, Standard 120")
    parser.add_argument("-k", "--kerne", type=int, default=cores, choices=range(1, cores + 1),
                        help="Anzahl Kerne, Standard alle")
    parser.add_argument("-m", "--max", type=float, default=80, help="Abbruch ab dieser Temperatur, Standard 80")
    args = parser.parse_args()
    if args.sekunden < 1:
        parser.error("Die Dauer muss mindestens 1 Sekunde sein")

    first = highest = temperature()
    if first >= args.max:
        raise SystemExit(f"Schon {first:.1f} °C, der Test startet nicht.")
    print(f"{args.kerne} Kerne, {args.sekunden} Sekunden, Abbruch ab {args.max:g} °C, Ctrl+C beendet\n")
    print(" Zeit    Last    Temp      Takt   Drosselung")

    begin = time.monotonic()
    end = begin + args.sekunden
    workers = [multiprocessing.Process(target=work, args=(end, os.getpid()), daemon=True)
               for _ in range(args.kerne)]
    flags = 0
    reason = "Fertig"
    psutil.cpu_percent()
    try:
        for worker in workers:
            worker.start()
        while (left := end - time.monotonic()) > 0:
            time.sleep(min(2, left))
            temp = temperature()
            highest = max(highest, temp)
            now = throttle_flags()
            flags |= now & 0xF
            print(f"{time.monotonic() - begin:4.0f}s  {psutil.cpu_percent():4.0f} %  {temp:5.1f}°  "
                  f"{clock_mhz():5d} MHz  {throttle_text(now)}", flush=True)
            if temp >= args.max:
                reason = f"Abgebrochen: {temp:.1f} °C erreicht"
                break
    except KeyboardInterrupt:
        reason = "Von Hand beendet"
    finally:
        for worker in workers:
            if worker.is_alive():
                worker.terminate()
        for worker in workers:
            if worker.pid:
                worker.join()

    print(f"\n{reason} nach {time.monotonic() - begin:.0f} Sekunden")
    print(f"Temperatur: Start {first:.1f}°, höchste {highest:.1f}°, jetzt {temperature():.1f}°")
    print(f"Gedrosselt während des Tests: {throttle_text(flags)}")


if __name__ == "__main__":
    main()
