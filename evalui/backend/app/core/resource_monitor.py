import ctypes
import threading
import time
from typing import Any, Dict

from app.core.config import settings


def get_process_memory_mb() -> float:
    """Return current process RSS memory in MB (Windows & POSIX compatible)."""
    try:
        import psutil
        return round(psutil.Process().memory_info().rss / (1024 * 1024), 2)
    except ImportError:
        try:
            from ctypes import wintypes

            class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ('cb', wintypes.DWORD),
                    ('PageFaultCount', wintypes.DWORD),
                    ('PeakWorkingSetSize', ctypes.c_size_t),
                    ('WorkingSetSize', ctypes.c_size_t),
                    ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
                    ('QuotaPagedPoolUsage', ctypes.c_size_t),
                    ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
                    ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
                    ('PagefileUsage', ctypes.c_size_t),
                    ('PeakPagefileUsage', ctypes.c_size_t),
                ]

            fn = ctypes.windll.psapi.GetProcessMemoryInfo
            fn.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS), wintypes.DWORD]
            fn.restype = wintypes.BOOL
            counters = PROCESS_MEMORY_COUNTERS()
            counters.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
            handle = ctypes.windll.kernel32.GetCurrentProcess()
            if fn(handle, ctypes.byref(counters), counters.cb):
                return round(counters.WorkingSetSize / (1024 * 1024), 2)
        except Exception:
            pass
    return 0.0


class ResourceMonitor:
    def __init__(self):
        self._lock = threading.Lock()
        self.peak_memory_mb: float = 0.0
        self.last_inference_time: float = 0.0
        self.last_processing_time: float = 0.0
        self.active_jobs: int = 0
        self.job_semaphore = threading.Semaphore(settings.MAX_CONCURRENT_JOBS)

    def record_memory(self) -> float:
        current = get_process_memory_mb()
        with self._lock:
            if current > self.peak_memory_mb:
                self.peak_memory_mb = current
        return current

    def record_timings(self, inference_time: float, processing_time: float) -> None:
        with self._lock:
            self.last_inference_time = round(inference_time, 4)
            self.last_processing_time = round(processing_time, 4)
        self.record_memory()

    def get_snapshot(self) -> Dict[str, Any]:
        current = self.record_memory()
        return {
            "current_ram_mb": current,
            "peak_ram_mb": self.peak_memory_mb,
            "ram_budget_mb": 8192,
            "within_8gb_budget": current < 8192,
            "last_inference_time_s": self.last_inference_time,
            "last_processing_time_s": self.last_processing_time,
            "max_concurrent_jobs": settings.MAX_CONCURRENT_JOBS,
            "active_jobs": self.active_jobs,
        }


resource_monitor = ResourceMonitor()
