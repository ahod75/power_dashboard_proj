import argparse
from dataclasses import FrozenInstanceError
from datetime import date, datetime

import pytest

import src.main as main_module
from src.main import (
    DEFAULT_TZ,
    IngestionConfig,
    Source,
    get_default_dates,
    main,
    parse_args,
    run_ingestion,
    valid_date,
)


@pytest.fixture
def config() -> IngestionConfig:
    return IngestionConfig(
        source=Source.ELEXON,
        start_date=date(2026, 12, 20),
        end_date=date(2026, 12, 21),
    )


# --- valid_date ---


@pytest.mark.parametrize(
    "value",
    [
        "2026-12-29",
        "2024-02-29",  # leap day
        "2026-03-29",  # spring clock change day
        "2026-10-25",  # autumn clock change day
    ],
)
def test_valid_date_accepts_iso_date(value: str) -> None:
    assert valid_date(value) == date.fromisoformat(value)


@pytest.mark.parametrize(
    "value",
    [
        "",
        "not-a-date",
        "29-12-2026",
        "2026-02-30",
        "2026-12-29T23:00:00Z",  # datetime, not a settlement date
    ],
)
def test_valid_date_rejects_invalid_dates(value: str) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        valid_date(value)


# --- get_default_dates ---


def test_get_default_dates_uses_london_calendar_date(monkeypatch: pytest.MonkeyPatch) -> None:
    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz: object = None) -> datetime:
            assert tz == DEFAULT_TZ
            # 00:30 BST on 30 March 2026 is still 29 March in UTC
            return datetime(2026, 3, 30, 0, 30, tzinfo=DEFAULT_TZ)

    monkeypatch.setattr(main_module, "datetime", FixedDatetime)

    start_date, end_date = get_default_dates()

    assert start_date == date(2026, 3, 28)
    assert end_date == date(2026, 3, 30)


# --- parse_args ---


@pytest.mark.parametrize(
    ("raw_source", "expected_source"),
    [
        ("elexon", Source.ELEXON),
        ("open-meteo", Source.OPEN_METEO),
    ],
)
def test_parse_args_parses_source_and_dates(
    raw_source: str, expected_source: Source
) -> None:
    args = parse_args(
        [raw_source, "--start-date", "2026-12-20", "--end-date", "2026-12-21"]
    )

    assert args.source is expected_source
    assert args.start_date == date(2026, 12, 20)
    assert args.end_date == date(2026, 12, 21)


def test_parse_args_leaves_dates_unset_when_not_provided() -> None:
    args = parse_args(["elexon"])

    assert args.source is Source.ELEXON
    assert args.start_date is None
    assert args.end_date is None


@pytest.mark.parametrize(
    "argv",
    [
        [],  # missing source
        ["unknown-source"],
        ["elexon", "--start-date", "not-a-date"],
        ["elexon", "--end-date", "2026-12-29T23:00:00Z"],
    ],
)
def test_parse_args_exits_on_invalid_input(argv: list[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        parse_args(argv)

    assert exc_info.value.code == 2


# --- IngestionConfig ---


def test_ingestion_config_is_frozen(config: IngestionConfig) -> None:
    with pytest.raises(FrozenInstanceError):
        config.start_date = date(2026, 12, 22)


# --- run_ingestion ---


@pytest.mark.parametrize("source", list(Source))
def test_run_ingestion_dispatches_config_to_matching_handler(
    monkeypatch: pytest.MonkeyPatch, source: Source
) -> None:
    received: list[IngestionConfig] = []

    def fake_handler(received_config: IngestionConfig) -> None:
        received.append(received_config)

    monkeypatch.setitem(main_module.SOURCES, source, fake_handler)
    test_config = IngestionConfig(
        source=source,
        start_date=date(2026, 12, 20),
        end_date=date(2026, 12, 21),
    )

    result = run_ingestion(test_config)

    assert result is None
    assert received == [test_config]


def test_run_ingestion_propagates_handler_exceptions(
    monkeypatch: pytest.MonkeyPatch, config: IngestionConfig
) -> None:
    def failing_handler(_: IngestionConfig) -> None:
        raise RuntimeError("handler failed")

    monkeypatch.setitem(main_module.SOURCES, Source.ELEXON, failing_handler)

    with pytest.raises(RuntimeError, match="handler failed"):
        run_ingestion(config)


# --- main ---


def test_main_passes_cli_dates_and_source_to_handler(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    received: list[IngestionConfig] = []

    def fake_handler(config: IngestionConfig) -> None:
        received.append(config)

    monkeypatch.setitem(main_module.SOURCES, Source.OPEN_METEO, fake_handler)

    exit_code = main(
        [
            "open-meteo",
            "--start-date",
            "2026-12-20",
            "--end-date",
            "2026-12-21",
        ]
    )

    assert exit_code == 0
    assert received == [
        IngestionConfig(
            source=Source.OPEN_METEO,
            start_date=date(2026, 12, 20),
            end_date=date(2026, 12, 21),
        )
    ]


def test_main_uses_default_dates_when_cli_dates_omitted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    received: list[IngestionConfig] = []

    def fake_handler(config: IngestionConfig) -> None:
        received.append(config)

    monkeypatch.setitem(main_module.SOURCES, Source.ELEXON, fake_handler)
    monkeypatch.setattr(
        main_module,
        "get_default_dates",
        lambda: (date(2026, 12, 27), date(2026, 12, 29)),
    )

    exit_code = main(["elexon"])

    assert exit_code == 0
    assert received == [
        IngestionConfig(
            source=Source.ELEXON,
            start_date=date(2026, 12, 27),
            end_date=date(2026, 12, 29),
        )
    ]


def test_main_cli_overrides_only_the_date_provided(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    received: list[IngestionConfig] = []

    def fake_handler(config: IngestionConfig) -> None:
        received.append(config)

    monkeypatch.setitem(main_module.SOURCES, Source.ELEXON, fake_handler)
    monkeypatch.setattr(
        main_module,
        "get_default_dates",
        lambda: (date(2026, 12, 27), date(2026, 12, 29)),
    )

    exit_code = main(["elexon", "--start-date", "2026-12-20"])

    assert exit_code == 0
    assert received == [
        IngestionConfig(
            source=Source.ELEXON,
            start_date=date(2026, 12, 20),
            end_date=date(2026, 12, 29),
        )
    ]


def test_main_rejects_start_date_after_end_date(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    received: list[IngestionConfig] = []

    def fake_handler(config: IngestionConfig) -> None:
        received.append(config)

    monkeypatch.setitem(main_module.SOURCES, Source.ELEXON, fake_handler)

    exit_code = main(
        [
            "elexon",
            "--start-date",
            "2026-12-22",
            "--end-date",
            "2026-12-21",
        ]
    )

    assert exit_code == 1
    assert received == []


def test_main_returns_error_when_source_not_implemented(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def not_implemented_handler(_: IngestionConfig) -> None:
        raise NotImplementedError("not yet")

    monkeypatch.setitem(main_module.SOURCES, Source.ELEXON, not_implemented_handler)

    exit_code = main(
        [
            "elexon",
            "--start-date",
            "2026-12-20",
            "--end-date",
            "2026-12-21",
        ]
    )

    assert exit_code == 1
    assert "not implemented yet" in caplog.text


def test_main_returns_error_on_unexpected_handler_exception(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def failing_handler(_: IngestionConfig) -> None:
        raise RuntimeError("boom")

    monkeypatch.setitem(main_module.SOURCES, Source.ELEXON, failing_handler)

    exit_code = main(
        [
            "elexon",
            "--start-date",
            "2026-12-20",
            "--end-date",
            "2026-12-21",
        ]
    )

    assert exit_code == 1
    assert "unexpected error" in caplog.text


def test_main_lets_argparse_errors_exit() -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["elexon", "--start-date", "bad-date"])

    assert exc_info.value.code == 2
