"""A client's data: its workspaces, what they show, and the plugins' data.

The registries map what the browser refers to (a guid) to the live Python objects. Each
session has one `State` (see `session.py`).
"""

from __future__ import annotations

import threading

DEFAULT_SESSION_ID = "default"


class State:
    """Everything one client has: its workspaces, what they show, and the plugins' data.

    The registries map what the browser refers to (a guid) to the live Python objects.
    """

    def __init__(self, session_id: str = DEFAULT_SESSION_ID):
        self.session_id = session_id  # the session it belongs to
        self.workspaces = {}  # id -> Workspace
        self.geometry = {}  # guid -> the geometry as added (a Brep, not its view mesh)
        self.materials = {}  # guid -> Material
        self.metadata = {}  # guid -> Metadata
        self.object_actions = {}  # guid -> its ObjectActions
        self.buttons = {}  # action guid -> callable, for UI elements and object actions
        self.actions = {}  # action name -> callable, see `App.register_action`
        self.brep_viewmeshes = {}  # (workspace id, brep guid) -> the mesh shown for it
        self.plugins = {}  # plugin name -> that plugin's data for this client
        self.lock = threading.Lock()  # guards geometry mutation against concurrent App.loop callbacks

    # ---- REGISTRATION (by Workspace, when something is sent out) ------------------------------

    def register_geometry(self, obj_id, geometry, metadata=None, actions=None):
        obj_id = str(obj_id)
        self.geometry[obj_id] = geometry
        if metadata:
            self.metadata[obj_id] = metadata
        if actions:
            self.object_actions[obj_id] = actions
            for action in actions:
                self.buttons[str(action.guid)] = action.action

    def register_material(self, obj_id, material):
        self.materials[str(obj_id)] = material

    def register_button(self, guid, action):
        self.buttons[guid] = action

    def register_action(self, name, callable_function):
        self.actions[name] = callable_function

    def forget_geometry(self, obj_id: str) -> None:
        """Drops every entry `register_geometry` made for `obj_id` (see `Workspace.remove_object`),
        so repeatedly removing and adding objects doesn't grow the registries for good."""
        self.geometry.pop(obj_id, None)
        self.metadata.pop(obj_id, None)
        actions = self.object_actions.pop(obj_id, None)
        if actions:
            for action in actions:
                self.buttons.pop(str(action.guid), None)

    def update_metadata(self, metadata):
        """Replaces the registered metadata with the same guid as `metadata`."""
        for key, value in self.metadata.items():
            if value.guid == metadata.guid:
                self.metadata[key] = metadata
                break
