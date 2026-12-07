import socket
import threading
import time
import webbrowser
from typing import Callable
from typing import Optional
from typing import Union

from compas.geometry import Point
from rich.console import Console

from .endpoint import SessionMiddleware
from .endpoint import session_of
from .inbox import Inbox
from .outbox import Outbox
from .plugin import Plugin
from .server import AppServer
from .session import DEFAULT_TIMEOUT
from .session import Session
from .session import SessionManager
from .session import bind_workspace
from .stores import SessionStore
from .workspace import CameraView
from .workspace import Workspace

console = Console()


def get_local_ip() -> str:
    """Best-effort discovery of this machine's LAN-facing IP address."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


class App:
    """
    The App class runs the viewer server and hosts one or more Workspaces. Each Workspace is
    an isolated, browser-facing viewport with its own camera, lighting, and geometry; a new App
    always starts with a "main" workspace, and the properties and methods below are shorthands
    that forward to it.

    Attributes
    ----------
    loop : callable
        A user-defined callback function that will be called in each iteration of the main loop.

    loop_interval : float, optional
        The interval in seconds for the main loop to run. Default is 0.02 (50 FPS).

    background_color : Color
        The background color of the main workspace.

    camera_damping : bool
        Whether camera damping is enabled. Default is True.

    default_lighting : bool, optional
        Whether to include default lighting in the scene. Default is True.
        This attribute can only be modifief before calling `App.start()`.


    world_axis : bool, optional
        Whether to show the world axis in the scene. Default is True.

    picker : bool, optional
        Whether to enable the object picker in the scene. Default is True.

    camera_fov : float, optional
        The camera field of view (FOV) in degrees. Default is 60.

    camera_zoom : float, optional
        The camera zoom level. Default is 1.

    dark_mode : bool, optional
        Whether to enable dark mode for the main workspace. Default is False.

    camera_position : Point, optional
        The camera position in world coordinates. Default is (8, -15, 15).

    camera_target : Point, optional
        The camera target point used by orbit controls. Default is (0, 0, 0).

    show_edges : bool, optional
        Whether to show edges of the mesh. Default is False.

    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        websocket_port: int = 9001,
        frontend_dir=None,
        sessions: bool = False,
        session_store: Optional[SessionStore] = None,
        session_timeout: float = DEFAULT_TIMEOUT,
    ):
        """
        Parameters
        ----------
        sessions : bool, optional
            Whether each client - a browser, with all its tabs - gets its own session: its own
            workspaces, geometry and plugin data, found from a cookie. Default False: every
            client shares one, as before. What is added outside of a session (at startup,
            here) is everyone's either way. See docs/sessions.md.
        session_store : SessionStore, optional
            Where the records of sessions are kept: `MemorySessionStore` (the default) or
            `RedisSessionStore`. See `App.sessions`.
        session_timeout : float, optional
            Seconds a session is kept after its last connection closed. Default 30 minutes.
        frontend_dir : str | pathlib.Path, optional
            Directory of a built frontend (an `index.html` plus its assets) to serve instead of
            this package's own bundled one at `viewer/frontend/`. Lets a consumer pin the served
            frontend to its own copy - e.g. one it rebuilds itself from a branch or fork of the
            frontend source - independent of whatever happens to be bundled in this installed
            package.
        """
        # Server
        self.host = host
        self.websocket_port = websocket_port
        self.websocket_server_thread = None

        # Sessions: one per client, each with its own State (see session.py). There's always
        # a default one, which every client joins until sessions are switched on.
        self.sessions = SessionManager(session_store, session_timeout)

        self.server = AppServer(frontend_dir=frontend_dir)
        self.outbox = Outbox(self.server)
        # The plugins hear of sessions starting and ending; what was kept to replay to an
        # ended session's tabs goes with it.
        self.sessions.on_started(self._session_started)
        self.sessions.on_ended(self._session_ended)
        self._authorize_callbacks = []
        if sessions:
            self.server.fastapi_app.add_middleware(SessionMiddleware, manager=self.sessions, authorize=self._authorized)
            self.server.resolve_session = lambda websocket: session_of(websocket.scope)
            # Ends the sessions that expired, keeps the ones with open tabs.
            self.server.every(min(60, session_timeout / 4), self.sessions.sweep)
        self.sessions_enabled = sessions
        self.inbox = Inbox(self)

        # Plugins: none by default, so the viewer starts without a toolbar
        self._plugins = []
        self._new_workspace_callbacks = []
        self._transform_callbacks = []
        self.server.add_route("/plugins.json", self._plugins_manifest)

        # Setter Attributes
        self._loop_interval = 0.01
        self._loop = None
        self._default_lighting = True

        # Workspaces: the default session's main one exists from the start
        self.get_workspace("main")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.stop()

    # ---- WORKSPACES ---------------------------------------------------------------------------

    @property
    def workspaces(self) -> dict:
        """The current session's workspaces, by id (see `App.sessions`)."""
        return self.sessions.current().state.workspaces

    @property
    def main(self) -> Workspace:
        """The current session's "main" workspace, which the shorthands below act on."""
        return self.get_workspace("main")

    def get_workspace(self, workspace_id: str) -> Workspace:
        """Gets or creates an isolated workspace viewport, in the current session."""
        state = self.sessions.current().state
        if workspace_id not in state.workspaces:
            state.workspaces[workspace_id] = Workspace(self, workspace_id, state)
        return state.workspaces[workspace_id]

    # ---- ATTRIBUTES (forwarded to the main workspace) ------------------------------------------

    @property
    def plugins(self) -> list:
        """The viewer's plugins, in toolbar order. Set before `start()`.

        A workspace shows all of them, or the subset in its `Workspace.plugins`.

        >>> app.plugins = [Standard(), Camera()]
        """
        return list(self._plugins)

    @plugins.setter
    def plugins(self, plugins):
        if self.websocket_server_thread:
            raise RuntimeError("Set App.plugins before App.start()")
        plugins = list(plugins)
        names = set()
        for plugin in plugins:
            if not isinstance(plugin, Plugin):
                raise TypeError(f"Not a Plugin: {plugin!r}")
            if plugin.name in names:
                raise ValueError(f"Two plugins are named {plugin.name!r}")
            names.add(plugin.name)
        for plugin in self._plugins:
            plugin.app = None
        for plugin in plugins:
            plugin.app = self
            plugin.attached()
        self._plugins = plugins

    def get_plugin(self, name: str):
        """The plugin named `name`, or None."""
        return next((plugin for plugin in self._plugins if plugin.name == name), None)

    def find_geometry(self, guid: str):
        """The geometry shown in the viewer with this guid (as plugins get it from the frontend), or None."""
        return self.inbox.geometry_registry.get(str(guid))

    def on_new_workspace(self, callback: callable) -> callable:
        """Calls ``callback(workspace)`` when a browser tab asks for a workspace that doesn't exist yet.

        It runs before the tab loads its plugins, so the callback can set `Workspace.plugins`
        and fill the workspace - e.g. for a tab a plugin opened with `viewer.workspaceUrl(id)`.
        Plugins get the same through `Plugin.new_workspace`. Usable as a decorator.
        """
        self._new_workspace_callbacks.append(callback)
        return callback

    def on_object_transform(self, callback: callable) -> callable:
        """Calls ``callback(geometry, transformation, workspace)`` when the user moves an object
        in a browser tab (the gizmo), once ``geometry`` is transformed. ``transformation`` is
        the move, in world coordinates. Usable as a decorator.
        """
        self._transform_callbacks.append(callback)
        return callback

    def _plugins_manifest(self, workspace: str = "main"):
        # The page asks for its plugins first of all, so this is usually where a tab's workspace starts.
        # A Python-only plugin (no `static`) has nothing for the page to load.
        return [plugin.manifest() for plugin in self._tab_workspace(workspace).plugins if plugin.static_dir]

    def _tab_workspace(self, workspace_id: str) -> Workspace:
        """The workspace a browser tab asks for, in the current session: created, with the
        `new_workspace` hooks run, if it doesn't exist yet."""
        if workspace_id in self.workspaces:
            return self.workspaces[workspace_id]
        created = self.get_workspace(workspace_id)
        for plugin in self._plugins:
            plugin.new_workspace(created)
        for callback in self._new_workspace_callbacks:
            callback(created)
        return created

    def _mount_plugins(self):
        for plugin in self._plugins:
            static_dir = plugin.static_dir
            if static_dir is None:
                continue  # Python only
            if not (static_dir / "plugin.js").exists():
                raise FileNotFoundError(f"Plugin {plugin.name!r} has no built frontend at {static_dir}/plugin.js - build it with `npm run build` in the plugin's repository.")
            self.server.add_static_mount(f"/plugins/{plugin.name}", static_dir, name=f"plugin_{plugin.name}")

    @property
    def loop(self) -> callable:
        """Set or get a user-defined callback function that will be called in each iteration of the main loop."""
        return self._loop

    @loop.setter
    def loop(self, callback: callable):
        self._loop = callback

    @property
    def loop_interval(self) -> float:
        """Set or get the interval in seconds for the main loop to run. Default is 0.02 (50 FPS)."""
        return self._loop_interval

    @loop_interval.setter
    def loop_interval(self, value: float):
        self._loop_interval = value

    @property
    def default_lighting(self) -> bool:
        """Set or get whether to include default lighting in the scene."""
        return self._default_lighting

    @default_lighting.setter
    def default_lighting(self, value: bool):
        self._default_lighting = value

    @property
    def background_color(self):
        """Set or get the background color of the main workspace."""
        return self.main.background_color

    @background_color.setter
    def background_color(self, value):
        self.main.background_color = value

    @property
    def camera_damping(self):
        """Set or get whether camera damping is enabled on the main workspace."""
        return self.main.camera_damping

    @camera_damping.setter
    def camera_damping(self, value):
        self.main.camera_damping = value

    @property
    def world_axis(self):
        """Set or get whether to show the world axis on the main workspace."""
        return self.main.world_axis

    @world_axis.setter
    def world_axis(self, value):
        self.main.world_axis = value

    @property
    def picker(self):
        """Set or get whether the object picker is enabled on the main workspace."""
        return self.main.picker

    @picker.setter
    def picker(self, value):
        self.main.picker = value

    @property
    def camera_fov(self):
        """Set or get the camera field of view (FOV) in degrees on the main workspace."""
        return self.main.camera_fov

    @camera_fov.setter
    def camera_fov(self, value):
        self.main.camera_fov = value

    @property
    def dark_mode(self):
        """Get or set dark mode for the main workspace."""
        return self.main.dark_mode

    @dark_mode.setter
    def dark_mode(self, value):
        self.main.dark_mode = value

    @property
    def camera_zoom(self):
        """Set or get the camera zoom level on the main workspace."""
        return self.main.camera_zoom

    @camera_zoom.setter
    def camera_zoom(self, value):
        self.main.camera_zoom = value

    @property
    def camera_position(self):
        """Set or get the camera position in world coordinates on the main workspace."""
        return self.main.camera_position

    @camera_position.setter
    def camera_position(self, value):
        self.main.camera_position = value

    @property
    def camera_target(self):
        """Set or get the camera target point on the main workspace."""
        return self.main.camera_target

    @camera_target.setter
    def camera_target(self, value):
        self.main.camera_target = value

    @property
    def show_edges(self):
        """Get or set if edges of the mesh should be shown on the main workspace."""
        return self.main.show_edges

    @show_edges.setter
    def show_edges(self, value):
        self.main.show_edges = value

    @property
    def url(self) -> str:
        """Get the URL to access the viewer in a web browser."""
        display_host = self.host if self.host != "0.0.0.0" else get_local_ip()
        return f"http://{display_host}:{self.websocket_port}/?ws_host={display_host}&ws_port={self.websocket_port}"

    def set_view(self, view: Union[CameraView, Point, tuple, list], target=None):
        """Set the main workspace's camera view from a preset or explicit point.

        Parameters
        ----------
        view : CameraView | Point | tuple | list
            Either a CameraView preset or an XYZ camera position.
        target : Point | tuple | list, optional
            Target point for the camera to look at when `view` is an explicit position.
            If omitted, the current camera target is kept.
        """
        self.main.set_view(view, target)

    # ---- SERVER ---------------------------------------------------------------------------------

    def add_static_mount(self, path, directory, name=None):
        """
        Serves `directory` at `path` on this App's own host/port, alongside its main frontend.
        Must be called before `start()`. See `AppServer.add_static_mount` for why.
        """
        self.server.add_static_mount(path, directory, name=name)

    def add_route(self, path, endpoint, methods=("GET",)):
        """
        Registers an additional HTTP route on this App's own host/port. Must be called before
        `start()`. See `AppServer.add_route` for why.
        """
        self.server.add_route(path, endpoint, methods=methods)

    def _initialize_server(self):
        """Starts the server in a background thread."""
        display_host = self.host if self.host != "0.0.0.0" else get_local_ip()

        console.log(f"http://{display_host}:{self.websocket_port}/?ws_host={display_host}&ws_port={self.websocket_port}")
        self.websocket_server_thread = threading.Thread(
            target=self.server.run,
            args=(display_host, self.websocket_port, self),
            daemon=True,
        )
        self.websocket_server_thread.start()

        while self.server.get_loop() is None:
            time.sleep(0.05)
        console.log("[green]Server ready![/green]")

    def start(self, show=False):
        """Initializes the server and keeps the main thread alive."""
        self._mount_plugins()
        self._initialize_server()

        # Re-send current main workspace settings now that the server (and its loop) exists.
        # The theme first: it resets the background to its own, and the set one wins.
        self.main.dark_mode = self.main.dark_mode
        self.main.background_color = self.main.background_color
        self.main.camera_damping = self.main.camera_damping
        self.main.send_default_view()

        if self._default_lighting:
            self.main.add_default_lighting()

        self.outbox.flush()

        if show:
            self.show()

        with console.status("[bold yellow] Running viewer... ", spinner="dots"):
            try:
                i = 0
                while True:
                    time.sleep(self.loop_interval)
                    callback = self.loop
                    if callback:
                        callback(i)
                    i += 1
            except KeyboardInterrupt:
                console.log("[green]Interruption ordered[/green]")
            finally:
                self.stop()

    def stop(self):
        """Stops the background server gracefully."""
        console.log("[green]Stopping server...[/green]")
        self.server.stop()
        if self.websocket_server_thread:
            self.websocket_server_thread.join()
        console.log("[green]App stopped successfully![/green]")

    def show(self):
        """Opens the main workspace in a web browser."""
        if self.host == "0.0.0.0":
            connect_host = get_local_ip()
            console.log("[bold cyan]Network sharing enabled[/bold cyan]")
        else:
            connect_host = self.host

        shareable_url = f"http://{connect_host}:{self.websocket_port}/?ws_host={connect_host}&ws_port={self.websocket_port}"
        console.log(f"[underline yellow]{shareable_url}[/underline yellow]")
        webbrowser.open(shareable_url)

    # ---- INCOMING MESSAGES ------------------------------------------------------------------------

    def _session_started(self, session):
        for plugin in list(self._plugins):
            try:
                plugin.new_session(session)
            except Exception:
                console.print_exception()

    def _session_ended(self, session):
        for plugin in list(self._plugins):
            try:
                plugin.end_session(session)
            except Exception:
                console.print_exception()
        self.server.connections.forget_session(session.id)

    def authorize_session(self, callback: Callable) -> Callable:
        """Calls ``callback(connection, session)`` for each request and WebSocket, with sessions
        on; a falsy answer refuses it (403). `connection` is a starlette ``HTTPConnection``
        (headers, cookies, client address). Logging in is the host app's job; this is where it
        says who may use a session. Usable as a decorator."""
        self._authorize_callbacks.append(callback)
        return callback

    def _authorized(self, connection, session) -> bool:
        return all(callback(connection, session) for callback in list(self._authorize_callbacks))

    def on_message(self, message, workspace_id: str = "main", session: Optional[Session] = None):
        """Default handler for messages received from the frontend. What handling it sends
        reaches the viewer together, when it's done (see `Outbox.batch`).

        The message is handled with its `session` (by default the default one) and its
        workspace bound, so the code handling it finds them (see `current_session`).
        """
        session = session or self.sessions.default
        self.sessions.touch(session)
        with session.active():
            workspace = self._tab_workspace(workspace_id)
            with bind_workspace(workspace), self.outbox.batch():
                self.inbox.handle(message, self.outbox, workspace_id=workspace_id)

    def update_metadata(self, metadata):
        """
        Updates the metadata associated with a geometry object in the viewer.

        Parameters
        ----------
        metadata : compas_threejs.metadata.Metadata
            The metadata object containing updated information. It must have a `guid` attribute that matches the geometry's GUID.
        """
        self.inbox.update_metadata(metadata)

    def register_action(self, name: str, callable_function):
        """
        Manually registers a callable against a fixed action name, for frontend elements that
        weren't created by a backend UI element and so have no auto-registered guid - e.g. a
        frontend button sending `{"dispatch": "other_action", "action": name, ...}`.

        Parameters
        ----------
        name : str
            The action name the frontend sends in its message.
        callable_function : callable
            Called with the message's `json_data` value when the action is received.
        """
        self.inbox.register_action(name, callable_function)

    # ---- GEOMETRY / LIGHTS / MATERIALS / TEXT / UI (forwarded to the main workspace) -----------

    def add_geometry(self, geometry, material=None, metadata=None, actions=None):
        """Adds a geometry object to the main workspace. See `Workspace.add_geometry`."""
        return self.main.add_geometry(geometry, material, metadata, actions)

    def add_geometries(self, geometries: list, material=None):
        """Adds multiple geometry objects to the main workspace."""
        self.main.add_geometries(geometries, material)

    def update_geometry(self, geometry):
        """Updates an existing geometry object in the main workspace."""
        self.main.update_geometry(geometry)

    def transform_geometry(self, geometry, transformation):
        """Applies a transformation to an existing geometry object in the main workspace.
        See `Workspace.transform_geometry`."""
        self.main.transform_geometry(geometry, transformation)

    def remove_object(self, geometry):
        """Removes a geometry object from the main workspace."""
        self.main.remove_object(geometry)

    def hide_geometry(self, geometry):
        """Hides a geometry object in the main workspace without removing it."""
        self.main.hide_geometry(geometry)

    def show_geometry(self, geometry):
        """Shows a previously hidden geometry object in the main workspace."""
        self.main.show_geometry(geometry)

    def show_geometry_edges(self, geometry, show=True):
        """Outlines one object's edges in the main workspace. See `Workspace.show_geometry_edges`."""
        self.main.show_geometry_edges(geometry, show)

    def add_text(self, text, material=None):
        """Adds a text object to the main workspace."""
        self.main.add_text(text, material)

    def add_tag(self, tag):
        """Adds a screen-space text tag to the main workspace."""
        self.main.add_tag(tag)

    def update_tag(self, tag):
        """Updates an existing text tag in the main workspace."""
        self.main.update_tag(tag)

    def hide_tag(self, tag):
        """Hides a text tag in the main workspace without removing it."""
        self.main.hide_tag(tag)

    def show_tag(self, tag):
        """Shows a previously hidden text tag in the main workspace."""
        self.main.show_tag(tag)

    def add_light(self, light):
        """Adds a light object to the main workspace."""
        self.main.add_light(light)

    def update_light(self, light):
        """Updates an existing light object in the main workspace."""
        self.main.update_light(light)

    def update_material(self, material):
        """Updates an existing material in the main workspace."""
        self.main.update_material(material)

    def add_ui_element(self, element):
        """Adds a UI element (e.g. button) to the main workspace."""
        self.main.add_ui_element(element)

    # ---- SPINNER ------------------------------------------------------------------------------

    def start_spinner(self, message: Optional[str] = None):
        """Shows a loading spinner overlay in the main workspace's frontend.

        See `Workspace.start_spinner`.
        """
        self.main.start_spinner(message)

    def stop_spinner(self):
        """Hides the loading spinner overlay in the main workspace's frontend."""
        self.main.stop_spinner()
