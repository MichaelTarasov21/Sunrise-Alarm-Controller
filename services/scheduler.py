from apscheduler.jobstores.base import JobLookupError
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger


class Scheduler:
    """Add alarm cron schedules to APScheduler."""

    def __init__(self):
        self._scheduler = BackgroundScheduler()
        self._started = False

    @staticmethod
    def _apscheduler_expression(expression):
        """Translate POSIX weekday numbers to APScheduler 3.x numbering."""
        fields = expression.split()
        if len(fields) != 5:
            raise ValueError(f"Expected a five-field cron expression: {expression!r}")

        weekday = fields[4]
        if weekday != "*":
            # POSIX: Sunday=0, Monday=1 ... Saturday=6.
            # APScheduler: Monday=0 ... Sunday=6.
            fields[4] = ",".join(
                str((int(day) - 1) % 7) for day in weekday.split(",")
            )
        return " ".join(fields)

    def _trigger_alarm(self, alarm):
        try:
            alarm.trigger()
        except Exception:
            import logging

            logging.getLogger(__name__).exception(
                "Error triggering alarm %s", alarm.get_id()
            )

    def add_alarm_job(self, alarm, expression, index):
        """Add one alarm cron expression and return its APScheduler job ID."""
        job_id = f"alarm-{alarm.get_id()}-{index}"
        trigger = CronTrigger.from_crontab(
            self._apscheduler_expression(expression)
        )
        job = self._scheduler.add_job(
            self._trigger_alarm,
            trigger=trigger,
            args=[alarm],
            id=job_id,
            name=f"{alarm.get_id()}: {expression}",
            misfire_grace_time=60,
            coalesce=True,
            max_instances=1,
            replace_existing=True,
        )
        return job.id

    def remove_scheduler_job_id(self, job_id):
        """Remove a job by ID if it is still present."""
        try:
            self._scheduler.remove_job(job_id)
        except JobLookupError:
            pass

    def remove_all_jobs(self):
        """Remove every job currently registered with APScheduler."""
        self._scheduler.remove_all_jobs()

    def start(self):
        """Start APScheduler; jobs are registered by the alarms collection."""
        if self._started:
            return
        self._scheduler.start()
        self._started = True

    def stop(self, wait=True):
        """Stop APScheduler without removing its jobs from the alarms."""
        if not self._started:
            return
        self._scheduler.shutdown(wait=wait)
        self._started = False
