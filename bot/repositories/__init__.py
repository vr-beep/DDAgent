from .base import BaseRepository
from .room_repository import RoomRepository
from .resident_repository import ResidentRepository
from .payment_repository import PaymentRepository
from .garbage_repository import GarbageRepository
from .settings_repository import SettingsRepository
from .admin_repository import AdminRepository

__all__ = [
    "BaseRepository",
    "RoomRepository",
    "ResidentRepository",
    "PaymentRepository",
    "GarbageRepository",
    "SettingsRepository",
    "AdminRepository",
]
