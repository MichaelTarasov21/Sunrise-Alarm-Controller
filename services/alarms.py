import re
from pathlib import Path
from uuid import uuid4

from services.alarm import Alarm, InvalidAlarmConfigError
from services.scheduler import Scheduler


ALARMS_DIR = "/etc/sunrise_alarm.d/alarms"


class Alarms:
    """Manage alarms stored as key=value files in a directory."""

    def __init__(self, alarms_dir=ALARMS_DIR):
        self._alarms_dir = Path(alarms_dir)
        self._alarms = {}
        self._scheduler = Scheduler()
        self._ensure_directory()
        self._load()

    def _ensure_directory(self):
        if not self._alarms_dir.exists():
            self._alarms_dir.mkdir(parents=True, exist_ok=True)

        if not self._alarms_dir.is_dir():
            raise NotADirectoryError(
                f"Alarms path is not a directory: {self._alarms_dir}"
            )
        return

    def _load(self):
        alarms = {}
        for path in sorted(self._alarms_dir.iterdir()):
            if not path.is_file():
                continue

            alarm_id = self._id_from_filename(path)
            if alarm_id in alarms.keys():
                raise ValueError(
                    f"Duplicate alarm ID {alarm_id!r} found in {path.name}"
                )

            try:
                values = self._parse_config(path)
                alarm = Alarm(values, path, alarm_id)
            except InvalidAlarmConfigError as error:
                print(error)
                continue
            alarms[alarm_id] = alarm

        self._alarms = alarms
        for alarm in self._alarms.values():
            self._schedule_alarm(alarm)

    def _schedule_alarm(self, alarm):
        if alarm.is_enabled():
            for index, expression in enumerate(alarm.cron_schedule):
                job_id = self._scheduler.add_alarm_job(alarm, expression, index)
                alarm.add_scheduler_job_id(job_id)
        else:
            self._unschedule_alarm(alarm)

    def _unschedule_alarm(self, alarm):
        job_ids = alarm.get_scheduler_job_ids()
        for job_id in job_ids:
            self._scheduler.remove_scheduler_job_id(job_id)
            alarm.clear_scheduler_job_id(job_id)

    def start(self):
        """Start the scheduler after alarms have been registered."""
        self._scheduler.start()

    def stop(self, wait=True):
        """Stop the scheduler without removing alarms' recorded job IDs."""
        self._scheduler.stop(wait=wait)

    @staticmethod
    def _parse_config(path):
        """Parse a key=value alarm file into a settings dictionary."""
        values = {}
        with path.open("r") as config:
            for line in config:
                line = line.split("#", 1)[0].strip()
                if not line or "=" not in line:
                    continue

                key, value = line.split("=", 1)
                key = key.strip().strip('"\'').lower()
                value = value.strip().strip('"\'')
                if key and value:
                    values[key] = value
        return values

    @staticmethod
    def _id_from_filename(path):
        """Read the required ID from a ``name - id`` filename."""
        stem = Path(path).stem
        if " - " not in stem:
            raise ValueError(f"Alarm filename is missing an ID: {Path(path).name}")
        alarm_id = stem.rsplit(" - ", 1)[1].strip()
        if not alarm_id:
            raise ValueError(f"Alarm filename is missing an ID: {Path(path).name}")
        return alarm_id

    def reload(self):
        """Reload alarms from disk and return them keyed by ID."""
        self._scheduler.remove_all_jobs()
        self._load()
        return self._alarms

    def create(self, values):
        """Create, save, and add a new alarm from a settings mapping."""
        if not isinstance(values, dict):
            raise TypeError("values must be a dictionary of alarm settings")

        alarm_name = re.sub(r'[\\/\0]+', "_", values["name"].strip()) or "Alarm"
        alarm_id = uuid4().hex
        config_file = self._alarms_dir / f"{alarm_name} - {alarm_id}"
        while alarm_id in self._alarms or config_file.exists():
            alarm_id = uuid4().hex
            config_file = self._alarms_dir / f"{alarm_name} - {alarm_id}"

        alarm = Alarm(values, config_file, alarm_id)
        self._alarms[alarm_id] = alarm
        try:
            self._schedule_alarm(alarm)
        except Exception:
            self._unschedule_alarm(alarm)
            del self._alarms[alarm_id]
            alarm.delete()
            raise
        return alarm

    def update(self, alarm_id, **values):
        """Update an alarm's settings and refresh its cron jobs."""
        alarm = self._alarms[alarm_id]
        alarm.update(**values)
        self._unschedule_alarm(alarm)
        try:
            self._schedule_alarm(alarm)
        except Exception:
            self._unschedule_alarm(alarm)
            raise
        return alarm

    def delete(self, alarm_id):
        """Delete an alarm and its file; return ``None`` if its ID is unknown."""
        alarm = self._alarms.get(alarm_id)
        if alarm is None:
            return None

        self._unschedule_alarm(alarm)
        try:
            alarm.delete()
        except OSError:
            self._schedule_alarm(alarm)
            raise
        del self._alarms[alarm_id]
        return alarm

    def getalarms(self):
        return self._alarms.copy()
    
    def getalarm(self, alarm_id):
        return self._alarms[alarm_id]
