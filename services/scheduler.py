from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger


class Scheduler:
    """Register enabled alarms as APScheduler cron jobs."""

    def __init__(self, alarms):
        self.alarms = alarms
        self._scheduler = BackgroundScheduler()
        self._started = False

    @staticmethod
    def _enabled(alarm):
        value = alarm.get("Enabled", "")
        return value is True or str(value).strip().lower() == "true"

    @staticmethod
    def _apscheduler_expression(expression):
        """Translate POSIX weekday numbers to APScheduler 3.x numbering."""
        fields = expression.split()
        if len(fields) != 5:
            raise ValueError(f"Expected a five-field cron expression: {expression!r}")

        weekday = fields[4]
        if weekday != "*":
            # POSIX: Sunday=0, Monday=1 ... Saturday=6.
            # APScheduler 3.x: Monday=0 ... Sunday=6.
            fields[4] = ",".join(str((int(day) - 1) % 7) for day in weekday.split(","))
        return " ".join(fields)

    def _trigger_alarm(self, alarm):
        try:
            alarm.trigger()
        except Exception:
            import logging

            logging.getLogger(__name__).exception(
                "Error triggering alarm %s", alarm.alarm_id
            )

    def sync_jobs(self):
        """Add, update, or remove scheduler jobs to match the Alarms collection."""
        desired = {}
        for alarm in self.alarms:
            if not self._enabled(alarm):
                continue
            for index, expression in enumerate(alarm.cron_schedule):
                job_id = f"alarm-{alarm.alarm_id}-{index}"
                translated = self._apscheduler_expression(expression)
                desired[job_id] = (alarm, expression, CronTrigger.from_crontab(translated))

        existing = {job.id: job for job in self._scheduler.get_jobs()}
        for job_id in existing.keys() - desired.keys():
            self._scheduler.remove_job(job_id)

        for job_id, (alarm, expression, trigger) in desired.items():
            job = existing.get(job_id)
            job_name = f"{alarm.alarm_id}: {expression}"
            if job is not None and job.name == job_name:
                continue
            if job is not None:
                self._scheduler.remove_job(job_id)
            self._scheduler.add_job(
                self._trigger_alarm,
                trigger=trigger,
                args=[alarm],
                id=job_id,
                name=job_name,
                misfire_grace_time=60,
                coalesce=True,
                max_instances=1,
            )

    def start(self):
        """Register current alarms and start APScheduler in the background."""
        if self._started:
            return
        self.alarms.add_listener(self.sync_jobs)
        self._scheduler.start()
        self._started = True
        self.sync_jobs()

    def stop(self, wait=True):
        """Stop APScheduler and detach from alarm collection updates."""
        if not self._started:
            return
        self.alarms.remove_listener(self.sync_jobs)
        self._scheduler.shutdown(wait=wait)
        self._started = False
