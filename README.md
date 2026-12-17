# Rigol LAN Dashboard

A local FastAPI and Plotly.js dashboard for the **Rigol DS1054Z**. The browser talks to a single Python process, which owns the SCPI connection to the instrument. The default configuration starts with a labeled, four-channel simulation. Plotly.js is served from the installed Plotly Python package. Once installed, the application works offline.

## Start locally

Use Python 3.11 or 3.12 from the repository root. The following commands create a virtual environment and install the dependencies. Subsequent launches need only the last command.

### Windows PowerShell or Command Prompt

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

### macOS and Linux

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

On Linux the distribution may package Python's venv module separately. With an activated virtual environment, the short launch command is `uvicorn backend.main:app`.

Open [localhost:8000](http://localhost:8000). Press Ctrl+C in the terminal to stop. Use one worker. All tabs share one connection, the current capture and any running recording. Closing the page leaves the server running. There is no authentication. Keep the listener on loopback and keep SCPI on a trusted private network. Do not expose either port to the internet.

## First capture

1. **Simulation** starts connected. Select CH1 and CH3, set **Samples / ch** to 500 and **Start sample** to 101, then click **Capture**. This returns 500 samples per channel starting at sample 101. Click a trace name below the plot to toggle visibility. The channel checkboxes select the next acquisition.
2. **Export** downloads the original samples. Select a subset of channels and a time reference. Sample ranges are inclusive and start at 1 within the captured data. The CSV sample index starts at 0. For a visible-region export, zoom in on the time plot first. Choose metadata JSON to save the acquisition details separately.
3. **Import CSV** accepts UTF-8 files with a `Sample,Time_s` header followed by one or more distinct `CH1_V` through `CH4_V` columns, finite numbers and strictly increasing time. Try [four channels](examples/four-channels.csv) or [a PID step](examples/pid-step.csv). Import and analysis work disconnected. A new capture or import replaces the current in-memory capture.
4. **Hardware** requires switching Simulation off, entering the scope's private IPv4 address and SCPI socket port (default 5555), then clicking Connect. Verify model and firmware. A failed connection never starts a simulation. The initial synchronization reads the existing settings. Use the circular arrow next to trigger status to refresh after front-panel changes.
5. The hardware controls apply individual settings immediately. The channel settings panel enables physical inputs. Enable an input before selecting it for download. Changing a probe ratio, timebase or channel count can change the available scales, sample rate or memory depth. Use **Single** to arm a new single-trigger acquisition, wait for STOP, then **Capture** to read it. **Auto setup** changes the instrument configuration.

### Capture and monitoring

| Mode | Capture or recording | Live |
| --- | --- | --- |
| Normal | Frozen display, up to 1,200 points | Sequential display reads |
| RAW | Frozen memory in BYTE chunks of up to 250,000 points | Stops and resumes a running scope on each transfer |
| MAX | Frozen internal memory | Display while running, internal memory when already stopped |

Single captures and recording frames stop a running device once for all selected channels, then attempt to restore RUN. A previously stopped scope stays stopped. If the scope is stopped, Live offers **Run scope and start Live**. This can replace the frozen waveform, so export it first if needed. Full display reads all 1,200 Normal points. Current range honors your selected mode and sample window. If the instrument stops during live polling the dashboard shows the frozen frame once and ends polling. Recording a stopped device can save identical frames. Sequential live reads can span different sweeps. Use Capture for cross-channel timing. The driver rejects unequal time axes, disabled channels, insufficient range and short transfers.

Choose **Span (s)** in the sample-count menu to request a first-to-last duration. The server rounds to the nearest interval and includes both endpoints. On hardware, adjust time per division and memory depth for indirect control of the interval. **Statistics** distinguishes the ADC rate, returned point interval, available points, transfer time, payload bytes per second and dashboard frame rate. In Normal mode, the returned interval can be much longer than one ADC clock. LAN speed includes the request and response overhead.

**Live** polls at the requested interval as throughput permits. Pause freezes browser rendering. Stop ends polling or cancels an active download between chunks. The acquisition loop skips any extra wait when a frame takes longer than its target interval, except in hardware RAW Live mode, which allows the full refresh interval after restarting acquisition. At most ten frames per second are rendered. If an established connection fails the server retries identification, without replaying control commands or restarting a recording. After a cable loss, check the physical RUN/STOP state before resuming.

### Recording and files

Use **Recording** to choose a frame count or duration, then **Record**. Each frame is a separate capture with an acquisition gap. A frame in progress may finish after the time limit. Recording speed includes disk writes. Each completed CSV is committed separately under `recordings/<session>/`. The adjacent `manifest.jsonl` contains IDs, UTC host times, host spacing, discontinuity flags and acquisition metadata. True ADC gap duration is unknown. Host spacing is measured between retrieval starts. The **Files** tab exposes completed CSVs and manifests. A partial write may leave a .part file.

Export waveform CSV with instrument time or time relative to the first exported point. Export measurements CSV for the displayed source, and PNG or SVG for the current graph. The camera button in hardware mode requests the instrument's own PNG, saves it under `screenshots/` and downloads a copy. Both output directories are created on demand.

### Display and analysis

- Drag to zoom, use the pan tool or scroll wheel and select **Fit** to restore automatic scaling. Fit uses the first and last displayed samples and the voltage range of visible traces. Zoom persists across live frames with the same sample window. Changing the timebase, sample window or selected inputs clears interactive zoom. Explicit manual limits persist until Fit or a change of source or axis units. The slider icon opens manual axes, stacking, colors and line width. Drag the gutters on wide screens to resize panels. The amber triangle indicates time zero only if it lies within the captured interval. Short RAW windows far from zero retain their own time range. For example, 120 samples at 5 MSa/s span 23.8 µs. If the trigger shows WAIT, check the selected edge and threshold or switch the trigger sweep to Auto for free-running updates. Cursors are draggable. In stacked view voltage cursors reference the first plot.
- Click a channel in **Measurements** to expand the basic Python readings. Stop polling to run **Analyze** on the full capture. A dash means insufficient information. **Scope readings** queries the physical screen at request time, which can differ from an earlier capture. Results show their source.
- Python amplitude is half the peak-to-peak range. DC is the mean. Rise and fall use interpolated 10–90% transitions. Frequency and positive duty use qualified midpoint crossings and require a complete, reasonably regular cycle. Noise is a robust second-difference white-noise estimate that can include high-frequency signal content. Phase compares the fundamental projections of matching periodic signals. Positive delay denotes lag and is ambiguous beyond half a cycle.
- FFT shows a Hann-windowed, mean-removed, one-sided peak spectrum. Dominant frequency is the largest non-DC bin. The optional low/high pass filters mask FFT bins. They assume a periodic record and can ring near edges. FFT and filtering require uniform time. Analyze again with Waveform and filter Off to return to the original. Waveform CSV always contains the original data.
- In the simulator, change one channel at a time under **Signal generator** and click **Apply signal**. Sample rate is shared to keep channel timing aligned. Phase is in degrees. Amplitude is a peak excursion, step size or noise standard deviation depending on signal type. Settings below Nyquist are the user's responsibility. The generator reconstructs each window independently. Its time zero is sample 601 and RAW capacity is three million points per channel.
- **Load PID example** configures a unit step on CH1 and an underdamped response on CH2. Choose Analyze → PID response, assign the roles and select ±2% or ±5%. Use one clean rising or falling step, matching setpoint and feedback units, with stable endpoints. One channel may serve multiple roles. Optional controller output and motor roles identify traces. An assigned error channel supplies final error, otherwise it is setpoint minus feedback.
- PID rise is 10–90%, delay is time to 10% and peak time is relative to the setpoint transition. Undershoot measures the excursion opposite the initial step direction. Settling requires remaining inside the band for the rest of the capture with at least a tenth of the record left. A short or unsettled tail can leave results undefined. The generator is an analytic second-order response. The dashboard does not tune or drive a controller.

## Configuration and development

Edit [config.json](config.json) and restart. The IP and port prefill the connection form. No physical device is contacted at startup. Set `start_in_simulation` to false for an offline start. Socket timeout and health interval are seconds. The CSV upload limit defaults to 512 MiB. The display point budget applies per channel. Larger traces use ordered bucket minima and maxima. Deep zoom shows that envelope. Capture a narrower range for individual points. Large imports, FFTs and captures require enough RAM for the original arrays and intermediate results.

Run the suite from the repository root with the virtual environment's Python.

```sh
python -m unittest discover -s tests -v
```

On macOS/Linux without activation use `.venv/bin/python`. On Windows use `.venv\Scripts\python.exe`. No test-only packages are needed.

The local [OpenAPI schema](http://localhost:8000/openapi.json) describes REST endpoints and works offline. WebSocket `/api/ws` sends JSON status messages and binary waveform frames. A little-endian uint32 gives the UTF-8 metadata length. For each channel in the header's sizes map, the body contains that many interleaved little-endian float64 (x, y) pairs.

- Implement another instrument using [the protocol](backend/instruments/base.py), register it in [the manager](backend/services/acquisition.py), and map its settings in the UI. Keep all device I/O inside the worker. Use an allowlist for commands.
- Add signal algorithms in [services](backend/services/measurements.py) and display units in [analysis.js](frontend/js/analysis.js). Add a synthetic regression case to tests. The browser never needs the full raw array for analysis.
- [SCPI reference and bench checklist](docs/SCPI.md) gives the guide sections, supported subset and outstanding physical checks.

## Validation status

Automated tests cover simulation, synchronized chunking, socket framing and timeouts with an in-process peer, range and duration selection, scaling, CSV, recording, disconnect behavior and numerical analysis. The local browser checks used headless Chrome on macOS with simulation. Windows and Linux startup commands are provided without platform execution here. A 120-point CH1 RAW frame from a physical DS1054Z running 00.04.05.SP1 was replayed in Chrome to verify the offset time axis. Direct hardware control, resumed acquisition, time alignment, throughput and scope screenshots still require bench validation.
