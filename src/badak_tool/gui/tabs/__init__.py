"""Tab widgets for the main window."""

from .command_center import CommandCenterTab
from .response_monitor import ResponseMonitorTab
from .settings import SettingsTab
from .catalog import CommandCatalogTab

__all__ = [
    "CommandCenterTab",
    "ResponseMonitorTab",
    "SettingsTab",
    "CommandCatalogTab",
]
