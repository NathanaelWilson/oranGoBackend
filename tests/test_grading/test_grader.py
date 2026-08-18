"""
Unit test untuk app.grading.rules & app.grading.grader — pakai nilai
sintetis (bukan foto asli) supaya cepat dan tidak tergantung vision.
"""

from app.grading import rules
from app.grading.grader import calculate_grade, grade_fruit
from app.models.threshold_config import ThresholdConfig


def test_score_size_bounds():
    assert rules.score_size(rules.SIZE_MIN_CM - 1) == 0.0
    assert rules.score_size(rules.SIZE_MAX_CM + 1) == 1.0
    mid = (rules.SIZE_MIN_CM + rules.SIZE_MAX_CM) / 2
    assert 0.0 < rules.score_size(mid) < 1.0


def test_score_color_bounds():
    assert rules.score_color(rules.COLOR_MIN_PCT - 1) == 0.0
    assert rules.score_color(rules.COLOR_MAX_PCT + 1) == 1.0


def test_score_weight_bounds():
    assert rules.score_weight(rules.WEIGHT_MIN_G - 1) == 0.0
    assert rules.score_weight(rules.WEIGHT_MAX_G + 1) == 1.0


def test_score_to_grade_best_and_worst():
    assert rules.score_to_grade(1.0) == 1
    assert rules.score_to_grade(0.0) == 5


def test_calculate_grade_best_case_returns_grade_1():
    result = calculate_grade(
        device_id="esp32-test",
        batch_id=None,
        timestamp="2026-08-11T10:00:00Z",
        diameter_cm=rules.SIZE_MAX_CM,
        orange_percentage=rules.COLOR_MAX_PCT,
        weight_grams=rules.WEIGHT_MAX_G,
    )
    assert result.grade == 1
    assert result.final_score == 1.0
    assert set(result.factor_scores.keys()) == {"size", "color", "weight"}


def test_calculate_grade_worst_case_returns_grade_5():
    result = calculate_grade(
        device_id="esp32-test",
        batch_id=None,
        timestamp="2026-08-11T10:00:00Z",
        diameter_cm=0.0,
        orange_percentage=0.0,
        weight_grams=0.0,
    )
    assert result.grade == 5
    assert result.final_score == 0.0


def test_calculate_grade_to_dict_roundtrip():
    result = calculate_grade(
        device_id="esp32-test",
        batch_id=1,  # int -- FK ke tabel `batch` Vapor (ERD_OranGo.svg), bukan string
        timestamp="2026-08-11T10:00:00Z",
        diameter_cm=6.0,
        orange_percentage=60.0,
        weight_grams=120.0,
    )
    payload = result.to_dict()
    assert payload["device_id"] == "esp32-test"
    assert payload["batch_id"] == 1
    assert payload["grade"] in (1, 2, 3, 4, 5)
    assert "size" in payload["factors"]


# =====================================================================
# WEAKEST-LINK OVERRIDE -- lihat rules.cap_grade_from_weakest_factor &
# 04-Research/Grading Algorithm Simulation.md di Obsidian vault untuk
# reasoning lengkap kenapa rule ini ditambahkan.
# =====================================================================

def test_undersized_fruit_forced_to_grade_5_despite_perfect_weight_and_color():
    # Diameter tepat di SIZE_MIN_CM (score_size=0.0, floor) -- tanpa
    # override ini, weight+color maksimal cukup buat lolos grade 2.
    result = calculate_grade(
        device_id="esp32-test",
        batch_id=None,
        timestamp="2026-08-11T10:00:00Z",
        diameter_cm=rules.SIZE_MIN_CM,
        orange_percentage=rules.COLOR_MAX_PCT,
        weight_grams=rules.WEIGHT_MAX_G,
    )
    assert result.grade == 5


def test_underweight_fruit_forced_to_grade_5_despite_perfect_size_and_color():
    result = calculate_grade(
        device_id="esp32-test",
        batch_id=None,
        timestamp="2026-08-11T10:00:00Z",
        diameter_cm=rules.SIZE_MAX_CM,
        orange_percentage=rules.COLOR_MAX_PCT,
        weight_grams=rules.WEIGHT_MIN_G,
    )
    assert result.grade == 5


def test_marginally_small_and_light_fruit_capped_at_grade_4():
    # Kasus kalibrasi eksplisit: diameter 5.3cm & berat 90g harus sudah
    # turun ke grade 4 walau warna sempurna -- ini bukan floor (score>0.15)
    # tapi cukup rendah (score<=0.25) buat kena tier kedua.
    result = calculate_grade(
        device_id="esp32-test",
        batch_id=None,
        timestamp="2026-08-11T10:00:00Z",
        diameter_cm=5.3,
        orange_percentage=rules.COLOR_MAX_PCT,
        weight_grams=90.0,
    )
    assert result.grade == 4


def test_normal_case_unaffected_by_weakest_link_override():
    # Semua faktor di atas FACTOR_LOW_SCORE -- grade sepenuhnya dari
    # weighted average, sama seperti sebelum override ditambahkan.
    result = calculate_grade(
        device_id="esp32-test",
        batch_id=None,
        timestamp="2026-08-11T10:00:00Z",
        diameter_cm=6.0,
        orange_percentage=60.0,
        weight_grams=120.0,
    )
    assert rules.cap_grade_from_weakest_factor(
        min(fs.score for fs in result.factor_scores.values())
    ) == 1
    assert result.grade == rules.score_to_grade(result.final_score)


# =====================================================================
# ThresholdConfig -- batas dinamis dari Vapor (ERD_OranGo, aturan_threshold)
# lihat 03-Decisions/Integrasi ERD Vapor - Threshold, Batch, Bentuk Wajar.md
# =====================================================================

def test_threshold_config_default_matches_rules_constants():
    cfg = ThresholdConfig.default()
    assert cfg.size_min_cm == rules.SIZE_MIN_CM
    assert cfg.size_max_cm == rules.SIZE_MAX_CM
    assert cfg.weight_min_g == rules.WEIGHT_MIN_G
    assert cfg.weight_max_g == rules.WEIGHT_MAX_G
    assert cfg.color_min_pct == rules.COLOR_MIN_PCT
    assert cfg.color_max_pct == rules.COLOR_MAX_PCT


def test_threshold_config_from_vapor_response_maps_fields():
    cfg = ThresholdConfig.from_vapor_response({
        "diameter_min": "5.0",
        "diameter_maks": "9.0",
        "berat_min": "70.0",
        "berat_maks": "200.0",
        "warna_oranye": "40.0",
    })
    assert cfg.size_min_cm == 5.0
    assert cfg.size_max_cm == 9.0
    assert cfg.weight_min_g == 70.0
    assert cfg.weight_max_g == 200.0
    assert cfg.color_min_pct == 40.0
    # color_max_pct tidak ada kolomnya di Vapor -- tetap fallback ke rules.py
    assert cfg.color_max_pct == rules.COLOR_MAX_PCT


def test_custom_thresholds_actually_change_the_score():
    # Diameter 6.0cm netral di bounds default (4.5-8.0), tapi jadi MAKSIMAL
    # (skor 1.0) kalau bounds custom bikin 6.0 jadi batas atasnya.
    narrow_bounds = ThresholdConfig(
        size_min_cm=4.5, size_max_cm=6.0,
        weight_min_g=rules.WEIGHT_MIN_G, weight_max_g=rules.WEIGHT_MAX_G,
        color_min_pct=rules.COLOR_MIN_PCT, color_max_pct=rules.COLOR_MAX_PCT,
    )
    result_default = calculate_grade(
        device_id="esp32-test", batch_id=None, timestamp="2026-08-11T10:00:00Z",
        diameter_cm=6.0, orange_percentage=60.0, weight_grams=120.0,
    )
    result_narrow = calculate_grade(
        device_id="esp32-test", batch_id=None, timestamp="2026-08-11T10:00:00Z",
        diameter_cm=6.0, orange_percentage=60.0, weight_grams=120.0,
        thresholds=narrow_bounds,
    )
    assert result_default.factor_scores["size"].score < 1.0
    assert result_narrow.factor_scores["size"].score == 1.0
    assert result_narrow.final_score > result_default.final_score


def test_grade_fruit_accepts_thresholds_too():
    custom = ThresholdConfig(
        size_min_cm=4.5, size_max_cm=6.0,
        weight_min_g=rules.WEIGHT_MIN_G, weight_max_g=rules.WEIGHT_MAX_G,
        color_min_pct=rules.COLOR_MIN_PCT, color_max_pct=rules.COLOR_MAX_PCT,
    )
    result = grade_fruit(6.0, 60.0, 120.0, thresholds=custom)
    assert result["factors"]["size"] == 1.0
