"""Máy trạng thái mascot (thuần Python, hẹn giờ giả)."""
from __future__ import annotations

import pytest

from movetrace.desktop.mascot.controller import IDLE_MESSAGE, MascotController, MascotState
from movetrace.desktop.mascot.events import AppEvent, Operation, Outcome


class FakeClock:
    def __init__(self):
        self.pending = []

    def __call__(self, ms, cb):
        self.pending.append((ms, cb))

    def fire_all(self):
        p, self.pending = self.pending, []
        for _, cb in p:
            cb()


def ev(outcome, msg="m"):
    return AppEvent(Operation.RECOGNITION, outcome, msg)


@pytest.fixture
def ctl():
    clock = FakeClock()
    c = MascotController(clock, success_ms=3000, warning_ms=8000, error_ms=8000, processing_timeout_ms=600000)
    c.clock = clock
    return c


def test_initial_idle(ctl):
    assert ctl.state is MascotState.IDLE and ctl.message == IDLE_MESSAGE


@pytest.mark.parametrize("outcome,state,ms", [(Outcome.STARTED, MascotState.PROCESSING, 600000),
                                              (Outcome.SUCCEEDED, MascotState.SUCCESS, 3000),
                                              (Outcome.WARNING, MascotState.WARNING, 8000),
                                              (Outcome.FAILED, MascotState.ERROR, 8000)])
def test_event_states_and_return_to_idle(ctl, outcome, state, ms):
    ctl.handle(ev(outcome, "thông điệp"))
    assert ctl.state is state and ctl.message == "thông điệp"
    assert [m for m, _ in ctl.clock.pending] == [ms]
    ctl.clock.fire_all()
    assert ctl.state is MascotState.IDLE


def test_listening_reachable_via_panel(ctl):
    ctl.panel_opened()
    assert ctl.state is MascotState.LISTENING
    ctl.panel_closed()
    assert ctl.state is MascotState.IDLE


def test_all_states_reachable(ctl):
    seen = {ctl.state}
    ctl.subscribe(lambda s, m: seen.add(s))
    ctl.panel_opened(); ctl.panel_closed()
    for o in Outcome:
        ctl.handle(ev(o))
    assert seen == set(MascotState)


def test_processing_then_success_then_idle(ctl):
    ctl.handle(ev(Outcome.STARTED))
    ctl.handle(ev(Outcome.SUCCEEDED))
    assert ctl.state is MascotState.SUCCESS
    ctl.clock.fire_all()  # timer processing cũ (stale) + timer success
    assert ctl.state is MascotState.IDLE


def test_stale_timer_does_not_override_newer_state(ctl):
    ctl.handle(ev(Outcome.SUCCEEDED))
    old = ctl.clock.pending.pop()[1]
    ctl.handle(ev(Outcome.FAILED))
    old()
    assert ctl.state is MascotState.ERROR


def test_warning_and_error_never_become_success(ctl):
    for o in (Outcome.WARNING, Outcome.FAILED):
        ctl.handle(ev(o))
        assert ctl.state is not MascotState.SUCCESS
        ctl.clock.fire_all()
        assert ctl.state is MascotState.IDLE


def test_panel_keeps_real_state_and_returns_to_listening(ctl):
    ctl.handle(ev(Outcome.WARNING, "có 2 cảnh báo"))
    ctl.panel_opened()
    assert ctl.state is MascotState.WARNING and ctl.message == "có 2 cảnh báo"
    ctl.clock.fire_all()
    assert ctl.state is MascotState.LISTENING
    ctl.panel_closed()
    assert ctl.state is MascotState.IDLE


def test_processing_has_priority_over_listening(ctl):
    ctl.handle(ev(Outcome.STARTED))
    ctl.panel_opened()
    assert ctl.state is MascotState.PROCESSING


def test_ignores_non_events(ctl):
    ctl.handle("success")
    ctl.handle({"outcome": "succeeded"})
    assert ctl.state is MascotState.IDLE and ctl.last_event is None
