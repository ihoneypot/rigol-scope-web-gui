from typing import Literal
from ipaddress import IPv4Address, IPv4Network
from pydantic import BaseModel, ConfigDict, Field, field_validator

Channel = Literal[1, 2, 3, 4]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Connection(Model):
    simulation: bool
    ip: IPv4Address
    port: int = Field(default=5555, ge=1, le=65535)

    @field_validator("ip")
    @classmethod
    def local_ip(cls, ip):
        if not any(ip in IPv4Network(net) for net in
                   ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16")):
            raise ValueError("Use a private LAN IPv4 address")
        return ip


class RequestSpec(Model):
    channels: list[Channel] = Field(default=[1, 2, 3, 4], min_length=1, max_length=4)
    start: int = Field(1, ge=1, le=24000000)
    count: int = Field(1200, ge=1, le=24000000)
    duration: float | None = Field(None, gt=0, le=86400)
    mode: Literal["NORM", "RAW", "MAX"] = "NORM"
    interval: float = Field(0.5, ge=0.1, le=3600)

    @field_validator("channels")
    @classmethod
    def unique(cls, channels):
        if len(set(channels)) != len(channels):
            raise ValueError("Duplicate channels")
        return sorted(channels)

    def for_interval(self, dt):
        if self.duration is None:
            return self
        count = round(self.duration / dt) + 1
        if not 2 <= count <= 24000000:
            raise ValueError("Duration outside available sample range at this interval")
        return self.model_copy(update={"count": count})

    def check_range(self, available):
        if self.start + self.count - 1 > available:
            raise ValueError(f"Only {available:,} points available in {self.mode}. "
                             "Reduce the range or use RAW with sufficient depth.")


class Signal(Model):
    kind: Literal["Sine", "Square", "Triangle", "Sawtooth", "DC", "PWM",
                  "Step", "PID response", "Damped", "Noise"] = "Sine"
    frequency: float = Field(1000, gt=0, le=1e9)
    amplitude: float = Field(0.75, ge=0, le=1e6)
    offset: float = Field(0, ge=-1e6, le=1e6)
    phase: float = Field(0, ge=-360, le=360)
    duty: float = Field(50, gt=0, lt=100)
    noise: float = Field(.006, ge=0, le=1e6)


class Recording(Model):
    count: int | None = Field(None, ge=1, le=100000)
    seconds: float | None = Field(None, gt=0, le=86400)


class Monitor(Model):
    spec: RequestSpec
    recording: Recording | None = None


class Setting(Model):
    key: str
    channel: Channel | None = None
    value: str = Field(max_length=32)


class Generator(Model):
    channel: Channel
    signal: Signal
    rate: float = Field(ge=1, le=1e9)


class Analysis(Model):
    kind: Literal["Waveform", "Spectrum", "PID", "Scope"] = "Waveform"
    filter: Literal["Off", "Low pass", "High pass"] = "Off"
    cutoff: float = Field(3000, gt=0, le=1e12)
    reference: Channel = 1
    feedback: Channel = 2
    error: Channel | None = None
    output: Channel | None = None
    motor: Channel | None = None
    tolerance: Literal[2, 5] = 2
