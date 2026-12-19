#!/usr/bin/env python3
import RPi.GPIO as GPIO
import time
import subprocess

FAN_PIN = 21
ONTEMP = 40   # fan on from this temperature (°C)
OFFTEMP = 36  # fan off below this temperature, in between it stays as it is

GPIO.setmode(GPIO.BCM)
GPIO.setup(FAN_PIN, GPIO.OUT)

fan_on = False

try:
    while True:
        # Read CPU temperature
        temp_str = subprocess.getoutput("vcgencmd measure_temp")
        temp = float(temp_str.replace("temp=","").replace("'C",""))
        print(f"Current temp: {temp}°C")

        if temp >= ONTEMP and not fan_on:
            print(f"Temperature from {ONTEMP}°C — fan ON")
            fan_on = True
        elif temp < OFFTEMP and fan_on:
            print(f"Temperature below {OFFTEMP}°C — fan OFF")
            fan_on = False
        GPIO.output(FAN_PIN, GPIO.HIGH if fan_on else GPIO.LOW)

        time.sleep(5)  # check every 5 seconds
except KeyboardInterrupt:
    pass
finally:
    GPIO.output(FAN_PIN, GPIO.LOW)
    GPIO.cleanup()

