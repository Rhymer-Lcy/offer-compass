"""Statutory red lines are hard constraints, separate from the tolerant employment-risk score."""

from conftest import make_offer, make_profile

from offer_compass.evaluate import contract_checks, evaluate

RED_LINES = [
    {"metric": "contract.statutory_violations", "max": 0, "label": "No statutory violation"},
    {"metric": "fact.wage_arrears", "max": 0, "label": "No wage arrears"},
    {"metric": "fact.written_contract", "min": 1, "label": "Written contract"},
]


def kinds(offer, rules):
    return sorted(k for k, _ in contract_checks(offer, rules))


def test_violations_and_warnings_are_distinguished(rules):
    assert kinds(make_offer(), rules) == []
    bad = make_offer(compensation={"probation_months": 6, "probation_pay_ratio": 0.7},
                     contract={"term_years": 1, "noncompete_months": 30})
    # pay below 80%, 6 months for a 1-year contract, non-compete over 24 months, plus the
    # missing non-compete compensation warning
    assert kinds(bad, rules) == ["violation", "violation", "violation", "warning"]
    ev = evaluate(make_profile(), [bad], rules)
    assert ev.offers["a"].numbers["contract.statutory_violations"][1] == 3


def test_local_employee_without_social_insurance_is_a_violation(rules):
    local = make_offer(social_insurance={"base": "none"})
    assert kinds(local, rules) == ["violation"]
    contractor = make_offer(city=None, social_insurance={"base": "none"},
                            compensation={"income_type": "service_fee"})
    assert kinds(contractor, rules) == []


def test_red_lines_exclude_regardless_of_score(rules):
    good = make_offer(id="good", facts={"wage_arrears": False, "written_contract": True})
    rich = make_offer(id="rich", compensation={"monthly_base": 60000},
                      facts={"wage_arrears": True, "written_contract": True})
    unclear = make_offer(id="unclear", compensation={"monthly_base": 30000})
    ev = evaluate(make_profile(constraints=RED_LINES), [good, rich, unclear], rules)
    by = {r.offer_id: r for r in ev.results}
    assert by["rich"].excluded  # best pay, but a red line is crossed
    assert [c.status for c in by["rich"].constraints] == ["pass", "fail", "pass"]
    # missing facts are flagged for verification, not silently passed or failed
    assert [c.status for c in by["unclear"].constraints] == ["pass", "unknown", "unknown"]
    assert not by["unclear"].excluded
    strict = [dict(c, strict=True) for c in RED_LINES]
    ev = evaluate(make_profile(constraints=strict), [good, unclear], rules)
    assert {r.offer_id for r in ev.results if r.excluded} == {"unclear"}


def test_conditional_constraints_apply_only_where_relevant(rules):
    lawful_remote = [
        {"metric": "fact.remote_legal_basis", "min": 1, "when": "fact.overseas_full_remote",
         "label": "Lawful long-term remote work from mainland China"},
    ]
    local = make_offer(id="local")
    remote_unverified = make_offer(id="remote", facts={"overseas_full_remote": True})
    remote_ok = make_offer(id="ok", facts={"overseas_full_remote": True,
                                           "remote_legal_basis": True})
    remote_bad = make_offer(id="bad", facts={"overseas_full_remote": True,
                                             "remote_legal_basis": False})
    ev = evaluate(make_profile(constraints=lawful_remote),
                  [local, remote_unverified, remote_ok, remote_bad], rules)
    status = {r.offer_id: r.constraints[0].status for r in ev.results}
    assert status == {"local": "n/a", "remote": "unknown", "ok": "pass", "bad": "fail"}
    excluded = {r.offer_id for r in ev.results if r.excluded}
    assert excluded == {"bad"}  # missing information is flagged, not decided


def test_review_constraint_flags_without_excluding(rules):
    prof = make_profile(constraints=[{"metric": "contract.noncompete_months", "max": 6,
                                      "on_fail": "review"}])
    long = make_offer(id="long", contract={"noncompete_months": 12,
                                           "noncompete_compensation_ratio": 0.3})
    short = make_offer(id="short", contract={"noncompete_months": 3,
                                             "noncompete_compensation_ratio": 0.3})
    ev = evaluate(prof, [long, short], rules, robustness=False)
    by = {r.offer_id: r for r in ev.results}
    assert by["long"].constraints[0].status == "review"
    assert not by["long"].excluded and by["long"].rank is not None
    assert by["short"].constraints[0].status == "pass"
    hard = make_profile(constraints=[{"metric": "contract.noncompete_months", "max": 6}])
    ev = evaluate(hard, [long, short], rules, robustness=False)
    assert {r.offer_id: r.excluded for r in ev.results} == {"long": True, "short": False}


def test_probation_without_a_contract_term_warns(rules):
    o = make_offer(compensation={"monthly_base": 20000, "probation_months": 6,
                                 "probation_pay_ratio": 0.9})
    found = contract_checks(o, rules)
    assert ("warning", "a: probation of 6 months but no contract term stated; it is lawful only "
            "with a fixed term of at least 3 years or an open-ended contract - confirm the "
            "term") in found
    o2 = make_offer(compensation={"monthly_base": 20000, "probation_months": 2},
                    contract={"term_years": 3})
    assert not any("no contract term" in m for _, m in contract_checks(o2, rules))


def test_unstated_noncompete_is_to_verify_not_pass(rules):
    prof = make_profile(constraints=[{"metric": "contract.noncompete_months", "max": 6}])
    ev = evaluate(prof, [make_offer(id="silent"), make_offer(id="none",
                                                              contract={"noncompete_months": 0})],
                  rules, robustness=False)
    status = {r.offer_id: r.constraints[0].status for r in ev.results}
    assert status == {"silent": "unknown", "none": "pass"}


def test_probation_beyond_any_term_is_a_violation_even_without_a_term(rules):
    # Review finding F09: seven months exceeds the six-month maximum for every contract term.
    o = make_offer(compensation={"monthly_base": 20000, "probation_months": 7})
    assert contract_checks(o, rules) == [
        ("violation", "a: probation of 7 months exceeds the statutory maximum of 6 for any "
         "contract term")]


def test_readiness_lists_material_gaps_and_separates_zero_from_unknown(rules):
    prof = make_profile(criteria={"financial": {"swing": 100}, "workload": {"swing": 50},
                                  "career": {"swing": 50, "sub": {"learning": 1,
                                                                  "team_quality": 1}}})
    unknown = make_offer(id="unknown", workload={"weekly_hours": {"value": 50,
                                                                 "source": "unknown"}})
    # Review finding F14: rent entered, other living costs omitted.
    rent_only = make_offer(id="rent_only", living_costs={"rent_monthly": 3000},
                           workload={"weekly_hours": {"value": 45, "source": "stated"},
                                     "commute_minutes_one_way": 20},
                           ratings={"career": {"learning": 3, "team_quality": 4}})
    ready = make_offer(id="ready", living_costs={"rent_monthly": 0, "other_monthly": 0},
                       workload={"weekly_hours": {"value": 45, "source": "stated"},
                                 "commute_minutes_one_way": 20},
                       ratings={"career": {"learning": 3, "team_quality": 4}})
    ev = evaluate(prof, [unknown, rent_only, ready], rules, robustness=False)
    by = {r.offer_id: r for r in ev.results}
    assert by["ready"].ready and by["ready"].gaps == [] and by["ready"].provisional == []
    assert by["rent_only"].gaps == ["other living costs not entered (0 if none)"]
    assert not by["rent_only"].ready
    gaps = by["unknown"].gaps
    assert "rent not entered (0 if none)" in gaps
    assert "commute not entered" in gaps
    assert "25% of the total weight rests on unrated sub-criteria" in gaps
    assert by["unknown"].provisional == ["weekly hours (unknown)"]
    assert not by["unknown"].ready


def test_placeholders_and_unstated_conditions_keep_an_offer_preliminary(rules):
    prof = make_profile(criteria={"financial": {"swing": 100}})
    o = make_offer(compensation={"monthly_base": 20000, "probation_months": 3,
                                 "performance_bonus_months": {"value": 2, "source": "stated"},
                                 "performance_bonus_certainty": "target"},
                   living_costs={"rent_monthly": {"value": 3000, "source": "assumption"},
                                 "other_monthly": 0},
                   workload={"weekly_hours": {"value": 45, "source": "stated"}})
    r = evaluate(prof, [o], rules, robustness=False).results[0]
    assert "variable bonus payment conditions not stated" in r.gaps
    assert "contract term not stated (it limits the lawful probation)" in r.gaps
    assert r.provisional == ["rent (assumption)"]


def test_any_placeholder_input_or_material_rating_blocks_readiness(rules):
    # Review finding F18: placeholders outside the previously enumerated fields.
    prof = make_profile(criteria={"financial": {"swing": 100},
                                  "career": {"swing": 50, "sub": {"learning": 1,
                                                                  "team_quality": 1}}})
    o = make_offer(living_costs={"rent_monthly": 0, "other_monthly": 0},
                   workload={"weekly_hours": {"value": 45, "source": "stated"},
                             "commute_minutes_one_way": 20,
                             "low_value_hours_per_week": {"value": 10, "source": "assumption"}},
                   ratings={"career": {"learning": {"value": 4, "source": "assumption"},
                                       "team_quality": {"value": 3, "source": "stated"}}})
    r = evaluate(prof, [o], rules, robustness=False).results[0]
    assert not r.ready
    assert r.provisional == ["low-value hours (assumption)",
                             "rating career.learning (assumption, 12% of the weight)"]
    tiny = make_profile(criteria={"financial": {"swing": 1000},
                                  "career": {"swing": 5, "sub": {"learning": 1,
                                                                 "team_quality": 1}}})
    o2 = make_offer(living_costs={"rent_monthly": 0, "other_monthly": 0},
                    workload={"weekly_hours": {"value": 45, "source": "stated"},
                              "commute_minutes_one_way": 20},
                    ratings={"career": {"learning": {"value": 4, "source": "assumption"},
                                        "team_quality": {"value": 3, "source": "stated"}}})
    r2 = evaluate(tiny, [o2], rules, robustness=False).results[0]
    assert r2.ready  # an immaterial placeholder rating is only an advisory
    assert any(a.startswith("rating career.learning (assumption") for a in r2.advisories)
