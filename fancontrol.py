#!/usr/bin/env python3
import RPi.GPIO as GPIO
import time
import subprocess

FAN_PIN = 21
ONTEMP = 36

GPIO.setmode(GPIO.BCM)
GPIO.setup(FAN_PIN, GPIO.OUT)

try:
    while True:
        # Read CPU temperature
        temp_str = subprocess.getoutput("vcgencmd measure_temp")
        temp = float(temp_str.replace("temp=","").replace("'C",""))
        print(f"Current temp: {temp}°C")

        if temp > ONTEMP:
            print(f"Temperature greater than {ONTEMP}°C — fan ON")
            GPIO.output(FAN_PIN, GPIO.HIGH)
        else:
            print(f"Temperature <= {ONTEMP}°C — fan OFF")
            GPIO.output(FAN_PIN, GPIO.LOW)

        time.sleep(5)  # check every 5 seconds
except KeyboardInterrupt:
    pass
finally:
    GPIO.output(FAN_PIN, GPIO.LOW)
    GPIO.cleanup()

