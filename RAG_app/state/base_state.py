import reflex as rx

from ..core.logging_config import logger
from ..core.session_registry import get_registry


class BaseState(rx.State):
    """Base state with session isolation and shared globals."""

    session_id: str = ""
    app_initialized: bool = False

    @rx.event
    def on_load(self):
        """Initialize session on page load and start the polling background task once."""
        registry = get_registry()
        registry.purge_expired()

        if not self.session_id or not registry.contains(self.session_id):
            self.session_id = registry.create_session()
            self.app_initialized = True
            logger.info("session_initialized", session_id=self.session_id)
        else:
            registry.touch(self.session_id)
            self.app_initialized = True

        if not registry.get_value(self.session_id, "polling", False):
            registry.set_value(self.session_id, "polling", True)
            from .upload_state import UploadState

            return UploadState.poll_document_tasks
