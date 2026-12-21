"""The run's row store comparison (the match-day rehearsal's design, "The report"): the fill's
check lines land where the report reads them, and the report judges rule 4 from them."""
from matchday import compare, report
from tests.fake_gcs import FakeBucket

RUN = "2026-03-21-20270105T1600Z"


def check(equal):
    def run():
        print("row-store-fill 2026 matches upserts=0 deletes=0 count=10 equal=yes")
        print("some other line of the fill")
        print(f"row-store-fill 2026 teams upserts=0 deletes=0 count=4 equal={'yes' if equal else 'no'}")
        return equal
    return run


def test_comparison_lines_reach_the_report():
    bucket = FakeBucket()
    assert compare.compare(bucket, RUN, check(True)) is True
    text = report.read_comparison(bucket, RUN)
    assert text.splitlines() == ["row-store-fill 2026 matches upserts=0 deletes=0 count=10 equal=yes",
                                 "row-store-fill 2026 teams upserts=0 deletes=0 count=4 equal=yes"]
    assert report.rule_4(text, 2026).state == "pass"
    assert compare.compare(bucket, RUN, check(False)) is False
    assert report.rule_4(report.read_comparison(bucket, RUN), 2026).state == "fail"
