import numpy as np, json
# Generated matte target: identical chart references, bands only outside them.
base=np.full((400,640),128,dtype=np.uint8)
band=base.copy()
for y in range(400): band[y,310:330]=116 if (y//20)%2==0 else 140
shade=base.copy()
shade[:,310:330]=np.round(np.linspace(120,136,400))[:,None].astype(np.uint8)
roi=[(20,30,20,30),(100,120,100,120),(230,250,500,520)]
def linear(v):
 v=v/255
 return v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4
def stats(im):
 rows=np.median(im[:,310:330],axis=1)
 med=[float(np.median(im[y0:y1,x0:x1])) for y0,y1,x0,x1 in roi]
 return dict(roi_medians=med,saturated=int(np.sum((im==0)|(im==255))),p95_p05=float(np.percentile(rows,95)-np.percentile(rows,5)))
out={k:stats(v) for k,v in [('flat',base),('striped',band),('shaded',shade)]}
out['band_linear_ev']=float(np.log2(linear(140)/linear(116)))
assert all(v['roi_medians']==[128,128,128] and v['saturated']==0 for k,v in out.items() if k!='band_linear_ev')
assert out['flat']['p95_p05']==0 and out['striped']['p95_p05']==24
print(json.dumps(out,indent=2))
