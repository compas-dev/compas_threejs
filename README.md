# COMPAS ThreeJS

<p align="center">
    <a href="https://pypi.org/project/compas-threejs/"><img src="https://img.shields.io/pypi/v/compas_threejs.svg" alt="PyPI version"></a>
    <a href="https://pypi.org/project/compas-threejs/"><img src="https://img.shields.io/pypi/pyversions/compas_threejs.svg" alt="Python versions"></a>
    <a href="https://github.com/compas-dev/compas_threejs/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License MIT"></a>
    <a href="https://github.com/compas-dev/compas_threejs/actions"><img src="https://github.com/compas-dev/compas_threejs/actions/workflows/build.yml/badge.svg" alt="Build Status"></a>
    <a href="https://compas.dev/compas_threejs"><img src="https://img.shields.io/badge/docs-latest-brightgreen.svg" alt="Documentation"></a>
    <a href="https://compas.dev/mission-control/#compas_threejs"><img src="https://compas.dev/badge.svg" alt="Made with COMPAS"></a>
</p>

`compas_threejs` is a browser-based 3D viewer for COMPAS geometry. The Python
package serves a bundled Three.js frontend and exchanges geometry, scene, and
interaction messages through COMPAS Protobuf and WebSockets.

## Installation

```bash
pip install compas_threejs
```

## Quick start

```python
from compas.geometry import Box
from compas_threejs.viewer import App

viewer = App()
viewer.add_geometry(Box(2, 3, 1))
viewer.start(show=True)
```

The viewer runs until interrupted with `Ctrl+C`.

## Related projects

- [TypeScript viewer](https://github.com/compas-dev/compas_threejs_ts)
- [COMPAS](https://github.com/compas-dev/compas)
- [COMPAS Protobuf](https://github.com/compas-dev/compas_pb)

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
