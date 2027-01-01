"""UNIT.RAW review-only shadow recipe. Standard library; never reads or writes images.
Reuses R02 fresh EV and robust block WB; R25 independent witness and abstention.
No inference of editor K/tint, skin targets or author intent from pixels.
"""
from __future__ import annotations
import hashlib
import json
import math
import statistics
import sys
from typing import Any

SCHEMA = "unit.raw.shadow-recipe/1.0"
INPUT_SCHEMA = "unit.raw.shadow-evidence/1.0"
POLICY = "R02-R25-conservative-review-v1"
CORE_API = "0.1.2"
MAX_EV = .50
MIN_LINEAR = .001
MAX_LINEAR = .97
PATCH_SPREAD = .11
BLOCK_SPREAD = .08
BLOCK_DRIFT = .125
WITNESS_SPREAD = .085
MAX_CLIP = .01

class InvalidEvidence(ValueError):
    pass

def require(ok: bool, reason: str) -> None:
    if not ok:
        raise InvalidEvidence(reason)

def canon(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("utf-8")

def sha(value: Any) -> str:
    return hashlib.sha256(canon(value)).hexdigest()

def exact_keys(x: Any, required: set[str], optional: set[str] = frozenset()) -> None:
    require(isinstance(x, dict) and required <= x.keys() <= required | optional,
            "SCHEMA_FIELDS")

def text(x: Any) -> str:
    require(isinstance(x, str) and 0 < len(x) <= 128 and x.isascii() and
            all(c.isalnum() or c in "_.:-" for c in x), "OPAQUE_ID")
    return x

def digest(x: Any) -> str:
    require(isinstance(x, str) and len(x) == 64 and
            all(c in "0123456789abcdef" for c in x), "SHA256")
    return x

def number(x: Any, low: float, high: float, reason: str = "NUMBER_RANGE") -> float:
    require(type(x) in (int, float) and math.isfinite(x) and low <= x <= high, reason)
    return float(x)

def flag(x: Any) -> bool:
    require(type(x) is bool, "BOOLEAN")
    return x

def med(values):
    return statistics.median(values)

def chroma(rgb):
    r, g, b = rgb
    return (math.log2(r/g), math.log2(b/g))

def chroma_span(a, b):
    # R02 spread of normalized log-channel ratios; green is the fixed origin.
    d = (a[0]-b[0], 0.0, a[1]-b[1])
    return max(d)-min(d)

def patch(raw: Any, *, spread: float = PATCH_SPREAD):
    require(isinstance(raw, list) and len(raw) == 5, "PATCH_COUNT")
    rgb = []
    for v in raw:
        require(isinstance(v, list) and len(v) == 3, "PATCH_RGB")
        vals = tuple(number(x, 0, 1, "PATCH_RANGE") for x in v)
        require(all(MIN_LINEAR < x < MAX_LINEAR for x in vals), "PATCH_DARK_OR_CLIPPED")
        rgb.append(vals)
    center = tuple(med([v[j] for v in rgb]) for j in range(3))
    good = sum(max(abs(math.log2(v[j]/center[j])) for j in range(3)) < spread for v in rgb)
    require(good >= 4, "PATCH_DISAGREEMENT")
    return center, good

def base_result(frame: dict, evidence_hash: str):
    return {"schema": SCHEMA, "policy": POLICY, "source_sha256": frame["source_sha256"],
            "frame_id": frame["frame_id"], "camera_key": frame["camera_key"],
            "profile_sha256": frame["profile_sha256"], "light_block_id": frame["light_block_id"],
            "input_sha256": evidence_hash, "status": "HOLD", "reasons": [],
            "controls": {"exposure_ev": None, "whites": None, "temperature_k": None, "tint": None},
            "evidence_grade": "NOT_EVALUABLE", "auto_apply": False, "can_release": False,
            "core_binding": {"api": CORE_API, "applicable": False,
                 "reason": "EDITOR_CONTROLS_REQUIRE_REVIEW_AND_CALIBRATED_ADAPTER"},
            "measurements": {}}

def finish(result: dict, status: str, reasons: list[str]) -> dict:
    result["status"] = status
    result["reasons"] = reasons
    result["recipe_sha256"] = sha(result)
    return result

def propose(payload: dict) -> dict:
    """Compute a shadow recipe from independently measured, explicitly trusted evidence.
    Invalid binding/schema raises InvalidEvidence; per-frame measurement failures return HOLD.
    Nothing is automatically applied, even on PROPOSE_REVIEW.
    """
    exact_keys(payload, {"schema", "frame", "block"})
    require(payload["schema"] == INPUT_SCHEMA, "INPUT_SCHEMA")
    frame = payload["frame"]
    exact_keys(frame, {"frame_id", "source_sha256", "camera_key", "profile_sha256", "light_block_id",
        "intent", "authored_settings", "metadata_verified", "reference_trusted", "subject_plane_verified",
        "neutral_region_id", "neutral_samples", "neutral_target_green", "witness_region_id",
        "witness_samples", "witness_target_green", "sampled_clip_fraction"}, {"white"})
    for k in ("frame_id", "camera_key", "light_block_id", "neutral_region_id", "witness_region_id"):
        text(frame[k])
    digest(frame["source_sha256"]); digest(frame["profile_sha256"])
    for k in ("authored_settings", "metadata_verified", "reference_trusted", "subject_plane_verified"):
        flag(frame[k])
    require(frame["intent"] in ("standard", "creative_dark", "unknown"), "INTENT")
    try:
        input_sha = sha(payload)
    except (ValueError, TypeError, OverflowError) as exc:
        raise InvalidEvidence("NONFINITE_OR_NON_JSON") from exc
    result = base_result(frame, input_sha)
    if frame["authored_settings"]:
        return finish(result, "PRESERVE", ["AUTHOR_SETTINGS_PRESERVED"])
    if frame["intent"] == "creative_dark":
        return finish(result, "PRESERVE", ["DECLARED_CREATIVE_DARK"])
    if frame["intent"] != "standard":
        return finish(result, "HOLD", ["INTENT_UNKNOWN"])
    if not frame["metadata_verified"] or not frame["reference_trusted"] or not frame["subject_plane_verified"]:
        return finish(result, "HOLD", ["TRUST_OR_SUBJECT_PLANE_MISSING"])
    try:
        block = payload["block"]
        exact_keys(block, {"camera_key", "profile_sha256", "light_block_id", "operator_calibrated",
                          "calibration_sha256", "temperature_k", "tint", "anchors"}, {"whites_response"})
        require(all(block[k] == frame[k] for k in ("camera_key", "profile_sha256", "light_block_id")),
                "BLOCK_BINDING_MISMATCH")
        require(flag(block["operator_calibrated"]), "EDITOR_WB_NOT_CALIBRATED")
        digest(block["calibration_sha256"])
        # Bounds come from the existing R19/R25 review envelope, not a direct sensor-to-editor conversion.
        temperature = number(block["temperature_k"], 2800, 8000, "EDITOR_K_RANGE")
        tint = number(block["tint"], -30, 30, "EDITOR_TINT_RANGE")
        anchors = block["anchors"]
        require(isinstance(anchors, list) and len(anchors) == 7, "BLOCK_ANCHOR_COUNT")
        seen_frames, seen_sha, axes = {frame["frame_id"]}, {frame["source_sha256"]}, []
        for anchor in anchors:
            exact_keys(anchor, {"frame_id", "source_sha256", "camera_key", "profile_sha256", "light_block_id",
                                "reference_trusted", "subject_plane_verified", "neutral_samples"})
            aid = text(anchor["frame_id"]); ah = digest(anchor["source_sha256"])
            require(aid not in seen_frames and ah not in seen_sha, "ANCHOR_DUPLICATE_OR_SELF")
            seen_frames.add(aid); seen_sha.add(ah)
            require(all(anchor[k] == frame[k] for k in ("camera_key", "profile_sha256", "light_block_id")),
                    "ANCHOR_BINDING_MISMATCH")
            trusted = flag(anchor["reference_trusted"]); plane = flag(anchor["subject_plane_verified"])
            if not (trusted and plane):
                continue
            try:
                center, _ = patch(anchor["neutral_samples"])
            except InvalidEvidence:
                continue
            axes.append(chroma(center))
        require(len(axes) >= 5, "BLOCK_ANCHOR_INSUFFICIENT")
        center = tuple(med([v[j] for v in axes]) for j in range(2))
        inliers = [a for a in axes if chroma_span(a, center) <= BLOCK_SPREAD]
        require(len(inliers) >= 5, "BLOCK_CHROMA_DISAGREEMENT")
        center = tuple(med([v[j] for v in inliers]) for j in range(2))
        neutral, neutral_good = patch(frame["neutral_samples"])
        require(frame["neutral_region_id"] != frame["witness_region_id"], "WITNESS_NOT_INDEPENDENT")
        witness, witness_good = patch(frame["witness_samples"])
        nt = number(frame["neutral_target_green"], .01, .90, "NEUTRAL_TARGET_RANGE")
        wt = number(frame["witness_target_green"], .01, .90, "WITNESS_TARGET_RANGE")
        ev = math.log2(nt / neutral[1])
        witness_ev = math.log2(wt / witness[1])
        drift = chroma_span(chroma(neutral), center)
        witness_chroma = chroma_span(chroma(neutral), chroma(witness))
        witness_ev_delta = abs(ev-witness_ev)
        clip = number(frame["sampled_clip_fraction"], 0, 1, "CLIP_FRACTION_RANGE")
        result["measurements"] = {"block_anchor_valid": len(axes), "block_anchor_inliers": len(inliers),
            "neutral_patch_inliers": neutral_good, "witness_patch_inliers": witness_good,
            "fresh_ev": round(ev, 6), "witness_ev": round(witness_ev, 6),
            "block_drift_log2": round(drift, 6), "witness_chroma_log2": round(witness_chroma, 6),
            "witness_ev_delta": round(witness_ev_delta, 6), "sampled_clip_fraction": clip,
            "calibration_sha256": block["calibration_sha256"]}
        require(abs(ev) <= MAX_EV, "EXPOSURE_OUTSIDE_REVIEW_ENVELOPE")
        require(drift <= BLOCK_DRIFT, "LIGHT_BLOCK_CHANGED")
        require(witness_chroma <= WITNESS_SPREAD and witness_ev_delta <= WITNESS_SPREAD,
                "INDEPENDENT_WITNESS_DISAGREEMENT")
        require(clip < MAX_CLIP, "SAMPLED_CLIPPING_REVIEW")
        whites = None
        reasons = ["RULE_BASED_REVIEW_ONLY"]
        if "white" not in frame or "whites_response" not in block:
            reasons.append("WHITES_NO_CALIBRATED_EVIDENCE")
        else:
            white = frame["white"]; response = block["whites_response"]
            exact_keys(white, {"region_id", "samples", "target_green", "trusted"})
            rid = text(white["region_id"])
            require(rid not in (frame["neutral_region_id"], frame["witness_region_id"]), "WHITE_NOT_INDEPENDENT")
            require(flag(white["trusted"]), "WHITE_NOT_TRUSTED")
            exact_keys(response, {"calibration_sha256", "profile_sha256", "camera_key", "ev_per_unit", "max_abs_units"})
            digest(response["calibration_sha256"])
            require(response["camera_key"] == frame["camera_key"] and response["profile_sha256"] == frame["profile_sha256"], "WHITE_CALIBRATION_BINDING")
            slope = number(response["ev_per_unit"], .0001, .2, "WHITE_RESPONSE_RANGE")
            max_units = number(response["max_abs_units"], 0, 20, "WHITE_REVIEW_RANGE")
            white_center, white_good = patch(white["samples"])
            target = number(white["target_green"], .2, .95, "WHITE_TARGET_RANGE")
            predicted = white_center[1] * 2**ev
            require(chroma_span(chroma(white_center), chroma(neutral)) <= WITNESS_SPREAD,
                    "WHITE_CHROMA_DISAGREEMENT")
            # Conservative channel headroom before and after the calibrated white adjustment.
            require(max(white_center) * 2**ev < MAX_LINEAR and
                    max(white_center) * target / white_center[1] < MAX_LINEAR,
                    "WHITE_HEADROOM_REVIEW")
            residual = math.log2(target/predicted)
            proposed = residual/slope
            result["measurements"].update({"white_patch_inliers": white_good,
                "predicted_white_green": round(predicted, 6), "white_residual_ev": round(residual, 6),
                "white_response_sha256": response["calibration_sha256"]})
            require(abs(proposed) <= max_units, "WHITE_OUTSIDE_REVIEW_ENVELOPE")
            whites = round(proposed, 4)
        result["controls"] = {"exposure_ev": round(ev, 6), "whites": whites,
                              "temperature_k": round(temperature, 3), "tint": round(tint, 4)}
        result["evidence_grade"] = "CALIBRATED_REVIEW_ONLY"
        return finish(result, "PROPOSE_REVIEW", reasons)
    except InvalidEvidence as exc:
        return finish(result, "HOLD", [str(exc)])

def verify_recipe(recipe: dict, expected_source_sha256: str) -> bool:
    """Pure integrity check; success is not permission to apply or release."""
    try:
        digest(expected_source_sha256)
        exact_keys(recipe, {"schema", "policy", "source_sha256", "frame_id", "camera_key", "profile_sha256",
            "light_block_id", "input_sha256", "status", "reasons", "controls", "evidence_grade",
            "auto_apply", "can_release", "core_binding", "measurements", "recipe_sha256"})
        digest(recipe["input_sha256"]); digest(recipe["profile_sha256"]); digest(recipe["recipe_sha256"])
        require(recipe["schema"] == SCHEMA and recipe["policy"] == POLICY and
                recipe["source_sha256"] == expected_source_sha256 and
                recipe["auto_apply"] is False and recipe["can_release"] is False and
                recipe["core_binding"]["applicable"] is False and
                recipe["status"] in ("HOLD", "PRESERVE", "PROPOSE_REVIEW"), "RECIPE_BINDING")
        require(recipe["recipe_sha256"] == sha({k:v for k,v in recipe.items() if k != "recipe_sha256"}), "RECIPE_DIGEST")
        require(set(recipe["controls"]) == {"exposure_ev", "whites", "temperature_k", "tint"}, "CONTROLS")
        if recipe["status"] != "PROPOSE_REVIEW":
            require(all(v is None for v in recipe["controls"].values()), "HOLD_CONTROLS")
        else:
            c = recipe["controls"]
            number(c["exposure_ev"], -.5, .5); number(c["temperature_k"], 2800, 8000)
            number(c["tint"], -30, 30)
            if c["whites"] is not None: number(c["whites"], -20, 20)
        return True
    except (KeyError, TypeError, ValueError, OverflowError):
        return False

def unique_object(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out, "DUPLICATE_JSON_KEY")
        out[key] = value
    return out

def reject_constant(value):
    raise InvalidEvidence("NONFINITE_JSON")

def main() -> int:
    try:
        data = sys.stdin.read(131073)
        require(len(data) <= 131072, "INPUT_TOO_LARGE")
        payload = json.loads(data, object_pairs_hook=unique_object, parse_constant=reject_constant)
        sys.stdout.write(canon(propose(payload)).decode() + "\n")
        return 0
    except (InvalidEvidence, ValueError, TypeError, OverflowError) as exc:
        # Input-schema fault is not silently turned into an accepted proposal.
        sys.stdout.write(canon({"schema": SCHEMA, "status": "INPUT_HOLD", "reason": str(exc)[:80],
                                "auto_apply": False, "can_release": False}).decode() + "\n")
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
