# Contributing

Contributions are welcome, especially test reports from owners of other Ninja
Woodfire models. See [TESTING.md](TESTING.md) for how to test a release on a
real grill.

## Commit style

Use small, focused commits with clear messages:

```text
feat(control): add probe target
fix(advert): handle short payload
test(control): cover stop while idle
docs: update README
```

## Development workflow

1. Read [ARCHITECTURE.md](ARCHITECTURE.md) for how the pieces fit together.
2. Add or update tests in `tests/` for every behaviour change, and run
   `pytest tests/ -v`.
3. Keep Bluetooth transport separate from decoding, and keep decoding
   deterministic and easy to test.
4. Never commit personal identifiers: device MAC addresses, Bluetooth names
   that contain them, serial numbers, account data or home network details.
   Use `AA:BB:CC:DD:EE:FF` in examples and tests.

## Code expectations

- Prefer Home Assistant's helper APIs and integration patterns.
- Validate every value before it is sent to the grill.
- Add comments only where they explain non-obvious grill behaviour.
