"""Display-only, fixed-light JPEG preview candidate. Not a RAW recipe or release gate."""
from __future__ import annotations
import hashlib, io, math, time
from typing import Any
import numpy as np
from PIL import Image, ImageChops, ImageFile
import school_numeric as q
from srgb import SHA256 as PINNED_ICC_SHA
from unit_raw_shadow_recipe import patch, chroma, chroma_span, InvalidEvidence

CAL="unit.camera.preview-calibration/1"
CTX="unit.camera.preview-frame/1"
REF="unit.camera.preview-reference/1"
RECEIPT="unit.camera.preview-receipt/1"
POLICY="fixed-display-srgb-v1"
CORE_NUMERIC_COMMIT="17364bb651f9e3187e710edb7062bfbccd300252"
MAX_BYTES=12*1024*1024
MAX_PIXELS=4_194_304
Q=95
ROLES=("neutral","witness","white")
BIND=("camera_key","camera_profile_sha256","base_recipe_sha256","light_block_id","icc_sha256","geometry","orientation")
SHADOW={"schema":"unit.raw.shadow-recipe/1.0","status":"HOLD","reason":"JPEG_DISPLAY_ONLY_REQUIRES_INDEPENDENT_CALIBRATED_RAW_EVIDENCE","controls":{"exposure_ev":None,"whites":None,"temperature_k":None,"tint":None},"can_release":False,"auto_apply":False}

class Hold(ValueError): pass
def need(ok,reason):
    if not ok: raise Hold(reason)
def sha(data): return hashlib.sha256(data).hexdigest()
def seal(doc): return {**doc,"receipt_sha256":q.digest(doc)}
def validseal(doc,expected):
    try:
        return isinstance(doc,dict) and q.is_sha(expected) and doc.get("receipt_sha256")==expected and q.digest({k:v for k,v in doc.items() if k!="receipt_sha256"})==expected
    except (ValueError,TypeError,OverflowError): return False

def decode(data):
    need(isinstance(data,bytes) and 0<len(data)<=MAX_BYTES and data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"),"JPEG_BOUNDS_OR_TRUNCATED")
    need(not ImageFile.LOAD_TRUNCATED_IMAGES,"UNSAFE_DECODER_CONFIGURATION")
    try:
        im=Image.open(io.BytesIO(data))
        need(im.format=="JPEG" and im.mode=="RGB" and im.width*im.height<=MAX_PIXELS and min(im.size)>=32,"JPEG_MODE_OR_GEOMETRY")
        im.load()
        ori=im.getexif().get(274)
        return im,{"geometry":list(im.size),"orientation":ori,"icc":im.info.get("icc_profile"),"exif":im.info.get("exif")}
    except Hold: raise
    except Exception as exc: raise Hold("JPEG_DECODE_FAILED") from exc

def validate_context(ctx,data,meta,schema):
    need(isinstance(ctx,dict) and ctx.get("schema")==schema,"CONTEXT_SCHEMA")
    need(ctx.get("source_sha256")==sha(data) and ctx.get("jpeg_sha256")==sha(data),"SOURCE_JPEG_BINDING")
    need(all(q.label(ctx.get(k)) for k in ("camera_key","light_block_id","capture_id","session_id")),"CONTEXT_IDENTIFIERS")
    need(all(q.is_sha(ctx.get(k)) for k in ("camera_profile_sha256","base_recipe_sha256","metadata_receipt_sha256","authority_receipt_sha256")),"CONTEXT_DIGESTS")
    need(ctx.get("geometry")==meta["geometry"] and ctx.get("orientation")==meta["orientation"]==1 and type(ctx.get("orientation")) is int,"GEOMETRY_OR_ORIENTATION")
    need(isinstance(meta["icc"],bytes) and ctx.get("icc_sha256")==sha(meta["icc"])==PINNED_ICC_SHA,"ICC_UNVERIFIED")
    need(ctx.get("intent")=="NORMAL_SCHOOL" and ctx.get("authored_settings") is False,"INTENT_OR_AUTHOR_PRESERVE")
    need(ctx.get("operator_confirmed_normal_light") is True and ctx.get("metadata_verified") is True and ctx.get("same_light_verified") is True,"LIGHT_OR_META_UNVERIFIED")

def rectangles(im,ctx):
    roles=ctx.get("rois")
    need(isinstance(roles,dict) and set(ROLES)<=set(roles)<=set(ROLES)|{"skin"},"REFERENCE_ROI_REQUIRED")
    seen=[]
    for k,r in roles.items():
        need(isinstance(r,dict) and r.get("operator_confirmed") is True and r.get("diffuse_only") is True and r.get("same_material_and_subject_plane") is True,"ROI_UNVERIFIED")
        rect=r.get("rect")
        need(isinstance(rect,list) and len(rect)==4 and all(type(x) is int for x in rect),"ROI_GEOMETRY")
        x,y,u,v=rect
        need(0<=x<u<=im.width and 0<=y<v<=im.height and u-x>=20 and v-y>=20 and (u-x)*(v-y)<=q.MAX_ROI_PIXELS,"ROI_GEOMETRY")
        need(all(max(x,a)>=min(u,c) or max(y,b)>=min(v,d) for a,b,c,d in seen),"ROI_OVERLAP")
        seen.append(rect)
        if k=="skin": need(r.get("owner_B87_appropriate") is True,"SKIN_REVIEW_ANCHOR_REQUIRED")
    return roles

def measure(im,roles):
    result={}
    for k in ROLES:
        r=roles[k]; x,y,u,v=r["rect"]; w=u-x; h=v-y
        tw=max(4,w//5); th=max(4,h//5); samples=[]
        for fx,fy in ((.2,.2),(.8,.2),(.5,.5),(.2,.8),(.8,.8)):
            xx=x+int(w*fx)-tw//2; yy=y+int(h*fy)-th//2
            a=np.asarray(im.crop((xx,yy,xx+tw,yy+th)))
            need(a.shape==(th,tw,3),"ROI_TILE_GEOMETRY")
            need(float(np.any(a==255,axis=2).mean())<=.01 and float(np.any(a==0,axis=2).mean())<=.01,"ROI_CLIPPED")
            samples.append([float(z) for z in np.median(q.LINEAR[a],axis=(0,1))])
        try: rgb,good=patch(samples)
        except InvalidEvidence as exc: raise Hold("PATCH_"+str(exc)) from exc
        metrics=q.roi(im,r)
        need(metrics["clip_high_any"]<=.01 and metrics["clip_low_any"]<=.01,"ROI_CLIPPED")
        result[k]={"linear_rgb":list(rgb),"tiles_inlier":good,"metric":metrics}
    return result

def linear_lstar(L):
    need(q.number(L,15,96),"NEUTRAL_TARGET")
    return ((L+16)/116)**3 if L>8 else L/(24389/27)

def check_targets(m,targets):
    w=m["white"]["metric"];n=m["neutral"]["metric"];v=m["witness"]["metric"]
    need(90<=w["B_median"]<=99 and w["spread_p95"]<=3 and w["clip_high_any"]<=.01,"WHITE_TARGET_HOLD")
    de_n=q.neutral_de00(n["lab_D65_median"],targets["neutral_Lstar"])
    de_w=q.neutral_de00(v["lab_D65_median"],targets["witness_Lstar"])
    need(de_n<=2 and de_w<=2,"NEUTRAL_OR_WITNESS_DE00_HOLD")
    residual={}
    for k in ROLES:
        target=targets["linear_Y"][k]; val=m[k]["metric"]["linear_Y_median"]
        need(val>0 and target>0,"EV_UNDEFINED")
        residual[k]=math.log2(val/target)
    need(max(map(abs,residual.values()))<=.15,"SAME_LIGHT_EV_HOLD")
    return {"white_B":w["B_median"],"white_spread_p95":w["spread_p95"],"white_hi_clip":w["clip_high_any"],"neutral_de00":de_n,"witness_de00":de_w,"residual_EV":residual}

def full_clip(im):
    a,b,c=im.split()
    high=ImageChops.lighter(ImageChops.lighter(a,b),c).histogram()[255]
    low=ImageChops.darker(ImageChops.darker(a,b),c).histogram()[0]
    return int(high),int(low)

def lut_for(gains):
    # One fixed, global multiplier per canonical DISPLAY-linear sRGB channel.
    # Not RAW camera multipliers, and not an editor's Temperature/Tint/Exposure control.
    out=[]
    for g in gains:
        y=np.clip(q.LINEAR*g,0,1)
        s=np.where(y<=.0031308,12.92*y,1.055*y**(1/2.4)-.055)
        out.extend(np.rint(np.clip(s,0,1)*255).astype(np.uint8).tolist())
    return out

def make_candidate(im,meta,lut):
    corrected=im.point(lut)
    # Encode one separate display JPEG. Final school RAW master remains unrelated.
    out=io.BytesIO()
    corrected.save(out,format="JPEG",quality=Q,subsampling=0,optimize=False,icc_profile=meta["icc"],exif=meta["exif"])
    blob=out.getvalue()
    check,actual=decode(blob)
    need(actual==meta,"OUTPUT_METADATA_OR_GEOMETRY_MISMATCH")
    before,after=full_clip(im),full_clip(check)
    need(after[0]<=before[0] and after[1]<=before[1],"POST_ENCODE_CLIPPING_GROWTH")
    return blob,check

def calibrate(reference:bytes,ctx:dict):
    im,meta=decode(reference);validate_context(ctx,reference,meta,REF)
    need(ctx.get("independent_D65_calibration_confirmed") is True and q.is_sha(ctx.get("calibration_evidence_sha256")),"CALIBRATION_UNVERIFIED")
    roles=rectangles(im,ctx); m=measure(im,roles)
    target_L=ctx.get("targets"); need(isinstance(target_L,dict) and set(target_L)=={"neutral_Lstar","witness_Lstar"},"CALIBRATION_TARGET")
    nY=linear_lstar(target_L["neutral_Lstar"]);wY=linear_lstar(target_L["witness_Lstar"])
    targets={**target_L,"linear_Y":{"neutral":nY,"witness":wY,"white":float(q.LINEAR[242])}}
    gains=nY/np.array(m["neutral"]["linear_rgb"]); lg=np.log2(gains)
    need(abs(lg[1])<=.5 and max(abs(lg[0]-lg[1]),abs(lg[2]-lg[1]))<=.2,"GAIN_ENVELOPE")
    for k in ("witness","white"):
        need(chroma_span(chroma(m["neutral"]["linear_rgb"]),chroma(m[k]["linear_rgb"]))<=.085,"CAL_REFERENCE_CHROMA_DISAGREEMENT")
        pred=np.asarray(m[k]["linear_rgb"])*gains
        need(float(pred.max())<.97 and max(abs(np.log2(pred/targets["linear_Y"][k])))<=.12,"CAL_REFERENCE_WITNESS_OR_HEADROOM")
    lut=lut_for(gains)
    _,candidate=make_candidate(im,meta,lut)
    checked=check_targets(measure(candidate,roles),targets)
    cal={"schema":CAL,"policy":POLICY,**{k:ctx[k] for k in BIND},"reference_sha256":sha(reference),"reference_context_sha256":q.digest(ctx),"calibration_evidence_sha256":ctx["calibration_evidence_sha256"],"authority_receipt_sha256":ctx["authority_receipt_sha256"],"reference_linear_rgb":{k:m[k]["linear_rgb"] for k in ROLES},"targets":targets,"display_linear_gains":gains.tolist(),"lut_sha256":sha(bytes(lut)),"reference_quality":checked,"can_release":False,"auto_apply":False}
    return seal(cal)

def frame_reason(current,cal):
    logs={}
    for k in ROLES:
        a=np.asarray(current[k]["linear_rgb"]); b=np.asarray(cal["reference_linear_rgb"][k]); d=np.log2(a/b)
        need(float(max(abs(d)))<=.15,"CHANGED_LIGHT_OR_MATERIAL_EV")
        need(chroma_span(chroma(a),chroma(b))<=.125,"CHANGED_LIGHT_CHROMA")
        logs[k]=float(d[1])
    need(max(abs(logs[k]-logs["neutral"]) for k in ("witness","white"))<=.085,"FRAME_WITNESS_DISAGREEMENT")

def preview(source:bytes,ctx:dict,cal:dict,*,expected_calibration_sha256:str):
    t0=time.perf_counter_ns(); stage={}; output=None; source_hash=sha(source) if isinstance(source,bytes) else None
    receipt={"schema":RECEIPT,"policy":POLICY,"source_sha256":source_hash,"output_sha256":None,"calibration_sha256":expected_calibration_sha256,"status":"HOLD_INVALID_SOURCE","reasons":[],"metrics":None,"skin_review":None,"can_release":False,"auto_apply_master":False,"shadow_raw":SHADOW.copy()}
    def tick(k):
        stage[k]=(time.perf_counter_ns()-t0)/1e6
    try:
        im,meta=decode(source);output=source;receipt["status"]="UNCHANGED_HOLD";tick("decode")
        validate_context(ctx,source,meta,CTX)
        need(validseal(cal,expected_calibration_sha256) and cal.get("schema")==CAL and cal.get("policy")==POLICY,"CALIBRATION_BINDING")
        need(all(cal.get(k)==ctx.get(k) for k in BIND) and ctx.get("reference_sha256")==cal.get("reference_sha256") and ctx.get("calibration_sha256")==expected_calibration_sha256,"REFERENCE_CONTEXT_SWAP")
        need(source_hash!=cal["reference_sha256"],"REFERENCE_NOT_INDEPENDENT")
        roles=rectangles(im,ctx); current=measure(im,roles); frame_reason(current,cal);tick("validate")
        gains=cal.get("display_linear_gains")
        need(isinstance(gains,list) and len(gains)==3 and all(q.number(g,.5,2) for g in gains),"CAL_GAIN")
        lg=np.log2(gains);need(abs(lg[1])<=.5 and max(abs(lg[0]-lg[1]),abs(lg[2]-lg[1]))<=.2,"CAL_GAIN")
        lut=lut_for(gains);need(sha(bytes(lut))==cal.get("lut_sha256"),"CAL_LUT_BINDING")
        if lut==list(range(256))*3:
            metrics=check_targets(current,cal["targets"]); candidate=im; blob=source; status="UNCHANGED_BASELINE"
        else:
            blob,candidate=make_candidate(im,meta,lut);metrics=check_targets(measure(candidate,roles),cal["targets"]);status="PREVIEW_CORRECTED_CANDIDATE"
        tick("transform_encode_verify")
        if "skin" in roles:
            v=q.roi(candidate,roles["skin"]); warns=[]
            if not 82<=v["B_median"]<=92:warns.append("SKIN_B_REVIEW")
            if v["hue_reliability"]<.5 or v["hue_median"] is None or not 18<=v["hue_median"]<=22:warns.append("SKIN_HUE_REVIEW")
            receipt["skin_review"]={"B":v["B_median"],"hue":v["hue_median"],"warnings":warns,"review_only":True}
        output=blob;receipt["status"]=status;receipt["metrics"]=metrics
    except (Hold, q.EvidenceHold, InvalidEvidence) as exc: receipt["reasons"]=[str(exc)]
    except (TypeError,KeyError,OverflowError,ValueError) as exc: receipt["reasons"]=["MALFORMED_EVIDENCE"]
    receipt["output_sha256"]=sha(output) if output is not None else None
    receipt["output_bytes"]=len(output) if output is not None else 0
    receipt["source_bytes"]=len(source) if isinstance(source,bytes) else 0
    receipt["source_preserved"]=True
    tick("total");receipt["elapsed_cumulative_ms"]=stage
    return output,receipt

def block_summary(receipts):
    out={}
    for r in receipts:
        # Only exact calibrated observations; unknowns are explicitly absent, never passing.
        if r["metrics"] is not None:
            k=r["calibration_sha256"];out.setdefault(k,set())
            for role,x in r["metrics"]["residual_EV"].items():
                out[k].add((r["source_sha256"],role,abs(x)))
    result={}
    for k,obs in out.items():
        vals=[z[2] for z in obs];p95=float(np.percentile(vals,95));mx=max(vals)
        result[k]={"n":len(vals),"p95":p95,"max":mx,"target_met":p95<=.15 and mx<=.5}
    return {"blocks":result,"observed":sum(x["n"] for x in result.values()),"unknown_or_hold":sum(r["metrics"] is None for r in receipts),"all_measured_blocks_target_met":all(x["target_met"] for x in result.values()) if result else None,"can_release":False}


TICKET="unit.camera.preview-ticket/1"
def capture_preview(event, source, ticket, frame_evidence, cal, *, expected_ticket_sha256):
    """Historical capture-ticket binding. Caller obtains ticket from trusted local ledger."""
    # Never read current visible pupil or current light block. Only immutable issued ticket.
    # External metadata/source verification and authority trust remain caller duties.
    try:
        need(validseal(ticket,expected_ticket_sha256) and ticket.get("schema")==TICKET,"CAPTURE_TICKET_BINDING")
        need(isinstance(event,dict) and event.get("version")==1 and event.get("mime")=="image/jpeg" and event.get("bytes")==len(source),"CAPTURE_EVENT")
        need(event.get("source_id")==event.get("sha256")==sha(source),"CAPTURE_EVENT_SOURCE")
        keys=("capture_id","source_session_id","generation","issued_ns")
        need(all(event.get(k)==ticket.get(k) for k in keys) and all(q.label(ticket.get(k)) for k in keys[:3]) and type(ticket.get("issued_ns")) is int and ticket["issued_ns"]>=0,"CAPTURE_TICKET_EVENT_MISMATCH")
        need(isinstance(frame_evidence,dict) and frame_evidence.get("source_sha256")==sha(source) and frame_evidence.get("capture_id")==ticket["capture_id"] and frame_evidence.get("session_id")==ticket["source_session_id"],"CAPTURE_FRAME_EVIDENCE_MISMATCH")
        need(all(frame_evidence.get(k)==ticket.get(k) for k in ("light_block_id","base_recipe_sha256","calibration_sha256","reference_sha256","camera_key","camera_profile_sha256","icc_sha256","geometry","orientation")),"CAPTURE_RECIPE_CHANGED")
        out,receipt=preview(source,frame_evidence,cal,expected_calibration_sha256=ticket["calibration_sha256"])
    except (Hold,ValueError,TypeError,KeyError) as exc:
        # Mismatched capture association must never produce a displayable frame.
        # The transport still retains immutable source bytes; quarantine/reconcile there.
        out=None;status="HOLD_CAPTURE_BINDING"
        receipt={"schema":RECEIPT,"policy":POLICY,"status":status,"reasons":[str(exc) if isinstance(exc,Hold) else "MALFORMED_CAPTURE_BINDING"],"source_sha256":sha(source) if isinstance(source,bytes) else None,"output_sha256":sha(out) if out is not None else None,"can_release":False,"auto_apply_master":False,"shadow_raw":SHADOW.copy(),"metrics":None}
    receipt["capture_ticket_sha256"]=expected_ticket_sha256
    receipt["capture_id"]=event.get("capture_id") if isinstance(event,dict) else None
    receipt["source_session_id"]=event.get("source_session_id") if isinstance(event,dict) else None
    return out,receipt


def project_correction(event, receipt):
    """Core v1 capture receipt projection: no source/identity fields changed."""
    need(isinstance(event,dict) and event.get("version")==1 and isinstance(receipt,dict),"PROJECTION_SCHEMA")
    need(event.get("capture_id")==receipt.get("capture_id") and event.get("source_session_id")==receipt.get("source_session_id"),"PROJECTION_CAPTURE")
    need(event.get("source_id")==event.get("sha256")==receipt.get("source_sha256"),"PROJECTION_SOURCE")
    return {**event,"correction":{k:receipt.get(k) for k in ("schema","policy","status","reasons","source_sha256","output_sha256","calibration_sha256","capture_ticket_sha256","metrics","skin_review","can_release","auto_apply_master","shadow_raw")}}
