# pytest-rich-tracebacks

`pytest-rich-tracebacks` is an opt-in pytest plugin that:

- formats failed test tracebacks with `rich_traceback_tweaks`
  - standard library and third-party frames are omitted
  - files have clickable URIs
- uses the active terminal width
- suppresses pytest's built-in failure sections
- prints a single `FAILURES` section at the very end of the report


## Enable

The plugin is installed automatically through pytest's `pytest11` entry point,
but it does nothing unless you pass:

```bash
pytest --rich-tracebacks
```

## Notes

- test call failures and setup / teardown errors are reformatted
- collection errors are still shown at the end, but fall back to pytest's
  original long representation because this plugin does not have `excinfo`
  for them

