# Contributing to COMPAS ThreeJS

We welcome contributions to COMPAS ThreeJS! Whether you're reporting bugs, suggesting features, or submitting code, your help is appreciated.

## Getting Started

1. **Fork the repository** on GitHub
2. **Clone your fork** locally:
   ```bash
   git clone https://github.com/YOUR_USERNAME/compas_threejs.git
   cd compas_threejs
   ```
3. **Create a new branch** for your work:
   ```bash
   git checkout -b feature/your-feature-name
   ```

## Development Setup

### Prerequisites

- Python 3.9 or higher
- Node.js 22.12+ (for frontend development)

### Python Setup

Install the package in development mode with dev dependencies:

```bash
pip install -e ".[dev]"
```

### Frontend Setup

The frontend is maintained in the separate `compas_threejs_ts` repository.
Clone it next to this repository and install its dependencies:

```bash
cd ..
git clone https://github.com/compas-dev/compas_threejs_ts.git
cd compas_threejs_ts
npm ci
```

## Making Changes

### Code Style

- Follow [PEP 8](https://www.python.org/dev/peps/pep-0008/) for Python code
- Use type hints where possible
- Write clear, descriptive commit messages

### Documentation

- Update docstrings for any public methods or classes using NumPy docstring style
- Update relevant documentation files in the `docs/` directory
- Add entries to the `CHANGELOG.md` under the "Unreleased" section

### Testing

Before submitting a pull request, run the formatter, linter, and tests:

```bash
invoke format
invoke lint
invoke test
```

### Frontend Changes

If you modify the sibling `compas_threejs_ts` repository:

1. Test your changes locally:
   ```bash
   cd ../compas_threejs_ts
   npm test
   npm run lint
   npm run dev
   ```
2. Build and sync the production assets from this Python repository:
   ```bash
   cd ../compas_threejs
   invoke sync-frontend
   ```
3. Commit and release the TypeScript source in its own repository. The build
   `invoke sync-frontend` copied in is only for local testing here -- it is **not**
   committed to this repository (see [The Built Frontend](#the-built-frontend)).
4. Once `compas_threejs_ts` has a new tagged release, bump
   [`FRONTEND_VERSION`](FRONTEND_VERSION) in this repository to that version, verify
   with `invoke pre-build`, and commit the bump as its own reviewable PR.

## The Built Frontend

- **Backend (this repo)**: `compas_threejs` - Python package with FastAPI server
- **Frontend (separate repo)**: `compas_threejs_ts` - Vue.js + Three.js viewer application

The built frontend (`src/compas_threejs/viewer/frontend/`) is **not** committed to this
repo. It's generated on demand by one of two invoke tasks, and it's `.gitignore`d.
That means a fresh clone has no working viewer until you run one of them once.

### Two ways to get a built frontend

#### `invoke pre-build` — reproduces a release build

`npm install`s `@compas-dev/compas-threejs-ts` at the version recorded in
[`FRONTEND_VERSION`](FRONTEND_VERSION) into a throwaway prefix, and copies the
prebuilt `dist/` out of `node_modules/` into `src/compas_threejs/viewer/frontend/`.
This is exactly what the release pipeline runs (see "Releasing" below), so it's the
way to reproduce locally what a `pip install compas_threejs` will actually ship. No
sibling checkout or build step needed — npm resolves and installs the published
package, which already ships a prebuilt `dist/`.

```bash
invoke pre-build
```

Use this when you just want a working viewer, or when verifying a `FRONTEND_VERSION`
bump before committing it.

#### `invoke sync-frontend` — fast loop against a local frontend checkout

Builds whatever is currently checked out in a sibling `../compas_threejs_ts` directory
and copies its `dist/` in. Ignores `FRONTEND_VERSION` entirely — it always reflects
your local working tree, including uncommitted changes.

```bash
cd ../compas_threejs_ts
npm run dev   # iterate here first if you like
cd ../compas_threejs
invoke sync-frontend
python examples/your_example.py   # test the integration
```

Use this while actively developing `compas_threejs_ts` itself.

Both tasks need Node.js/npm available on `PATH` (see `compas_threejs_ts`'s
`package.json` `engines` field for the minimum version). `sync-frontend` additionally
expects the Python and TypeScript repositories to be sibling directories; `pre-build`
does not — it installs the published package instead.

### Picking up a new compas_threejs_ts release

1. Finish and release the change in `compas_threejs_ts` (tagged `vX.Y.Z`, published to npm).
2. In `compas_threejs`, edit [`FRONTEND_VERSION`](FRONTEND_VERSION) to `X.Y.Z`.
3. Run `invoke pre-build` and test (`pytest`, `python examples/your_example.py`).
4. Commit the `FRONTEND_VERSION` bump. Do **not** commit the generated
   `src/compas_threejs/viewer/frontend/` directory — it's gitignored on purpose.

Pinning the version this way (rather than always building whatever is newest) is
deliberate: `compas_threejs_ts` and this package share a wire-format contract via
`compas-pb`/`compas-pb-ts`, and an unreviewed frontend bump could silently break that
contract. Bumping `FRONTEND_VERSION` is a normal, reviewable PR.

### Troubleshooting

#### "npm was not found on PATH"

Install Node.js (matching `compas_threejs_ts`'s `engines.node` requirement) and make
sure `npm` is on `PATH`.

#### `invoke pre-build` fails to install

Check that `FRONTEND_VERSION` names a version that's actually published to npm as
`@compas-dev/compas-threejs-ts` (versions are `X.Y.Z`, e.g. `1.2.0`, matching that
package's `package.json`).

#### "PlaneHelpers" import warnings during build

These are non-fatal warnings from Three.js imports. The build will still succeed.

#### Large bundle size warning

Consider code-splitting in the frontend if the bundle grows too large. See:
https://rollupjs.org/configuration-options/#output-manualchunks

## Releasing (maintainers)

Start from a clean, up-to-date `main` branch with all changes listed under
`Unreleased` in `CHANGELOG.md`, then run:

```bash
invoke pre-build
invoke release --release-type=minor
```

Use `major`, `minor`, or `patch` as appropriate. The task updates the package
version and changelog, commits and tags the release, builds the distributions,
prepares the next `Unreleased` section, and asks before pushing. Pushing the tag
triggers the Trusted Publishing workflow.

`invoke pre-build` npm-installs the `compas_threejs_ts` release pinned in
[`FRONTEND_VERSION`](FRONTEND_VERSION) and vendors its build into
`src/compas_threejs/viewer/frontend/` so the distributions built by `invoke release`
bundle it -- `invoke release` does not do this on its own. The automated GitHub
Actions release pipeline runs the equivalent step itself, so this manual step is only
needed for local releases.

## Submitting Changes

1. **Push your branch** to your fork:
   ```bash
   git push origin feature/your-feature-name
   ```
2. **Open a Pull Request** on GitHub with a clear title and description:
   - Reference any related issues (e.g., "Fixes #123")
   - Describe the changes and why they're needed
   - List any breaking changes

3. **Respond to feedback** and make requested changes

## Reporting Issues

When reporting bugs or suggesting features:

- **Use descriptive titles** that summarize the issue
- **Provide detailed descriptions** including:
  - Steps to reproduce (for bugs)
  - Expected vs. actual behavior
  - Python and package versions
  - Operating system
- **Include code samples** or screenshots if relevant

## Code of Conduct

Please be respectful and constructive in all interactions. We aim to maintain a welcoming community.

## Questions?

If you have questions about contributing, feel free to open an issue or start a discussion on GitHub.

Thank you for contributing to COMPAS ThreeJS! 🎉
