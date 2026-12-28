"""System metrics for the LCD dashboard: CPU, RAM, NVIDIA GPU. All cheap enough for 1 Hz.

Sources:
  CPU %     /proc/stat (delta between calls)
  CPU °C    hwmon coretemp "Package id 0" (k10temp "Tctl" fallback)
  RAM %     /proc/meminfo (MemTotal - MemAvailable)
  GPU       NVML via ctypes (libnvidia-ml.so.1), ~2 ms per read; values are None if unavailable
"""
import ctypes
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Sample:
    cpu_util: float | None = None
    cpu_temp: float | None = None
    ram_used: float | None = None
    gpu_util: float | None = None
    gpu_temp: float | None = None
    vram_used: float | None = None
    gpu_power: float | None = None  # W


def _find_cpu_sensor() -> Path | None:
    for hw in Path("/sys/class/hwmon").glob("hwmon*"):
        try:
            name = (hw / "name").read_text().strip()
        except OSError:
            continue
        for label in hw.glob("temp*_label"):
            if (name, label.read_text().strip()) in (("coretemp", "Package id 0"), ("k10temp", "Tctl")):
                return label.with_name(label.name.replace("_label", "_input"))
    return None


class _Utilization(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class _Memory(ctypes.Structure):
    _fields_ = [("total", ctypes.c_ulonglong), ("free", ctypes.c_ulonglong), ("used", ctypes.c_ulonglong)]


class Metrics:
    def __init__(self):
        self.cpu_sensor = _find_cpu_sensor()
        self._prev_stat = self._read_stat()
        self._nv = None
        self._gpu_h = ctypes.c_void_p()
        try:
            nv = ctypes.CDLL("libnvidia-ml.so.1")
            if nv.nvmlInit_v2() == 0 and nv.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(self._gpu_h)) == 0:
                self._nv = nv
        except OSError:
            pass

    @staticmethod
    def _read_stat():
        f = [int(x) for x in Path("/proc/stat").read_text().split("\n", 1)[0].split()[1:]]
        idle = f[3] + f[4]  # idle + iowait
        return sum(f), idle

    def _cpu_util(self):
        total, idle = self._read_stat()
        pt, pi = self._prev_stat
        self._prev_stat = (total, idle)
        dt = total - pt
        return 100.0 * (1 - (idle - pi) / dt) if dt > 0 else None

    def _cpu_temp(self):
        if not self.cpu_sensor:
            return None
        try:
            return int(self.cpu_sensor.read_text()) / 1000.0
        except OSError:
            return None

    @staticmethod
    def _ram_used():
        info = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            k, v = line.split(":", 1)
            info[k] = int(v.split()[0])
        return 100.0 * (1 - info["MemAvailable"] / info["MemTotal"])

    def _read_gpu(self, s: Sample):
        if not self._nv:
            return
        u, t, m = _Utilization(), ctypes.c_uint(), _Memory()
        if self._nv.nvmlDeviceGetUtilizationRates(self._gpu_h, ctypes.byref(u)) == 0:
            s.gpu_util = float(u.gpu)
        if self._nv.nvmlDeviceGetTemperature(self._gpu_h, 0, ctypes.byref(t)) == 0:
            s.gpu_temp = float(t.value)
        if self._nv.nvmlDeviceGetMemoryInfo(self._gpu_h, ctypes.byref(m)) == 0 and m.total:
            s.vram_used = 100.0 * m.used / m.total
        mw = ctypes.c_uint()
        if self._nv.nvmlDeviceGetPowerUsage(self._gpu_h, ctypes.byref(mw)) == 0:
            s.gpu_power = mw.value / 1000.0

    def sample(self) -> Sample:
        s = Sample(cpu_util=self._cpu_util(), cpu_temp=self._cpu_temp(), ram_used=self._ram_used())
        self._read_gpu(s)
        return s
