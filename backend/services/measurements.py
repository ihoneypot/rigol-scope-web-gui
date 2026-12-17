"""Waveform-derived measurements in SI units. None means insufficient evidence."""
import numpy as np


def crossings(t, v, level):
    idx = np.flatnonzero((v[:-1] < level) & (v[1:] >= level))
    return t[idx] + (level-v[idx])*(t[idx+1]-t[idx])/(v[idx+1]-v[idx])


def qualified_crossings(t, v, mid, margin):
    """Count one rising transition per excursion across both hysteresis thresholds."""
    up = crossings(t, v, mid)
    if not len(up):
        return up
    arm = crossings(t, -v, -(mid-margin))
    confirm = crossings(t, v, mid+margin)
    cycle = np.searchsorted(arm, up)
    ends = np.r_[arm, np.inf][cycle]
    reached = np.r_[confirm, np.inf][np.searchsorted(confirm, up)]
    # Linear interpolation can place crossings together at very sharp edges.
    valid = (reached < ends) & ((cycle > 0) | (v[0] <= mid-margin))
    return up[valid & np.r_[True, np.diff(cycle)>0]]


def edge_time(t, v, low, high):
    a, b = crossings(t, v, low), crossings(t, v, high)
    if not len(a) or not len(b):
        return None
    i = np.searchsorted(b, a)
    valid = i < len(b)
    if not valid.any():
        return None
    return float(np.median(b[i[valid]] - a[valid]))


def metrics(t, v):
    lo, hi, avg = float(v.min()), float(v.max()), float(v.mean())
    span = hi-lo
    result = dict(Min=lo, Max=hi, Mean=avg, RMS=float(np.sqrt(np.mean(v*v))),
                  Vpp=span, Amplitude=span/2, DC=avg, Std=float(v.std()),
                  Frequency=None, Period=None, Duty=None, Rise=None, Fall=None, Noise=None)
    if len(v)<3:
        return result
    # Robust high-frequency residual for locally linear signals with white noise.
    result["Noise"] = float(np.median(np.abs(np.diff(v,2))) / (.67448975*np.sqrt(6)))
    if span <= max(1e-14, result["Noise"]*6):
        return result
    mid = (lo+hi)/2
    low, high = lo+.1*span, hi-.1*span
    result.update(Rise=edge_time(t,v,low,high), Fall=edge_time(t,-v,-high,-low))
    up = qualified_crossings(t,v,mid,span*.1)
    down = qualified_crossings(t,-v,-mid,span*.1)
    if len(up)<2:
        up,down=down,up
        inverted=True
    else:
        inverted=False
    if len(up)<2 or not len(down):
        return result
    periods = np.diff(up)
    period = float(np.median(periods))
    if np.max(np.abs(periods-period)) > .15*period:
        return result
    j = np.searchsorted(down,up[:-1])
    if np.any(j>=len(down)) or np.any(down[j]>=up[1:]):
        return result
    duty = float(np.median((down[j]-up[:-1])/periods))
    result.update(Frequency=1/period, Period=period, Duty=100*(1-duty if inverted else duty))
    return result


def spectrum(y, dt):
    if not dt or len(y)<4:
        raise ValueError("Spectrum requires at least four uniformly spaced samples")
    window = np.hanning(len(y))
    amp = np.abs(np.fft.rfft((y-y.mean())*window)) * (2/window.sum())
    amp[0] = 0
    if not len(y)%2:
        amp[-1] *= .5
    f = np.fft.rfftfreq(len(y),dt)
    peak = int(amp.argmax())
    return f,amp,float(f[peak]) if amp[peak]>1e-14 else None


def filtered(y, dt, kind, cutoff):
    if kind == "Off":
        return y
    if not dt or cutoff >= .5/dt or len(y)<4:
        raise ValueError("Use uniform data and a cutoff below Nyquist (half the sample rate)")
    buf = np.fft.rfft(y)
    bins = np.fft.rfftfreq(len(y),dt)
    buf[bins>cutoff if kind=="Low pass" else bins<cutoff] = 0
    return np.fft.irfft(buf,n=len(y))


def relative(t, waves, results, reference):
    freq = results.get(reference,{}).get("Frequency")
    if not freq:
        return
    vector = np.exp((-2j*np.pi*freq)*t)
    def project(y):
        return np.dot(y-y.mean(), vector)
    ref = project(waves[reference])
    if abs(ref)<1e-12:
        return
    for ch,y in waves.items():
        other = results[ch]["Frequency"]
        if ch==reference or not other or abs(freq-other)>.01*freq:
            continue
        z = project(y)
        if abs(z)>1e-12:
            phase = float(np.angle(z/ref,deg=True))
            results[ch].update(Phase=phase,Delay=-phase/(360*freq))


def analyze(capture, request):
    from .pid_analysis import response
    t, dt = capture.time, capture.meta["dt"]
    waves, results, series = {}, {}, {}
    for ch,raw in capture.volts.items():
        y = waves[ch] = filtered(raw, dt, request.filter, request.cutoff)
        results[ch] = metrics(t,y)
        if request.kind=="Spectrum":
            freq,amp,peak = spectrum(y,dt)
            results[ch]["Dominant"] = peak
            series[ch] = freq,amp
        else:
            series[ch] = t,y
    relative(t,waves,results,request.reference)
    pid = response(t,waves,request) if request.kind=="PID" else None
    return series,results,pid
