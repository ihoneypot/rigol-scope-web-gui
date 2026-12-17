from io import BytesIO
import unittest
from unittest.mock import patch
import numpy as np
from backend.instruments.rigol_ds1054z import Preamble, Rigol, identify
from backend.instruments.simulator import Simulator
from backend.instruments.scpi_transport import Transport, read_block
from backend.models import Connection, RequestSpec
from backend.services.export import select, rows, read_csv
from backend.services.waveform import envelope, pack

target = Connection(ip="192.168.1.2", simulation=False)


class Fake:
    def __init__(self):
        self.sent = []
        self.running = True

    def write(self, cmd):
        self.sent.append(cmd)
        if cmd in (":STOP", ":RUN"):
            self.running = cmd == ":RUN"

    def query(self, cmd):
        if cmd.endswith("DISP?"):
            return "1"
        return {"*IDN?": "RIGOL TECHNOLOGIES,DS1054Z,123,01.01",
                ":ACQ:SRAT?": "1e6", ":ACQ:MDEP?": "300000",
                ":TRIG:STAT?": "RUN" if self.running else "STOP",
                ":WAV:PRE?": "0,2,300000,1,1e-6,-.15,0,0.02,-4,128"}[cmd]

    def block(self, cmd):
        assert not self.running
        return bytes([130]) * (int(self.sent[-1].split()[1]) - int(self.sent[-2].split()[1])+1)


class Core(unittest.TestCase):
    def test_id(self):
        self.assertEqual(identify(Fake().query("*IDN?"))["model"], "DS1054Z")
        with self.assertRaises(ValueError):
            identify("Rigol,DS1104Z,0,0")

    def test_block(self):
        self.assertEqual(read_block(BytesIO(b"#9000000004a\nb\x00\n").read), b"a\nb\x00")
        for invalid in [b"", b"#0", b"#2a7", b"#13a", b"#10"]:
            with self.assertRaises(ConnectionError):
                read_block(BytesIO(invalid).read)

    def test_scaling(self):
        p = Preamble.parse("0,0,1200,1,.1,-1,2,.02,-4,128")
        np.testing.assert_allclose(p.volts(bytes([0,124,145])), [-2.48,0,.42])
        np.testing.assert_allclose(p.times(4,3), [-.9,-.8,-.7])
        with self.assertRaises(ValueError):
            Preamble.parse("1,2")

    def test_transfer(self):
        scope = Rigol(target, print)
        scope.io = Fake()
        spec = RequestSpec(channels=[1,4], mode="RAW", start=3, count=250012)
        cap = scope.capture(spec, lambda x: None)
        self.assertEqual(len(cap.time), spec.count)
        np.testing.assert_allclose(cap.volts[1], .12)
        np.testing.assert_equal(cap.volts[1], cap.volts[4])
        self.assertEqual(scope.io.sent.count(":STOP"), 1)
        self.assertEqual(scope.io.sent[-1], ":RUN")
        self.assertEqual(scope.io.sent.count(":WAV:STOP 250014"), 2)
        self.assertEqual(scope.io.sent.count(":WAV:STAR 250003"), 2)
        with self.assertRaises(ValueError):
            scope.capture(RequestSpec(mode="RAW", count=300001), print)
        self.assertTrue(scope.io.running)

    def test_timeout(self):
        with patch("socket.create_connection", side_effect=TimeoutError) as create:
            with self.assertRaises(TimeoutError):
                Transport(("10.0.0.1",5555), 1.5, print).open()
            create.assert_called_once_with(("10.0.0.1",5555),timeout=1.5)

    def test_csv(self):
        sim=Simulator(target, print)
        cap=sim.capture(RequestSpec(channels=[1,3],start=16,count=57),lambda x:None)
        text="".join(rows(cap,select(cap)))
        self.assertEqual(len(text.splitlines()),58)
        imported=read_csv(BytesIO(text.encode()))
        np.testing.assert_equal(imported.time,cap.time)
        np.testing.assert_equal(imported.volts[3],cap.volts[3])
        part="".join(rows(cap,select(cap,[3],3,6),True))
        self.assertEqual(part.splitlines()[0],"Sample,Time_s,CH3_V")
        self.assertEqual(len(part.splitlines()),5)
        self.assertTrue(part.splitlines()[1].startswith("0,0.0,"))
        with self.assertRaises(ValueError):
            sim.capture(RequestSpec(count=1201),print)

    def test_large(self):
        cap=Simulator(target, print).capture(RequestSpec(mode="RAW", count=1000000),lambda x:None)
        cap.volts[4][123456]=987
        self.assertIn(123456,envelope(cap.volts[4],5000))
        self.assertLess(len(pack(cap)),350000)

    def test_duration(self):
        sim=Simulator(target, print)
        cap=sim.capture(RequestSpec(duration=.001),lambda x:None)
        self.assertEqual(len(cap.time),201)
        self.assertAlmostEqual(cap.meta['duration'],.001)

    def test_live_raw_preserves_run_state(self):
        scope=Rigol(target,print)
        spec=RequestSpec(channels=[1],mode="RAW",count=120)
        for running in (True,False):
            scope.io=Fake()
            scope.io.running=running
            cap=scope.capture(spec,lambda x:None,live=True)
            self.assertEqual(cap.meta["trigger_before_read"],"RUN" if running else "STOP")
            self.assertEqual(scope.io.running,running)
            self.assertEqual(scope.io.sent.count(":RUN"),int(running))
            self.assertEqual(scope.io.sent.count(":STOP"),int(running))
