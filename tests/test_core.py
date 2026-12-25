import pytest

from wavevision import truth
from wavevision.core import Busy


def test_starts_off_and_stop_cleans(rig):
    core = rig.core
    assert core.state()["mode"] == "off" and not core.engine.active
    core.start()
    rig.play("reposo", 20)
    assert core.state()["level"] == 1 and core.state()["allowed_level"] == 1
    core.stop()
    s = core.state()
    assert s["state"] == "apagado" and s["level"] == 0 and s["events"] == [] and not core.engine.streams
    assert core.store.sessions() == []  # sin historial salvo que se active


def test_pause_and_resume(rig):
    rig.core.start()
    rig.core.pause()
    assert rig.core.state()["state"] == "pausado"
    rig.play("reposo", 5)
    assert rig.core.engine.streams["xiaomi"].counts["total"] == 0
    rig.core.resume()
    rig.play("reposo", 5)
    assert rig.core.engine.streams["xiaomi"].counts["total"] == 5


def test_history_only_when_enabled(rig):
    rig.core.set_config({"save_history": True})
    rig.core.start()
    rig.play("movimiento", 30)
    rig.core.stop()
    row = rig.core.store.sessions()[0]
    assert row["summary"]["samples"] == 30 and len(rig.core.store.session(row["id"])["samples"]) == 30


def test_auto_shutdown_without_viewer(rig):
    rig.core.set_config({"viewer_timeout_min": 1})
    rig.core.start()
    rig.play("reposo", 70)
    assert rig.core.mode == "off" and "ningún visor" in rig.core.state()["notice"]


def test_empty_room_creates_baseline(rig):
    rig.record("A1")
    recs = rig.core.store.recordings()
    assert recs[0]["status"] == "valida" and recs[0]["band"] == "5"
    assert rig.core.profile["baseline"]["recordings"] == 1
    rig.core.start()
    rig.play("reposo", 30)
    assert rig.core.state()["state"] == "estable"
    rig.play("movimiento", 60)
    s = rig.core.state()
    assert s["state"] == "perturbacion" and s["level"] == 2 and s["zone"] is None


def test_band_change_discards_recording(rig):
    rig.core.record("E5")
    rig.play("movimiento", 20)
    rig.play("movimiento", 20, freq=2437)
    rec = rig.core.store.recordings()[0]
    assert rec["status"] == "descartada" and "banda" in rec["note"]


def test_recording_guards(rig):
    with pytest.raises(ValueError):
        rig.core.record("G2")  # sin consentimiento
    with pytest.raises(ValueError):
        rig.core.record("Z9")
    rig.core.start()
    with pytest.raises(Busy):
        rig.core.record("A1")
    rig.core.stop()
    rig.core.record("A1")
    with pytest.raises(Busy):
        rig.core.start()
    rig.core.cancel_recording()
    assert rig.core.mode == "off" and rig.core.store.recordings() == []


def test_training_needs_data(rig):
    rig.core.train("movimiento")
    assert "habitación vacía" in rig.job()["error"]


def test_full_cycle_unlocks_motion_only_after_blind_test(rig):
    core = rig.core
    for _ in range(6):
        rig.record("A1")
        rig.record("E8")
    core.train("movimiento")
    assert rig.job()["error"] is None
    model = core.store.models(core.profile["id"])[0]
    assert model["active"] and model["report"]["score"] > 0.8

    core.start()
    rig.play("reposo", 30)
    rig.play("movimiento", 60)
    assert core.state()["level"] == 2, "sin prueba ciega no puede llamarse movimiento"
    core.stop()

    for _ in range(12):
        rig.record("E8", "prueba", {"movimiento": "movimiento"}, seconds=45)
        rig.record("A1", "prueba", {"movimiento": "reposo"}, seconds=45)
    core.evaluate("movimiento")
    assert rig.job()["error"] is None
    result = core.store.evaluations(core.profile["id"])[0]["result"]
    assert result["n"] == 24
    gate = core.context()["gates"]["movimiento"]
    assert gate["passed"], (gate, result["confusion"])
    status = {c["name"]: c["status"] for c in core.capabilities()}
    assert status["Movimiento probable"] == truth.VERIFIED
    assert status["Contar o separar personas"] == truth.INCOMPATIBLE

    core.start()
    rig.play("reposo", 30)
    rig.play("movimiento", 60)
    s = core.state()
    assert s["state"] == "movimiento_probable" and s["level"] == 3 and s["zone"] is None
    core.stop()

    core.set_config({"sensitivity": 0.9})  # cambiar algo invalida la validación
    gate = core.context()["gates"]["movimiento"]
    assert not gate["passed"] and "repítela" in gate["reasons"][0]


def test_new_empty_recording_keeps_trained_models_usable(rig):
    core = rig.core
    for _ in range(6):
        rig.record("A1")
        rig.record("E8")
    core.train("movimiento")
    assert rig.job()["error"] is None
    rig.record("A1")
    assert core.context()["unused"] == []
    core.set_config({"window_s": 20.0})
    assert core.context()["unused"] == ["movimiento"] and core.context()["models"] == {}


def run_sequence(rig, limit=80):
    """Hace lo que pide el modo automático hasta que deja de grabar."""
    seen = []
    while rig.core.mode == "record" and len(seen) < limit:
        rec = rig.core.recorder
        seen.append((rec["purpose"], rec["labels"]["movimiento"]))
        while rig.core.recorder is rec:
            rig.play(rec["labels"]["movimiento"], 1)
    return seen


def test_automatic_mode_records_what_is_missing_then_trains_and_tests(rig):
    core = rig.core
    rig.record("A1")
    rig.record("E5")
    assert core.start_sequence("entrenar") == {"total": 13}
    seen = run_sequence(rig)
    assert len(seen) == 13 and seen.count(("entrenar", "reposo")) == 4
    assert [a for a, b in zip(seen, seen[1:]) if a == b == ("entrenar", "reposo")] == []  # alternadas
    assert rig.job()["error"] is None and core.sequence is None
    assert core.store.models(core.profile["id"])[0]["task"] == "movimiento"

    core.start_sequence("prueba")
    seen = run_sequence(rig)
    assert seen.count(("prueba", "reposo")) == seen.count(("prueba", "movimiento")) == 10
    assert rig.job()["error"] is None
    assert core.store.evaluations(core.profile["id"])[0]["result"]["n"] == 20


def test_automatic_mode_can_be_cancelled_and_gives_up(rig):
    core = rig.core
    with pytest.raises(ValueError):
        core.start_sequence("prueba")  # sin referencia
    core.start_sequence("entrenar")
    assert core.state()["recording"]["sequence"] == {"done": 0, "total": 15}
    core.cancel_recording()
    rig.play("reposo", 60)
    assert core.sequence is None and core.mode == "off"

    core.start_sequence("entrenar")
    for _ in range(600):  # sin ninguna señal: se descartan todas
        rig.now += 1
        core.tick()
    assert core.mode == "off" and "tres grabaciones" in core.state()["notice"]
    assert len(core.store.recordings(status="descartada")) == 3


def test_test_recordings_never_reach_training(rig):
    for _ in range(2):
        rig.record("A1")
        rig.record("A1", "prueba")
    core = rig.core
    data, groups, _ = core.dataset(core.profile["id"], "movimiento", 15.0, None, "5")
    train_ids = {r["id"] for r in core.store.recordings(purpose="entrenar")}
    assert set(groups) == train_ids and len(train_ids) == 2


def test_lab_and_compare(rig):
    rig.core.start()
    assert rig.core.lab_live()["ready"] is False
    rig.play("movimiento", 90)
    lab = rig.core.lab_live()
    assert lab["ready"] and not lab["spectral"]["allowed"] and 0.2 < lab["update_hz"] < 0.5
    assert "Sin datos suficientes" in rig.core.compare("band")["verdict"]


def test_survey(rig):
    with pytest.raises(Busy):
        rig.core.survey_point(1, 1, 1, 1.0)
    rig.core.start()
    rig.play("reposo", 20)
    for x, y in ((0.5, 0.5), (2.5, 0.5)):
        rig.core.survey_point(x, y, 1.0, 1.0)
    m = rig.core.survey_map(1.0)
    cells = {(c["i"], c["j"]): c for c in m["cells"]}
    assert m["measured"] == 2 and cells[0, 0]["measured"]
    assert not cells[1, 0]["measured"] and cells[1, 0]["rssi"] is not None
    assert cells[3, 4]["rssi"] is None  # lejos de lo medido no se inventa nada


def test_wipe_removes_everything(rig):
    rig.record("A1")
    rig.core.wipe()
    assert rig.core.store.recordings() == [] and rig.core.profile["baseline"] is None


@pytest.fixture
def learner(rig):
    for _ in range(2):
        rig.record("A1")
    with pytest.raises(ValueError):
        rig.core.set_learning(True)  # sin consentimiento
    rig.core.set_learning(True, consent=True)
    rig.core.start()
    rig.play("reposo", 40)
    return rig


def visit(rig):
    rig.play("movimiento", 25)
    rig.play("reposo", 70)


def test_daily_learning_asks_instead_of_guessing(learner):
    core = learner.core
    visit(learner)
    pending = core.learning()["pending"]
    assert len(pending) == 1 and pending[0]["kind"] == "evento"
    before = len(core.store.recordings())
    core.answer_clip(pending[0]["id"], "entro", 2)
    rec = core.store.recordings()[-1]
    assert len(core.store.recordings()) == before + 1
    assert rec["labels"] == {"movimiento": "movimiento", "direccion": "entrada", "zona": "puerta_2"}
    assert core.learning()["pending"] == [] and core.learning()["verdicts"] == {"acierto": 1}

    visit(learner)
    core.answer_clip(core.learning()["pending"][0]["id"], "nadie")
    assert core.store.recordings()[-1]["labels"] == {"movimiento": "reposo"}
    visit(learner)
    core.answer_clip(core.learning()["pending"][0]["id"], "nose")
    assert core.learning()["verdicts"] == {"acierto": 1, "falsa_alarma": 1}  # «no sé» no enseña nada


def test_daily_learning_checks_quiet_moments_and_missed_ones(learner):
    core = learner.core
    learner.play("reposo", 41 * 60)
    clips = core.learning()["pending"]
    assert clips and all(c["kind"] == "control" for c in clips)
    core.answer_clip(clips[0]["id"], "caminaba")
    core.report_missed("entro", 1)
    assert core.learning()["verdicts"] == {"fallo": 2}
    with pytest.raises(ValueError):
        core.report_missed("nadie")


def test_daily_learning_needs_no_viewer_but_ends_by_itself(learner):
    core = learner.core
    core.set_config({"viewer_timeout_min": 1})
    learner.play("reposo", 180)
    assert core.mode == "detect"
    learner.now += 12 * 3600
    core.tick()
    assert core.mode == "off" and "12 horas" in core.state()["notice"]


def test_nothing_is_kept_when_learning_is_off(learner):
    core = learner.core
    visit(learner)
    core.set_learning(False)
    assert core.store.clips(core.profile["id"], 1e9) == []
    visit(learner)
    assert core.store.clips(core.profile["id"], 1e9) == [] and core.state()["pending"] == 0


def test_daily_answers_retrain_while_detecting(learner):
    core = learner.core
    for i in range(12):
        visit(learner)
        for clip in core.learning()["pending"]:
            core.answer_clip(clip["id"], "caminaba" if i % 2 else "entro")
        if core.job:
            break
    assert core.job is None or learner.job()["error"]  # falta la otra categoría: lo dice y no inventa
    core.stop()
    for _ in range(4):
        learner.record("A1")
    core.job = None
    core.start()
    learner.play("reposo", 40)
    visit(learner)
    core.answer_clip(core.learning()["pending"][0]["id"], "caminaba")
    assert learner.job()["error"] is None and core.mode == "detect"
    assert core.learning()["fresh"] == 0 and "movimiento" in core.ctx["models"]
    assert "direccion" not in {m["task"] for m in core.store.models(core.profile["id"])}  # solo hay entradas


def test_leaving_the_room_empty_collects_reference_until_something_changes(learner):
    core = learner.core
    core.declare_empty(True)
    learner.play("movimiento", 20)  # la persona sale
    assert core.state()["empty"]
    learner.play("reposo", 25 * 60)
    empties = [r for r in core.store.recordings() if r["exercise"] == "Vida diaria"]
    assert len(empties) == 3 and all(r["labels"] == {"movimiento": "reposo", "estacionaria": "vacia"} for r in empties)
    learner.play("movimiento", 30)
    assert not core.state()["empty"]
    learner.play("reposo", 15 * 60)
    assert sum(r["exercise"] == "Vida diaria" for r in core.store.recordings()) == 3


def test_an_altered_moment_cannot_become_the_calm_reference(learner):
    visit(learner)
    clip = learner.core.learning()["pending"][0]["id"]
    for answer in ("vacia", "quieto", "otra"):
        with pytest.raises(ValueError):
            learner.core.answer_clip(clip, answer)
    learner.core.answer_clip(clip, "sento")
    assert learner.core.store.recordings()[-1]["labels"]["actividad"] == "sentarse_levantarse"


def test_everything_with_enough_examples_is_trained_together(learner):
    core, pid = learner.core, learner.core.profile["id"]
    from tests import synth
    for i in range(6):
        for answer, kind, door in (("entro", "movimiento", 1), ("salio", "movimiento", 2), ("quieto", "reposo", None), ("vacia", "reposo", None)):
            core._learn_from(pid, "marcado", synth.samples(kind, 35, seed=i * 7 + (door or 5)), 35.0, "5", answer, door)
    core._train_if_worth()
    assert learner.job()["error"] is None and core.mode == "detect"
    assert {m["task"] for m in core.store.models(pid)} == {"movimiento", "estacionaria", "zona", "direccion"}
