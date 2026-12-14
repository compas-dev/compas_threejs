"""State: one place for what a client has - the workspaces and the registries of what they
show - instead of the App's workspaces plus the Inbox's registries (see docs/sessions.md)."""

from compas.geometry import Box

from compas_threejs.ui import Button
from compas_threejs.viewer import App
from compas_threejs.viewer import Remote
from compas_threejs.viewer import State


def test_the_workspaces_and_registries_are_one_state():
    app = App()
    state = app.main.state
    assert isinstance(state, State)
    assert app.workspaces is state.workspaces
    assert state.workspaces["main"] is app.main
    assert app.inbox.state is state
    beam = app.get_workspace("beam")
    assert beam.state is state


def test_what_a_workspace_shows_is_registered_in_the_state():
    app = App()
    state = app.main.state
    box = Box(1)
    app.get_workspace("beam").add_geometry(box)
    assert state.geometry[str(box.guid)] is box
    # The Inbox's registries, under their old names, are views onto it.
    assert app.inbox.geometry_registry is state.geometry
    assert app.inbox.material_registry is state.materials
    assert app.inbox.buttons is state.buttons
    assert app.find_geometry(box.guid) is box


def test_actions_and_buttons_are_in_the_state():
    app = App()
    state = app.main.state
    app.register_action("ping", lambda data: None)
    button = Button("Go", action=lambda: None)
    app.add_ui_element(button)
    assert "ping" in state.actions
    assert state.buttons[button.guid] is button.action


def test_removing_an_object_forgets_its_registrations():
    app = App()
    state = app.main.state
    box = Box(1)
    app.add_geometry(box)
    app.remove_object(box)
    assert str(box.guid) not in state.geometry


def test_a_remote_keeps_its_own_state():
    remote = Remote()
    box = Box(1)
    remote.add_geometry(box)
    assert remote.inbox.geometry_registry[str(box.guid)] is box
    assert remote.main.state is remote.inbox.state


def test_two_apps_have_their_own_state():
    a, b = App(), App()
    assert a.main.state is not b.main.state
