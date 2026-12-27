"""Everything that can go wrong. Catch `AmpereHunterError` for all of it."""


class AmpereHunterError(Exception):
    """Base of all errors of this package, except wrong arguments (ValueError)."""


class DeviceNotFoundError(AmpereHunterError):
    """No Ampere Hunter is connected, or more than one."""


class DeviceError(AmpereHunterError):
    """The device reported a problem, or does not answer."""


class DeviceLostError(DeviceError):
    """The connection broke. What was recorded until then is kept."""


class LostDataError(AmpereHunterError):
    """Data is missing from a recording, so results would be wrong."""


class RecordingError(AmpereHunterError):
    """A file is not a recording, or is damaged at the start."""


class ProjectError(AmpereHunterError):
    """The project file has a mistake."""
