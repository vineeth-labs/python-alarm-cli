import io

from alarm_cli import sound
from alarm_cli.repl import Console


class FakeProcess:
    started: list = []

    def __init__(self, command, **kwargs):
        self.command, self.returncode = command, None
        FakeProcess.started.append(self)

    def poll(self):
        return self.returncode


def test_each_ring_plays_once():
    plays = []
    console = Console(out=io.StringIO(), sound=lambda: plays.append(1))
    console.ring([])
    console.ring([])
    assert len(plays) == 2


def test_player_does_not_stack_sounds(monkeypatch):
    FakeProcess.started = []
    monkeypatch.setattr(sound.subprocess, "Popen", FakeProcess)
    player = sound._Player(["afplay", "x"])
    player.play()
    player.play()
    assert len(FakeProcess.started) == 1
    FakeProcess.started[0].returncode = 0
    player.play()
    assert len(FakeProcess.started) == 2


def test_player_ignores_launch_failure():
    sound._Player(["/no/such/player"]).play()


def test_no_sound_off_macos(monkeypatch):
    monkeypatch.setattr(sound.sys, "platform", "linux")
    assert sound.system_sound() is None
