from pathlib import Path

from services.alarm import Alarm, InvalidAlarmConfigError


ALARMS_DIR = "/etc/sunrise_alarm.d/alarms"


class Alarms:
    """Collection of alarm objects loaded from a directory of alarm files."""

    def __init__(self, alarms_dir=ALARMS_DIR):
        self.alarms_dir = Path(alarms_dir)
        self._listeners = []
        self._ensure_directory()
        self.alarms = self._load()

    def add_listener(self, callback):
        """Register a callback for alarm collection changes."""
        if callback not in self._listeners:
            self._listeners.append(callback)

    def remove_listener(self, callback):
        """Remove a previously registered change callback."""
        if callback in self._listeners:
            self._listeners.remove(callback)

    def _notify_listeners(self):
        for callback in tuple(self._listeners):
            callback()

    def _ensure_directory(self):
        print(f"Alarm directory {self.alarms_dir} does not exist. Attempting to create...")
        self.alarms_dir.mkdir(parents=True, exist_ok=True)
        if not self.alarms_dir.is_dir():
            raise NotADirectoryError(f"Alarms path is not a directory: {self.alarms_dir}")
        print(f"Created alarm directory {self.alarms_dir}")

    def _load(self):
        self._ensure_directory()

        alarms = []
        for path in sorted(self.alarms_dir.iterdir()):
            if not path.is_file():
                continue
            try:
                alarm = Alarm(config_file=path)
                alarm.add_change_listener(self._notify_listeners)
                alarms.append(alarm)
            except InvalidAlarmConfigError as error:
                print(error)
        return alarms

    def reload(self):
        """Reload alarm files from the configured directory."""
        for alarm in self.alarms:
            alarm.remove_change_listener(self._notify_listeners)
        self.alarms = self._load()
        self._notify_listeners()
        return self.alarms

    def add(self, alarm):
        """Persist and add a new Alarm object to this collection."""
        if not isinstance(alarm, Alarm):
            raise TypeError("alarm must be an Alarm instance")
        if alarm.config_file is None or alarm.config_file.parent != self.alarms_dir:
            alarm.config_file = self.alarms_dir / (
                f"{alarm._safe_name(alarm.get('Name'))} - {alarm.alarm_id}"
            )
        while alarm.config_file.exists():
            from uuid import uuid4

            alarm.alarm_id = uuid4().hex
            alarm.config_file = self.alarms_dir / (
                f"{alarm._safe_name(alarm.get('Name'))} - {alarm.alarm_id}"
            )
        alarm.save()
        alarm.add_change_listener(self._notify_listeners)
        self.alarms.append(alarm)
        self._notify_listeners()
        return alarm

    def create(self, values):
        """Create, persist, and return an alarm from a settings mapping."""
        alarm = Alarm(values=values)
        return self.add(alarm)

    def delete(self, alarm_id):
        """Delete an alarm by its unique ID and remove its config file.

        Returns the deleted Alarm, or ``None`` if no alarm has that ID.
        If removing the config file fails, the alarm remains in the collection.
        """
        for index, alarm in enumerate(self.alarms):
            if alarm.alarm_id != alarm_id:
                continue

            if alarm.config_file is not None:
                try:
                    alarm.config_file.unlink(missing_ok=True)
                except OSError as error:
                    raise OSError(
                        f"Unable to delete alarm config {alarm.config_file}: {error}"
                    ) from error

            deleted = self.alarms.pop(index)
            deleted.remove_change_listener(self._notify_listeners)
            self._notify_listeners()
            return deleted
        return None

    def __iter__(self):
        return iter(self.alarms)

    def __len__(self):
        return len(self.alarms)

    def __getitem__(self, index):
        return self.alarms[index]
