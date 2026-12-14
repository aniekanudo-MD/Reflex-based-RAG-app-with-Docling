import reflex as rx

from ..core.logging_config import get_logger
from ..core.session_registry import get_registry

logger = get_logger(__name__)


class BaseState(rx.State):
    """Base state with session isolation and shared globals."""

    session_id: str = ""

    @rx.event
    def on_load(self):
        """Initialize session on page load and start the polling background task once."""
        registry = get_registry()
        registry.purge_expired()

        if not self.session_id or not registry.contains(self.session_id):
            self.session_id = registry.create_session()
            logger.info("session_initialized", session_id=self.session_id)
        else:
            registry.touch(self.session_id)

        from .upload_state import UploadState

        return UploadState.ensure_polling
