from pathlib import Path
from uuid import uuid4

from services.alarm import Alarm, InvalidAlarmConfigError


ALARMS_DIR = "/etc/sunrise_alarm.d/alarms"


class Alarms:
    """Manage alarms stored as key=value files in a directory."""

    def __init__(self, alarms_dir=ALARMS_DIR):
        self._alarms_dir = Path(alarms_dir)
        self._alarms = {}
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
            if alarm_id in alarms:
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
        self._load()
        return self._alarms

    def create(self, values):
        """Create, save, and add a new alarm from a settings mapping."""
        if not isinstance(values, dict):
            raise TypeError("values must be a dictionary of alarm settings")

        alarm_name = values["name"]
        alarm_id = uuid4().hex
        while alarm_id in self._alarms.keys():
            alarm_id = uuid4().hex
        config_file = self._alarms_dir / f"{alarm_name} - {alarm_id}"

        alarm = Alarm(values, config_file, alarm_id)
        self._alarms[alarm_id] = alarm
        return alarm

    def delete(self, alarm_id):
        """Delete an alarm and its file; return ``None`` if its ID is unknown."""
        alarm = self._alarms.get(alarm_id)
        if alarm is None:
            return None

        alarm.delete()
        del self._alarms[alarm_id]
        return alarm

    def getalarms(self):
        return self._alarms.copy()
    
    def getalarm(self, alarm_id):
        return self._alarms[alarm_id]
