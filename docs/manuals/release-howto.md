# Creating a New Release

## Checklist

Before starting a release, make sure:

- All intended changes are committed and pushed
- The test suite passes: `make check`
- You have Docker installed and running (required for package builds)
- You are on the `main` branch with a clean working tree

## Step 1 — Bump the version
The version number is read from `pyproject.toml` by the build scripts, but
the Debian and RPM metadata are **not** generated from it. Update all of
these files by hand:

| File | What to change |
|------|----------------|
| `pyproject.toml` | `version = "1.6.0"` under `[project]` |
| `packaging/debian/changelog` | Add a new top entry `linxpad (1.6.0) unstable; urgency=medium` |
| `packaging/specs/linxpad.spec` | `Version:` line, and a new top entry in `%changelog` |
| `packaging/release-note.md` | Release notes and compare link |

`make release` runs `packaging/scripts/check-version.sh` and fails if the
versions in `pyproject.toml`, `debian/changelog`, the spec `Version:` line
and the top spec `%changelog` entry do not match.

Then commit:

```bash
git add pyproject.toml packaging/debian/changelog packaging/specs/linxpad.spec packaging/release-note.md
git commit -m "chore: bump version to 1.6.0"
git push origin main
```

## Step 2 — Build all packages

### Option A — Automated (CI / non-interactive)

```bash
make release
```

This runs `packaging/scripts/release.sh`, which:

1. Runs `ruff`, `black`, and `pytest` as pre-flight checks
2. Verifies the working tree is clean
3. Verifies the version matches in `pyproject.toml`, `debian/changelog` and `linxpad.spec`
4. Builds every package type for every version in `distro-versions.conf`
5. Runs the full package installation test suite
6. Prints a summary of all outputs

The script exits non-zero on any failure, making it safe to use in CI pipelines.

### Option B — Interactive (local, selective)

```bash
make packages
```

Use the interactive menu to build only the package types and versions you need. This path does not run the version consistency check, so verify the files from Step 1 yourself.

## Step 3 — Test packages

If you used `make release`, testing ran automatically. To run tests separately:

```bash
make test-packages
```

Or interactively to select specific distros:

```bash
make test-package
```

All built packages must pass before publishing. See [packaging-and-testing.md](packaging-and-testing.md) for details on what each test verifies.

## Step 4 — Tag the release
Tag only after all packages are built and tested, so a failed build does not
leave a pushed tag that must be moved. Nothing in CI reacts to tags; the
tag is only used when drafting the GitHub release in Step 5.

```bash
git tag -a v1.6.0 -m "Release v1.6.0"
git push origin v1.6.0
```

## Step 5 — Publish the release on GitHub

1. Go to [github.com/apapamarkou/linxpad/releases](https://github.com/apapamarkou/linxpad/releases)
2. Click **Draft a new release**
3. Select the tag you created in Step 4
4. Set the release title to `v1.6.0`
5. Write release notes (features, fixes, breaking changes)
6. Upload all files from `packaging/output/`:
   - `linxpad-1.6.0-linux.tar.gz` (binary tarball)
   - `linxpad-1.6.0.tar.gz` (source tarball)
   - `linxpad-1.6.0-1.fc43.noarch.rpm`
   - `linxpad-1.6.0-1.fc44.noarch.rpm`
   - `linxpad-1.6.0-1.opensusetumbleweed.noarch.rpm`
   - `linxpad_1.6.0_all~24.04.deb`
   - `linxpad_1.6.0_all~26.04.deb`
   - `linxpad_1.6.0_all~13.deb`
   - `packaging/output/arch/linxpad-1.6.0-1-any.pkg.tar.zst`
   - `LinxPad-1.6.0-x86_64.AppImage`
7. Click **Publish release**

## Adding new target distro versions

To add a new distro version to future releases, edit `packaging/distro-versions.conf`:

```ini
fedora-versions=44,43,42
ubuntu-versions=25.04,24.04,22.04
```

Each comma-separated value will produce a separate package build and test run. No other files need to change.

## Troubleshooting

**Pre-flight lint fails** — run `make format` to auto-fix style issues, then re-commit.

**A package build fails with exit code 2** — Docker is not available or the image could not be pulled. Check your Docker daemon and network connectivity.

**A package test fails** — run the individual test script directly (see [packaging-and-testing.md](packaging-and-testing.md)) to see the full container output. Common causes are missing dependencies in the base image or a changed package name in the distro's repositories.

**Working tree is not clean** — `release.sh` refuses to proceed if there are uncommitted changes. Commit or stash everything before running `make release`.

