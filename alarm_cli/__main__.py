"""Entry point: python -m alarm_cli"""

from .manager import AlarmManager
from .repl import run


def main() -> None:
    run(AlarmManager())


if __name__ == "__main__":
    main()
