# Publishing BlitzCoder to PyPI

This guide will help you publish the BlitzCoder package to PyPI (Python Package Index).

## Prerequisites

1. **PyPI Account**: Create an account at [PyPI](https://pypi.org/account/register/)
2. **TestPyPI Account**: Create an account at [TestPyPI](https://test.pypi.org/account/register/)
3. **API Tokens**: Needed only if using the manual upload instructions below; the automated workflow uses Trusted Publishing.

## Automated publishing with GitHub Actions (recommended)

The `Release to PyPI` workflow increments the patch version from the higher of the current package version and the highest stable version tag, commits the updated metadata, creates a `v*` tag, and dispatches the release checks. It publishes only after lint, tests, build, and security checks pass. Publishing uses PyPI Trusted Publishing (OIDC), so no PyPI API token needs to be stored in GitHub.

### Configure PyPI Trusted Publishing

In PyPI's **Publishing** settings (or **Your projects → Publishing → Add a new pending publisher** for a brand-new package), add a GitHub Actions publisher with:

- **PyPI Project Name:** `blitzcoder-ai`
- **Owner:** `Raghu6798`
- **Repository:** `Blitz_Coder`
- **Workflow:** `release.yml`
- **Environment:** `pypi`

### Release a version

1. Commit and push the release workflow and CI workflow changes to `main`.
2. In GitHub, open **Actions → Release to PyPI → Run workflow**, select `main`, and run it.
3. The workflow increments the patch version, commits and pushes the version files and tag, then starts the release checks on that tag. Follow the second run in **Actions**; it publishes if all checks pass.

The workflow requires permission to push a release commit and tag to `main`. Existing branch protection rules must allow the GitHub Actions token to do this.

## Step 1: Install Required Tools

```bash
pip install build twine
```

## Step 2: Configure PyPI Credentials

### Option A: Using .pypirc file (Recommended)

1. Copy the template:
```bash
cp .pypirc.template .pypirc
```

2. Edit `.pypirc` and add your credentials:
```ini
[distutils]
index-servers =
    pypi
    testpypi

[pypi]
repository = https://upload.pypi.org/legacy/
username = __token__
password = pypi-your-api-token-here

[testpypi]
repository = https://test.pypi.org/legacy/
username = __token__
password = pypi-your-test-api-token-here
```

### Option B: Environment Variables

```bash
export TWINE_USERNAME=__token__
export TWINE_PASSWORD=pypi-your-api-token-here
```

## Step 3: Build the Package

```bash
# Clean previous builds
rm -rf build/ dist/ *.egg-info/

# Build the package
python -m build
```

## Step 4: Test on TestPyPI (Recommended)

```bash
# Upload to TestPyPI
python -m twine upload --repository testpypi dist/*

# Test installation from TestPyPI
pip install --index-url https://test.pypi.org/simple/ blitzcoder-ai
```

## Step 5: Publish to PyPI

```bash
# Upload to PyPI
python -m twine upload dist/*
```

## Step 6: Verify Installation

```bash
# Install from PyPI
pip install blitzcoder-ai

# Test the CLI
blitzcoder --help
```

## Package Information

- **Package Name**: `blitzcoder-ai`
- **Version**: Automatically incremented from the current package version or latest stable version tag
- **Description**: AI-Powered Development Assistant
- **Author**: BlitzCoder Team
- **License**: MIT
- **Homepage**: https://github.com/Raghu6798/Blitz_Coder

## Troubleshooting

### Common Issues

1. **Package name already exists**: Change the package name in `setup.py` and `pyproject.toml`
2. **Version already exists**: Increment the version number
3. **Authentication failed**: Check your API tokens
4. **Build errors**: Ensure all dependencies are listed in `install_requires`

### Version Management

To release a new version:

1. Update version in:
   - `setup.py`
   - `pyproject.toml`
   - `src/blitzcoder/__init__.py`

2. Build and publish:
```bash
python build_and_publish.py
```

## Security Notes

- Never commit `.pypirc` with real credentials
- Use API tokens instead of passwords
- Keep your API tokens secure
- Consider using GitHub Actions for automated publishing

## Links

- [PyPI](https://pypi.org/)
- [TestPyPI](https://test.pypi.org/)
- [Python Packaging User Guide](https://packaging.python.org/)
- [Twine Documentation](https://twine.readthedocs.io/) 

