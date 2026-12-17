import pytest
from compas import geometry as g
from compas.datastructures import Mesh
from compas_pb import pb_dump_bts
from compas_pb import pb_load_bts

from compas_threejs.viewer.workspace import _display_geometry


@pytest.mark.parametrize(
    "item",
    [
        g.Ellipse(2, 1),
        g.Bezier([[0, 0, 0], [1, 1, 0], [2, 0, 0]]),
        g.Hyperbola(2, 1),
        g.Parabola(1),
        g.LineCurve([0, 0, 0], [1, 0, 0]),
        g.PlanarRegion([[0, 0, 0], [1, 0, 0], [0, 1, 0]]),
        g.PolygonalSurface([[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 1, 2]]),
        g.PlanarSurface(),
        g.SphericalSurface(1),
        g.CylindricalSurface(1),
        g.ConicalSurface(1, 2),
        g.ToroidalSurface(2, 1),
    ],
)
def test_new_geometry_has_renderable_wire_representation(item):
    before = item.__data__
    display = _display_geometry(item)
    restored = pb_load_bts(pb_dump_bts(display))
    assert isinstance(restored, (Mesh, g.Polyline))
    assert restored.guid == item.guid
    assert restored.name == item.name
    assert item.__data__ == before


@pytest.mark.parametrize("external", [False, True], ids=["core", "external"])
def test_brep_update_retains_render_identity_and_removes_latest_mesh(external):
    pytest.importorskip("OCP")
    from compas_brep import Brep

    from compas_threejs.viewer.app import App

    app = App()
    item = (Brep if external else g.Brep).from_box(g.Box(2))
    app.main.add_geometry(item)
    initial = pb_load_bts(app.outbox._queue[-1][0])
    app.main.transform_geometry(item, g.Translation.from_vector([3, 0, 0]))
    updated = pb_load_bts(app.outbox._queue[-1][0])
    assert updated.guid == initial.guid
    assert min(x for x, y, z in updated.vertices_attributes("xyz")) == pytest.approx(min(x for x, y, z in initial.vertices_attributes("xyz")) + 3)
    assert app.inbox.geometry_registry[str(initial.guid)] is item
    assert app.inbox.brep_viewmesh_registry[("main", item.guid)].guid == initial.guid
    app.outbox._queue.clear()
    app.main.remove_object(item)
    command = pb_load_bts(app.outbox._queue[0][0])
    assert command["guid"] == str(initial.guid)


def test_gaussian_splats_are_sent_as_spz():
    import numpy as np

    from compas_threejs.viewer.app import App

    rng = np.random.default_rng(7)
    rotations = rng.normal(size=(20, 4))
    rotations /= np.linalg.norm(rotations, axis=1, keepdims=True)
    splats = g.GaussianSplats(rng.uniform(-1, 1, (20, 3)), rng.uniform(0.01, 0.1, (20, 3)), rotations, rng.uniform(0, 1, 20), rng.uniform(-0.5, 0.5, (20, 4, 3)), name="scan")
    app = App()
    guid = app.main.add_geometry(splats)
    sent = pb_load_bts(app.outbox._queue[-1][0])
    assert isinstance(sent, g.GaussianSplats)
    assert str(sent.guid) == guid
    assert sent.name == "scan"
    assert len(sent) == 20 and sent.degree == 1
    assert app.inbox.geometry_registry[guid] is splats
