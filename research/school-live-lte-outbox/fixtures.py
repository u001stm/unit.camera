"""Generated non-person JPEGs; no re-encoding in upload."""
import io, struct, random
from PIL import Image, ImageDraw, ImageCms
from outbox import inspect_jpeg,sha,VERSION,policy

def image(i):
    im=Image.new("RGB",(160,112),(20+i%210,72,96)); d=ImageDraw.Draw(im)
    for x in range(0,160,16):
        for y in range(0,112,16):
            d.rectangle((x,y,x+15,y+15),fill=((x*3+y+i*13)%255,(x+y*7+i*17)%255,(x*3+y*2+i*19)%255))
    d.text((2,2), str(i), fill="white")
    rng=random.Random(i+961)
    im=Image.frombytes("RGB",im.size,bytes(max(0,min(255,v+rng.randint(-5,5))) for v in im.tobytes()))
    # Freeze profile timestamp, avoid temporal corpus drift.
    icc=bytearray(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
    icc[24:36]=struct.pack(">6H",2027,1,1,0,0,0);icc[84:100]=bytes(16)
    exif=Image.Exif();exif[274]=1;exif[270]="fixture-"+str(i)
    buf=io.BytesIO();im.save(buf,format="JPEG",quality=100,subsampling=0,icc_profile=bytes(icc),exif=exif)
    return buf.getvalue()

def fixture(i,p=None):
    p=p or policy(); data=image(i)
    m=dict(schema=VERSION,synthetic_only=True,declared_consent=True,verified_master=True,quality_receipt="fixture-exact",
           **{k:p[k] for k in ("provider","account","policy_revision","approval_id")},
           source_sha256=sha(("synthetic-source-"+str(i)).encode()),
           recipe_sha256=sha(b"fixture-q100-444-v1"),
           capture_id=f"capture-{i}",session_id=f"session-{i//20}",roster_revision="roster-fixture-v1",
           category="portrait",destination=p["root"]+f"session-{i//20}/image-{i}.jpg",**inspect_jpeg(data))
    return m,data
