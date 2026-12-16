from unittest.mock import MagicMock, patch

from oacs.jobs.app import TASK_MODULES, celery_app, enqueue
from oacs.jobs.examples import echo


def test_task_modules_register_their_tasks() -> None:
    celery_app.loader.import_default_modules()
    assert "oacs.jobs.examples" in TASK_MODULES
    assert "examples.echo" in celery_app.tasks


def test_only_json_is_accepted() -> None:
    assert celery_app.conf.accept_content == ["json"]
    assert celery_app.conf.task_acks_late is True


async def test_enqueue_sends_the_job_without_blocking() -> None:
    with patch.object(echo, "apply_async", return_value=MagicMock(id="job-1")) as send:
        job_id = await enqueue(echo, message="hello")

    assert job_id == "job-1"
    send.assert_called_once_with(args=(), kwargs={"message": "hello"})
