"""A twisting tower: plugins for the toolbar and layers, a slider that drives the geometry.

The scene shown at the top of the README. Needs the plugins:

    pip install compas_threejs_plugins
"""

import math

from compas.geometry import Box
from compas.geometry import Frame
from compas.geometry import Point
from compas.geometry import Rotation

from compas_threejs.ui import Slider
from compas_threejs.viewer import App
from compas_threejs_axes import Axes
from compas_threejs_draw import Draw
from compas_threejs_essentials import Essentials
from compas_threejs_layers import Layers
from compas_threejs_views import Views

FLOORS = 18
HEIGHT = 0.9
CORNERS = [(-2.7, -2.7), (2.7, -2.7), (2.7, 2.7), (-2.7, 2.7)]

app = App()
layers = Layers(controls=("visible", "ghost", "color", "count"))
app.plugins = [Essentials(), Views(), Draw(), layers, Axes()]

layers.add_layer("slabs", "Slabs", "#d9d4cc")
layers.add_layer("columns", "Columns", "#c2703d")
layers.add_layer("core", "Core", "#5b7a99")


def frames(twist):
    """The frame of every slab and column, for a twist in degrees over the full height."""
    for floor in range(FLOORS):
        angle = math.radians(twist) * floor / FLOORS
        rotation = Rotation.from_axis_and_angle([0, 0, 1], angle)
        z = floor * HEIGHT
        yield ("slab", floor), Frame(Point(0, 0, z), [1, 0, 0], [0, 1, 0]).transformed(rotation)
        for corner, (x, y) in enumerate(CORNERS):
            point = Point(x, y, z + HEIGHT / 2)
            yield ("column", floor, corner), Frame(point, [1, 0, 0], [0, 1, 0]).transformed(rotation)


boxes = {}
for key, frame in frames(90):
    if key[0] == "slab":
        boxes[key] = Box(6, 6, 0.12, frame=frame)
        layers.add(boxes[key], "slabs")
    else:
        boxes[key] = Box(0.18, 0.18, HEIGHT, frame=frame)
        layers.add(boxes[key], "columns")

core = Box(1.6, 1.6, FLOORS * HEIGHT, frame=Frame(Point(0, 0, FLOORS * HEIGHT / 2 - 0.06), [1, 0, 0], [0, 1, 0]))
layers.add(core, "core")


def twist(value):
    for key, frame in frames(value):
        boxes[key].frame = frame
        app.update_geometry(boxes[key])


app.add_ui_element(Slider(min=0, max=180, step=1, default_value=90, action=twist, label="Twist (deg)"))
app.set_view(Point(13, -15, 14), target=Point(0, 0, 7.5))
app.start(show=True)
