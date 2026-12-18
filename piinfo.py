#!/usr/bin/env python3

import os
import socket
import string
import subprocess


from luma.core.interface.serial import i2c
from luma.core.sprite_system import framerate_regulator
from luma.core.render import canvas
from luma.oled.device import sh1106
from time import sleep
from pathlib import Path
from PIL import ImageFont
from gpiozero import CPUTemperature

import json
import math
import random
import threading
import urllib.request
from collections import deque
import time
import psutil
import netifaces as ni

serial = i2c(port=1, address=0x3C)
device = sh1106(serial, rotate=2, width=128, height=128)
device.contrast(200)  # 0-255; the driver defaults to 127


#font_path = str(Path(__file__).resolve().parent.joinpath('fonts', 'FreePixel.ttf'))
font_path = "/home/pi/scripts/luma.examples/examples/fonts/FreePixel.ttf"
font = ImageFont.truetype(font_path, 50)
font2 = ImageFont.truetype(font_path, 80)
font3 = ImageFont.truetype(font_path, 19)

regulator = framerate_regulator(fps=1)


def get_ip():
    # Address of the interface currently used for the default route.
    # connect() on a UDP socket only selects the route, it sends no packet.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
    except OSError:
        pass
    # No default route: use any address that is still assigned
    for iface in ("eth0", "wlan0"):
        try:
            return ni.ifaddresses(iface)[ni.AF_INET][0]['addr']
        except (ValueError, KeyError, IndexError):
            continue
    return "keine IP"


# Burn-in protection: text moves a little every minute
SHIFTS = [(0, 0), (1, 1), (2, 2), (3, 1), (3, 0), (2, 1), (1, 2), (0, 1)]


# Display off while nobody is home: somebody is home as long as one of these
# phones answers in the local network. Their Wi-Fi MAC addresses are listed in
# phones.txt next to this script, one per line. Without entries the display
# always stays on.
def read_phones():
    try:
        lines = Path(__file__).resolve().with_name("phones.txt").read_text()
    except FileNotFoundError:
        return set()
    entries = (line.split("#")[0].strip().lower() for line in lines.splitlines())
    return {entry for entry in entries if entry}


PHONES = read_phones()
AWAY_AFTER = 15 * 60    # sleeping phones miss probes, so wait before "away"
SEARCH_EVERY = 5 * 60   # look through the whole network this often
last_seen = time.monotonic()  # assume "home" after a start


def probe(addresses):
    # Any packet makes the kernel ask for the MAC address (ARP) of the target
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setblocking(False)
        for address in addresses:
            try:
                s.sendto(b"", (address, 9))
            except OSError:
                pass
    sleep(9)  # the kernel needs up to 8 s to confirm or drop an old entry
    out = subprocess.run(["ip", "-4", "neigh", "show", "nud", "reachable"],
                         capture_output=True, text=True, timeout=10).stdout
    found = {}
    for line in out.splitlines():
        parts = line.split()
        if "lladdr" in parts:
            found[parts[0]] = parts[parts.index("lladdr") + 1].lower()
    return found


def watch_phones():
    global last_seen
    known = set()
    next_search = 0.0
    while True:
        try:
            own = get_ip()
            net = own.rsplit(".", 1)[0] + "."
            if own.count(".") != 3:      # no network: cannot tell, stay "home"
                last_seen = time.monotonic()
            else:
                found = probe(known) if known else {}
                hits = {a for a, mac in found.items() if mac in PHONES}
                if not hits and time.monotonic() >= next_search:
                    next_search = time.monotonic() + SEARCH_EVERY
                    found = probe(net + str(i) for i in range(1, 255))
                    hits = {a for a, mac in found.items() if mac in PHONES}
                    if not set(found) - {own}:  # nobody answers: network fault
                        last_seen = time.monotonic()
                if hits:
                    known = hits
                    last_seen = time.monotonic()
        except Exception as error:
            print("Anwesenheit:", error, flush=True)
            last_seen = time.monotonic()
        sleep(20)


def is_away():
    return bool(PHONES) and time.monotonic() - last_seen > AWAY_AFTER


def get_shift(now):
    return SHIFTS[int(now // 60) % len(SHIFTS)]


# Pages rotate in the order of PAGES (further down), PAGE_SECONDS each
PAGE_SECONDS = 10
font_clock = ImageFont.truetype(font_path, 80)
CLOCK_GAP = 10  # pixels between hours and minutes
font_small = ImageFont.truetype(font_path, 16)


# CPU load, one sample per second, newest last (one pixel column each)
cpu_history = deque(maxlen=118)


def draw_bar(draw, x, y, label, percent):
    draw.text((x, y), "%-5s%3d%%" % (label, round(percent)), fill=255, font=font_small)
    draw.rectangle((x, y + 17, x + 119, y + 27), outline=255)
    width = round(115 * percent / 100)
    if width > 0:
        draw.rectangle((x + 2, y + 19, x + 1 + width, y + 25), fill=255)


def draw_graphs(draw, cycle):
    x, y = get_shift(time.time())
    # CPU curve: zoom in while the load is low, the range is shown top right
    peak = max(cpu_history, default=0)
    top = next(limit for limit in (25, 50, 100) if peak <= limit)
    now = cpu_history[-1] if cpu_history else 0
    draw.text((x, y), "CPU  %3d%%" % round(now), fill=255, font=font_small)
    scale = "0-%d" % top
    draw.text((x + 120 - draw.textlength(scale, font=font_small), y),
              scale, fill=255, font=font_small)
    base = y + 60
    draw.line((x, y + 18, x, base), fill=255)
    draw.line((x, base, x + 119, base), fill=255)
    start = x + 119 - len(cpu_history)
    points = [(start + i, base - 1 - round(40 * v / top))
              for i, v in enumerate(cpu_history)]
    if len(points) > 1:
        draw.line(points, fill=255)

    draw_bar(draw, x, y + 66, "RAM", psutil.virtual_memory().percent)
    draw_bar(draw, x, y + 97, "DISK", psutil.disk_usage('/').percent)


def draw_clock(draw, cycle):
    # Hours above minutes. Measured with "88" so the lines never jump.
    l, t, r, b = draw.textbbox((0, 0), "88", font=font_clock)
    width, height = r - l, b - t
    spot = random.Random(cycle)
    x = spot.randint(0, max(0, device.width - width))
    y = spot.randint(0, max(0, device.height - 2 * height - CLOCK_GAP))
    draw.text((x - l, y - t), time.strftime("%H"), fill=255, font=font_clock)
    draw.text((x - l, y - t + height + CLOCK_GAP), time.strftime("%M"),
              fill=255, font=font_clock)


# Outdoor temperature in Biel, fetched in the background so the display never waits
WEATHER_URL = ("https://api.open-meteo.com/v1/forecast"
               "?latitude=47.137&longitude=7.247&current=temperature_2m")
WEATHER_EVERY = 15 * 60     # seconds between updates
WEATHER_RETRY = 60          # seconds until the next try after an error
WEATHER_MAX_AGE = 2 * 3600  # older values are shown as "--"
weather = (None, 0.0)       # (degrees, time.monotonic() of the update)


def update_weather():
    global weather
    while True:
        try:
            with urllib.request.urlopen(WEATHER_URL, timeout=15) as reply:
                value = float(json.load(reply)["current"]["temperature_2m"])
            weather = (value, time.monotonic())
            wait = WEATHER_EVERY
        except Exception as error:
            print("Wetter:", error, flush=True)
            wait = WEATHER_RETRY
        sleep(wait)


def draw_degrees(draw, spot, name, text):
    # Largest size that fits next to the degree sign, e.g. "7", "23", "-12"
    for size in (112, 96, 80, 64):
        big = ImageFont.truetype(font_path, size)
        l, t, r, b = draw.textbbox((0, 0), text, font=big)
        ring = size // 6
        width = r - l + 4 + ring
        if width <= device.width - 4:
            break
    digits_top = draw.textbbox((0, 0), "8", font=big)[1]
    digits_height = draw.textbbox((0, 0), "8", font=big)[3] - digits_top
    label = 26  # room for the name above the digits
    x = spot.randint(0, device.width - 1 - width)
    y = spot.randint(0, device.height - 1 - label - digits_height)
    draw.text((x, y), name, fill=255, font=font3)
    draw.text((x - l, y + label - digits_top), text, fill=255, font=big)
    left = x + r - l + 4
    draw.ellipse((left, y + label, left + ring, y + label + ring),
                 outline=255, width=3)


def draw_biel(draw, cycle):
    value, updated = weather
    fresh = value is not None and time.monotonic() - updated < WEATHER_MAX_AGE
    draw_degrees(draw, random.Random(cycle), "Biel",
                 str(round(value)) if fresh else "--")


def draw_cpu_temp(draw, cycle):
    # Other seed than the Biel page, so both pages use different spots
    draw_degrees(draw, random.Random(cycle + 500000), "CPU Temp",
                 str(round(CPUTemperature().temperature)))


def draw_cpu_usage(draw, cycle):
    # Mean of the last 5 seconds, right-aligned in a fixed width so the
    # digits stay in place while the value changes
    recent = list(cpu_history)[-5:]
    text = str(round(sum(recent) / len(recent))) if recent else "0"
    room = "88" if len(text) < 3 else "888"
    for size in (96, 80, 64, 48):
        big = ImageFont.truetype(font_path, size)
        unit = ImageFont.truetype(font_path, size // 2)
        l, t, r, b = draw.textbbox((0, 0), room, font=big)
        ul, ut, ur, ub = draw.textbbox((0, 0), "%", font=unit)
        width = r - l + 6 + ur - ul
        if width <= device.width - 4:
            break
    label = 26
    spot = random.Random(cycle + 900000)
    x = spot.randint(0, device.width - 1 - width)
    y = spot.randint(0, device.height - 1 - label - (b - t))
    draw.text((x, y), "CPU Last", fill=255, font=font3)
    shift = draw.textlength(room, font=big) - draw.textlength(text, font=big)
    draw.text((x - l + shift, y + label - t), text, fill=255, font=big)
    draw.text((x + r - l + 6 - ul, y + label - ut), "%", fill=255, font=unit)


def draw_info(draw, cycle):
    dx, dy = get_shift(time.time())
    cpu = str(cpu_history[-1]) + '%'
    clock = str(math.trunc(psutil.cpu_freq(percpu=False).current)) + "MHz"
    mem_info = str(psutil.virtual_memory().percent) + '%'
    disk_info = str(psutil.disk_usage('/').percent) + '%'
    cpu_temp_info = str(round(CPUTemperature().temperature)) + "c"

    draw.text((dx, 0 + dy), get_ip(), fill=255, font=font3)
    draw.text((dx, 30 + dy), "FRQ: " + clock, fill=255, font=font3)
    draw.text((dx, 50 + dy), "CPU:   " + cpu, fill=255, font=font3)
    draw.text((dx, 70 + dy), "RAM:   " + mem_info, fill=255, font=font3)
    draw.text((dx, 90 + dy), "DISK:  " + disk_info, fill=255, font=font3)
    draw.text((dx, 110 + dy), "TEMP:    " + cpu_temp_info, fill=255, font=font3)


# Shown in this order; remove the "#" to bring a page back
PAGES = [
    # draw_info,    # IP address and stats
    # draw_graphs,  # CPU curve, RAM and disk bars
    # draw_clock,   # time on two lines
    # draw_biel,    # outdoor temperature
    draw_cpu_temp,
    draw_cpu_usage,
]

threading.Thread(target=update_weather, daemon=True).start()
if PHONES:
    threading.Thread(target=watch_phones, daemon=True).start()

display_on = True

while True:
    if is_away():
        if display_on:
            device.hide()
            cpu_history.clear()
            display_on = False
        sleep(5)
        continue

    with regulator:
        cpu_history.append(psutil.cpu_percent())
        cycle, page = divmod(int(time.time() // PAGE_SECONDS), len(PAGES))
        with canvas(device) as draw:
            PAGES[page](draw, cycle)

    if not display_on:
        device.show()
        display_on = True

    sleep(0.8)
