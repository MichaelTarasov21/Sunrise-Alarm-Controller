from datetime import date, datetime, timedelta
from pathlib import Path
import re


class InvalidAlarmConfigError(ValueError):
    """Raised when an alarm file or mapping contains invalid settings."""


class Alarm:
    """One alarm's settings and the file where they are persisted."""

    def __init__(self, values, config_file, alarm_id):
        if not isinstance(values, dict):
            raise TypeError("values must be a dictionary of alarm settings")
        if not alarm_id:
            raise ValueError("alarm_id is required")

        self._alarm_id = str(alarm_id)
        self._config_file = Path(config_file)
        self._values = dict(values)

        if not self._config_file.exists():
            safe_filename = (
                f"{self._safe_name(values.get('Name'))} - {self._alarm_id}"
            )
            if self._config_file.name != safe_filename:
                raise InvalidAlarmConfigError(
                    "Alarm Name contains characters that are unsafe for a filename"
                )
            else:
                self.save()

        self.cron_schedule = []
        self._build_cron_schedule()

    @staticmethod
    def _safe_name(name):
        name = str(name or "Alarm").strip()
        return re.sub(r'[\\/\0]+', "_", name) or "Alarm"

    def _invalid(self, reason):
        source = self._config_file
        raise InvalidAlarmConfigError(f"Invalid alarm config {source}: {reason}")

    def _build_cron_schedule(self):
        """Validate schedule settings and build standard five-field cron entries."""
        values = {key.lower(): str(value).strip() for key, value in self._values.items()}
        if (
            values.get("audio", "").lower() == "false"
            and values.get("lights", "").lower() == "false"
        ):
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
        """Write settings to the alarm's config file."""
        try:
            self._config_file.parent.mkdir(parents=True, exist_ok=True)
            target = self._config_file.parent / (
                f"{self._safe_name(self.get('Name'))} - {self._alarm_id}"
            )
            if target != self._config_file:
                if target.exists():
                    raise FileExistsError(f"Alarm config already exists: {target}")
                self._config_file.rename(target)
                self._config_file = target
            with self._config_file.open("w") as config:
                for key, value in self._values.items():
                    config.write(f"{key}={value}\n")
        except OSError as error:
            raise OSError(
                f"Unable to save alarm config {self._config_file}: {error}"
            ) from error

    def delete(self):
        """Remove this alarm's config file, if it exists."""
        try:
            self._config_file.unlink(missing_ok=True)
        except OSError as error:
            raise OSError(
                f"Unable to delete alarm config {self._config_file}: {error}"
            ) from error

    def get_id(self):
        """Return this alarm's unique identifier."""
        return self._alarm_id

    def update(self, **kwargs):
        """Update settings, rebuild the schedule, and save them."""
        previous_values = self._values.copy()
        previous_schedule = self.cron_schedule
        self._values.update(kwargs)
        try:
            self._build_cron_schedule()
            self.save()
        except Exception:
            self._values = previous_values
            self.cron_schedule = previous_schedule
            raise
    def get(self, key, default=None):
        """Retrieve a setting."""
        return self._values.get(key, default)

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
