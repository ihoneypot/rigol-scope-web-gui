import numpy as np
from .measurements import crossings


def response(t, waves, config):
    roles = {key:getattr(config,key) for key in ("reference","feedback","error","output","motor")}
    if any(ch and ch not in waves for ch in roles.values()) or config.reference==config.feedback:
        raise ValueError("Choose different captured channels for setpoint and feedback")
    ref, y = waves[config.reference], waves[config.feedback]
    if len(t)<30:
        raise ValueError("Need more samples before and after the step")
    n = max(3,len(t)//10)
    r0, target = np.median(ref[:n]), np.median(ref[-n:])
    step = target-r0
    if abs(step)<=max(1e-12,6*ref[:n].std(),6*ref[-n:].std()):
        raise ValueError("No clear setpoint step with stable endpoints")
    mid = (ref-r0)/step >= .5
    if np.count_nonzero(np.diff(mid))!=1 or mid[0] or not mid[-1]:
        raise ValueError("Select a single step with stable endpoints")
    k = int(mid.argmax())
    if k<n or len(t)-k<n*2:
        raise ValueError("Include more pre-step or post-step data")
    initial = np.median(y[:k])
    delta = target-initial
    if delta*step<=0 or abs(delta)<=max(1e-12,5*y[:k].std()):
        raise ValueError("Feedback baseline is unstable or already at target")
    v = (y[k:]-initial)/delta
    x = t[k:]-t[k]
    tol = config.tolerance/100
    outside = np.flatnonzero(abs(v-1)>tol)
    last = int(outside[-1]+1) if len(outside) else 0
    settled = float(x[last]) if last<=len(v)-n else None
    def first(level):
        i=np.flatnonzero(v>=level)
        return float(x[i[0]]) if len(i) else None
    low,high=first(.1),first(.9)
    peak=int(v.argmax())
    # Require multiple complete cycles above the measured baseline noise.
    noise=max(4*y[:k].std()/abs(delta),1e-6)
    up=crossings(x,v,1+noise)
    periods=np.diff(up)
    freq=None
    if len(periods)>=2 and periods.std()<.15*periods.mean():
        freq=float(1/periods.mean())
    tail=(waves[config.error][-n:] if config.error else ref[-n:]-y[-n:])
    stable=tail.std()<=tol*abs(delta) and abs(tail[:n//2].mean()-tail[n//2:].mean())<=tol*abs(delta)
    return dict(roles=roles, target=float(target), band=float(tol*abs(delta)), start=float(t[k]),
                values=dict(Overshoot=float(max(0,v.max()-1)*100),
                            Undershoot=float(max(0,-v.min())*100),
                            Rise=high-low if high is not None and low is not None else None,
                            Settling=settled, Error=float(tail.mean()) if stable else None,
                            Oscillation=freq, Delay=low,
                            Peak=float(x[peak]) if 0<peak<len(v)-1 and v[peak]>1+noise else None))
