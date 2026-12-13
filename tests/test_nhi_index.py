"""Tests for the official Taiwan NHI CSV-to-SQLite index."""

from pathlib import Path

import pytest

from pharmacy_mcp.infrastructure.api.nhi import NHIClient
from pharmacy_mcp.infrastructure.storage.nhi_index import NHIIndex

CSV_HEADER = (
    "異動,藥品代號,藥品英文名稱,藥品中文名稱,成分,規格量,規格單位,"
    "單複方,支付價,有效起日,有效迄日,藥商,製造廠名稱,劑型,藥品分類,"
    "分類分組名稱,ATC代碼,給付規定章節,藥品代碼超連結,給付規定章節連結\n"
)

CSV_ROWS = (
    ",A000000001,Warfarin tablets,華法林錠,WARFARIN SODIUM,5,MG,單方,"
    "4.50,990101,990731,Vendor,Factory,錠劑,一般藥品,Warfarin,B01AA03,"
    "2.1,https://example.test/license,https://example.test/rule\n"
    ",A000000001,Warfarin tablets,華法林錠,WARFARIN SODIUM,5,MG,單方,"
    "4.20,1150101,9991231,Vendor,Factory,錠劑,一般藥品,Warfarin,B01AA03,"
    "2.1,https://example.test/license,https://example.test/rule\n"
    ",A000000002,Aspirin tablets,阿斯匹靈錠,ASPIRIN,100,MG,單方,1.50,"
    "1150101,9991231,Vendor,Factory,錠劑,一般藥品,Aspirin,B01AC06,,"
    "https://example.test/license,\n"
)


@pytest.fixture
def index(tmp_path: Path) -> NHIIndex:
    source = tmp_path / "nhi.csv"
    source.write_text(CSV_HEADER + CSV_ROWS, encoding="utf-8-sig")
    result = NHIIndex(
        tmp_path / "nhi.sqlite3",
        dataset_url="https://example.test/nhi.csv",
        auto_download=False,
    )
    assert result.build_from_csv(source) == 3
    return result


def test_index_status_contains_provenance(index: NHIIndex) -> None:
    status = index.status()

    assert status["ready"] is True
    assert status["row_count"] == 3
    assert status["dataset_url"] == "https://example.test/nhi.csv"


@pytest.mark.asyncio
async def test_search_returns_only_current_records_by_default(index: NHIIndex) -> None:
    results = await index.search("warfarin")

    assert len(results) == 1
    assert results[0]["nhi_code"] == "A000000001"
    assert results[0]["price"] == 4.2
    assert results[0]["is_current"] is True
    assert results[0]["dataset_resource_id"] == "A21030000I-E41001-001"


@pytest.mark.asyncio
async def test_six_digit_roc_end_date_is_historical(index: NHIIndex) -> None:
    results = await index.search("warfarin", current_only=False)

    assert len(results) == 2
    historical = next(item for item in results if item["effective_end"] == "990731")
    assert historical["is_current"] is False


@pytest.mark.asyncio
async def test_exact_code_returns_newest_current_record(index: NHIIndex) -> None:
    result = await index.get_by_code("a000000001")

    assert result is not None
    assert result["effective_start"] == "1150101"


@pytest.mark.asyncio
async def test_nhi_client_queries_official_index_adapter(index: NHIIndex) -> None:
    client = NHIClient(index=index, auto_download=False)

    results = await client.search_by_drug_name("阿斯匹靈")

    assert len(results) == 1
    assert results[0]["ingredient"] == "ASPIRIN"


@pytest.mark.asyncio
async def test_query_day_boundaries_and_no_placeholder(tmp_path, monkeypatch):
    from pharmacy_mcp.infrastructure.storage import nhi_index

    day = "1151201"
    monkeypatch.setattr(nhi_index, "_roc_today", lambda: day)
    source = tmp_path / "prices.csv"
    db = NHIIndex(tmp_path / "index.db", auto_download=False)
    row = CSV_ROWS.splitlines()[1].replace("A000000001", "A022664100")
    source.write_text(
        CSV_HEADER
        + row.replace("9991231", "1151231")
        + "\n"
        + row.replace("1150101", "1160101").replace("4.20", "6.20")
    )
    db.build_from_csv(source)
    client = NHIClient(index=db)
    assert (await client.get_drug_price("A022664100"))["price"] == 4.2
    assert len(await db.search("warfarin")) == 1
    day = "1151231"
    assert (await db.get_by_code("A022664100"))["price"] == 4.2
    day = "1160101"
    assert (await client.get_drug_price("A022664100"))["price"] == 6.2
    source.write_text(CSV_HEADER + row + "\n" + row.replace("4.20", "1.50"))
    db.build_from_csv(source)
    with pytest.raises(ValueError, match="Conflicting"):
        await client.get_drug_price("A022664100")
    day = "1141231"
    assert await db.get_by_code("A022664100") is None


def test_empty_or_corrupt_import_keeps_snapshot(index, tmp_path):
    digest = index.status()["sha256"]
    for rows in (
        "",
        CSV_ROWS.replace("1150101", "1150230"),
        CSV_ROWS.replace("4.20", "NaN"),
    ):
        source = tmp_path / "invalid.csv"
        source.write_text(CSV_HEADER + rows)
        with pytest.raises(ValueError):
            index.build_from_csv(source)
        assert index.status()["sha256"] == digest


@pytest.mark.asyncio
async def test_stale_index_requires_refresh(index):
    import sqlite3
    from contextlib import closing
    from datetime import UTC, datetime, timedelta

    with closing(sqlite3.connect(index.database_path)) as db:
        db.execute(
            "UPDATE metadata SET value=? WHERE key='indexed_at'",
            ((datetime.now(UTC) - timedelta(days=8)).isoformat(),),
        )
        db.commit()
    assert index.status()["fresh"] is False
    assert await index.get_by_code("A000000001") is None


@pytest.mark.asyncio
async def test_exact_local_read_never_refreshes_or_uses_stale_data(
    tmp_path, monkeypatch
):
    import sqlite3

    db = NHIIndex(tmp_path / "index.db", auto_download=True)
    monkeypatch.setattr(db, "_download_csv", lambda: pytest.fail("Unexpected download"))
    assert not (await db.local_code_snapshot("A000000001"))["index"]["ready"]
    assert not db.database_path.exists()
    source = tmp_path / "nhi.csv"
    source.write_text(CSV_HEADER + CSV_ROWS)
    db.build_from_csv(source)
    with sqlite3.connect(db.database_path) as connection:
        connection.execute(
            "UPDATE metadata SET value='2001-01-01T00:00:00+00:00' WHERE key='indexed_at'"
        )
    data = await db.local_code_snapshot("A000000001")
    assert data["index"]["ready"] and not data["index"]["fresh"]
    assert data["results"] == []
