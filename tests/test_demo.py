from rich.console import Console


def trigger_rich_failure() -> None:
    Console().print("x", style="not-a-style[")


def test_local_failure() -> None:
    values = [1, 2, 3]
    assert sum(values) == 999


def test_chained_third_party_failure() -> None:
    try:
        trigger_rich_failure()
    except Exception as exc:
        raise RuntimeError("application wrapper failed") from exc
