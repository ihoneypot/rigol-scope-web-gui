# DS1054Z communication reference

The driver targets Rigol's [MSO1000Z/DS1000Z Programming Guide](https://www.rigol.com/dam/global/downloads/brochures/en/program-guide/oscilloscopes/DS1000Z_ProgrammingGuide_EN.pdf), publication PGA19108-1110, December 2015, software 00.04.03.SP2. The table uses SCPI short forms from chapter 2. Page references use the printed numbers. Compare the connected firmware with the guide before bench validation.

The default raw socket is TCP port 5555. Commands end with LF. [Transport](../backend/instruments/scpi_transport.py) reads one complete text line or a definite-length binary block and its line ending. The block starts with a hash and one digit specifying how many ASCII digits encode the byte count. Binary data can contain LF, NUL or any other byte. A timeout or framing error closes the transport. One queued worker owns the entire request/response sequence. No arbitrary command endpoint is exposed.

## Implemented command set

In this table, n is an analog input number from 1 through 4. Read/write settings use the listed command and a value to set, or the same command with a final question mark to query.

| Function | Commands | Behavior and guide pages |
| --- | --- | --- |
| Identify | `*IDN?` | Manufacturer, DS1054Z, serial and firmware. Reject other models. 2-80 |
| Acquisition | `:RUN`, `:STOP`, `:SING`, `:AUT` | Run, stop, arm single or auto scale. 2-2 to 2-3 |
| Acquisition settings | `:ACQ:TYPE`, `:ACQ:MDEP`, `:ACQ:SRAT?` | NORM, AVER, PEAK, HRES. Depth is AUTO or a supported point count. Sample rate is read-only. 2-4 to 2-7 |
| Inputs | `:CHANn:DISP`, `:CHANn:INV`, `:CHANn:COUP`, `:CHANn:BWL` | Enable and inversion use 0/1. Coupling is AC, DC or GND. Limit is OFF or 20M. 2-9 to 2-11 |
| Vertical | `:CHANn:SCAL`, `:CHANn:OFFS`, `:CHANn:PROB` | V/div, volts and probe factor. The allowed range depends on the probe and vernier. 2-11 to 2-15 |
| Horizontal | `:TIM:MAIN:SCAL`, `:TIM:MAIN:OFFS` | Seconds/division and seconds. 2-156 to 2-157 |
| Trigger | `:TRIG:MODE`, `:TRIG:SWE`, `:TRIG:STAT?` | Existing type is read. Editing type supports EDGE. Sweep supports AUTO, NORM and SING. Status is polled. 2-158 to 2-160 |
| Edge settings | `:TRIG:EDG:SOUR`, `:TRIG:EDG:SLOP`, `:TRIG:EDG:LEV` | CHAN1 through CHAN4, POS/NEG/RFAL and level in volts. Read the level only for an analog source. Chapter 2, Trigger → Edge |
| Waveform transfer | `:WAV:SOUR CHANn`, `:WAV:MODE`, `:WAV:FORM BYTE`, `:WAV:PRE?`, `:WAV:STAR`, `:WAV:STOP`, `:WAV:DATA?` | NORM, MAX or RAW. One-based inclusive ranges. 2-216 to 2-226 |
| Measurements | `:MEAS:ITEM? item,CHANn` | VMIN, VMAX, VPP, VAMP, VAVG, VRMS, FREQ, PER, PDUT, RTIM, FTIM. Invalid large values are suppressed. 2-125 |
| Screen | `:DISP:DATA? ON,OFF,PNG` | Color PNG without inversion. Checks PNG signature. 2-63 |
| Errors | `:SYST:ERR?` | Reads and removes one instrument error after an explicit control change. An entry can predate the change. 2-145 |

The driver never resets the instrument on connection. Capturing sets waveform transfer source, format, mode and range. These transfer parameters remain at their last values. Only acquisition RUN/STOP is restored. The dashboard assumes voltage inputs and a main timebase. Non-edge trigger types are preserved until the user explicitly selects EDGE.

### Depth and scaling

The guide's analog memory depth choices depend on **enabled scope channels**, including channels omitted from the download.

| Enabled | Base points | Supported multipliers |
| --- | --- | --- |
| 1 | 12,000 | 1, 10, 100, 1,000, optional 2,000 |
| 2 | 6,000 | 1, 10, 100, 1,000, optional 2,000 |
| 3 or 4 | 3,000 | 1, 10, 100, 1,000, optional 2,000 |

Use AUTO or select a supported value. Actual downloadable range comes from the waveform preamble. The driver uses at most 250,000 BYTE points per request and checks the length of every reply. For example, 250,012 points from sample 3 require ranges 3–250,002 and 250,003–250,014.

For a zero-based index i within the returned capture and the one-based requested start S, the driver uses the channel's own preamble.

```text
time[i] = Xorigin + (S - 1 + i - Xreference) * Xincrement
volts[i] = (byte[i] - Yorigin - Yreference) * Yincrement
```

All selected channels must have the same X parameters. No channel-specific vertical scaling is shared. The configuration snapshot in metadata reflects the last synchronization. The preambles, ADC rate and memory-depth response are obtained during each retrieval.

## Physical validation still required

1. Note the existing configuration and RUN/STOP state. Connect, compare the ID, firmware, trigger and four channel settings, and verify that no settings change. Use a known, stable reference waveform.
2. Test Normal at 1,200 points and a partial range. Compare voltages and time zero with the display, including nonzero vertical and horizontal offsets and a non-unity probe factor.
3. Select a supported depth of at least 300,000 points. Capture RAW with the two-chunk example above. Confirm the sample count, both sides of the chunk boundary and restoration of the previous run state. Repeat starting from STOP and check MAX in both run states.
4. Feed a common signal to two channels. Compare phase and delay, then repeat with all enabled inputs. Validate the SCPI measurements, especially duty-cycle units and VAMP versus Python's half range. Check LAN throughput, display update frequency and timeout margin.
5. Exercise each desired remote control individually and read back the result. Verify single triggering and auto setup only when changes to the current setup are acceptable. Confirm screenshot format, content and local file output.
6. Record several frames, interrupt the LAN link and verify that completed files remain readable. Reconnect and verify settings, RUN/STOP state and trigger status before starting another recording.
