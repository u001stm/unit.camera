"""Locked owner school numeric QA v1. No detection, correction, image write or release.
Only trusted post-decode canonical sRGB RGB8 rectangles; no external dataset values.
"""
from __future__ import annotations
import hashlib, json, math, re
import numpy as np
from PIL import Image
SCHEMA="unit.school.numeric/1"
PROFILE={"white_B_target":95,"white_B_range":[90,99],"white_spread_p95_max":3,"material_clip_max":.01,
         "skin_B_target":87,"skin_B_range":[82,92],"skin_H_review_range":[18,22],"hue_reliability_min":.5,
         "ev_residual_aim":.10,"ev_residual_p95_max":.15,"ev_residual_max":.5,"neutral_deltaE00_max":2}
MAX_REGIONS=16; MAX_ROI_PIXELS=1_000_000
LINEAR=np.where(np.arange(256)/255<=.04045,np.arange(256)/255/12.92,((np.arange(256)/255+.055)/1.055)**2.4)
Y=np.array([.2126729,.7151522,.0721750]); MAT=np.array([[.4124564,.3575761,.1804375],Y,[.0193339,.1191920,.9503041]])
WHITE=np.array([.95047,1,1.08883])
class EvidenceHold(ValueError): pass
def need(ok,code):
    if not ok:raise EvidenceHold(code)
def is_sha(s):return isinstance(s,str) and re.fullmatch(r"[0-9a-f]{64}",s) is not None
def digest(obj):return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()).hexdigest()
def number(v,lo,hi):return type(v) in (int,float) and math.isfinite(v) and lo<=v<=hi
def label(s):return isinstance(s,str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,80}",s) is not None
def roi(im,r):
    need(type(r) is dict and r.get("operator_confirmed") is True and r.get("diffuse_only") is True,"ROI_UNVERIFIED")
    box=r.get("rect");need(type(box) is list and len(box)==4 and all(type(x) is int for x in box),"ROI_GEOMETRY")
    x,y,w,h=box;need(0<=x<w<=im.width and 0<=y<h<=im.height and w-x>=8 and h-y>=8 and (w-x)*(h-y)<=MAX_ROI_PIXELS,"ROI_GEOMETRY")
    a=np.asarray(im.crop(tuple(box)),dtype=np.uint8).reshape(-1,3);p=a.max(1);q=a.min(1);d=p.astype(np.int16)-q
    sat=np.divide(d,p,out=np.zeros_like(p,dtype=float),where=p>0);valid=(sat>=.10)&(d>=5)&(p>=20)&(p<255)
    l=LINEAR[a];lin_y=l@Y;xyz=l@MAT.T/WHITE;f=np.where(xyz>(6/29)**3,np.cbrt(xyz),xyz*(29/6)**2/3+4/29);lab=np.stack([116*f[:,1]-16,500*(f[:,0]-f[:,1]),200*(f[:,1]-f[:,2])],axis=1)
    rgb=a.astype(float);red,green,blue=rgb.T
    hue=(60*np.choose(a.argmax(1),[green-blue,blue-red+2*d,red-green+4*d])/np.maximum(d,1))%360
    hh=None
    if valid.any():
        v=np.mean(np.exp(1j*np.deg2rad(hue[valid])))
        if abs(v)>=.1:
            center=np.rad2deg(np.angle(v));hh=float((center+np.median((hue[valid]-center+180)%360-180))%360)
    return {"pixels":len(p),"B_median":float(np.median(p)*100/255),"B_p05":float(np.percentile(p,5)*100/255),"B_p95":float(np.percentile(p,95)*100/255),
            "spread_p95":float(np.percentile(d,95)),"clip_high_any":float((p==255).mean()),"clip_low_any":float((q==0).mean()),
            "hue_median":hh,"hue_reliability":float(valid.mean()),"linear_Y_median":float(np.median(lin_y)),"lab_D65_median":np.median(lab,axis=0).tolist()}
def neutral_de00(lab,target_l):
    # CIEDE2000 against a calibrated neutral (L*,0,0); dH=0, RT term vanishes.
    L,a,b=(float(x) for x in lab); c=math.hypot(a,b)/2; power=c**7
    g=.5*(1-math.sqrt(power/(power+25**7))); cp=math.hypot((1+g)*a,b); lm=(L+target_l)/2
    sl=1+.015*(lm-50)**2/math.sqrt(20+(lm-50)**2);sc=1+.045*cp/2
    return math.hypot((L-target_l)/sl,cp/sc)
def validate_anchor(a,*,role,light_block,recipe_sha,source_sha,roi_id):
    need(type(a) is dict and a.get("schema")==SCHEMA and a.get("operator_confirmed") is True and a.get("same_material_and_light") is True,"ANCHOR_UNVERIFIED")
    need(a.get("role")==role and a.get("roi_id")==roi_id and a.get("light_block")==light_block and a.get("recipe_sha256")==recipe_sha,"ANCHOR_CONTEXT")
    need(is_sha(a.get("source_sha256")) and a["source_sha256"]!=source_sha and is_sha(a.get("output_sha256")) and is_sha(a.get("icc_sha256")),"ANCHOR_IDENTITY")
    need(a.get("measurement_domain")=="CANONICAL_SRGB_RGB8" and number(a.get("linear_Y_median"),1e-12,1) and number(a.get("B_median"),0,100) and number(a.get("clip_high_any"),0,PROFILE["material_clip_max"]) and number(a.get("clip_low_any"),0,PROFILE["material_clip_max"]),"ANCHOR_MEASUREMENT")
    need(is_sha(a.get("sha256")) and a["sha256"]==digest({k:v for k,v in a.items() if k!="sha256"}),"ANCHOR_DIGEST")
    return a
def evaluate(im,*,spec,source_sha256,recipe_sha256,light_block,output_sha256,icc_sha256):
    out={"schema":SCHEMA,"profile_sha256":digest(PROFILE),"source_sha256":source_sha256,"recipe_sha256":recipe_sha256,"output_sha256":output_sha256,"icc_sha256":icc_sha256,"measurement_domain":"CANONICAL_SRGB_RGB8","light_block":light_block,"status":"HOLD_CORRECTION_EVIDENCE","reasons":[],"regions":[],"auto_apply":False,"can_release":False}
    try:
        need(isinstance(im,Image.Image) and im.mode=="RGB" and all(is_sha(x) for x in (source_sha256,recipe_sha256,output_sha256,icc_sha256)) and label(light_block),"BINDING")
        need(type(spec) is dict,"ROI_MISSING")
        need(spec.get("schema")==SCHEMA and spec.get("source_sha256")==source_sha256 and spec.get("recipe_sha256")==recipe_sha256 and spec.get("light_block")==light_block and spec.get("geometry")==list(im.size) and spec.get("orientation")==1,"ROI_BINDING")
        if "output_sha256" in spec:need(spec["output_sha256"]==output_sha256,"ROI_OUTPUT_BINDING")
        if spec.get("style")!="NORMAL_SCHOOL":
            out["status"]="PRESERVE_REVIEW";out["reasons"]=["OTHER_OR_UNKNOWN_LIGHT_INTENT"];return out
        need(spec.get("operator_confirmed_normal_light") is True,"LIGHT_UNVERIFIED")
        rois=spec.get("rois");need(type(rois) is list and 1<=len(rois)<=MAX_REGIONS,"ROI_MISSING_OR_LIMIT")
        expected=spec.get("expected_roles");need(type(expected) is list and expected and all(x in ("white","neutral","skin","same_material") for x in expected) and len(set(expected))==len(expected),"ROI_ROLES")
        need(any(x in ("white","neutral") for x in expected),"WHITE_OR_NEUTRAL_REQUIRED")
        seen=set();roles=set()
        for r in rois:
            need(type(r) is dict and label(r.get("id")) and r["id"] not in seen and r.get("role") in ("white","neutral","skin","same_material"),"ROI_ROLE_OR_DUPLICATE")
            rid=r["id"];role=r["role"];seen.add(rid);roles.add(role);v=roi(im,r);check={};warnings=[]
            if role=="white":
                check={"white_B":90<=v["B_median"]<=99,"white_spread_p95":v["spread_p95"]<=3,"material_clip":v["clip_high_any"]<=.01}
            if role=="neutral":
                need(r.get("calibrated_D65") is True and is_sha(r.get("calibration_sha256")) and number(r.get("target_Lstar"),0,100),"NEUTRAL_UNCALIBRATED")
                v["neutral_deltaE00"]=neutral_de00(v["lab_D65_median"],r["target_Lstar"]);check={"neutral_deltaE00":v["neutral_deltaE00"]<=2,"material_clip":v["clip_high_any"]<=.01}
            if role=="skin":
                check["material_clip"]=v["clip_high_any"]<=.01
                if r.get("owner_B87_appropriate") is True:
                    check["skin_B"]=82<=v["B_median"]<=92
                    if v["hue_reliability"]<.5 or v["hue_median"] is None: warnings.append("HUE_UNCERTAIN_REVIEW")
                    elif not 18<=v["hue_median"]<=22:warnings.append("HUE_OUTSIDE_REVIEW")
                else:need("anchor" in r,"INDIVIDUAL_ANCHOR_REQUIRED")
            if role=="same_material":need("anchor" in r,"SAME_LIGHT_ANCHOR_REQUIRED")
            if "anchor" in r:
                a=validate_anchor(r["anchor"],role=role,light_block=light_block,recipe_sha=recipe_sha256,source_sha=source_sha256,roi_id=rid)
                need(v["linear_Y_median"]>0 and v["clip_high_any"]<=.01 and v["clip_low_any"]<=.01,"EV_INVALID_CLIPPED")
                ev=math.log2(v["linear_Y_median"]/a["linear_Y_median"]);v["ev_residual"]=ev
                v["anchor_sha256"]=a["sha256"];check["ev_max"]=abs(ev)<=.5
                if abs(ev)>.15:warnings.append("EV_P95_TARGET_REVIEW")
                if role=="skin" and r.get("owner_B87_appropriate") is not True:check["individual_B"]=abs(v["B_median"]-a["B_median"])<=5
            out["regions"].append({"id":rid,"role":role,"rect":r["rect"],"measurement":v,"checks":check,"warnings":warnings})
            out["reasons"] += [rid+":"+k for k,b in check.items() if not b] + [rid+":"+w for w in warnings]
        need(set(expected)<=roles,"EXPECTED_ROLE_MISSING")
        out["status"]="REVIEW_EXCEPTION" if out["reasons"] else "REVIEW_TARGETS_MET"
    except EvidenceHold as exc:out["reasons"].append(str(exc))
    return out
def series(receipts):
    """Per-light-block exact residuals, no pooling faces or blocks for correction."""
    seen=set();vals=[];groups={};n_eligible=0;n_complete=0;n_unknown=0;n_exception=0
    for r in receipts:
        if r.get("schema")!=SCHEMA:continue
        n_eligible+=1;status=r.get("status")
        if status=="REVIEW_TARGETS_MET":n_complete+=1
        elif status=="REVIEW_EXCEPTION":n_exception+=1
        else:n_unknown+=1
        if status not in ("REVIEW_TARGETS_MET","REVIEW_EXCEPTION"):continue
        for q in r.get("regions",[]):
            v=q["measurement"];key=(r["source_sha256"],q["id"],v.get("anchor_sha256"))
            if "ev_residual" in v and key not in seen:
                seen.add(key);value=abs(v["ev_residual"]);vals.append(value);groups.setdefault(r.get("light_block","UNBOUND"),[]).append(value)
    def summary(v):
        p95=float(np.percentile(v,95)) if v else None;mx=max(v) if v else None
        return {"n":len(v),"p95":p95,"max":mx,"target_met":None if p95 is None else p95<=PROFILE["ev_residual_p95_max"] and mx<=PROFILE["ev_residual_max"],"aim_met":None if p95 is None else p95<=PROFILE["ev_residual_aim"]}
    all_obs=summary(vals);block_stats={k:summary(v) for k,v in sorted(groups.items())}
    return {"schema":SCHEMA,"frames_opted_in":n_eligible,"frames_targets_met":n_complete,"frames_review_exception":n_exception,"frames_unknown_or_preserve":n_unknown,
            "ev_n":all_obs["n"],"ev_abs_p95":all_obs["p95"],"ev_abs_max":all_obs["max"],"ev_target_met":None if not block_stats else all(x["target_met"] for x in block_stats.values()),"ev_aim_met":None if not block_stats else all(x["aim_met"] for x in block_stats.values()),"ev_blocks":block_stats,"ev_summary_is_descriptive":True,"auto_apply":False,"can_release":False}
