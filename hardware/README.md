# Hardware

## 433 MHz remote reader

Arduino Nano reads the remote. It prints the code of each button to the serial port.
Use these codes in the frame software later.

Wiring:

| Receiver | Nano |
|----------|------|
| VCC      | 5V   |
| GND      | GND  |
| DATA     | D2   |

Flash and read:

```sh
brew install arduino-cli
arduino-cli core install arduino:avr
arduino-cli lib install rc-switch
arduino-cli compile -b arduino:avr:nano:cpu=atmega328old hardware/rx433
arduino-cli upload -b arduino:avr:nano:cpu=atmega328old -p /dev/cu.usbserial-* hardware/rx433
arduino-cli monitor -p /dev/cu.usbserial-* -c baudrate=115200
```

Press each button. Note the `value` of each one.
The commands use the old bootloader. Clone Nano boards need it. For an original Nano, use `arduino:avr:nano`.

Codes read from the remote:

| Button | value  | bits | protocol |
|--------|--------|------|----------|
| (name) | 133857 | 24   | 1        |

The `pulse` value changes with each press. This is normal. Ignore it.

Limits: RCSwitch decodes fixed-code remotes only. A rolling-code remote shows a new value each press, or nothing. Then use the `ReceiveDemo_Advanced` example or a raw-pulse sketch.
