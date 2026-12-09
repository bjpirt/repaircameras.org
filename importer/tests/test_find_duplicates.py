"""find_duplicates.py's pure rules: how long a run must be, and what it adds up to."""

import find_duplicates as fd


def test_long_documents_need_the_usual_run():
    assert fd.pair_min_run(40, 40) == fd.MIN_RUN
    assert fd.pair_min_run(3, 40) == fd.MIN_RUN          # a short extract proves nothing


def test_short_same_length_documents_must_match_whole():
    assert fd.pair_min_run(3, 3) == 3
    assert fd.pair_min_run(1, 1) == 1
    whole = fd.runs_from([(0, 0), (1, 1), (2, 2)], fd.pair_min_run(3, 3))
    assert fd.classify(3, 3, whole)[0] == "identical"
    partial = fd.runs_from([(0, 0), (1, 1)], fd.pair_min_run(3, 3))
    assert partial == [] and fd.classify(3, 3, partial)[0] is None
