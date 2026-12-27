# Contributing

Contributions are welcome: bug reports, test reports from owners of other
Ninja Woodfire models, and code. See [TESTING.md](TESTING.md) for how to test a
release on a real grill.

## Reporting a problem

Open an issue with the **Bug report** template and include:

- grill model, Home Assistant version and integration version;
- the Bluetooth adapter (built-in, USB dongle or ESPHome Bluetooth proxy) and
  whether it uses active scanning;
- what you did, what you expected and what happened;
- the diagnostics file: **Settings → Devices & services → Ninja Woodfire →
  ⋮ → Download diagnostics**. Up to version 0.10.0 the grill's address can
  still be in it, under `issues` near the end: replace it first;
- a debug log of the problem (see below).

**Never paste your grill's Bluetooth/MAC address, serial number, Bluetooth name
(`NCEU…`) or account details.** Replace them with `AA:BB:CC:DD:EE:FF`.

### Debug logging

Turn on debug logging under **Settings → Devices & services → Ninja Woodfire →
Enable debug logging**, reproduce the problem, then select **Disable debug
logging** to download the log. Or add this to `configuration.yaml` and restart:

```yaml
logger:
  logs:
    custom_components.ninja_woodfire: debug
```

## Testing another model

Owners of other Ninja Woodfire models can run the manual tests in
[TESTING.md](TESTING.md) and share the results with the **Test report**
issue template. Results are useful even when only part of the plan works.

## Development setup

Requirements: Python 3.13 or newer. The tests run a real Home Assistant with a
simulated grill, using Home Assistant's test harness for custom integrations.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install pytest-homeassistant-custom-component pycryptodome
# plus the requirements of Home Assistant's bluetooth integration;
# .github/workflows/validate.yml shows how CI collects and installs them
pytest tests/ -v
node --test tests/card.test.js   # the dashboard card; needs Node.js, no packages
```

See [TESTING.md](TESTING.md#2-automated-tests) for what the tests cover.

Read [ARCHITECTURE.md](ARCHITECTURE.md) for how the pieces fit together.

## Pull requests

1. Keep changes small and focused; one topic per pull request.
2. Add or update tests in `tests/` for every behaviour change.
3. Update [README.md](README.md), [TESTING.md](TESTING.md) and
   [CHANGELOG.md](CHANGELOG.md) (in an *Unreleased* section at the top; add
   it if it is not there) when behaviour changes.
4. The **Validate** workflow runs the tests on every pull request; it must pass.
5. Never commit personal identifiers: device MAC addresses, Bluetooth names
   that contain them, serial numbers, account data or home network details.
   Use `AA:BB:CC:DD:EE:FF` in examples and tests.
6. Do not commit raw Bluetooth captures or proprietary vendor files.

### Commit style

```text
feat(control): add probe target
fix(advert): handle short payload
test(control): cover stop while idle
docs: update README
```

## Code expectations

- Prefer Home Assistant's helper APIs and integration patterns.
- Keep Bluetooth transport separate from decoding, and keep decoding
  deterministic and easy to test.
- Validate every value before it is sent to the grill.
- Add comments only where they explain non-obvious grill behaviour.

## Blueprints

The notification blueprint lives in
`blueprints/automation/ninja_woodfire/grill_notifications.yaml`. The blueprint
finds the grill's entities by device class and name, so keep entity names and
device classes stable or update the blueprint with them.
`tests/test_blueprints.py` validates it against Home Assistant's blueprint
schema, and `tests/test_blueprint_automations.py` runs it as real automations
on a simulated grill. Keep the input names stable, so users can re-import a new
version without recreating their automations.
