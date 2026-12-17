"""Real COMPAS backend fixture for the companion Playwright integration suite.

Run with an editable COMPAS 3 environment. No geometry or transport is mocked.
The same build_app function can run inside Rhino to verify native NURBS.
"""

import os
from importlib.util import find_spec

from compas import geometry as g
from compas.datastructures import Mesh

from compas_threejs.viewer import App
from compas_threejs.viewer import Plugin
from compas_threejs.viewer import action


def specimens():
    points = [[-1, -1, 0], [1, -1, 0], [1, 1, 0], [-1, 1, 0]]
    values = [
        g.Point(0, 0, 0),
        g.Vector(2, 1, 1),
        g.Frame.worldXY(),
        g.Plane.worldXY(),
        g.Line(points[0], points[2]),
        g.Polyline(points),
        g.Polygon(points),
        g.Pointcloud(points),
        g.Arc(2, 0, 2),
        g.Circle(2),
        g.Ellipse(2, 1),
        g.Bezier(points),
        g.LineCurve(points[0], points[2]),
        g.Hyperbola(2, 1),
        g.Parabola(1),
        g.Box(2),
        g.Sphere(1),
        g.Cone(1, 2),
        g.Cylinder(1, 2),
        g.Capsule(1, 2),
        g.Torus(2, 1),
        g.Polyhedron.from_platonicsolid(6),
        g.PolygonalSurface(points, [[0, 1, 2, 3]]),
        g.PlanarRegion(points),
        g.PlanarSurface(),
        g.SphericalSurface(1),
        g.CylindricalSurface(1),
        g.ConicalSurface(1, 2),
        g.ToroidalSurface(2, 1),
        Mesh.from_vertices_and_faces(points, [[0, 1, 2, 3]]),
    ]
    cases = {type(value).__name__: value for value in values}
    if find_spec("OCP") is not None or find_spec("Rhino") is not None:
        from compas_brep import Brep as ExternalBrep

        cases["Brep"] = g.Brep.from_box(g.Box(2))
        cases["ExternalBrep"] = ExternalBrep.from_box(g.Box(2))
    if find_spec("Rhino") is not None:
        cases["NurbsCurve"] = g.NurbsCurve.from_points(points, degree=2)
        cases["NurbsSurface"] = g.NurbsSurface.from_points([[[-1, -1, 0], [0, -1, 1], [1, -1, 0]], [[-1, 1, 0], [0, 1, 1], [1, 1, 0]]], degree_u=2, degree_v=1)
    return cases


def build_app(port=8765):
    app = App(websocket_port=port)
    cases = specimens()
    state = {"active": None, "source_type": None, "guid": None, "callbacks": []}
    active = {}

    def manifest():
        return {"cases": list(cases), "backend": "Rhino" if find_spec("Rhino") is not None else "OCP"}

    def clear(workspace="main"):
        item = active.pop(workspace, None)
        if item is not None:
            app.get_workspace(workspace).remove_object(item)
        return {"cleared": True}

    def load(name: str, workspace: str = "main"):
        clear(workspace)
        # Fresh copies prevent transforms from one test contaminating another.
        item = cases[name].copy()
        view = app.get_workspace(workspace)
        view.world_axis = False
        view.camera_damping = False
        view.camera_position = g.Point(6, -9, 7)
        view.camera_target = g.Point(0, 0, 0)
        view.add_geometry(item)
        active[workspace] = item
        state.update(active=name, source_type=type(item).__name__, guid=str(item.guid))
        return dict(state)

    def transform(workspace: str = "main"):
        item = active[workspace]
        app.get_workspace(workspace).transform_geometry(item, g.Translation.from_vector([3, 0, 0]))
        return dict(state)

    def current():
        item = active.get("main")
        result = dict(state)
        if item is not None:
            if isinstance(item, g.Brep):
                result["center"] = list(item.centroid)
            elif hasattr(item, "frame"):
                result["center"] = list(item.frame.point)
        return result

    class Probe(Plugin):
        """Python half of the browser fixture's `e2e` plugin; records what its channel sends."""

        name = "e2e"

        @action("probe")
        def probe(self, data, workspace):
            state["callbacks"].append(data)

    app.plugins = [Probe()]
    app.add_route("/e2e/cases", manifest)
    app.add_route("/e2e/load/{name}", load, methods=("POST",))
    app.add_route("/e2e/clear", clear, methods=("POST",))
    app.add_route("/e2e/transform", transform, methods=("POST",))
    app.add_route("/e2e/state", current)
    return app


if __name__ == "__main__":
    build_app(int(os.environ.get("COMPAS_E2E_PORT", "8765"))).start()
