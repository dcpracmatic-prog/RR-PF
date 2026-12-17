# Contributing to RR-PF

Thank you for your interest in contributing to **RR-PF** (exact rational numbers and rational interval enclosures with formal Lean 4 correspondence).

## Code of Conduct

This project adheres to the [Contributor Covenant Code of Conduct](CODE_OF_CONDUCT.md). By participating, you are expected to uphold this code.

## How to Contribute

### Reporting Bugs

- Search existing [issues](https://github.com/dcpracmatic-prog/RR-PF/issues) before opening a new one.
- Provide a minimal reproducible example.
- Include the version of `rr-pf`, Python version, and operating system.
- Describe expected vs. actual behaviour.

### Suggesting Enhancements

- Open an issue describing the proposed change and its motivation.
- For substantial changes (new arithmetic operations, changes to the Lean model, API modifications), discuss the design first.

### Pull Requests

1. Fork the repository and create a feature branch from `main`.
2. Install the development dependencies:
   ```bash
   pip install -e ".[test]"
   ```
3. Make your changes.
4. Add or update tests. The test suite must pass:
   ```bash
   pytest -q
   ```
5. If you modify the Lean model or the correspondence cases, ensure the Lean build succeeds and the generated cases remain consistent:
   ```bash
   cd lean
   lake exe cache get
   lake build
   ```
6. Update documentation (`README.md`, `docs/`, `CHANGELOG.md`) when relevant.
7. Ensure the version constraints and release notes remain consistent if your change affects the public API.
8. Open a pull request against `main` with a clear description of the change and the related issue (if any).

### Style and Quality Expectations

- Follow existing code style and naming conventions.
- Prefer clarity and correctness over micro-optimisations (the library prioritises exactness).
- All new public functions should be covered by tests and, where applicable, documented in the correspondence matrix (`docs/CORRESPONDENCE.md`).
- Do not introduce floating-point comparisons that could mask exactness failures.

### Commit Messages

Use clear, descriptive commit messages. Reference issue numbers when applicable.

## Development Setup

```bash
git clone https://github.com/dcpracmatic-prog/RR-PF.git
cd RR-PF
pip install -e ".[test]"
pytest -q
```

For the formal side:

```bash
cd lean
lake exe cache get
lake build
```

## License

By contributing, you agree that your contributions will be licensed under the Apache License 2.0 (see [LICENSE](LICENSE)).

## Questions

Open an issue or contact the maintainer via the channels listed in the repository.
