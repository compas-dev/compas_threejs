"""A client's data: its workspaces, what they show, and the plugins' data.

The registries map what the browser refers to (a guid) to the live Python objects. Each
session has one `State` (see `session.py`).
"""

from __future__ import annotations

import threading
from copy import deepcopy
from typing import Optional

DEFAULT_SESSION_ID = "default"


class State:
    """Everything one client has: its workspaces, what they show, and the plugins' data.

    The registries map what the browser refers to (a guid) to the live Python objects.
    """

    def __init__(self, session_id: str = DEFAULT_SESSION_ID, shared: Optional["State"] = None):
        self.session_id = session_id  # the session it belongs to
        # What everyone has - the default session's State, holding what app.py added at
        # startup - for the other sessions: read through, copied when changed (see `own`).
        self.shared = shared
        self.workspaces = {}  # id -> Workspace
        self.geometry = {}  # guid -> the geometry as added (a Brep, not its view mesh); None: everyone's, removed here
        self.materials = {}  # guid -> Material
        self.metadata = {}  # guid -> Metadata
        self.object_actions = {}  # guid -> its ObjectActions
        self.buttons = {}  # action guid -> callable, for UI elements and object actions
        self.actions = {}  # action name -> callable, see `App.register_action`
        self.brep_viewmeshes = {}  # (workspace id, brep guid) -> the mesh shown for it
        self.plugins = {}  # plugin name -> that plugin's data for this client (`Plugin.state`)
        self.plugin_buttons = {}  # plugin name -> (hidden, disabled) ids, this client's own
        self.plugin_fields = {}  # plugin name -> {attribute: value}, see `per_session`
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

    # ---- WHAT EVERYONE HAS, AND THIS CLIENT'S OWN COPIES -------------------------------------

    def is_shared(self, guid) -> bool:
        """Whether `guid` is everyone's object (added at startup) that this client hasn't got
        its own copy of yet."""
        guid = str(guid)
        return self.shared is not None and guid not in self.geometry and guid in self.shared.geometry

    def find(self, guid):
        """The geometry with `guid` this client sees: its own, or everyone's. None if neither."""
        guid = str(guid)
        if guid in self.geometry:
            return self.geometry[guid]
        return self.shared.find(guid) if self.shared is not None else None

    def own(self, guid):
        """This client's own geometry with `guid`, to change: if it is everyone's, a copy -
        made the first time, with the same guid, so the browser swaps it in this client's
        tabs only; everyone else keeps the original. None if there's no such geometry.

        Changing everyone's object in place would change it for every client: code that
        changes an object from inside a session takes it from here.
        """
        guid = str(guid)
        if not self.is_shared(guid):
            return self.geometry.get(guid)
        shared = self.shared
        copy = shared.geometry[guid].copy(copy_guid=True)
        self.geometry[guid] = copy
        if guid in shared.metadata:
            self.metadata[guid] = shared.metadata[guid]
        if guid in shared.object_actions:
            self.object_actions[guid] = shared.object_actions[guid]
        if guid in shared.materials:
            self.materials[guid] = deepcopy(shared.materials[guid])
        for (workspace_id, brep_id), viewmesh in shared.brep_viewmeshes.items():
            if str(brep_id) == guid:
                self.brep_viewmeshes[(workspace_id, brep_id)] = viewmesh
        return copy

    def own_material(self, guid):
        """This client's own material of the geometry `guid`, to change (see `own`): if it is
        everyone's, a copy - the material only, the geometry stays everyone's. None if it has
        none."""
        guid = str(guid)
        if guid not in self.materials and self.shared is not None:
            shared = self.shared.materials.get(guid)
            if shared is not None:
                self.materials[guid] = deepcopy(shared)
        return self.materials.get(guid)

    def viewmesh(self, workspace_id, brep_id):
        """The mesh shown for a Brep in a workspace: this client's, or everyone's."""
        viewmesh = self.brep_viewmeshes.get((workspace_id, brep_id))
        if viewmesh is None and self.shared is not None:
            return self.shared.viewmesh(workspace_id, brep_id)
        return viewmesh
