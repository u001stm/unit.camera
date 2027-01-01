"""No-person deterministic synthetic studio card/texture JPEGs."""
import io,math
import numpy as np
from PIL import Image, ImageDraw
import school_numeric as q
from srgb import ICC,SHA256
from color_preview import *

SIZE=(1920,1080)
TARGET={"neutral":180,"witness":150,"white":242}
ROIS={"neutral":[40,40,88,88],"witness":[160,40,208,88],"white":[280,40,328,88]}
def Lstar(code):
    x=q.LINEAR[code]
    return float(116*x**(1/3)-16 if x>(6/29)**3 else 24389/27*x)
def encode_linear(x):
    x=np.clip(x,0,1);return np.rint(np.where(x<=.0031308,x*12.92,1.055*x**(1/2.4)-.055)*255).astype(np.uint8)
def gen(seed,gains=(1.11,1.20,1.27),bright=0,witness_color=False,clip=False,size=SIZE,orientation=1,icc=ICC):
    rng=np.random.default_rng(seed)
    w,h=size
    # Low-frequency deterministic colored texture with an independent random small-tile field.
    tiles=rng.integers(60,152,size=(max(2,h//32),max(2,w//32),3),dtype=np.uint8)
    im=Image.fromarray(tiles).resize(size,Image.Resampling.BILINEAR)
    d=ImageDraw.Draw(im)
    for k,r in ROIS.items():
        rgb=encode_linear(q.LINEAR[TARGET[k]]/np.asarray(gains)*2**bright)
        if witness_color and k=="witness":rgb[0]+=22
        x,y,z,t=r; d.rectangle((x-12,y-12,z+12,t+12),fill=tuple(int(v) for v in rgb))
    if clip:
        d.rectangle((400,180,700,400),fill=(250,250,250))
    ex=Image.Exif(); ex[274]=orientation;ex[271]="Synthetic fixture";ex[272]="Studio card";ex[270]=f"fixture-{seed}"
    b=io.BytesIO();im.save(b,"JPEG",quality=95,subsampling=0,icc_profile=icc,exif=ex)
    return b.getvalue()
def ctx(data,seed,*,ref=False,light="L1",cal=None):
    rois={k:{"rect":v.copy(),"operator_confirmed":True,"diffuse_only":True,"same_material_and_subject_plane":True} for k,v in ROIS.items()}
    c={"schema":REF if ref else CTX,"source_sha256":sha(data),"jpeg_sha256":sha(data),"camera_key":"fixture-camera","camera_profile_sha256":sha(b"fixture-profile"),"base_recipe_sha256":sha(light.encode()),"light_block_id":light,"icc_sha256":SHA256,"geometry":list(SIZE),"orientation":1,"capture_id":f"cap-{seed}","session_id":f"ses-{light}","metadata_receipt_sha256":sha(b"synthetic-metadata"),"authority_receipt_sha256":sha(b"synthetic-operator"),"intent":"NORMAL_SCHOOL","authored_settings":False,"operator_confirmed_normal_light":True,"metadata_verified":True,"same_light_verified":True,"rois":rois}
    if ref:c.update(independent_D65_calibration_confirmed=True,calibration_evidence_sha256=sha(b"synthetic-defined-targets"),targets={"neutral_Lstar":Lstar(180),"witness_Lstar":Lstar(150)})
    else:c.update(reference_sha256=cal["reference_sha256"],calibration_sha256=cal["receipt_sha256"])
    return c
def ticket_event(data,c,*,generation="gen-1"):
    event={"version":1,"capture_id":c["capture_id"],"source_session_id":c["session_id"],"source_id":sha(data),"sha256":sha(data),"generation":generation,"issued_ns":123,"mime":"image/jpeg","bytes":len(data),"original_id":"UNKNOWN-RAW-IDENTITY"}
    t=seal({"schema":TICKET,**{k:event[k] for k in ("capture_id","source_session_id","generation","issued_ns")},**{k:c[k] for k in ("light_block_id","base_recipe_sha256","calibration_sha256","reference_sha256","camera_key","camera_profile_sha256","icc_sha256","geometry","orientation")}})
    return t,event

