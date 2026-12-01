"""The dummy sample set is consistent (SAPS-18 TS-04, TS-05, TS-06); runs in CI."""

import hashlib
import json
import re
from datetime import date
from pathlib import Path

import pytest
from pypdf import PdfReader

from saps.adapters.extraction.dummy_extraction import MANIFEST, ExtractedInvoiceFixture, Manifest, load_sample
from saps.domain.extraction import unusable_reason
from saps.domain.matching import DELAY_MONTHS, months_before

FIXTURES = Path(__file__).parents[2] / "fixtures"
MANIFEST_DATA = Manifest.model_validate_json((FIXTURES / MANIFEST).read_bytes())
SAMPLES = MANIFEST_DATA.samples
NO_SAMPLE_NEEDED = {"ds-19"}  # sign-in and role access only


def test_every_sample_file_matches_its_manifest_hash() -> None:  # TS-04, EC-05
    for entry in SAMPLES:
        content = (FIXTURES / entry.file).read_bytes()
        assert hashlib.sha256(content).hexdigest() == entry.sha256, f"{entry.file}: run `make fixtures`"


def test_every_result_is_listed_once_with_one_file() -> None:
    listed = sorted(entry.data for entry in SAMPLES)
    on_disk = sorted(p.relative_to(FIXTURES).as_posix() for p in FIXTURES.glob("*/invoices/*.json"))
    assert listed == on_disk
    for entry in SAMPLES:
        assert Path(entry.file).stem == Path(entry.data).stem
        siblings = [
            p
            for p in (FIXTURES / entry.data).parent.glob(f"{Path(entry.data).stem}.*")
            if p.suffix != ".json"
        ]
        assert [p.name for p in siblings] == [Path(entry.file).name]


def test_every_result_is_valid_and_usable() -> None:  # TS-04, BR-04
    for entry in SAMPLES:
        assert unusable_reason(load_sample(FIXTURES / entry.data).to_domain()) is None, entry.data


def test_committed_schema_is_up_to_date() -> None:
    committed = json.loads((FIXTURES / "schema" / "extracted-invoice.schema.json").read_text())
    assert committed == ExtractedInvoiceFixture.model_json_schema(), "run `make fixtures`"


def test_every_demo_scenario_has_its_samples() -> None:  # TS-05, BR-07
    scenarios = {f"ds-{n:02d}" for n in range(1, 32)} - NO_SAMPLE_NEEDED
    with_samples = {Path(entry.data).parts[0] for entry in SAMPLES}
    unregistered = {p.parts[-3] for p in FIXTURES.glob("*/unregistered/*.*") if p.suffix != ".json"}
    assert scenarios == with_samples | unregistered
    assert unregistered == {"ds-07"}


def test_unregistered_files_are_not_in_the_sample_set() -> None:  # DS-07 → EX1
    hashes = {entry.sha256 for entry in SAMPLES}
    files = [p for p in FIXTURES.glob("*/unregistered/*") if p.suffix != ".json"]
    assert files
    assert all(hashlib.sha256(p.read_bytes()).hexdigest() not in hashes for p in files)


def test_each_supported_file_type_has_a_sample() -> None:
    assert {Path(entry.file).suffix for entry in SAMPLES} == {".pdf", ".png", ".jpg"}


@pytest.mark.parametrize("entry", [e for e in SAMPLES if e.file.endswith(".pdf")], ids=lambda e: e.file)
def test_pdf_shows_the_values_of_its_json(entry) -> None:
    text = " ".join(page.extract_text() for page in PdfReader(FIXTURES / entry.file).pages)
    text = re.sub(r"\s+", " ", text)
    sample = load_sample(FIXTURES / entry.data)
    expected = [sample.invoice_number, sample.vendor_name, str(sample.total_amount)]
    for line in sample.lines:
        expected += [line.po_number, str(line.quantity), str(line.unit_price), str(line.line_amount)]
        expected += [line.do_number]  # SAPS-51
    for value in expected:
        if value is not None:
            assert value in text, f"{entry.file}: {value!r} not shown"


DEMO_DAY = date(2027, 8, 30)  # DEC-052


def test_non_trade_and_non_po_samples_keep_their_dates_on_the_demo_day() -> None:  # SAPS-54 §3.8
    """The dates age: when this fails, move the non-trade sample dates closer to the demo (TD-05)."""
    po_dates = {
        po["po_number"]: date.fromisoformat(po["po_date"])
        for path in FIXTURES.glob("*/erp/*.json")
        for po in json.loads(path.read_text()).get("purchase_orders", [])
    }
    for entry in SAMPLES:
        sample = load_sample(FIXTURES / entry.data)
        numbers = {line.po_number for line in sample.lines if line.po_number}
        scenario = Path(entry.data).parts[0]
        if (
            not numbers and sample.invoice_date is not None
        ):  # non-PO: delayed means a manager review (DEC-075)
            delayed = sample.invoice_date < months_before(DEMO_DAY, DELAY_MONTHS)
            assert delayed is (scenario == "ds-30"), f"{entry.data}: non-PO delayed on the demo day"
            continue
        if not numbers or not all(n.startswith("1") for n in numbers) or sample.invoice_date is None:
            continue  # only non-trade PO samples are checked (DEC-072, DEC-073)
        delayed = sample.invoice_date < months_before(DEMO_DAY, DELAY_MONTHS)
        late = any(po_dates[n] > sample.invoice_date for n in numbers if n in po_dates)
        assert delayed is (scenario == "ds-28"), f"{entry.data}: delayed on the demo day"
        assert late is (scenario == "ds-27"), f"{entry.data}: late PO"
