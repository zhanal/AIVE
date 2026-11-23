import pytest

from app.config import Settings
from app.worker import worker_lock


def test_worker_lock_rejects_second_owner_and_releases_on_exit(tmp_path):
    settings = Settings(tmp_path)
    settings.prepare()
    with worker_lock(settings):
        with pytest.raises(RuntimeError, match="already owns this storage directory"):
            with worker_lock(settings):
                pytest.fail("A second worker acquired the lock")
    with worker_lock(settings):
        pass
