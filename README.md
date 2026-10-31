<h1 align="center">COMPAS ThreeJS</h1>

<p align="center">
    <strong>A live 3D viewer for <a href="https://compas.dev">COMPAS</a>, in your browser.<br>
    Write Python, see geometry, click on it, and get the answer back in Python.</strong>
</p>

<p align="center">
    <a href="https://pypi.org/project/compas-threejs/"><img src="https://img.shields.io/pypi/v/compas_threejs.svg" alt="PyPI version"></a>
    <a href="https://pypi.org/project/compas-threejs/"><img src="https://img.shields.io/pypi/pyversions/compas_threejs.svg" alt="Python versions"></a>
    <a href="https://www.npmjs.com/package/@compas-dev/compas-threejs-ts"><img src="https://img.shields.io/npm/v/@compas-dev/compas-threejs-ts.svg?label=npm" alt="npm version"></a>
    <a href="https://github.com/compas-dev/compas_threejs/actions"><img src="https://github.com/compas-dev/compas_threejs/actions/workflows/build.yml/badge.svg" alt="Build Status"></a>
    <a href="https://compas.dev/compas_threejs"><img src="https://img.shields.io/badge/docs-latest-brightgreen.svg" alt="Documentation"></a>
    <a href="https://github.com/compas-dev/compas_threejs/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License MIT"></a>
    <a href="https://compas.dev/mission-control/#compas_threejs"><img src="https://compas.dev/badge.svg" alt="Made with COMPAS"></a>
</p>

<p align="center">
    <a href="https://compas.dev/compas_threejs">Documentation</a> ·
    <a href="#quick-start">Quick start</a> ·
    <a href="#plugins">Plugins</a> ·
    <a href="examples/">Examples</a> ·
    <a href="https://github.com/compas-dev/compas_threejs_ts">TypeScript viewer</a>
</p>

<p align="center">
    <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/assets/images/readme/hero_dark.png">
        <img src="docs/assets/images/readme/hero_light.png" alt="A twisting tower in the COMPAS ThreeJS viewer, with the Essentials, Views and Draw toolbar, a Layers panel and a Twist slider driven from Python" width="100%">
    </picture>
    <br>
    <sub>A twisting tower in about 70 lines of Python: plugins for the toolbar and the layers panel, and a Python slider that rebuilds the geometry. See <a href="examples/twisting_tower.py"><code>examples/twisting_tower.py</code></a>.</sub>
</p>

---

## Why COMPAS ThreeJS?

- **Python in, browser out.** Add COMPAS geometry in a script and it shows up in any browser.
  You don't need a CAD licence, a desktop app or any JavaScript.
- **It works both ways.** Picking, gizmo edits, buttons and sliders arrive in Python as
  callbacks. Your script and your users work on the same live scene.
- **Every COMPAS geometry type.** Boxes, spheres, meshes, BReps, polylines, NURBS, text and tags,
  with physical materials, lights and a sky.
- **Add only the tools you need.** The core viewer is a plain renderer. The toolbar, gizmo,
  drawing tools, layers and glTF export each come from a pip-installable
  [plugin](#plugins), and you can write your own.
- **It scales up to an app.** Several workspaces, remote scripts pushing geometry into a
  running viewer, and your own routes on the same server turn a sketch into a web app.

## Installation

```bash
pip install compas_threejs
```

The Three.js frontend comes built inside the wheel, so you don't need Node.js.

## Quick start

```python
from compas.geometry import Box
from compas_threejs.viewer import App

app = App()
app.add_geometry(Box(2, 3, 1))
app.start(show=True)   # opens http://127.0.0.1:9001 in your browser
```

The viewer runs until you stop it with `Ctrl+C`.

### Make it interactive

UI elements call your Python functions, and the scene updates as soon as the geometry changes:

```python
from compas.colors import Color
from compas.geometry import Box
from compas_threejs.materials import Material
from compas_threejs.ui import Button, Slider
from compas_threejs.viewer import App

app = App()
box = Box(1, 1, 1)
app.add_geometry(box, Material(color=Color.red(), metalness=0.8, roughness=0.3))

def resize(value):
    box.zsize = value
    app.update_geometry(box)

app.add_ui_element(Slider(min=0.1, max=5, step=0.1, default_value=1, action=resize, label="Height"))
app.add_ui_element(Button(text="Reset", action=lambda: resize(1)))
app.start(show=True)
```

The same approach works for picking: give an object `actions`, or use the
`Essentials` gizmo, and Python is told what the user did.

## Plugins

The viewer itself only renders. You choose what goes on the toolbar:

```python
from compas_threejs.viewer import App
from compas_threejs_draw import Draw
from compas_threejs_essentials import Essentials
from compas_threejs_views import Views

app = App()
app.plugins = [Essentials(), Views(), Draw()]   # toolbar order
app.start(show=True)
```

<p align="center">
    <img src="docs/assets/images/readme/draw.png" alt="The Draw plugin: a polygon drawn in the browser, extruded, with the gizmo and its object panel" width="85%">
    <br>
    <sub>The Draw plugin: whatever the user draws arrives in Python as a COMPAS object.</sub>
</p>

| Plugin | What it adds |
| --- | --- |
| **Essentials** | picking, move / rotate / scale gizmo, hide and lock, screenshots, dark mode |
| **Views** | view presets, and saved views kept in Python |
| **Draw** | points, lines, polylines, polygons, rectangles, arcs, circles, extrude, snapping and undo; every shape arrives as a COMPAS object |
| **Layers** | a layers panel: show, hide, ghost, lock or isolate groups of objects, with a legend |
| **IO** | glTF / GLB export of the scene, and import as COMPAS meshes |
| **Pixels** | a PDF page or an image under the scene, as a plan to draw over |
| **Axes** | a corner axes widget; click an axis to look along it |
| **Wizard** | guided walkthroughs shown the first time someone opens your app |

They all live in one package, `compas_threejs_plugins`, where each plugin is its own
module (`compas_threejs_draw`, `compas_threejs_layers`, ...).

### Write your own

A plugin has a **Python half** and a **frontend half** (Vue + TypeScript, built once and
shipped inside the wheel). Both use the same name, and they exchange messages:

```python
from pathlib import Path
from compas_threejs.viewer import Plugin, action

class Notes(Plugin):
    name = "notes"
    static = Path(__file__).parent / "static"   # the built plugin.js

    @action("clear")
    def _clear(self, data, workspace):
        self.notify("Notes cleared")
```

```ts
import { definePlugin } from "@compas-dev/compas-threejs-ts";

export default definePlugin({
  name: "notes",
  groups: { edit: { clear: ClearButton } },        // toolbar buttons
  panels: { list: { component: NotesPanel, title: "Notes" } },
});
```

Plugins can add toolbar groups, buttons in a picked object's panel, docked panels,
shortcuts and scene overlays. Python can hide or disable any of them by id. Start with
[How plugins work](https://compas.dev/compas_threejs/latest/plugins/), then build one
step by step in the [plugin tutorial](https://compas.dev/compas_threejs/latest/plugins/tutorial/).

## More you can do

<table>
<tr>
<td width="50%" valign="top">

**Remote scripts**<br>
Keep one viewer running and send geometry to it from other processes, notebooks or
terminals.

```python
from compas.geometry import Box
from compas_threejs.viewer import Remote

remote = Remote(host="localhost", port=9001)
remote.connect()
remote.add_geometry(Box(1, 1, 1))
```

[Remote viewer guide →](https://compas.dev/compas_threejs/latest/remote/)

</td>
<td width="50%" valign="top">

**Workspaces**<br>
One app can serve several independent scenes, each at `?workspace=<id>`. For example,
an overview in one tab and a detail editor in another.

```python
detail = app.get_workspace("detail")
detail.add_geometry(Sphere(1))
# http://127.0.0.1:9001/?workspace=detail
```

[`examples/workspace.py` →](examples/workspace.py)

</td>
</tr>
<tr>
<td valign="top">

**Edits come back to Python**<br>
When the user moves an object with the gizmo, the geometry is updated in Python and your
callback is told how it moved.

```python
@app.on_object_transform
def moved(geometry, transformation, workspace):
    print(geometry.name, "moved")
```

[App hooks →](https://compas.dev/compas_threejs/latest/plugins/python/#the-other-hooks)

</td>
<td valign="top">

**Embed it in a web app**<br>
The frontend is also an npm package, so you can mount the viewer in your own page
without a Python server.

```bash
npm install @compas-dev/compas-threejs-ts
```

[compas_threejs_ts →](https://github.com/compas-dev/compas_threejs_ts)

</td>
</tr>
</table>

Plus **lights** (point, spot, rect, sun, sky), **physical materials**, **text and tags**,
**metadata** shown when an object is picked, **camera control** from Python, and
[keyboard shortcuts](https://compas.dev/compas_threejs/latest/shortcuts/).

## How it works

<p align="center">
    <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/assets/images/compas_threejs_scheme_black.png">
        <img src="docs/assets/images/compas_threejs_scheme_white.png" alt="Python (COMPAS) sends geometry to the Three.js frontend; messages and callbacks come back; the user works with both" width="70%">
    </picture>
</p>

Your Python process runs a small FastAPI server. Geometry and scene commands go to the
browser through a WebSocket, serialized with
[COMPAS Protobuf](https://github.com/compas-dev/compas_pb). The Three.js frontend renders
them and sends picks, edits and UI events back to your callbacks.

## Examples

The [`examples/`](examples/) folder has a short script for most features:

| | |
| --- | --- |
| [`box.py`](examples/box.py) | buttons and sliders that add and resize geometry |
| [`lights.py`](examples/lights.py) | every kind of light, in dark mode |
| [`brep.py`](examples/brep.py) | BReps via `compas_occ` |
| [`tags.py`](examples/tags.py), [`text.py`](examples/text.py) | labels in the scene |
| [`objects_action.py`](examples/objects_action.py) | buttons on a picked object |
| [`remote_viewer.py`](examples/remote_viewer.py) + [`remote_client.py`](examples/remote_client.py) | a viewer driven from another process |
| [`twisting_tower.py`](examples/twisting_tower.py) | the scene at the top of this page |

```bash
python examples/box.py
```

## Related projects

- [COMPAS](https://github.com/compas-dev/compas): the computational framework for research and collaboration in architecture, engineering and digital fabrication
- [compas_threejs_ts](https://github.com/compas-dev/compas_threejs_ts): the TypeScript viewer behind this package
- [COMPAS Protobuf](https://github.com/compas-dev/compas_pb): the wire format between Python and the browser

## Contributing

Bug reports, ideas and pull requests are all welcome. See [CONTRIBUTING.md](CONTRIBUTING.md)
to set up a development environment, and the [changelog](CHANGELOG.md) for what's new.

## License

MIT, copyright COMPAS Association. See [LICENSE](LICENSE).

## COMPAS 3 development migration

The `compas3` branch accepts core Breps through the
compas_brep provider and converts new curves/surfaces to supported Polyline/Mesh
wire objects while retaining identity for callbacks. `occ` is an optional extra;
the framework default supplies the backend where available.

The pinned frontend candidate must be published before the Python release's
pre-build hook runs. For local development use `invoke sync-frontend` or the
framework's standalone frontend helper. The framework web qualification command
bundles the local frontend and tests the installed server's asset mount.
