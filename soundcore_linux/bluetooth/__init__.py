"""Bluetooth discovery and RFCOMM client for Soundcore devices on Linux."""

from .client import AbstractSoundcoreClient, MockSoundcoreClient, SoundcoreClient
from .discovery import DiscoveredDevice, discover_soundcore_devices

__all__ = [
    "AbstractSoundcoreClient",
    "DiscoveredDevice",
    "MockSoundcoreClient",
    "SoundcoreClient",
    "discover_soundcore_devices",
]
