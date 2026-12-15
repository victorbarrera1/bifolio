from bifolio.match import contains_term, coverage, job_terms, numbers, resume_text, score, tokens


def test_tokens_keep_tech_names_whole():
    assert tokens("C++, C#, Node.js and CI/CD.") == ["c++", "c#", "node.js", "and", "ci/cd"]


def test_job_terms_rank_known_skills_first(job):
    terms = job_terms(job)
    assert set(terms[:5]) == {"aws", "kafka", "kubernetes", "postgresql", "python"}
    assert {"rest apis", "ci/cd"} <= set(terms)


def test_job_terms_skip_company_names(job):
    assert "lumen" not in job_terms(job)


def test_job_terms_use_resume_vocabulary():
    assert "tarifa" in job_terms("We use Tarifa daily. tarifa experience needed.", extra_vocab=["Tarifa"])


def test_single_mention_plain_words_are_ignored():
    assert job_terms("We need someone thoughtful who uses Python.") == ["python"]


def test_contains_term_respects_boundaries():
    assert contains_term("Built with C++ and Go", "c++")
    assert not contains_term("Built with Cython", "c")
    assert not contains_term("javascript", "java")
    assert contains_term("REST APIs in Python", "rest apis")


def test_coverage_and_score():
    covered, missing = coverage("Python and Redis", ["python", "kafka"])
    assert covered == ["python"] and missing == ["kafka"]
    assert score("Python and Redis", ["python", "kafka"]) == 50
    assert score("anything", []) == 0


def test_numbers():
    assert numbers("from 900 ms to 310 ms, 40,000 refunds and 2.5x") == {"900", "310", "40.000", "2.5"}


def test_resume_text_skips_urls(sample):
    text = resume_text(sample)
    assert "Tidepool Payments" in text and "https://" not in text
