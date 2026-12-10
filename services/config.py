from pathlib import Path

DEFAULTS = {
        "WEB_HOST": "127.0.0.1",
        "WEB_PORT": "5000",
        "LOG_LEVEL": "INFO",
}


class Config:
    def __init__(self, config_file="/etc/sunrise_alarm.conf"):
        self.config_file = Path(config_file)
        self._values = {}
        self._load()
        self._load_defaults()

    def _load(self):
        """Load configuration from file."""
        self._values = {}

        if not self.config_file.exists():
            return

        with self.config_file.open("r") as f:
            for line in f:
                line = line.strip()

                # Skip empty lines and comments
                if not line or line.startswith("#"):
                    continue

                if "=" not in line:
                    continue

                key, value = line.split("=", 1)

                self._values[key.strip()] = value.strip()

    def _load_defaults(self):
        """Populate missing configuration values with defaults."""
        defaults_added = False
        for key, value in DEFAULTS.items():
            if key not in self._values.keys():
                print(f"Setting for {key} not found using default value: {value}")
                self._values[key] = value
                defaults_added = True
        if defaults_added:
            self.save()

    def save(self):
        """Save current configuration to file."""
        self.config_file.parent.mkdir(parents=True, exist_ok=True)

        with self.config_file.open("w") as f:
            for key, value in self._values.items():
                f.write(f"{key}={value}\n")

    def update(self, **kwargs):
        """Update one or more configuration values."""
        self._values.update(kwargs)
        self.save()

    def get(self, key, default=None):
        """Retrieve a configuration value."""
        return self._values.get(key, default)

    def __getitem__(self, key):
        """Allow dictionary-style access."""
        return self._values[key]

    def __setitem__(self, key, value):
        """Allow dictionary-style assignment."""
        self._values[key] = value
