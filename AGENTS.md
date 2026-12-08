# rigol-dho804

Python lib `dho804` and field notes for a Rigol DHO804 oscilloscope. Public repo (github.com/soyuka/rigol-dho804): no personal data, no vehicle identifiers, no private hosts or paths in anything committed.

## Layout

- `dho804/transport.py`: `LanTransport` (raw SCPI socket, TCP 5555, IEEE 488.2 blocks, `reset()` reconnects after a timeout).
- `dho804/scope.py`: `Scope` (chunked RAW reads with retries, `single`, `wait_acquired`, `timebase`, `set_mdep`, `volts`), `mdep_cmd`, `volts_from`.
- `dho804/presets.py`: channel/trigger setups (`can_bus`, `rgb_video`).
- `dho804/__main__.py`: CLI `python -m dho804 idn|err|grab|png`.
- `tests/`: pytest with scripted fakes (`tests/fakes.py`). No hardware tests.
- `NOTES.md`: verified facts about the instrument, the source of truth. `docs/rigol/`: Rigol PDFs (programming guide = SCPI reference), firmware release notes. `docs/img/`: photos (strip EXIF before adding).

## Commands

```
.venv/bin/pip install -e .[dev]
.venv/bin/python -m pytest tests -q
.venv/bin/python -m dho804 idn          # needs the scope at 192.168.100.2 on LAN
```

Grep the programming guide with `pdftotext -layout docs/rigol/DHO800900_ProgrammingGuide_EN.pdf -`, never load the PDF whole.

## Rules

- Every quirk in the code carries a one-line comment with the date it was observed. Nothing else is commented.
- A new fact goes to `NOTES.md` only when observed on the scope (command + real reply). Otherwise mark it **[unverified]**. When the scope disagrees with the programming guide, write both.
- Every SCPI change comes with a test against the fakes asserting the exact command sequence written.
- LAN only, never USB: usbtmc lost reads then froze the scope (2026-11-13). Don't add a USB transport back. Keep all 4 channels on before a RAW read. Read `:SYST:ERR?` after settings.
- The firmware zip is too big for git (105 MB): it lives in a GitHub release, only its release notes are committed.

## Users of the lib

Sibling local projects, not public: a car diagnostics repo (CAN bench) installs it editable from `../rigol`, and a car nav analog RGB capture project whose `video_rigol/grab.py` the transport comes from (not migrated yet). Don't name them or their paths in committed files beyond this.
