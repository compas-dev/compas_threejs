import webbrowser
from enum import IntEnum
from math import isfinite
from typing import Optional
from typing import Union
from urllib.parse import quote

import compas_pb
from compas.colors import Color
from compas.geometry import Arc
from compas.geometry import Brep as CoreBrep
from compas.geometry import Circle
from compas.geometry import Curve
from compas.geometry import PlanarRegion
from compas.geometry import Point
from compas.geometry import PolygonalSurface
from compas.geometry import Surface
from compas.geometry import Transformation
from compas_brep import Brep
from rich.console import Console

from compas_threejs.lights.ambientlight import AmbientLight
from compas_threejs.lights.sunlight import Sunlight

from .state import DEFAULT_SESSION_ID
from .state import State


def _display_geometry(geometry):
    """Convert new core types to supported wire primitives, retaining identity."""
    if isinstance(geometry, Curve) and not isinstance(geometry, (Arc, Circle)):
        domain = None if all(isfinite(t) for t in geometry.domain) else (-1.0, 1.0)
        display = geometry.to_polyline(domain=domain)
    elif isinstance(geometry, Surface):
        display = geometry.to_tessellation().to_mesh()
    elif isinstance(geometry, (PolygonalSurface, PlanarRegion)):
        display = geometry.to_mesh()
    else:
        return geometry
    display._guid = geometry.guid
    display.name = geometry.name
    return display


console = Console()


class CameraView(IntEnum):
    """Numpad-compatible camera view presets."""

    BOTTOM = 0
    FRONT_LEFT = 1
    FRONT = 2
    FRONT_RIGHT = 3
    LEFT = 4
    TOP = 5
    RIGHT = 6
    BACK_LEFT = 7
    BACK = 8
    BACK_RIGHT = 9


class Workspace:
    """An isolated viewport: its own camera, background, lighting, and geometry.

    An App always has a "main" workspace, and can host additional named workspaces,
    each independently addressable from a browser tab via `App.get_workspace(workspace_id)`.

    Attributes
    ----------
    background_color : Color
        The background color of this workspace.
    camera_damping : bool
        Whether camera damping is enabled. Default is True.
    world_axis : bool
        Whether to show the world axis in the scene. Default is True.
    picker : bool
        Whether to enable the object picker in the scene. Default is True.
    camera_fov : float
        The camera field of view (FOV) in degrees. Default is 60.
    camera_zoom : float
        The camera zoom level. Default is 1.
    dark_mode : bool
        Whether to enable dark mode for this workspace. Default is False.
    camera_position : Point
        The camera position in world coordinates. Default is (8, -15, 15).
    camera_target : Point
        The camera target point used by orbit controls. Default is (0, 0, 0).
    show_edges : bool
        Whether to show edges of the mesh. Default is False.
    """

    def __init__(self, app, workspace_id: str = "main", state=None):
        self.app = app
        self.workspace_id = workspace_id
        # The `State` of the session this workspace belongs to, where what it shows is
        # registered - by default the one its app's inbox resolves with.
        if state is None:
            inbox = getattr(app, "inbox", None)
            state = inbox.state if inbox is not None else State()
        self.state = state

        self._background_color = Color(0.9, 0.9, 0.9)
        self._dark_mode = False
        self._camera_damping = True
        self._world_axis = True
        self._picker = True
        self._camera_fov = 60
        self._camera_zoom = 1
        self._camera_position = Point(8, -15, 15)
        self._camera_target = Point(0, 0, 0)
        self._show_edges = False
        self._plugins = None

    @property
    def _address(self) -> dict:
        """Where this workspace's messages go (see `Outbox.send_bytes`): its id, in its own session.
        The default session's isn't named, for outboxes that know no sessions."""
        if self.state.session_id == DEFAULT_SESSION_ID:
            return {"workspace_id": self.workspace_id}
        return {"workspace_id": self.workspace_id, "session_id": self.state.session_id}

    @property
    def plugins(self) -> list:
        """The plugins this workspace's browser tabs show: a subset of `App.plugins`.

        By default all of them - in the main workspace, those whose `Plugin.in_main` is
        True. Plugins are shared between workspaces - the same objects,
        told which workspace each message comes from. A tab loads the list when it opens.

        >>> beam = app.get_workspace("beam")
        >>> beam.plugins = [essentials, timber]
        """
        if self._plugins is None:
            if self.workspace_id == "main":
                return [plugin for plugin in self.app.plugins if plugin.in_main]
            return self.app.plugins
        return [plugin for plugin in self._plugins if plugin.app is self.app]

    @plugins.setter
    def plugins(self, plugins):
        if plugins is None:
            self._plugins = None
            return
        plugins = list(plugins)
        for plugin in plugins:
            if plugin not in self.app.plugins:
                raise ValueError(f"Plugin {getattr(plugin, 'name', plugin)!r} is not in App.plugins; add it there first")
        self._plugins = plugins

    @property
    def url(self) -> str:
        """The URL of this workspace's viewer page, as `App.url` gives the main one."""
        return f"{self.app.url}&workspace={quote(self.workspace_id)}"

    def _send_scene_message(self, type_: str, **fields):
        # Each scene setting (camera position, background color, ...) represents a single
        # current value, so it's persisted under one stable key per type - re-sending an
        # updated value overwrites its own slot instead of piling up a new entry every time
        # (e.g. every camera move).
        self.app.outbox.send_dict(
            {"dispatch": "scene", "type": type_, **fields},
            **self._address,
            obj_id=("scene", self.workspace_id, type_),
        )

    # ---- CAMERA / SCENE ATTRIBUTES ------------------------------------------------------------

    @property
    def background_color(self) -> Color:
        """Set or get the background color of this workspace."""
        return self._background_color

    @background_color.setter
    def background_color(self, value: Color):
        self._background_color = value
        self._send_scene_message("background_color", color=value.hex)

    @property
    def camera_damping(self) -> bool:
        """Set or get whether camera damping is enabled."""
        return self._camera_damping

    @camera_damping.setter
    def camera_damping(self, value: bool):
        self._camera_damping = value
        self._send_scene_message("controls_damping", damping=value)

    @property
    def world_axis(self) -> bool:
        """Set or get whether to show the world axis in the scene."""
        return self._world_axis

    @world_axis.setter
    def world_axis(self, value: bool):
        self._world_axis = value
        self._send_scene_message("world_axis", show=value)

    @property
    def picker(self) -> bool:
        """Set or get whether to enable the object picker in the scene."""
        return self._picker

    @picker.setter
    def picker(self, value: bool):
        self._picker = value
        self._send_scene_message("picker", enabled=value)

    @property
    def camera_fov(self) -> float:
        """Set or get the camera field of view (FOV) in degrees."""
        return self._camera_fov

    @camera_fov.setter
    def camera_fov(self, value: float):
        self._camera_fov = value
        self._send_scene_message("camera_fov", fov=value)

    @property
    def dark_mode(self) -> bool:
        """Get or set dark mode for this workspace. When set, the frontend will switch theme."""
        return self._dark_mode

    @dark_mode.setter
    def dark_mode(self, value: bool):
        self._dark_mode = bool(value)
        # Single current setting, like the scene messages above - stable key so toggling it
        # repeatedly overwrites its own slot instead of accumulating a new entry each time.
        self.app.outbox.send_dict(
            {
                "dispatch": "theme",
                "type": "background_mode",
                "mode": "dark" if self._dark_mode else "light",
            },
            **self._address,
            obj_id=("theme", self.workspace_id),
        )

    @property
    def camera_zoom(self) -> float:
        """Set or get the camera zoom level."""
        return self._camera_zoom

    @camera_zoom.setter
    def camera_zoom(self, value: float):
        self._camera_zoom = value
        self._send_scene_message("camera_zoom", zoom=value)

    @property
    def camera_position(self) -> Point:
        """Set or get the camera position in world coordinates."""
        return self._camera_position

    @camera_position.setter
    def camera_position(self, value):
        point = value if isinstance(value, Point) else Point(*value)
        self._camera_position = point
        self._send_scene_message("camera_position", x=point.x, y=point.y, z=point.z)

    @property
    def camera_target(self) -> Point:
        """Set or get the camera target point used by orbit controls."""
        return self._camera_target

    @camera_target.setter
    def camera_target(self, value):
        point = value if isinstance(value, Point) else Point(*value)
        self._camera_target = point
        self._send_scene_message("camera_target", x=point.x, y=point.y, z=point.z)

    @property
    def show_edges(self) -> bool:
        """Get or set if edges of the mesh should be shown."""
        return self._show_edges

    @show_edges.setter
    def show_edges(self, value: bool):
        self._show_edges = value
        self._send_scene_message("show_edges", show=value)

    def set_view(self, view: Union[CameraView, Point, tuple, list], target=None):
        """Set camera view from a preset or explicit point.

        Parameters
        ----------
        view : CameraView | Point | tuple | list
            Either a CameraView preset or an XYZ camera position.
        target : Point | tuple | list, optional
            Target point for the camera to look at when `view` is an explicit position.
            If omitted, the current camera target is kept.
        """
        if isinstance(view, (Point, tuple, list)):
            camera_point = view if isinstance(view, Point) else Point(*view)
            self.camera_position = camera_point
            if target is not None:
                target_point = target if isinstance(target, Point) else Point(*target)
                self.camera_target = target_point
            return

        if not isinstance(view, CameraView):
            raise ValueError("Invalid view. Use CameraView for presets or Point/xyz for position")

        self._send_scene_message("camera_view", preset=view.name.lower())

    def send_default_view(self):
        """Re-sends the current camera position and target, e.g. once the server becomes ready."""
        self.camera_position = self.camera_position
        self.camera_target = self.camera_target
        console.log(f"[green]Default view sent to workspace '{self.workspace_id}'![/green]")

    # ---- LIGHTS ---------------------------------------------------------------------------------

    def add_default_lighting(self):
        """Adds the standard bundle of sun and ambient lights to this workspace."""
        sunlight = Sunlight(point=Point(30, -10, 30), intensity=1)
        self.add_light(sunlight)

        sunlight2 = Sunlight(point=Point(-30, -20, 30), intensity=0.5)
        self.add_light(sunlight2)

        sunlight3 = Sunlight(point=Point(-30, 20, 10), intensity=0.5)
        self.add_light(sunlight3)

        ambient_light = AmbientLight(color=Color.white(), intensity=0.5)
        self.add_light(ambient_light)
        console.log(f"[green]Default lighting sent to workspace '{self.workspace_id}'![/green]")

    def add_light(self, light):
        """Adds a light object to this workspace.

        Parameters
        ----------
        light : compas_threejs.lights.Light
            The light object to be added to the viewer.
        """
        obj_id = light.guid
        binary_data = compas_pb.pb_dump_bts(light.as_dict())
        self.app.outbox.send_bytes(binary_data, obj_id, **self._address)

    def update_light(self, light):
        """Updates an existing light object in this workspace.

        Parameters
        ----------
        light : compas_threejs.lights.Light
            The light object to be updated.
        """
        self.add_light(light)

    # ---- GEOMETRY -------------------------------------------------------------------------------

    def add_geometry(self, geometry, material=None, metadata=None, actions=None):
        """
        Adds a geometry object to this workspace. Optionally, a material can be associated with the geometry.

        Parameters
        ----------
        geometry : compas.geometry.Geometry | compas.datastructures.Mesh
            The geometry object to be added to the viewer. It must have a unique GUID.
        material : compas_threejs.material.Material, optional
            An optional material to be associated with the geometry.
        metadata: compas_threejs.metadata.Metadata, optional
            An optional metadata object to be associated with the geometry. This metadata can be
            sent back to the frontend when the geometry is picked, allowing interactive exploration
            of object properties.
        actions: list of compas_threejs.ui.Button, optional
            An optional list of Button objects representing actions that can be performed on the geometry.
            The function associated with the button need to accept `object` parameter.

        Returns
        -------
        str
            The GUID of the `geometry` object passed in. For a `Brep`, this is the Brep's
            own GUID, not the GUID of the internal viewmesh sent to the frontend.
        """
        # if it is a Brep we need to get its viewmesh, but keep the Brep itself as the
        # object registered against its guid, so pick/action callbacks receive the Brep
        # the caller added rather than the internal viewmesh.
        original_geometry = geometry
        if isinstance(geometry, (CoreBrep, Brep)):
            brep_id = geometry.guid
            brep_viewmesh = geometry.to_tessellation().to_mesh() if isinstance(geometry, CoreBrep) else geometry.to_viewmesh()
            # Keyed by (workspace, brep guid), not just the brep guid: a Brep's `.geometry`
            # is typically cached, so the *same* Brep instance can legitimately be added to
            # more than one workspace (e.g. the main scene and a per-element viewer) - each
            # needs its own mapping to its own viewmesh, or a later add in one workspace
            # would silently overwrite the lookup the other workspace's remove/update relies on.
            self.state.brep_viewmeshes[(self.workspace_id, brep_id)] = brep_viewmesh
            # the geometry variable now gets the viewmesh
            geometry = brep_viewmesh

        obj_id = geometry.guid
        binary_data = compas_pb.pb_dump_bts(_display_geometry(geometry))
        self.app.outbox.send_bytes(binary_data, obj_id, **self._address)

        if material:
            material._geometry_guid = str(obj_id)
            self.state.register_material(obj_id, material)
            material_dict = material.as_dict()
            material_dict["geometryBackendGuid"] = str(obj_id)
            material_data = compas_pb.pb_dump_bts(material_dict)
            # Keyed off the geometry's own id (not a fresh uuid4 each call) so re-adding the
            # same geometry's material overwrites this slot instead of leaving the previous
            # one behind as a permanent orphan - and so remove_object can clean it up below.
            self.app.outbox.send_bytes(material_data, ("material", obj_id), **self._address)

        self.state.register_geometry(obj_id, original_geometry, metadata, actions)
        return str(original_geometry.guid)

    def add_geometries(self, geometries: list, material=None):
        """Adds multiple geometry objects to this workspace."""
        for geo in geometries:
            self.add_geometry(geo, material)

    def update_geometry(self, geometry):
        """
        Updates an existing geometry object in this workspace.

        Parameters
        ----------
        geometry : compas.geometry.Geometry | compas.datastructures.Mesh
            The geometry object to be updated.
        """
        obj_id = geometry.guid

        # If the geometry is a Brep get its respective viewmesh
        if isinstance(geometry, (CoreBrep, Brep)):
            viewmesh = self.state.viewmesh(self.workspace_id, geometry.guid)
            if viewmesh:
                obj_id = viewmesh.guid
            brep_id = geometry.guid
            geometry = geometry.to_tessellation().to_mesh() if isinstance(geometry, CoreBrep) else geometry.to_viewmesh()
            # The frontend replaces by the GUID inside the payload, not the outbox key.
            # Retain that identity when regenerating a Brep's display mesh.
            geometry._guid = obj_id
            self.state.brep_viewmeshes[(self.workspace_id, brep_id)] = geometry

        binary_data = compas_pb.pb_dump_bts(_display_geometry(geometry))
        self.app.outbox.send_bytes(binary_data, obj_id, **self._address)

    def transform_geometry(self, geometry, transformation: Transformation):
        """
        Applies a transformation to an existing geometry object and sends only the
        transform to the frontend, instead of re-sending the full geometry.

        Parameters
        ----------
        geometry : compas.geometry.Geometry | compas.datastructures.Mesh
            The geometry object to transform. Must already have been added via
            `add_geometry`.
        transformation : compas.geometry.Transformation
            The transformation to apply. `Translation` and `Rotation` are also
            accepted, since both are subclasses of `Transformation`.
        """
        # Everyone's object (added at startup), moved from a session: that session's own copy.
        key = self._displayed(geometry).guid  # what it is registered under: a Brep's viewmesh's
        if self.state.is_shared(key):
            geometry = self.state.own(key)
        obj_id = geometry.guid

        if isinstance(geometry, (CoreBrep, Brep)):
            # A Brep's displayed viewmesh is a cached mesh generated independently
            # of the Brep's own frame (see add_geometry/update_geometry) - a rigid
            # transform on the Brep doesn't rigidly move that cached mesh, so
            # there's no lightweight path here; fall back to a full regenerate+resend.
            geometry.transform(transformation)
            self.update_geometry(geometry)
            return

        geometry.transform(transformation)

        self.app.outbox.send_dict(
            {"dispatch": "handle_geometry", "type": "apply_transform", "guid": str(obj_id), "matrix": transformation.matrix},
            **self._address,
        )
        # Refresh the reconnect-replay snapshot to the new position too, so a client
        # that connects after this call sees the object where it actually is -
        # without re-broadcasting the full geometry to clients that already applied
        # the small delta above live.
        binary_data = compas_pb.pb_dump_bts(_display_geometry(geometry))
        self.app.outbox.send_bytes(binary_data, obj_id, **self._address, broadcast=False)

    def remove_object(self, geometry):
        """Removes a geometry object from this workspace."""
        # If the geometry is a Brep, remove its viewmesh from the registry
        shared = self.state.is_shared(self._displayed(geometry).guid)
        brep_id = None
        if isinstance(geometry, (CoreBrep, Brep)):
            brep_id = geometry.guid
            viewmesh = self.state.viewmesh(self.workspace_id, brep_id)
            if viewmesh:
                geometry = viewmesh

        obj_id = geometry.guid
        message = {"dispatch": "handle_geometry", "type": "remove", "guid": str(obj_id)}
        if shared:
            # Everyone's object, removed for this session only: its "add" stays, replayed to
            # this session's tabs too, so the removal is kept after it, under its key.
            self.app.outbox.send_bytes(compas_pb.pb_dump_bts(message), obj_id, **self._address)
        else:
            self.app.outbox.send_dict(message, **self._address, remove_key=obj_id)
        # Drops the geometry's associated material/visibility slots too, if any - a no-op
        # for whichever it never had.
        self.app.outbox.forget(("material", obj_id), **self._address)
        self.app.outbox.forget(("visibility", obj_id), **self._address)
        self.app.outbox.forget(("edges", obj_id), **self._address)
        # Drops the inbox-side registrations too (geometry/metadata/action-callbacks) - see
        # Inbox.forget_geometry for why that matters on its own, not just as an outbox mirror.
        self.state.forget_geometry(str(obj_id))
        if brep_id is not None:
            self.state.brep_viewmeshes.pop((self.workspace_id, brep_id), None)
        if shared:
            # Gone for this session, still there for everyone else: its own registry says so.
            self.state.geometry[str(obj_id)] = None

    def hide_geometry(self, geometry):
        """Hides a geometry object in this workspace without removing it.

        Parameters
        ----------
        geometry : compas.geometry.Geometry | compas.datastructures.Mesh
            The geometry object to hide.
        """
        self._set_geometry_visibility(geometry, visible=False)

    def show_geometry(self, geometry):
        """Shows a previously hidden geometry object in this workspace.

        Parameters
        ----------
        geometry : compas.geometry.Geometry | compas.datastructures.Mesh
            The geometry object to show.
        """
        self._set_geometry_visibility(geometry, visible=True)

    def show_geometry_edges(self, geometry, show=True):
        """Outlines one object's edges (or stops), whatever `show_edges` - the scene-wide
        setting - says. The outline is as see-through as the object.

        Parameters
        ----------
        geometry : compas.geometry.Geometry | compas.datastructures.Mesh
            The geometry object.
        show : bool, optional
            Whether to outline it. Default is True.
        """
        obj_id = self._displayed(geometry).guid
        # Same reasoning as _set_geometry_visibility below - stable per-object key.
        self.app.outbox.send_dict(
            {"dispatch": "handle_geometry", "type": "set_edges", "guid": str(obj_id), "show": bool(show)},
            **self._address,
            obj_id=("edges", obj_id),
        )

    def _displayed(self, geometry):
        """The object the frontend shows for `geometry`: a Brep's viewmesh, if it has one."""
        if isinstance(geometry, (CoreBrep, Brep)):
            viewmesh = self.state.viewmesh(self.workspace_id, geometry.guid)
            if viewmesh:
                return viewmesh
        return geometry

    def _set_geometry_visibility(self, geometry, visible):
        obj_id = self._displayed(geometry).guid
        # A geometry's visibility is a single current value, so it's persisted under a key
        # stable per object - re-toggling it overwrites its own slot instead of piling up a
        # new entry every time (e.g. every hide/show of a processing feature).
        self.app.outbox.send_dict(
            {
                "dispatch": "handle_geometry",
                "type": "set_visibility",
                "guid": str(obj_id),
                "visible": visible,
            },
            **self._address,
            obj_id=("visibility", obj_id),
        )

    # ---- TEXT -----------------------------------------------------------------------------------

    def add_text(self, text, material=None):
        """
        Adds a text object to this workspace. Optionally, a material can be associated with the text.

        Parameters
        ----------
        text : compas.geometry.Text
            The text object to be added to the viewer. It must have a unique GUID.
        material : compas_threejs.material.Material, optional
            An optional material to be associated with the text.
        """
        obj_id = text.guid
        binary_data = compas_pb.pb_dump_bts(text.as_dict())
        self.app.outbox.send_bytes(binary_data, obj_id, **self._address)
        if material:
            material._geometry_guid = obj_id
            material_data = compas_pb.pb_dump_bts(material.as_dict())
            self.app.outbox.send_bytes(material_data, ("material", obj_id), **self._address)

    # ---- TAGS -----------------------------------------------------------------------------------

    def add_tag(self, tag):
        """
        Adds a screen-space text tag to this workspace, anchored to a 3D point in the scene.

        Parameters
        ----------
        tag : compas_threejs.tag.TextTag
            The tag object to be added to the viewer. It must have a unique GUID.
        """
        obj_id = tag.guid
        binary_data = compas_pb.pb_dump_bts(tag.as_dict())
        self.app.outbox.send_bytes(binary_data, obj_id, **self._address)

    def update_tag(self, tag):
        """
        Updates an existing text tag in this workspace.

        Parameters
        ----------
        tag : compas_threejs.tag.TextTag
            The tag object to be updated.
        """
        self.add_tag(tag)

    def hide_tag(self, tag):
        """Hides a text tag in this workspace without removing it.

        Parameters
        ----------
        tag : compas_threejs.tag.TextTag
            The tag object to hide.
        """
        self._set_tag_visibility(tag, visible=False)

    def show_tag(self, tag):
        """Shows a previously hidden text tag in this workspace.

        Parameters
        ----------
        tag : compas_threejs.tag.TextTag
            The tag object to show.
        """
        self._set_tag_visibility(tag, visible=True)

    def _set_tag_visibility(self, tag, visible):
        obj_id = tag.guid
        # Same reasoning as _set_geometry_visibility above - stable per-tag key.
        self.app.outbox.send_dict(
            {
                "dispatch": "handle_geometry",
                "type": "set_visibility",
                "guid": str(obj_id),
                "visible": visible,
            },
            **self._address,
            obj_id=("visibility", obj_id),
        )

    # ---- MATERIALS --------------------------------------------------------------------------------

    def update_material(self, material):
        """
        Updates an existing material in this workspace.

        Parameters
        ----------
        material : compas_threejs.material.Material
            The material object to be updated.
        """
        mat_id = material.guid
        binary_data = compas_pb.pb_dump_bts(material.as_dict())
        self.app.outbox.send_bytes(binary_data, mat_id, **self._address)

    # ---- UI -----------------------------------------------------------------------------------------

    def add_ui_element(self, element):
        """
        Adds a UI element (e.g., button) to this workspace and registers its associated action.

        Parameters
        ----------
        element : compas_threejs.ui.UIElement
            The UI element to be added to the viewer. It must have a unique GUID and an action.
        """
        if element.action is None:
            console.log(f"[yellow]Warning: UI element with GUID {element.guid} has no associated action.[/yellow]")

        self.state.register_button(element.guid, element.action)

        msg = element.as_dict()
        msg["workspace_id"] = self.workspace_id
        binary_data = compas_pb.pb_dump_bts(msg)
        self.app.outbox.send_bytes(binary_data, element.guid, persist=True, **self._address)

    # ---- SPINNER ----------------------------------------------------------------------------------

    def start_spinner(self, message: Optional[str] = None):
        """
        Shows a loading spinner overlay in this workspace's frontend.

        Use around long-running backend work (e.g. deserializing and building geometry for a
        large model) to give the user feedback while the UI would otherwise appear frozen.

        Parameters
        ----------
        message : str, optional
            A short description to display alongside the spinner, e.g. "Loading model...".
        """
        # obj_id="spinner" - a fixed, stable key (see Outbox.send_dict's own docstring) - so
        # this overwrites the *same* persisted slot every call rather than each start/stop
        # piling up as its own separate history entry. Combined with "spinner" no longer
        # being excluded from persistence (see Outbox.send_dict), a client that reconnects
        # mid-load (or right after) always replays whatever the CURRENT spinner state
        # actually is, instead of only ever seeing whichever call happened to reach it live.
        self.app.outbox.send_dict(
            {"dispatch": "spinner", "visible": True, "message": message},
            **self._address,
            obj_id="spinner",
        )
        # Now, not when the handler calling this is done (see Outbox.batch).
        self.app.outbox.send_batch()

    def stop_spinner(self):
        """Hides the loading spinner overlay in this workspace's frontend."""
        self.app.outbox.send_dict(
            {"dispatch": "spinner", "visible": False},
            **self._address,
            obj_id="spinner",
        )

    def open_in_browser(self):
        """Launches a browser window tracking only this workspace."""
        connect_host = self.app.host if self.app.host != "0.0.0.0" else "127.0.0.1"

        url = f"http://{connect_host}:{self.app.websocket_port}/?ws_host={connect_host}&ws_port={self.app.websocket_port}&workspace={self.workspace_id}"
        webbrowser.open(url)
