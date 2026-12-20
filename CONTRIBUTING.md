# Contributing to Strix

Thank you for your interest in contributing to Strix! This guide will help you get started with development and contributions.

## Local development

Use the fork at `github.com/asmnh/strix` and review updates from `downstream` separately. GitHub Actions is disabled. Builds, generated assets and verification stay local. Keep private model credentials, session state, images and build caches out of the checkout and public reports.

Use Python 3.12 or newer, uv and the committed lock. `make install` and `make dev-install` sync offline and allow only the local `strix-agent` package to build from source for editable installation. Cache the pinned Hatchling backend, its dependencies and the required platform wheels first. `make dev-install` also needs the development group. `make setup-dev` additionally installs Git hooks.

The npm and Go Make targets need prefilled caches. The recipes in `supply_chain/` separate network acquisition from offline compilation. Routine dependency promotion requires a 14-day release age and manual security review. Keep Vite development servers off shared networks. The runtime viewer uses static assets.

Read the [operator manual](docs/README.md#local-builds-and-updates) and [review](HARDENING-REVIEW.md) for the actual artifact requirements and known issues.

## 📚 Contributing Skills

Skills are specialized knowledge packages that enhance agent capabilities. See [strix/skills/README.md](strix/skills/README.md) for detailed guidelines.

### Quick Guide

1. **Choose the right category** (`/vulnerabilities`, `/frameworks`, `/technologies`, etc.)
2. **Create a** `.md` file with your skill content
3. **Include practical examples** - Working payloads, commands, or test cases
4. **Provide validation methods** - How to confirm findings and avoid false positives
5. **Submit via PR** with clear description

## 🔧 Contributing Code

### Pull Request Process

1. **Create an issue first** - Describe the problem or feature
2. **Fork and branch** - Work from the `main` branch
3. **Make your changes** - Follow existing code style
4. **Write/update tests** - Ensure coverage for new features
5. **Run quality checks** - `make check-all` should pass
6. **Submit PR** - Link to issue and provide context

### PR Guidelines

- **Clear description** - Explain what and why
- **Small, focused changes** - One feature/fix per PR
- **Include examples** - Show before/after behavior
- **Update documentation** - If adding features
- **Pass all checks** - Tests, linting, type checking

### Code Style

- Follow PEP 8 with 100-character line limit
- Use type hints for all functions
- Write docstrings for public methods
- Keep functions focused and small
- Use meaningful variable names

## 🐛 Reporting Issues

When reporting bugs, please include:

- Python version and OS
- Strix version
- LLMs being used
- Full error traceback
- Steps to reproduce
- Expected vs actual behavior

## 💡 Feature Requests

We welcome feature ideas! Please:

- Check existing issues first
- Describe the use case clearly
- Explain why it would benefit users
- Consider implementation approach
- Be open to discussion

## Package builds

The viewer source is under `strix/interface/viewer/frontend`. Commit reviewed changes to the corresponding `strix/interface/viewer/static` output. The checked-in app serves static files through Python.

An editable install skips the sidecar hook. Running the source TUI needs a local Go toolchain and modules. Platform wheels include the matching `strix/bin/strix-tui`. The hook either checks a prebuilt sidecar using `STRIX_TUI_SHA256` or compiles from local Go inputs offline. From the repository root, `docker buildx bake -f supply_chain/docker-bake.hcl` builds the UI, checks the viewer output and platform sidecar digest, packages the wheel and loads the controller and network images locally. The sandbox remains separate.

## Community

Use [fork issues](https://github.com/asmnh/strix/issues) for sanitized reports only. Contact the maintainer privately about sensitive findings.
