from collections.abc import Mapping
from datetime import date, datetime, timedelta
from pathlib import Path
import re
from uuid import uuid4


class InvalidAlarmConfigError(ValueError):
    """Raised when an alarm file or mapping contains invalid settings."""


class Alarm:
    """One alarm's settings, loaded from a file or an in-memory mapping."""

    def __init__(self, config_file=None, values=None):
        if isinstance(config_file, Mapping):
            if values is not None:
                raise TypeError("Pass either a mapping or values=, not both")

        self.config_file = Path(config_file) if config_file is not None else None
        self._values = dict(values) if values is not None else {}
        self._change_listeners = []
        self.alarm_id = uuid4().hex
        self.cron_schedule = []
        if self.config_file is not None:
            self.alarm_id = self._id_from_filename(self.config_file) or self.alarm_id
            self._load()
        self._build_cron_schedule()

    def _load(self):
        """Load settings from the configured key=value file, if it exists."""
        self._values = {}

        if not self.config_file.exists():
            return

        with self.config_file.open("r") as config:
            for line in config:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue

                key, value = line.split("=", 1)
                # Sample files use trailing comments after values.
                value = value.split("#", 1)[0].strip().strip('"\'')
                self._values[key.strip()] = value

    @staticmethod
    def _id_from_filename(path):
        """Read the alarm identifier from the ``name - identifier`` filename."""
        stem = path.stem
        if " - " not in stem:
            return None
        return stem.rsplit(" - ", 1)[1] or None

    @staticmethod
    def _safe_name(name):
        name = str(name or "Alarm").strip()
        return re.sub(r'[\\/\0]+', "_", name) or "Alarm"

    def _invalid(self, reason):
        source = self.config_file if self.config_file is not None else "alarm values"
        raise InvalidAlarmConfigError(f"Invalid alarm config {source}: {reason}")

    def _build_cron_schedule(self):
        """Validate schedule settings and build standard five-field cron entries."""
        values = {key.lower(): str(value).strip() for key, value in self._values.items()}
        if values.get("audio", "").lower() == "false" and values.get("lights", "").lower() == "false":
            self._invalid("Audio and Lights cannot both be false")

        raw_time = values.get("time")
        if not raw_time:
            self._invalid("Time is required")
            return
        if not re.fullmatch(r"\d{1,2}:\d{2}", raw_time):
            self._invalid(f"invalid Time value {raw_time!r}; expected HH:MM in 24-hour time")
            return
        try:
            parsed_time = datetime.strptime(raw_time, "%H:%M")
        except ValueError:
            self._invalid(f"invalid Time value {raw_time!r}; expected HH:MM in 24-hour time")
            return

        minute, hour = parsed_time.minute, parsed_time.hour
        dates = []
        raw_dates = values.get("dates", "")
        if raw_dates:
            for item in raw_dates.split(","):
                item = item.strip()
                bounds = [part.strip() for part in item.split("-")]
                if len(bounds) not in (1, 2):
                    self._invalid(f"invalid Dates value {item!r}; expected a date or date range")
                    return
                parsed_bounds = []
                for bound in bounds:
                    if not re.fullmatch(r"\d{2}/\d{2}", bound):
                        self._invalid(
                            f"invalid Dates value {bound!r}; expected Day/Month"
                        )
                        return
                    try:
                        day, month = map(int, bound.split("/"))
                        parsed = date(2000, month, day)
                    except ValueError:
                        self._invalid(f"invalid Dates value {bound!r}; expected a real Day/Month")
                        return
                    parsed_bounds.append(parsed)

                start = parsed_bounds[0]
                end = parsed_bounds[-1]
                if end < start:
                    # A range crossing New Year wraps around the annual calendar.
                    end = end.replace(year=2001)
                current = start
                while current <= end:
                    dates.append((current.month, current.day))
                    current += timedelta(days=1)

        day_numbers = {
            "monday": 1, "tuesday": 2, "wednesday": 3, "thursday": 4,
            "friday": 5, "saturday": 6, "sunday": 0,
        }
        days = []
        raw_days = values.get("days", "")
        if dates and raw_days:
            self._invalid("Dates and Days cannot both be set")
            return
        if raw_days:
            for item in raw_days.split(","):
                day = item.strip().lower()
                if day not in day_numbers:
                    self._invalid(f"invalid Days value {item.strip()!r}; expected weekday names")
                    return
                number = day_numbers[day]
                if number not in days:
                    days.append(number)

        if not dates and not days:
            self.cron_schedule = [f"{minute} {hour} * * *"]
            return

        # Cron does not have a year field, so Dates repeat annually.
        self.cron_schedule = [
            f"{minute} {hour} {day} {month} *"
            for month, day in dict.fromkeys(dates)
        ]
        if days:
            self.cron_schedule.append(
                f"{minute} {hour} * * {','.join(map(str, days))}"
            )

    def save(self):
        """Save settings to the configured file.

        In-memory alarms have no destination file, so saving them raises
        ``ValueError`` rather than silently discarding the operation.
        """
        if self.config_file is None:
            raise ValueError("Cannot save an in-memory alarm without a config file")
        try:
            self.config_file.parent.mkdir(parents=True, exist_ok=True)
            target = self.config_file.parent / (
                f"{self._safe_name(self.get('Name'))} - {self.alarm_id}"
            )
            if target != self.config_file:
                self.config_file.rename(target)
                self.config_file = target
            with self.config_file.open("w") as config:
                for key, value in self._values.items():
                    config.write(f"{key}={value}\n")
        except OSError as error:
            raise OSError(
                f"Unable to save alarm config {self.config_file}: {error}"
            ) from error

    def update(self, **kwargs):
        """Update settings and persist them when this alarm is file-backed."""
        previous_values = self._values.copy()
        previous_schedule = self.cron_schedule
        self._values.update(kwargs)
        try:
            self._build_cron_schedule()
        except InvalidAlarmConfigError:
            self._values = previous_values
            self.cron_schedule = previous_schedule
            raise
        if self.config_file is not None:
            self.save()
        self._notify_change_listeners()

    def add_change_listener(self, callback):
        """Register a callback to run after this alarm is updated."""
        if callback not in self._change_listeners:
            self._change_listeners.append(callback)

    def remove_change_listener(self, callback):
        """Remove a previously registered update callback."""
        if callback in self._change_listeners:
            self._change_listeners.remove(callback)

    def _notify_change_listeners(self):
        for callback in tuple(self._change_listeners):
            callback()

    def get(self, key, default=None):
        """Retrieve a setting."""
        return self._values.get(key, default)

    def to_dict(self):
        """Return a copy of the alarm settings."""
        return dict(self._values)

    def trigger(self):
        """Print the configured values that apply when this alarm fires."""
        def is_enabled(key):
            value = self.get(key, "")
            return value is True or str(value).strip().lower() == "true"

        audio_enabled = is_enabled("Audio")
        lights_enabled = is_enabled("Lights")

        printable = (
            ("Audio_File", audio_enabled),
            ("Light_Warmup", lights_enabled),
            ("Audio_Warmup", audio_enabled),
            ("Max_Volume", audio_enabled),
            ("Max_Light", lights_enabled),
            ("Lights", True),
            ("Audio", True),
        )
        for key, should_print in printable:
            if should_print and key in self._values:
                print(f"{key}={self._values[key]}")

    def __getitem__(self, key):
        return self._values[key]

    def __setitem__(self, key, value):
        self.update(**{key: value})
