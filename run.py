import signal
import threading

from services.alarms import Alarms
from services.config import Config
from services.scheduler import Scheduler


def main():
    Config()
    alarms = Alarms()
    scheduler = Scheduler(alarms)
    shutdown = threading.Event()

    def request_shutdown(_signum, _frame):
        shutdown.set()

    signal.signal(signal.SIGINT, request_shutdown)
    signal.signal(signal.SIGTERM, request_shutdown)
    scheduler.start()

    try:
        shutdown.wait()
    finally:
        scheduler.stop()


if __name__ == "__main__":
    main()
