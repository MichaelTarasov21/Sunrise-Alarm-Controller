import signal
import threading

from services.alarms import Alarms
from services.config import Config


def main():
    Config()
    alarms = Alarms()
    shutdown = threading.Event()

    def request_shutdown(_signum, _frame):
        shutdown.set()

    signal.signal(signal.SIGINT, request_shutdown)
    signal.signal(signal.SIGTERM, request_shutdown)
    alarms.start()

    try:
        shutdown.wait()
    finally:
        alarms.stop()


if __name__ == "__main__":
    main()
