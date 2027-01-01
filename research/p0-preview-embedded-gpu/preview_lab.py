"""Read-only narrow Sony TIFF JPEG proxy adapter, isolated research, not a RAW master."""
import io,os,struct,hashlib,json,stat,time,resource,platform,sys,math
from pathlib import Path
from PIL import Image,ImageOps,ImageCms
import numpy as np
import rawpy

MAX_IFD=16; MAX_TAGS=1024; MAX_JPEG=32*1024*1024
TARGET=1200; MIN_LONG=1200; MAX_PIXELS=64_000_000
ORIENT={1:None,2:Image.Transpose.FLIP_LEFT_RIGHT,3:Image.Transpose.ROTATE_180,
        4:Image.Transpose.FLIP_TOP_BOTTOM,5:Image.Transpose.TRANSPOSE,6:Image.Transpose.ROTATE_270,
        7:Image.Transpose.TRANSVERSE,8:Image.Transpose.ROTATE_90}

class Hold(ValueError): pass
def require(c,msg):
    if not c: raise Hold(msg)

def sha(b): return hashlib.sha256(b).hexdigest()
def file_sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        while b:=f.read(1<<20):h.update(b)
    return h.hexdigest()

class Reader:
    def __init__(self,f,n):
        self.f=f;self.n=n;self.read=0
    def exact(self,off,k):
        require(0<=off<=self.n and 0<=k<=self.n-off,'RANGE')
        self.f.seek(off);b=self.f.read(k);self.read+=len(b);require(len(b)==k,'SHORT_READ')
        return b

def parse(r):
    """Parse only top-level classic TIFF IFD chain 513/514; no MakerNote/recursive scans."""
    hdr=r.exact(0,8);e={b'II':'<',b'MM':'>'}.get(hdr[:2]); require(e,'ENDIAN')
    magic,off=struct.unpack(e+'HI',hdr[2:]);require(magic==42,'TIFF_MAGIC')
    seen=set(); candidates=[]; first_orientation=None
    for _ in range(MAX_IFD):
        if not off:break
        require(off>=8 and off not in seen,'CYCLE');seen.add(off)
        n=struct.unpack(e+'H',r.exact(off,2))[0];require(n<=MAX_TAGS,'IFD_COUNT')
        table=r.exact(off+2,12*n+4);tags={}
        for i in range(n):
            code,typ,count=struct.unpack(e+'HHI',table[i*12:i*12+8]);v=table[i*12+8:i*12+12]
            if code not in (259,274,513,514):continue
            require(code not in tags,'DUPLICATE_TAG')
            require(count==1 and typ in (3,4),'TAG_SCALAR')
            tags[code]=struct.unpack(e+('H' if typ==3 else 'I'),v[:2] if typ==3 else v)[0]
        off=struct.unpack(e+'I',table[12*n:])[0]
        if len(seen)==1: first_orientation=tags.get(274)
        orientation=tags.get(274)
        if 513 in tags or 514 in tags:
            require(513 in tags and 514 in tags and tags.get(259)==6,'JPEG_PAIR')
            require(orientation in ORIENT and orientation==first_orientation,'ORIENTATION_UNKNOWN_OR_CONFLICT')
            o,k=tags[513],tags[514]
            require(o>=8 and 4<=k<=MAX_JPEG and o+k<=r.n,'JPEG_BOUNDS')
            candidates.append((o,k,orientation))
    else:
        require(not off,'IFD_LIMIT')
    require(candidates,'NO_JPEG_IFD')
    return candidates

def decode_jpeg(b,ori,minimum=MIN_LONG):
    require(b[:2]==b'\xff\xd8' and b[-2:]==b'\xff\xd9','JPEG_MARKERS')
    with Image.open(io.BytesIO(b)) as src:
        require(src.format=='JPEG','JPEG_FORMAT')
        w,h=src.size;require(w*h<=MAX_PIXELS and min(w,h)>0,'JPEG_SIZE')
        require(max(w,h)>=minimum,'THUMBNAIL_TOO_SMALL')
        ex=src.getexif();jo=ex.get(274)
        require(jo is None or jo==ori,'JPEG_TIFF_ORIENTATION_CONFLICT')
        icc=src.info.get('icc_profile')
        src.load()
        im=src.convert('RGB')
        if icc:
            try: im=ImageCms.profileToProfile(im,io.BytesIO(icc),ImageCms.createProfile('sRGB'),outputMode='RGB')
            except Exception as exc:raise Hold('ICC_INVALID') from exc
        if ORIENT[ori]:im=im.transpose(ORIENT[ori])
        return im,{'encoded_wh':[w,h],'display_source_wh':list(im.size),'jpeg_bytes':len(b),
                   'jpeg_sha':sha(b),'orientation_tiff':ori,'orientation_jpeg':jo,
                   'icc':'converted_to_srgb' if icc else 'untagged_camera_proxy',
                   'embedded_exif_model':ex.get(272), 'embedded_exif_datetime_present':bool(ex.get(36867))}

def best_candidate(r):
    """Choose largest decoded pixel dimensions, not largest byte count. No silent upscaling."""
    c=parse(r); accepted=[]; rejected=[]
    for o,k,ori in c:
        b=r.exact(o,k)
        try:
            # Header-only dimensions to avoid decode of too-small preview; full decode only winner.
            require(b[:2]==b'\xff\xd8' and b[-2:]==b'\xff\xd9','JPEG_MARKERS')
            with Image.open(io.BytesIO(b)) as im:
                require(im.format=='JPEG','JPEG_FORMAT')
                w,h=im.size
                require(w*h<=MAX_PIXELS and min(w,h)>0,'JPEG_SIZE')
                require(max(w,h)>=MIN_LONG,'THUMBNAIL_TOO_SMALL')
            accepted.append((w*h,o,k,ori,b))
        except (ValueError,OSError) as exc:rejected.append({'offset':o,'bytes':k,'reason':str(exc)})
    require(accepted,'NO_SUITABLE_PREVIEW:'+repr(rejected))
    _,o,k,ori,b=max(accepted,key=lambda x:x[0])
    im,m=decode_jpeg(b,ori)
    m.update(offset=o,span_bytes=k,other_candidates_rejected=rejected)
    return im,m

def fit(im):
    # Same orientation-aware 3:2 canvas. Never stretch/crop; compare overlap separately.
    target=(1200,800) if im.width>=im.height else (800,1200)
    thumb=ImageOps.contain(im,target,Image.Resampling.LANCZOS)
    x=(target[0]-thumb.width)//2;y=(target[1]-thumb.height)//2
    canvas=Image.new('RGB',target);canvas.paste(thumb,(x,y))
    return canvas,[x,y,x+thumb.width,y+thumb.height]

def bounded(path,read_all=False):
    start=time.perf_counter_ns()
    with path.open('rb') as file:
        st=os.fstat(file.fileno());require(stat.S_ISREG(st.st_mode),'NOT_REGULAR')
        if read_all:
            data=file.read();require(len(data)==st.st_size,'FILE_CHANGED')
            r=Reader(io.BytesIO(data),len(data))
        else:r=Reader(file,st.st_size)
        im,m=best_candidate(r)
        end_parse=time.perf_counter_ns()
        m['logical_file_bytes']=st.st_size if read_all else r.read
        m['parser_read_bytes']=r.read
    canvas,rect=fit(im)
    t=(time.perf_counter_ns()-start)/1e6
    m.update(rect=rect,canvas=list(canvas.size),pixels_sha=sha(canvas.tobytes()),
             parse_decode_ms=(end_parse-start)/1e6,fit_ms=t-(end_parse-start)/1e6)
    return canvas,m

def libthumb(path):
    start=time.perf_counter_ns()
    with rawpy.imread(str(path)) as r:
        th=r.extract_thumb(); require(th.format==rawpy.ThumbFormat.JPEG,'NOT_JPEG_PREVIEW')
        with Image.open(io.BytesIO(th.data)) as j:ori=j.getexif().get(274)
        # rawpy may synthesize metadata; compare same RAW top-level orientation.
        with path.open('rb') as f:
            cand=parse(Reader(f,os.fstat(f.fileno()).st_size))
        rawori=cand[0][2]; require(ori is None or ori==rawori,'LIBRAW_ORIENTATION_CONFLICT')
        im,m=decode_jpeg(th.data,rawori)
    d=(time.perf_counter_ns()-start)/1e6
    canvas,rect=fit(im); r=(time.perf_counter_ns()-start)/1e6
    m.update(logical_file_bytes=None,rect=rect,canvas=list(canvas.size),pixels_sha=sha(canvas.tobytes()),parse_decode_ms=d,fit_ms=r-d)
    return canvas,m

def full(path):
    start=time.perf_counter_ns()
    with rawpy.imread(str(path)) as r:
        a=r.postprocess(use_camera_wb=True,no_auto_bright=True,output_color=rawpy.ColorSpace.sRGB,
                        output_bps=8,demosaic_algorithm=rawpy.DemosaicAlgorithm.AHD)
    d=(time.perf_counter_ns()-start)/1e6
    im=Image.fromarray(a); canvas,rect=fit(im)
    return canvas,{'encoded_wh':None,'display_source_wh':list(im.size),'logical_file_bytes':None,
                   'icc':'LibRaw_sRGB_render','rect':rect,'canvas':list(canvas.size),
                   'pixels_sha':sha(canvas.tobytes()),'parse_decode_ms':d,'fit_ms':(time.perf_counter_ns()-start)/1e6-d}

METHODS={'bounded':bounded,'read_all':lambda p:bounded(p,True),'libraw_thumbnail':libthumb,'full_ahd':full}
def timing(name,p):
    t=time.perf_counter_ns();im,m=METHODS[name](p);elapsed=(time.perf_counter_ns()-t)/1e6
    return im,m,elapsed

def stats(v):
    a=sorted(v)
    return {'samples':len(a),'p50_ms':round(float(np.median(a)),4),'p95_ms':round(a[math.ceil(.95*len(a))-1],4),
            'min_ms':round(a[0],4),'max_ms':round(a[-1],4),'wall_sum_ms':round(sum(a),4)}

def compare(a,am,b,bm):
    require(a.size==b.size,'CANVAS_MISMATCH')
    x0=max(am['rect'][0],bm['rect'][0]);y0=max(am['rect'][1],bm['rect'][1])
    x1=min(am['rect'][2],bm['rect'][2]);y1=min(am['rect'][3],bm['rect'][3])
    aa=np.asarray(a,dtype=np.int16)[y0:y1,x0:x1];bb=np.asarray(b,dtype=np.int16)[y0:y1,x0:x1]
    delta=np.abs(aa-bb)
    # Appearance discrepancy, not independent artistic ground truth.
    return {'overlap_wh':[x1-x0,y1-y0],'mae_rgb8':round(float(delta.mean()),4),
            'p95_abs_rgb8':float(np.percentile(delta,95)), 'max_abs_rgb8':int(delta.max()),
            'exact_canvas':am['pixels_sha']==bm['pixels_sha'],'equal_rect':am['rect']==bm['rect']}

def run(root):
    rows=json.loads((root/'manifest.json').read_text()); eligible=[];preflight=[]
    for r in rows:
        p=root/'input'/r['name']
        if not p.exists() or p.stat().st_size!=r['size']:
            preflight.append(dict(camera=r['camera'],status='HOLD_MISSING_OR_PARTIAL'));continue
        t=time.perf_counter_ns(); h=file_sha(p);audit_ms=(time.perf_counter_ns()-t)/1e6
        require(h==r['sha256'],'SOURCE_SHA');eligible.append((r,p))
        preflight.append(dict(camera=r['camera'],sha=h,bytes=p.stat().st_size,sha_audit_ms=audit_ms,status='PINNED_CC0'))
    require(eligible,'NO_INPUT')
    result={'scope':'local Linux warm cache, bounded proxy only, no capture/transport/GPU', 'inputs':preflight,
            'versions':{'python':platform.python_version(),'rawpy':rawpy.__version__,'libraw':rawpy.libraw_version,'pillow':Image.__version__,'numpy':np.__version__},'platform':platform.platform(),
            'cpu_name':next((z.split(':',1)[1].strip() for z in Path('/proc/cpuinfo').read_text().splitlines() if z.startswith('model name')),'unknown'),
            'affinity':sorted(os.sched_getaffinity(0)), 'gpu':{'dri':Path('/dev/dri').exists(),'nvidia0':Path('/dev/nvidia0').exists(),'state':'HOLD_NO_GPU_DEVICE'},
            'measurements':[],'quality':[],'batches':[],'cache':[]}
    # Actual first call per method is recorded, not physical cold-cache.
    baseline={}
    for row,p in eligible:
        ims={}
        for name in ('bounded','read_all','libraw_thumbnail','full_ahd'):
            try:
                im,m,ms=timing(name,p);ims[name]=(im,m);result['measurements'].append(dict(phase='first_call',camera=row['camera'],source_sha=row['sha256'],method=name,elapsed_ms=ms,**m));print(row['camera'],name,round(ms,2),flush=True)
            except Exception as e:result['measurements'].append(dict(phase='first_call',camera=row['camera'],source_sha=row['sha256'],method=name,error=repr(e)));print(row['camera'],name,'HOLD',repr(e),flush=True)
        if 'bounded' in ims:
            a,am=ims['bounded'];baseline[row['sha256']]=am['pixels_sha']
            for name,(b,bm) in ims.items():
                if name!='bounded':result['quality'].append(dict(camera=row['camera'],source_sha=row['sha256'],method=name,**compare(a,am,b,bm)))
    # Parity against first bounded result each time. Repeat cohorts are explicitly not unique.
    valid=[(r,p) for r,p in eligible if r['sha256'] in baseline]
    require(valid,'NO_VALID_BOUNDED_PROXY')
    for count in (1,10,20,100):
        cohort=[valid[i%len(valid)] for i in range(count)]
        for name in ('bounded','read_all','libraw_thumbnail'):
            lat=[];errors=[];byte_count=0; exact=0;t=time.perf_counter_ns()
            for r,p in cohort:
                try:
                    _,m,ms=timing(name,p);lat.append(ms);byte_count+=m['logical_file_bytes'] or 0; exact+=m['pixels_sha']==baseline[r['sha256']]
                except Exception as e:errors.append({'camera':r['camera'],'error':repr(e)})
            result['batches'].append(dict(method=name,n=count,unique=len({r['sha256'] for r,_ in cohort}),repeat_input=count>len(valid),**(stats(lat) if lat else {}),expected=count,exact_proxy=exact,errors=errors,
                                           app_logical_file_reads_bytes=byte_count if name!='libraw_thumbnail' else None,wall_ms=(time.perf_counter_ns()-t)/1e6))
            print('batch',count,name,'exact',exact,'wall',result['batches'][-1]['wall_ms'],flush=True)
    # Decode reuse under one immutable local source and recipe = identity preview.
    # Store immutable RGB preview bytes, construct fresh display image on each hit; no unbounded cache.
    for row,p in valid:
        cache={};times={'uncached':[],'cache_reuse':[]}
        for i in range(3):
            t=time.perf_counter_ns();im,m=bounded(p);times['uncached'].append((time.perf_counter_ns()-t)/1e6)
            cache[(row['sha256'],m['orientation_tiff'],'identity-v1',TARGET)]=(im.size,im.tobytes(),m['pixels_sha'])
        for i in range(3):
            t=time.perf_counter_ns();size,b,d=cache[(row['sha256'],m['orientation_tiff'],'identity-v1',TARGET)]
            hit=Image.frombytes('RGB',size,b);require(sha(hit.tobytes())==d,'CACHE_PARITY');times['cache_reuse'].append((time.perf_counter_ns()-t)/1e6)
        result['cache'].append({'camera':row['camera'],'source_sha':row['sha256'],'scope':'3 same-source renders, pinned identity recipe, one preview cache slot', 'uncached':stats(times['uncached']),'reuse':stats(times['cache_reuse']),'rgb_cache_bytes':len(b)})
    result['postflight']=[{'sha':r['sha256'],'unchanged':file_sha(p)==r['sha256']} for r,p in eligible]
    require(all(x['unchanged'] for x in result['postflight']),'SOURCE_CHANGED')
    result['peak_rss_kib']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    (root/'results.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')

if __name__=='__main__':run(Path(sys.argv[1]))
