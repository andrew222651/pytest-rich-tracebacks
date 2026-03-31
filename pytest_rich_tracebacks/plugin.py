from __future__ import annotations

import shutil
from typing import Any

import pytest
from rich_traceback_tweaks import get_formatted_traceback

OPTION_NAME = "rich_tracebacks"
FORMATTED_ATTR = "_rich_tracebacks_formatted"
FORMATTED_PROPERTY = "rich_tracebacks_formatted"
REPORTS_ATTR = "_rich_tracebacks_reports"
DEFAULT_WIDTH = 100
ACTIVE_CONFIG: pytest.Config | None = None
ORIGINAL_TBSTYLE_ATTR = "_rich_tracebacks_original_tbstyle"
TERMINAL_WIDTH_ATTR = "_rich_tracebacks_terminal_width"
BASE_PATH_ATTR = "_rich_tracebacks_base_path"


def _enabled(config: pytest.Config) -> bool:
    return bool(config.getoption(OPTION_NAME, default=False))


def _is_worker(config: pytest.Config) -> bool:
    return hasattr(config, "workerinput")


def _stored_reports(config: pytest.Config) -> list[Any]:
    reports = getattr(config, REPORTS_ATTR, None)
    if reports is None:
        reports = []
        setattr(config, REPORTS_ATTR, reports)
    return reports


def _terminal_width(config: pytest.Config) -> int:
    configured_width = getattr(config, TERMINAL_WIDTH_ATTR, None)
    if isinstance(configured_width, int) and configured_width > 0:
        return configured_width

    terminalreporter = config.pluginmanager.getplugin("terminalreporter")
    terminal_writer = getattr(terminalreporter, "_tw", None)

    for attr in ("fullwidth", "width"):
        value = getattr(terminal_writer, attr, None)
        if isinstance(value, int) and value > 0:
            return value

    return shutil.get_terminal_size(fallback=(DEFAULT_WIDTH, 24)).columns


def _base_path(config: pytest.Config) -> str:
    configured_base_path = getattr(config, BASE_PATH_ATTR, None)
    if isinstance(configured_base_path, str) and configured_base_path:
        return configured_base_path

    rootpath = getattr(config, "rootpath", None)
    if rootpath is not None:
        return str(rootpath)

    return str(config.invocation_params.dir)


def _report_label(report: Any) -> str:
    nodeid = getattr(report, "nodeid", "<unknown>")
    when = getattr(report, "when", "")
    return f"{nodeid} [{when}]" if when and when != "call" else nodeid


def _set_formatted_report(report: Any, formatted: str) -> None:
    setattr(report, FORMATTED_ATTR, formatted)

    user_properties = getattr(report, "user_properties", None)
    if isinstance(user_properties, list):
        user_properties[:] = [
            (name, value)
            for name, value in user_properties
            if name != FORMATTED_PROPERTY
        ]
        user_properties.append((FORMATTED_PROPERTY, formatted))


def _get_formatted_report(report: Any) -> str | None:
    formatted = getattr(report, FORMATTED_ATTR, None)
    if isinstance(formatted, str):
        return formatted

    user_properties = getattr(report, "user_properties", None)
    if isinstance(user_properties, list):
        for name, value in user_properties:
            if name == FORMATTED_PROPERTY and isinstance(value, str):
                return value

    return None


def _write_original_longrepr(terminalreporter: Any, report: Any) -> None:
    longrepr = getattr(report, "longrepr", None)
    if longrepr is None:
        return

    if isinstance(longrepr, str):
        terminalreporter.write(longrepr)
        if not longrepr.endswith("\n"):
            terminalreporter.write("\n")
        return

    toterminal = getattr(longrepr, "toterminal", None)
    if callable(toterminal):
        toterminal(terminalreporter._tw)
        return

    terminalreporter.line(str(longrepr))


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("rich-tracebacks")
    group.addoption(
        "--rich-tracebacks",
        action="store_true",
        dest=OPTION_NAME,
        default=False,
        help="Format failed pytest tracebacks with rich-traceback-tweaks and print them at the end.",
    )


def pytest_configure(config: pytest.Config) -> None:
    global ACTIVE_CONFIG

    if not _enabled(config):
        return

    ACTIVE_CONFIG = config
    _stored_reports(config)
    setattr(config, ORIGINAL_TBSTYLE_ATTR, config.option.tbstyle)
    config.option.tbstyle = "no"
    setattr(config, TERMINAL_WIDTH_ATTR, _terminal_width(config))
    setattr(config, BASE_PATH_ATTR, _base_path(config))


@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node: Any) -> None:
    config = node.config
    if not _enabled(config):
        return

    node.workerinput[TERMINAL_WIDTH_ATTR] = _terminal_width(config)
    node.workerinput[BASE_PATH_ATTR] = _base_path(config)


def pytest_sessionstart(session: pytest.Session) -> None:
    config = session.config
    workerinput = getattr(config, "workerinput", None)

    if not workerinput or not _enabled(config):
        return

    setattr(config, TERMINAL_WIDTH_ATTR, workerinput.get(TERMINAL_WIDTH_ATTR, DEFAULT_WIDTH))
    setattr(config, BASE_PATH_ATTR, workerinput.get(BASE_PATH_ATTR, str(config.invocation_params.dir)))


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[Any]) -> Any:
    outcome = yield
    report = outcome.get_result()

    if not _enabled(item.config):
        return

    if report.failed:
        if call.excinfo is not None:
            _set_formatted_report(
                report,
                get_formatted_traceback(
                    call.excinfo.type,
                    call.excinfo.value,
                    call.excinfo.tb,
                    width=_terminal_width(item.config),
                    show_locals=True,
                    base_path=_base_path(item.config),
                ),
            )


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    config = ACTIVE_CONFIG
    if config is None or not _enabled(config) or not report.failed:
        return

    _stored_reports(config).append(report)


def pytest_collectreport(report: pytest.CollectReport) -> None:
    config = ACTIVE_CONFIG
    if config is None or not _enabled(config) or not report.failed:
        return

    _stored_reports(config).append(report)

@pytest.hookimpl(trylast=True)
def pytest_unconfigure(config: pytest.Config) -> None:
    global ACTIVE_CONFIG

    if not _enabled(config):
        return

    terminalreporter = config.pluginmanager.getplugin("terminalreporter")
    reports = list(_stored_reports(config))
    ACTIVE_CONFIG = None
    original_tbstyle = getattr(config, ORIGINAL_TBSTYLE_ATTR, None)
    if original_tbstyle is not None:
        config.option.tbstyle = original_tbstyle

    if _is_worker(config):
        return

    if terminalreporter is None or not reports:
        return

    terminalreporter.ensure_newline()
    terminalreporter.section("FAILURES", sep="=", red=True, bold=True)

    for report in reports:
        terminalreporter.line("")
        terminalreporter.line(f"___ {_report_label(report)} ___", red=True, bold=True)

        formatted = _get_formatted_report(report)
        if isinstance(formatted, str):
            terminalreporter.write(formatted)
            if not formatted.endswith("\n"):
                terminalreporter.write("\n")
        else:
            _write_original_longrepr(terminalreporter, report)
