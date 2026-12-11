"""Entry point: python -m alarm_cli"""

from .manager import AlarmManager
from .repl import Console, run
from .sound import system_sound


def main() -> None:
    run(AlarmManager(), Console(sound=system_sound()))


if __name__ == "__main__":
    main()
