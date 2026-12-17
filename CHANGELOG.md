# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## Unreleased

### Added

- `Workspace.add_geometry` accepts `compas.geometry.GaussianSplats`, which compas_pb sends as an SPZ file and the frontend renders with Spark.
- Real COMPAS 3 backend fixture for the companion TypeScript browser integration suite.

### Changed

- Preserve Brep display-mesh GUIDs on updates so regeneration replaces the existing object and removal remains reliable.
- Do not persist transform deltas already incorporated into geometry snapshots, preventing double transforms after reconnect.
- Require `compas_pb` 1.3, which encodes Gaussian splats, and `compas_brep` 1.0, the first release for COMPAS 3.
- Moved the workflows to `compas-actions@v2`, which installs from the locked `uv.lock` and fails CI when the lock is out of date.

### Fixed

* Fixed adding and updating a core `Brep`, which called the nonexistent `Brep.to_tesselation` instead of converting `Brep.to_tessellation()` to a mesh.

### Removed


## [2.1.0] - 2026-12-14

### Added

* Added a [codemap](https://github.com/gramaziokohler/codemap) of the code base, published to `/codemap` on the docs site on every push to `main`.
* Added `compas_threejs.viewer.State`: a client's workspaces and the registries of what they show (geometry, materials, metadata, object actions, buttons, actions), in one place. `Workspace.state` is the `State` it registers into.
* Added sessions, still one for every client: `Session`, `SessionManager` (`App.sessions`, with a default session), `current_session`, `current_state`, `current_workspace`, `NoSession`, `Session.bind` for threads.
* Added `SessionStore`, `MemorySessionStore` and `RedisSessionStore` (extra `sessions`), `App(session_store=..., session_timeout=...)`, and a `docker-compose.yml` with Redis.
* Added `ConnectionManager`: open WebSockets and replayed messages by session and workspace.
* Added `App(sessions=True)`: each browser its own session, found from the cookie `compas_threejs_session` (`SessionMiddleware`, HTTP and WebSocket). Added `App.authorize_session`, `Remote(session=...)`, expiry of idle sessions, `examples/sessions.py` and a Docker setup.
* Added copies on edit: a session changing an object added at startup gets its own copy (`State.own`, `State.own_material`).
* Added plugin data per session: `Plugin.session_state`, `Plugin.inherit_state`, `Plugin.state`, `Plugin.everyone`, `Plugin.new_session`, `Plugin.end_session`, and `per_session` for plugin attributes.

### Changed

* Changed `App.workspaces` and the `Inbox` registries (`geometry_registry`, `buttons`, ...) into views onto the App's `State`.
* Changed `App.on_message` to bind the message's session and workspace for every message, not only plugin messages. Buttons and actions registered in `app.py` are every session's.
* Changed `Plugin.send_all` and `Plugin.notify(workspace="all")` to reach the current session's tabs from inside a session, and everyone outside of one.
* Changed `Plugin.hide`, `show`, `disable` and `enable` to act on the current session inside one, and on everyone outside.

### Removed


## [2.0.0] - 2026-11-17

### Added

* `Plugin` and `@action` in `compas_threejs.viewer`: a toolbar plugin's Python half, talking to its frontend buttons with `@action` handlers and `send()`.
* `App.plugins`: the viewer's plugins, in toolbar order. The App serves each plugin's built frontend and lists them at `/plugins.json`.
* `Plugin.hide`/`show`/`disable`/`enable`: hide or disable a plugin's button groups, buttons or object actions by id.
* `Plugin.attached()`, called once a plugin is added to an App, and `App.find_geometry(guid)`.
* Workspace-aware plugins: `@action` handlers get `(data, workspace)`, the `Workspace` of the browser tab that sent the message; inside a handler `Plugin.send` answers that tab, `send(..., workspace=)` picks one, and `Plugin.send_all` reaches every tab. Button state reaches every tab.
* `Workspace.plugins`: the subset of `App.plugins` a workspace's tabs show, served at `/plugins.json?workspace=<id>`. `Workspace.url`.
* `App.on_new_workspace(callback)` and `Plugin.new_workspace(workspace)`: set up a workspace a browser tab asks for before it exists (e.g. one a plugin opened with `viewer.workspaceUrl`), before the tab loads its plugins.
* Plugin panels: `hide`/`show`/`disable`/`enable` also take the ids of a plugin's docked panels.
* `Plugin.notify(message, kind)`: a short message for the user, at the bottom of the view.
* `App.show_geometry_edges(geometry, show=True)` / `Workspace.show_geometry_edges`: outline one object's edges, whatever the scene-wide `show_edges`.

### Fixed

* A picked object's metadata shows its fields in order (sent along as `"__order__"`); sending it no longer writes into the registered `Metadata`.
* `App.start` sends the theme before the background color, so a background set with dark mode on is kept.

### Changed

* The viewer has no toolbar unless plugins add one, e.g. `app.plugins = [Essentials(), Views()]` from `compas_threejs_essentials` and `compas_threejs_views`.
* The transform gizmo and object locking are plugin behaviour (`Essentials` in `compas_threejs_essentials`); the viewer applies a gizmo edit to the geometry as before.

### Removed


## [1.1.2] - 2026-10-13

### Added

### Changed

- Fixed the spinner getting stuck after a WebSocket reconnect: spinner messages are now persisted (under a stable `obj_id="spinner"`) like other viewer state, so a reconnecting client sees the current spinner state instead of missing a "stop" it never received.

### Removed


## [1.1.1] - 2026-09-07

### Added

### Changed

### Removed


## [1.1.0] - 2026-09-07

### Added

- Bidirectional sync between the frontend and live backend COMPAS objects: gizmo drags/rotations (`object_transform`), toolbar-added geometry (`create_geometry`), and material edits (`material_edit`) now mutate the same live objects a running script sees, instead of only flowing updates one way. See `src/compas_threejs/viewer/BIDIRECTIONAL_SYNC.md`.
- `Workspace.transform_geometry(geometry, transformation)`: applies a `compas.geometry.Transformation` (or `Translation`/`Rotation`) to an existing geometry and sends only the small transform matrix to the frontend, instead of re-sending the full geometry - useful for moving/rotating large meshes without a full re-serialize on every update.

### Changed

- Bumped `compas-pb` to 1.2.0 (within the existing `>=1,<2` constraint), matching the version the bundled frontend's `compas-pb-ts` was upgraded to.
- Fixed `Workspace.remove_object()` never clearing an object's `Inbox`-side registrations (`geometry_registry`, `metadata_registry`, `object_actions_registry`, the guid-keyed `buttons` callback map, and a removed `Brep`'s `brep_viewmesh_registry` entry) - only the `Outbox`'s persisted material/visibility slots were forgotten, so any workflow that repeatedly removes and re-adds objects under the same guid (e.g. a viewer that rebuilds part of its own scene, or an object action whose geometry gets refreshed to pick up a new default value) leaked a growing set of stale entries, unbounded, for the life of the process.
- The bundled frontend is no longer committed to the repository. It's now built automatically at release time from the `compas_threejs_ts` version pinned in `FRONTEND_VERSION`, via a new `invoke pre-build` task wired into the release pipeline (`run-prebuild` on `prepare-release@v1`). `pip install compas_threejs` still requires no Node.js. See "The Built Frontend" in `CONTRIBUTING.md`.

### Removed

- `scripts/sync-frontend.py` and `sync-frontend.bat`, superseded by the `invoke sync-frontend` task.

## [1.0.1] - 2026-08-13

### Added

### Changed

- Aligned the release pipeline with `compas_pb` so publishing from `main` can proceed to GitHub release creation and documentation deployment
- Added package, Python, license, build, documentation, and COMPAS badges to the README
- Consolidated documentation automation in the release workflow

### Removed


## [1.0.0] - 2026-08-13

### Added

- Public package documentation and release-oriented README
- Continuous integration for tests, documentation, and changelog verification

### Changed

- Migrated CI, documentation, and trusted publishing to `compas-actions@v1` and repository-owned release pull requests
- Transferred project ownership and copyright to the COMPAS Association
- Updated the bundled TypeScript viewer to the current public-release build
- Made the default physical-material attenuation distance JSON-safe
- Standardized version bumping, Ruff checks, contributor guidance, documentation metadata, and Trusted Publishing releases

### Removed

## [0.1.0] - 2026-05-26

### Added

- Initial release of COMPAS ThreeJS
- Core viewer component for visualizing COMPAS geometry in Three.js
- Support for multiple material types:
  - Generic Material
  - Physical Material
  - Point Material
  - Line Material
- Lighting support:
  - Point Light
  - Spot Light
  - Rect Light
  - Sky (environment lighting)
  - Sun (directional light)
- UI Components:
  - Button
  - Slider
  - Number Field
- Metadata support for geometry annotation
- Text rendering capabilities
- WebSocket-based server for live updates using FastAPI
- Protobuf serialization for efficient data transfer
- Comprehensive documentation with MkDocs
- Python and frontend build automation with GitHub Actions
