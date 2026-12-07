"""A client's data: its workspaces and the registries of what they show.

One place for what used to be spread over `Inbox` (the registries) and `App` (the
workspaces), so that it can later be kept once per client.
"""

import threading


class State:
    """Everything a client of the App has: its workspaces and the registries of what they show.

    The registries map what the browser refers to (a guid) to the live Python objects. The
    App keeps one; every workspace registers what it shows into it, and the `Inbox` resolves
    incoming messages with it.
    """

    def __init__(self):
        self.workspaces = {}  # id -> Workspace
        self.geometry = {}  # guid -> the geometry as added (a Brep, not its view mesh)
        self.materials = {}  # guid -> Material
        self.metadata = {}  # guid -> Metadata
        self.object_actions = {}  # guid -> its ObjectActions
        self.buttons = {}  # action guid -> callable, for UI elements and object actions
        self.actions = {}  # action name -> callable, see `App.register_action`
        self.brep_viewmeshes = {}  # (workspace id, brep guid) -> the mesh shown for it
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
