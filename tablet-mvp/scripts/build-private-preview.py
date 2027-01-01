"""Build a private, authentication-gated Site artifact from local approved JPEGs.
No photo input/output is tracked. Never put real photo bytes into Git.
"""
from pathlib import Path
import sys, base64, json, shutil, re
from PIL import Image
root=Path(__file__).resolve().parent.parent
source=root/'dist'; out=source/'client'
if len(sys.argv) not in (2,3): raise SystemExit('Pass explicitly authorized private preview input directory outside this repository.')
inputs=Path(sys.argv[1]).resolve()
if root==inputs or root in inputs.parents: raise SystemExit('Private input must remain outside the source tree.')
paths=sorted(inputs.glob('photo-*.jpg'))
if len(paths)!=13: raise SystemExit('Expected the exact previously approved 13-photo low-resolution set.')
for i,p in enumerate(paths,1):
 if p.name!=f'photo-{i:02d}.jpg':raise SystemExit('Unexpected name')
 with Image.open(p) as im:
  if im.size!=(200,300) or im.getexif() or im.format!='JPEG':raise SystemExit('Unexpected photo dimensions or metadata')
  if im.info.get('exif') or im.info.get('xmp') or im.info.get('icc_profile'):raise SystemExit('Metadata not allowed')
out.mkdir(exist_ok=True)
for name in ('app.css','app.js','model.js','sw.js'):
 shutil.copyfile(source/name,out/name)
html=(source/'index.html').read_text()
data=['data:image/jpeg;base64,'+base64.b64encode(p.read_bytes()).decode() for p in paths]
# Preload only in the authenticated HTML. No public asset URL, and never write bytes to the tracked source.
preload='window.PrivateSchoolPreviews='+json.dumps(data,separators=(',',':'))+';'
extra=[]
if len(sys.argv)==3:
 full=Path(sys.argv[2]).resolve()
 if root==full or root in full.parents: raise SystemExit('Full inputs must remain outside source tree.')
 for kind,source_dir in [('full',full),('display',full/'display')]:
  dest=out/'private'/kind;dest.mkdir(parents=True,exist_ok=True);urls=[]
  for i in range(1,14):
   name=f'frame-{i:02d}.jpg';p=source_dir/name
   with Image.open(p) as im:
    if im.format!='JPEG' or im.getexif() or any(im.info.get(k) for k in ('exif','xmp','icc_profile')):raise SystemExit('Private photo contains unexpected metadata')
    if kind=='full' and max(im.size)<3000:raise SystemExit('Unexpected full resolution')
   shutil.copyfile(p,dest/name);urls.append(f'private/{kind}/{name}')
  preload+='window.PrivateSchool'+('Full' if kind=='full' else 'Display')+'='+json.dumps(urls,separators=(',',':'))+';'
 extra=['private']
html=html.replace('</head>','<script>'+preload+'</script></head>',1)
(out/'index.html').write_text(html)
assert html.count('data:image/jpeg;base64,')==13
assert sorted(p.name for p in out.iterdir())==sorted(['app.css','app.js','index.html','model.js','sw.js']+extra)
print('Private build: 13 metadata-free 200x300 previews embedded in HTML only; source remains text.')
