"""Exercise the actual socket stream parser against an in-process SCPI peer."""
import socket
import threading
import unittest
from unittest.mock import patch
import numpy as np
from backend.instruments.rigol_ds1054z import Rigol
from backend.models import Connection, RequestSpec


class StreamTest(unittest.TestCase):
    def setUp(self):
        self.client,self.peer=socket.socketpair()
        self.client.settimeout(.5)
        self.scope=Rigol(Connection(ip="10.0.0.1",simulation=False),lambda msg:None)
        self.sent=[]

    def tearDown(self):
        self.scope.close()
        self.client.close()
        self.peer.close()

    def respond(self):
        with self.peer.makefile("rb") as f:
            for line in f:
                cmd=line.decode().strip()
                self.sent.append(cmd)
                answer={"*IDN?":b"RIGOL TECHNOLOGIES,DS1054Z,12345,00.04\n",
                        ":TRIG:STAT?":b"STOP\n",
                        ":TRIG:MODE?":b"EDGE\n",
                        ":TRIG:EDG:SOUR?":b"CHAN1\n",
                        ":WAV:PRE?":b"0,0,1200,1,1e-6,-6e-4,0,.1,0,127\r\n",
                        ":ACQ:SRAT?":b"1e9\n",":ACQ:MDEP?":b"AUTO\n",
                        ":WAV:DATA?":b"#9000000004\x00\n\x7f\xff\n",
                        ":DISP:DATA? ON,OFF,PNG":b"#18\x89PNG\r\n\x1a\n\n"}.get(cmd)
                if answer is None and cmd.endswith("?"):
                    answer=b"1\n"
                if answer:
                    self.peer.sendall(answer[:3])
                    self.peer.sendall(answer[3:])

    def test_fragmented_replies(self):
        server=threading.Thread(target=self.respond,daemon=True)
        server.start()
        with patch("socket.create_connection",return_value=self.client):
            self.assertEqual(self.scope.open()["firmware"],"00.04")
        self.assertEqual(len(self.scope.settings()["channels"]),4)
        self.assertTrue(all(s.endswith("?") for s in self.sent))
        cap=self.scope.capture(RequestSpec(channels=[1,2],start=601,count=4),lambda x:None)
        np.testing.assert_allclose(cap.volts[2],[-12.7,-11.7,0,12.8])
        self.assertAlmostEqual(cap.time[0],0)
        self.assertTrue(self.scope.screenshot().startswith(b"\x89PNG"))
        self.assertNotIn(":RUN",self.sent)
        self.assertNotIn(":STOP",self.sent)
        self.scope.close()
        server.join(1)
        self.assertFalse(server.is_alive())

    def test_query_timeout(self):
        self.client.settimeout(.03)
        with patch("socket.create_connection",return_value=self.client):
            with self.assertRaises(TimeoutError):
                self.scope.open()
