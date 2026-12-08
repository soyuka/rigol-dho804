# rigol-dho804

Drive a Rigol DHO804 oscilloscope from Python over LAN, with the SCPI quirks we hit already worked around.

![The DHO804 on the passenger seat, probing the car nav](docs/img/dho804-in-car.jpg)

```
python3 -m venv .venv && .venv/bin/pip install -e .
.venv/bin/python -m dho804 idn
.venv/bin/python -m dho804 grab 1 2 3 -o capture.npz
```

The scope is expected at `192.168.100.2:5555` (static IP, raw SCPI socket), `--host` to change it. LAN only: USB (usbtmc) froze the scope, see the notes.

```python
from dho804 import Scope
from dho804.presets import can_bus

scope = Scope.connect()
can_bus(scope)
scope.single()
scope.wait_acquired()
xinc, volts = scope.volts(1)
print(scope.error())
```

`Scope.raw_bytes(ch)` reads the full memory in chunks, re-reading truncated ones, `Scope.wait_acquired()` filters the false `STOP` the scope reports mid-acquisition, `mdep_cmd()` formats depths the way the firmware accepts them. All 4 channels must stay on for RAW reads, see below.

## Notes

[`NOTES.md`](NOTES.md) is the useful part: LAN setup, why not USB, every SCPI quirk observed on firmware 00.01.05.00.02 (RAW data on the wrong channel when CH1 is off, `*OPC?` stuck at 0, memory depth vs enabled channels), timing accuracy, measurement lessons and what the scope was used for. The longest story is [recording a 2006 car nav boot animation with it](https://soyuka.me/recording-a-2006-car-nav-boot-animation-with-an-oscilloscope/).

## Rigol documents

Mirrored from download.rigol.com in [`docs/rigol/`](docs/rigol/), © RIGOL TECHNOLOGIES: programming guide (the SCPI reference), user guide, quick guide, datasheet, firmware release notes. The firmware update zip (00.01.05.00.02, 105 MB, over GitHub's file limit) is attached to the [firmware-00.01.05.00.02 release](https://github.com/soyuka/rigol-dho804/releases/tag/firmware-00.01.05.00.02). The official product page is [rigolshop.eu/dho804.html](https://rigolshop.eu/dho804.html).

## Tests

```
.venv/bin/pip install -e .[dev]
.venv/bin/python -m pytest tests -q
```

Fake transports only, nothing touches the hardware.

## License

Code MIT. Rigol documents and firmware remain Rigol's.
