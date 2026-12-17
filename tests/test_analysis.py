import unittest
import numpy as np
from backend.models import Analysis,Signal
from backend.services.measurements import metrics,analyze,spectrum,filtered
from backend.services.waveform import Capture
from backend.services.pid_analysis import response
from backend.instruments.simulator import synthesize


class AnalysisTest(unittest.TestCase):
    def setUp(self):
        self.t=np.arange(-1000,4000)/100000
        self.sine=np.sin(2*np.pi*1000*self.t)

    def test_sine(self):
        m=metrics(self.t,self.sine)
        for key,value in dict(RMS=2**-.5,Max=1,Min=-1,Frequency=1000,Duty=50,
                              Period=.001,Mean=0,Vpp=2).items():
            self.assertAlmostEqual(m[key],value)
        self.assertAlmostEqual(m['Rise'],m['Fall'])
        self.assertIsNone(metrics(self.t,self.sine*0)['Frequency'])

    def test_fft(self):
        _,_,peak=spectrum(self.sine,1e-5)
        self.assertAlmostEqual(peak,1000)
        np.testing.assert_allclose(filtered(self.sine,1e-5,"Low pass",500),0,atol=1e-12)

    def test_phase(self):
        cap=Capture(self.t,{1:self.sine,2:np.roll(self.sine,25)},dict(dt=1e-5))
        _,m,_=analyze(cap,Analysis())
        self.assertAlmostEqual(m[2]["Phase"],-90)
        self.assertAlmostEqual(m[2]["Delay"],.00025)

    def test_pid(self):
        waves={i:synthesize(Signal(kind=kind,frequency=200,noise=0,amplitude=1),self.t,np.random.default_rng())
               for i,kind in enumerate(["Step","PID response"],1)}
        result=response(self.t,waves,Analysis())["values"]
        self.assertAlmostEqual(result["Overshoot"],36.59,delta=.1)
        self.assertAlmostEqual(result["Error"],0,places=5)
        self.assertGreater(result["Settling"],result["Rise"])
        with self.assertRaises(ValueError):
            response(self.t,{1:self.sine,2:self.sine},Analysis())

    def test_noise_and_pwm(self):
        rng=np.random.default_rng(42)
        for kind in ['Sine','PWM']:
            signal=Signal(kind=kind,frequency=1000,duty=30,noise=.025)
            y=synthesize(signal,self.t,rng)
            m=metrics(self.t,y)
            self.assertAlmostEqual(m['Frequency'],1000,delta=5)
            if kind=='PWM':
                self.assertAlmostEqual(m['Duty'],30,delta=1)
