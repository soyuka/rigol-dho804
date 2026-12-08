# Rigol DHO804: what we know

Everything here was observed on our own DHO804 unless marked **[unverified]**. Dates are when it was seen. Programming guide references point to `docs/rigol/DHO800900_ProgrammingGuide_EN.pdf` (April 2025 edition, page numbers as printed).

## Instrument

- `*IDN?` → `RIGOL TECHNOLOGIES,DHO804,<serial>,00.01.05`.
- Firmware `00.01.05.00.02` (released 2026-05-19), installed from USB stick on 2026-10-28. The release asset of this repo holds the update zip, its release notes are in `docs/rigol/firmware-release-notes.txt`.
- 4 channels, 70 MHz, 1.25 GSa/s, 12-bit ADC (read as 8-bit with `:WAV:FORM BYTE`, see below). Probes PVP3150, 10X.
- RS232/UART and CAN decoders built in (4 buses).

## Connecting

### LAN (the only transport we use)

- Scope: static `192.168.100.2/24`, set in Utility → I/O → LAN with DHCP and Auto IP off. Without a DHCP server and with DHCP on, it stays "disconnected".
- Raw SCPI socket on TCP **5555**, one command per line, `\n` terminated.
- PC side: a USB-Ethernet dongle (r8152) at `192.168.100.1/24`. Ad hoc: `sudo ip link set <if> up && sudo ip addr replace 192.168.100.1/24 dev <if>`. Persistent: a systemd-networkd file matching the dongle's MAC with `Address=192.168.100.1/24`.
- The r8152 dongle sometimes wedges (`fail -110`), toggling `authorized` timed out, only replugging it fixed it.
- Throughput ~2.6 MB/s: 5 Mpts on one channel in ~1.9 s, 3 × 5 Mpts in ~6 s, 1 Mpts in ~0.4 s.

### USB (USBTMC): don't

Kept for the record, the lib dropped it.


- `/dev/usbtmc0`. udev rule: `SUBSYSTEM=="usbmisc", ATTRS{idVendor}=="1ab1", MODE="0660", TAG+="uaccess"`.
- **Read at most 16 KiB per `read()`.** 1 MiB reads blocked usbtmc and then crashed the scope (2026-10-28).
- The `\n` closing a binary block can arrive in a separate transfer; not draining it desyncs the next read.
- On 2026-11-13 USB started losing reads, then the scope stopped answering even `*IDN?`. LAN has been used for every large transfer since. USB is fine for small queries.
- Timeout via ioctl `USBTMC_IOCTL_SET_TIMEOUT` (`0x40045B0A`), clear via `USBTMC_IOCTL_CLEAR` (`(ord('[') << 8) | 2`).

## SCPI quirks

Always read `:SYST:ERR?` after a batch of settings: refusals (-120, -200, -222) are otherwise silent.

### Memory depth

- Send `:ACQ:MDEP 5M`, not `5000000`: the latter gave `-222 Data out of range` here even though the guide lists it.
- Allowed depths depend on how many channels are on (guide p.20). DHO800: 1 channel up to 25M, 2 channels up to 10M, 3-4 channels up to **5M**. Asking 10M/25M with 4 channels on is accepted without error and read back as 5M. `2M` is not a valid value at all.
- Combined with the RAW channel bug below (all 4 channels must stay on), **5M is our practical ceiling**. Single-channel 25M capture is untested.
- Point count to read = `int(float(:ACQ:MDEP?))`. The `points` field of `:WAV:PRE?` is the current STAR/STOP window, not the depth (100000 seen with MDEP 5M).

Sample rate at 5M, 4 channels on (`:ACQ:SRAT?`, 2026-11-17):

| timebase | rate | window |
|---|---|---|
| 2 ms/div | 156.25 MSa/s | 32 ms |
| 5 ms/div | 62.5 MSa/s | 80 ms |
| 7 or 10 ms/div | 31.25 MSa/s | 160 ms |
| 20 ms/div | 12.5 MSa/s | 400 ms |
| 50 ms/div | 6.25 MSa/s | 800 ms |
| 100 or 200 ms/div | 2.5 MSa/s | 2 s |

At 1M and 2 ms/div: 31.25 MSa/s.

### RAW read: all channels on, or the data lands on the wrong channel

With `:WAV:MODE RAW` and CH1 turned off, the data comes back attributed to the wrong channels (2026-10-28, firmware 1.05.00.02, reproduced 2026-11-17 with CH4 off: "mapping KO"). Keep all 4 channels displayed, connected or not. Once, CH2 also returned wrong RAW data while NORM showed the frames correctly: cross-check a surprising RAW read against `:WAV:MODE NORM`.

### Reading memory

- `:STOP` (or a finished `:SING`) first: RAW only reads from a stopped scope.
- `:WAV:SOUR CHANn`, `:WAV:MODE RAW`, `:WAV:FORM BYTE`, then `:WAV:STAR`/`:WAV:STOP` windows and `:WAV:DATA?`. The reply is an IEEE 488.2 block `#N<len><bytes>\n`.
- The scope ignores a STAR greater than the current STOP and a STOP lower than the current STAR. Reset `:WAV:STAR 1` per channel, then for each chunk write STOP before STAR.
- Chunks: 250000 points over LAN, 100000 over USB.
- A chunk can come back short with no error (CH1 at 4.75 Mpts, 2026-11-17): check the length and re-read.
- Volts: `(byte - yorigin - yref) * yinc`, with `:WAV:PRE?` = `format,type,points,count,xinc,xorigin,xref,yinc,yorigin,yref`. Example: `0,2,100000,1,1.6E-8,-4E-2,0,6.8267E-03,-87,128`.
- BYTE is 8 bits: one LSB = 6.83 mV at 0.2 V/div, 34.1 mV at 1 V/div. Noise is 1-5 LSB. `WORD` (12-bit) is **[unverified]**.

### Acquisition state

- `*OPC?` always returned 0 here: unusable. After changing settings, wait ~1-1.5 s before `:SING`, otherwise the scope applies the settings after `:SING`, restarts the acquisition and RAW memory comes back empty.
- False STOP: `:TRIG:STAT?` still says STOP right after `:SING`, and passes through STOP for ~0.3 s mid-acquisition (at 0.1 s/div: WAIT, STOP at 1.26 s, WAIT at 1.56 s, STOP at 2.17 s). Wait to leave STOP first, then for a STOP that holds 0.6 s (`Scope.wait_acquired`).
- At ≥ 100 ms/div the scope switches to roll mode and `:SING` never arms: `:TIM:ROLL 0` (`OFF` → -120).
- `:TIM:MAIN:OFFS` caps at ~70 ms (8 s asked, `7.0E-2` read back). Longer delays: re-arm from software, timed to ~0.1 ms.
- `:TFOR` forces a trigger, useful to read flat channels when nothing triggers.
- `:TRIG:STAT?` values seen: `STOP`, `WAIT`, `RUN`, `AUTO`.
- The scope sometimes comes back with factory settings: scripts set everything they rely on.

### Probes and trigger level

- Setting `:CHANn:PROB 10` rescales the trigger level (0.2 V becomes 2 V): set the probe ratio before the trigger level.
- After a reboot `:CHANn:PROB?` reads 1 even with a 10X probe: always set it explicitly.
- The probe body switch can flip 1X/10X on its own. Probe at 1X with the menu at 10X clips the trace and is off by ×10.

### Other

- RS232 decoder: `:BUS1:MODE RS232`, TX on CH2, RX on CH1, 9600 8O1, `:BUS1:RS232:POL POS` worked. `:BUS1:RS232:TTHR` → -120.
- Screenshot `:DISP:DATA? PNG` is in the guide (p.112) but **[unverified]** here.
- The CAN decoder has never been driven over SCPI.
- `-200 Command execute failed` shows up on every arm sequence, cause unknown, no visible effect.

## Timing accuracy (video capture, 2026-11-17)

- Sync edges quantised to ±0.45 sample, constant line pitch (399.40 samples at 6.25 MSa/s).
- Channel-to-channel skew of about one sample between blue and green (144 ns at 160 ns/sample), red −5 ns. Scope or wiring, not isolated.
- On-screen measurements, 31 Hz VGA check: HSync 63.8 µs (±0.2 µs), VSync 16.65 ms (±0.05 ms).

## Measurement lessons

- A mains-powered scope ties the probe ground clip to earth. Clipping it on a floating common changes the circuit, and a floating line read through 10 MΩ can show a phantom voltage (~0.59 V) that a multimeter does not see. Cross-check surprising values with a multimeter, run the scope on battery, or clip ground only on earth and read A − B.
- A multimeter averages: use the scope to tell DC from pulsed.
- Probe ratio must match on the probe body and in the menu.
- Memory = sample rate × window: pick the window first, the rate follows.
- Log time, settings and what the device under test showed with every capture.

## What it was used for

| date | project | what | outcome |
|---|---|---|---|
| 2026-10-28 | car nav (Renault Espace IV) | firmware update, LAN setup, UART captures of the nav ↔ display link at startup, shutdown and in use | frames decoded, RAW channel bug found |
| 2026-10-30 | car diag, USB-CAN adapter bench | CAN H/L at 500k while a vLinker and a cheap USB-CAN adapter talk | bus idle 2.45 V, 2 µs bits, adapter ACKs but emits nothing (later solved with the vendor protocol) |
| 2026-10-31 | car nav / Raspberry Pi | micro-HDMI→VGA cable output | HSync 63.8 µs, VSync 16.65 ms, cable kept |
| ~2026-11-01 | car nav | RS232 decoder on the nav ↔ display serial link, 9600 8O1 | frame `10 02 24 0A 21 10 03 1C`, display never answers |
| 2026-11-02 | car audio | dash dimmer rheostat (DC, no PWM), CD changer signals | |
| 2026-11-04 | heating controller | sensor input with a 1.8 kΩ substitute, open wire | ~0.59 V on the open wire = mains-ground artefact, controller input faulty |
| 2026-11-13 | car nav | RGB video captures of static screens and boot | USB failed, LAN from then on |
| 2026-11-17 | car nav | calibration sweep, long bursts, boot animation rebuilt from the analog RGB | [blog post](https://soyuka.me/recording-a-2006-car-nav-boot-animation-with-an-oscilloscope/) |

Planned, not done: K-line sniffing on OBD pin 7 (UART 10400 baud), single-channel 25M capture, segmented memory / Waveform Record over SCPI.
