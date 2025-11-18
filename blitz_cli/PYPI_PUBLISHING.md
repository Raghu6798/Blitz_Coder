# Publishing BlitzCoder to PyPI

This guide will help you publish the BlitzCoder package to PyPI (Python Package Index).

## Prerequisites

1. **PyPI Account**: Create an account at [PyPI](https://pypi.org/account/register/)
2. **TestPyPI Account**: Create an account at [TestPyPI](https://test.pypi.org/account/register/)
3. **API Tokens**: Generate API tokens for both PyPI and TestPyPI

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
pip install --index-url https://test.pypi.org/simple/ blitzcoder
```

## Step 5: Publish to PyPI

```bash
# Upload to PyPI
python -m twine upload dist/*
```

## Step 6: Verify Installation

```bash
# Install from PyPI
pip install blitzcoder

# Test the CLI
blitzcoder --help
```

## Using the Build Script

For convenience, you can use the provided build script:

```bash
python build_and_publish.py
```

This script will:
1. Clean previous builds
2. Build the package
3. Check for issues
4. Guide you through uploading to TestPyPI or PyPI

## Package Information

- **Package Name**: `blitzcoder`
- **Version**: 1.0.16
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

