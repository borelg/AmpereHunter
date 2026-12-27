"""Record and analyse the current of embedded devices with the Ampere Hunter power profiler."""

from .device import AmpereHunter, find_ports
from .errors import (
    AmpereHunterError,
    DeviceError,
    DeviceLostError,
    DeviceNotFoundError,
    LostDataError,
    ProjectError,
    RecordingError,
)
from .phases import Rule
from .project import Project
from .protocol import Info, OutputChange
from .recording import Recording, Samples, Trace
from .report import Phase, Report, Violation

__all__ = [
    "AmpereHunter",
    "AmpereHunterError",
    "DeviceError",
    "DeviceLostError",
    "DeviceNotFoundError",
    "Info",
    "LostDataError",
    "OutputChange",
    "Phase",
    "Project",
    "ProjectError",
    "Recording",
    "RecordingError",
    "Report",
    "Rule",
    "Samples",
    "Trace",
    "Violation",
    "find_ports",
]
