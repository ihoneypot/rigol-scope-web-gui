import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from backend.models import Generator, Monitor, RequestSpec, Signal
from backend.services.acquisition import Manager
from backend.instruments.rigol_ds1054z import Rigol
from backend.models import Connection, Setting

target=Connection(ip="10.0.0.2",simulation=True)


class MonitorTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.m = Manager()
        await self.m.connect(target)

    async def asyncTearDown(self):
        await self.m.disconnect()
        self.m.worker.shutdown()

    async def test_record(self):
        with TemporaryDirectory() as d, patch('backend.services.recording.DIRECTORY', Path(d)):
            self.m.start(Monitor(spec=dict(count=12,interval=.1), recording=dict(count=2)))
            with self.assertRaises(ValueError):
                await self.m.capture(RequestSpec())
            await self.m.task
            path=Path(d)/self.m.session["folder"]
            entries=[json.loads(line) for line in (path/'manifest.jsonl').read_text().splitlines()]
            self.assertEqual(len(entries),2)
            self.assertTrue(entries[1]['discontinuity'])
            self.assertGreater(entries[1]['host_spacing_s'],0)
            for entry in entries:
                self.assertEqual(len((path/entry["file"]).read_text().splitlines()),13)

    async def test_monitor_stop(self):
        await self.m.control("change", Generator(channel=3,rate=5000,signal=Signal(kind="DC",offset=3,noise=0)))
        self.m.start(Monitor(spec=dict(channels=[3],interval=2)))
        await asyncio.sleep(.1)
        self.m.stop.set()
        await self.m.task
        self.assertEqual(self.m.latest.volts[3][0],3)
        self.assertEqual(self.m.latest.meta["rate"],5000)

    async def test_loss(self):
        with patch.object(self.m.device,'capture',side_effect=TimeoutError()):
            with self.assertRaises(ConnectionError):
                await self.m.capture(RequestSpec())
        self.assertIsNone(self.m.identity)
        self.assertEqual(self.m.target,target)
        await self.m._open()
        self.assertTrue(self.m.identity)

    def test_scpi_settings(self):
        scope=Rigol(target,print)
        with patch.object(scope.io,'write') as send, patch.object(scope.io,'query',return_value='0,"No error"'),patch.object(scope,'settings'):
            scope.change(Setting(key="scale",value=".12",channel=3))
            send.assert_called_with(":CHAN3:SCAL 0.12")
            with self.assertRaises(ValueError):
                scope.change(Setting(key="coupling",value="DC;*RST",channel=3))

    async def test_preserve_on_loss_and_reconnect(self):
        original=self.m.device.capture
        calls=0
        def fail_second(*args):
            nonlocal calls
            calls+=1
            if calls==2:
                raise TimeoutError("test cable loss")
            return original(*args)
        with TemporaryDirectory() as d, patch('backend.services.recording.DIRECTORY', Path(d)), \
                patch.object(self.m.device,'capture',side_effect=fail_second), \
                patch.dict('backend.services.acquisition.CONFIG',health_seconds=.01):
            self.m.start(Monitor(spec=dict(count=5,interval=.1), recording=dict(count=4)))
            await self.m.task
            self.assertIsNone(self.m.identity)
            self.assertEqual(self.m.session['saved'],1)
            session=Path(d)/self.m.session['folder']
            self.assertEqual(len(list(session.glob('*.csv'))),1)
            heartbeat=asyncio.create_task(self.m.health())
            try:
                for _ in range(50):
                    if self.m.identity:
                        break
                    await asyncio.sleep(.01)
                self.assertIsNotNone(self.m.identity)
                self.assertIsNone(self.m.task)
            finally:
                heartbeat.cancel()
                await asyncio.gather(heartbeat,return_exceptions=True)

    async def test_reject_device(self):
        target=Connection(ip="10.0.0.4",simulation=False)
        with patch.object(Rigol,'open',side_effect=ValueError("Unexpected identity")):
            with self.assertRaises(ValueError):
                await self.m.connect(target)
        self.assertIsNone(self.m.identity)
        self.assertIsNone(self.m.device)
        self.assertIsNone(self.m.target)

    async def test_live_stopped_scope_shows_one_frame(self):
        # A cached trigger status can be stale during consecutive transfers.
        self.m.settings["trigger"] = "RUN"
        capture=self.m.device.capture
        calls=0

        def stopped(*args):
            nonlocal calls
            calls+=1
            data=capture(*args)
            data.meta["trigger_before_read"]="STOP"
            return data

        with patch.object(self.m.device,'capture',side_effect=stopped):
            self.m.start(Monitor(spec=dict(channels=[1],mode='RAW',count=120,interval=.1)))
            await asyncio.wait_for(self.m.task,1)
        self.assertEqual(calls,1)
        self.assertEqual(self.m.session["frames"],1)
        self.assertEqual(self.m.latest.meta["received"],120)
        self.assertEqual(self.m.state()["settings"]["trigger"],"STOP")
        self.assertFalse(self.m.state()["monitoring"])
