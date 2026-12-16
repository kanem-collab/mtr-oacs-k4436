"""Background jobs (Celery workers) and recurring schedules (Celery beat), with Redis as broker.

- Define a job in the module that owns it (``modules/<name>/tasks.py``) with
  ``@celery_app.task``, and add that module to ``TASK_MODULES`` in ``jobs/app.py``.
- Queue it from async code with ``await enqueue(my_task, alarm_id=42)``.
- Recurring jobs go in ``beat_schedule`` in ``jobs/app.py``.
"""
