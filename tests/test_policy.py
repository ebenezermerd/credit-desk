from credit_desk import guards
from credit_desk.features import Signals
from credit_desk.policy import View, allocate, classify, propose, read_notes, score


def view(**kw):
    base = dict(id="B01", name="A", sector="x", group="", limit=6000, drawn=5200, weeks_over=0, suppliers_waiting=0,
                security="none", status="trading", asks_for=0, worth=3000, notes="Never late. Steady profit.",
                sig=Signals("B01", weeks_seen=2, base_in=1000, base_out=1000, recent_in=1000, recent_out=1000))
    base.update(kw)
    return View(**base)


def test_never_late_is_not_late():
    assert not read_notes("Never late in five years.")["late"]
    assert read_notes("Late 6 days once.")["late"]


def test_a_payer_that_still_pays_others_is_late_not_gone():
    sig = Signals("B09", weeks_seen=2, base_in=1000, recent_in=400, receipts_ratio_pct=40, main_payer="Roads Bureau",
                  main_payer_share_pct=59, main_payer_lost=True)
    alive = view(sig=sig, notes="Asks for more until its main customer pays.")
    score(alive, {"Roads Bureau"}, set())
    assert not alive.dead_payer and classify(alive) != "wind_down"
    # a payer that only ever paid this borrower and missed one week is late, not gone (closed file 6)
    late = view(sig=sig, notes="Asks for more until its main customer pays.")
    late.chance, _ = score(late, {"Someone else"}, set(), {"B01": set()})
    assert not late.dead_payer and classify(late) != "wind_down"
    # it used to pay another borrower on the book and pays none of them now: gone
    gone = view(sig=sig, notes="Asks for more until its main customer pays.")
    gone.chance, _ = score(gone, {"Someone else"}, set(), {"B01": {"Roads Bureau"}})
    assert gone.dead_payer and classify(gone) == "wind_down"
    # three closed weeks in a row with nothing from it: gone
    sig3 = Signals("B09", weeks_seen=3, base_in=1000, recent_in=400, receipts_ratio_pct=40, main_payer="Roads Bureau",
                   main_payer_share_pct=59, main_payer_lost=True, main_payer_missed=3)
    gone3 = view(sig=sig3)
    gone3.chance, _ = score(gone3, set(), set(), {"B01": set()})
    assert gone3.dead_payer


def test_a_chain_victim_is_carried_not_wound_down():
    sig = Signals("B03", weeks_seen=2, base_in=3000, recent_in=2400, receipts_ratio_pct=80,
                  paid_by_borrowers={"Worku": 500})
    v = view(sig=sig, worth=4107, weeks_over=1)
    v.chance, v.why = score(v, set(), {"Worku"})
    v.klass = classify(v)
    assert v.klass == "carry"
    target, _ = propose(v, 5, False)
    assert target > v.drawn


def test_wind_down_never_raises_and_never_cuts_under_drawn():
    v = view(limit=6000, drawn=7000, klass="wind_down")
    assert propose(v, 5, False)[0] == 6000
    v = view(limit=6000, drawn=5000, klass="wind_down")
    assert propose(v, 5, False)[0] == 5000


def test_guards_stop_a_harsh_cut_a_big_move_and_overspending():
    st = guards.DeskState(funds=20000, group_cap=9000)
    ds = guards.check_all(st, [
        ("B01", "", 6000, 5200, 4000, 10, 3000, "cut"),      # under drawn and >3% under old: harsh
        ("B02", "", 5000, 1000, 20000, 10, 3000, "huge"),    # too big a move and over the central bank limit
        ("B03", "", 5000, 4000, 9000, 50, 100, "raise"),     # funds run out
    ])
    d1, d2, d3 = ds
    assert d1.final == 5200 and "harsh" in d1.checks[0]
    assert d2.final <= 9000                     # the central bank limit
    used = sum(max(d.final, d.drawn) for d in ds)
    assert used <= 20000 - 20000 * guards.RESERVE_PCT // 100


def test_group_limit_counts_borrowers_together():
    st = guards.DeskState(funds=100000, group_cap=10000)
    ds = guards.check_all(st, [("B01", "Desta", 6000, 5000, 7000, 50, 3000, "r"), ("B10", "Desta", 4000, 3000, 5000, 10, 2000, "r")])
    assert sum(d.final for d in ds) <= 10000


def test_harsh_budget_is_two_in_four_weeks():
    st = guards.DeskState(funds=1, group_cap=1)
    st.harsh_done(1); st.harsh_done(2)
    assert not st.harsh_allowed(5) and st.harsh_allowed(6)


def test_a_sound_borrower_that_repays_keeps_its_limit():
    v = view(limit=5953, drawn=2169, klass="support")
    assert propose(v, 7, False)[0] >= 5953


def test_funds_short_trims_unused_room_before_a_sound_borrowers_need():
    # B05 of run 2: sound, repaying, with its season four weeks away. The desk is short.
    season = Signals("B05", weeks_seen=2, base_in=800, base_out=800, recent_in=800, recent_out=800, season_need=1500)
    b05 = view(id="B05", limit=3437, drawn=2169, sig=season, klass="support")
    idle = view(id="B04", limit=6186, drawn=1340, sig=Signals("B04", weeks_seen=2, base_in=100, base_out=100,
                                                               recent_in=100, recent_out=100), klass="support")
    views = [b05, idle]
    plan = allocate(views, {v.id: propose(v, 7, False) for v in views}, funds=7000)
    assert plan["B05"][0] >= 2169 + 1500          # its season is covered
    assert plan["B04"][0] < 6186                  # the idle room went back


def test_no_sound_borrower_is_lean_while_funds_are_idle():
    a = view(id="B01", limit=6000, drawn=5900, klass="support")
    b = view(id="B02", limit=3000, drawn=1000, klass="support")
    views = [a, b]
    plan = allocate(views, {v.id: propose(v, 3, False) for v in views}, funds=20000)
    assert plan["B01"][0] - 5900 >= 590        # at least a tenth of drawn as room
    st = guards.DeskState(funds=20000, group_cap=20000)
    ds = guards.check_all(st, [(v.id, "", v.limit, v.drawn, plan[v.id][0], 5, 3000, "") for v in views])
    assert all(d.final == plan[d.borrower][0] for d in ds)   # the guards do not undo the plan


def test_harsh_window_counts_five_weeks():
    st = guards.DeskState(funds=1, group_cap=1)
    st.harsh_done(1); st.harsh_done(3)
    assert not st.harsh_allowed(5) and st.harsh_allowed(6)
