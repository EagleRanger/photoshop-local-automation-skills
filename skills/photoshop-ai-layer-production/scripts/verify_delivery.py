"""Offline evidence only: cannot replace native layer editing or visual acceptance."""
import argparse
import hashlib
import json
import os
import struct
from pathlib import Path
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
def digest(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def photoshop_fingerprint(path,size):
    # Header and fingerprint from the same stream; this is not a substitute for the actual native reopen.
    with path.open('rb') as f:
        sig,ver,reserved,channels,h,w,depth,mode=struct.unpack('>4sH6sHIIHH',f.read(26))
        if not (sig==b'8BPS' and reserved==bytes(6) and {1:'.psd',2:'.psb'}.get(ver)==path.suffix.lower()
                and (w,h)==size and 1<=channels<=56 and depth in (1,8,16,32) and mode in (0,1,2,3,4,7,8,9)):
            raise ValueError("Output is not a Photoshop document matching the accepted canvas")
        f.seek(0)
        return hashlib.file_digest(f,'sha256').hexdigest(),os.fstat(f.fileno()).st_size

def verify(job_file, receipt_path):
    raw=job_file.read_bytes()
    job=json.loads(raw)
    out,src=map(lambda k:Path(job[k]).resolve(),('output_document','source_image'))
    receipt=json.loads((receipt_path or Path(str(out)+'.receipt.json')).read_bytes())
    if receipt.get('schema')!='photoshop_assembly_receipt_v2':
        raise ValueError('Existing receipt lacks exact job/output binding; obtain same-version evidence, do not re-sign it')
    checks=[]
    def test(name,value): checks.append(dict(name=name,ok=bool(value)))
    def agrees(hexval,actual): return isinstance(hexval,str) and hexval.lower()==actual
    test('receipt_success',receipt.get('status')=='success' and job.get('schema')=='photoshop_ai_layer_job_v1')
    test('job_identity',agrees(receipt.get('job_sha256'),hashlib.sha256(raw).hexdigest()))
    test('file_identity',src!=out and Path(receipt['source']).resolve()==src and Path(receipt['output']).resolve()==out)
    src_sha=digest(src)
    test('source_unchanged',receipt.get('source_unchanged') is True and
         all(agrees(receipt.get(k),src_sha) for k in ('source_sha256_before','source_sha256_after')))
    with Image.open(src) as im: size=im.size
    fingerprint,length=photoshop_fingerprint(out,size)
    test('saved_output_fingerprint',agrees(receipt.get('output_sha256'),fingerprint) and length==receipt.get('output_bytes'))
    test('reopened_saved',receipt.get('reopened_saved') is True)
    layers=job['layers']; bound=receipt['assets']
    test('complete_layer_set',isinstance(layers,list) and isinstance(bound,dict) and type(receipt.get('layer_count')) is int
         and len(layers)>0 and len(layers)==len(bound)==receipt.get('layer_count') and
         len({x['name'].casefold() for x in layers})==len(layers) and
         {x['name'].casefold() for x in layers}=={key.casefold() for key in bound})
    if job.get('asset_receipt'):
        inventory_raw=Path(job['asset_receipt']).read_bytes()
        inventory=json.loads(inventory_raw)
        test('inventory_identity',agrees(receipt.get('inventory_sha256'),hashlib.sha256(inventory_raw).hexdigest())
             and inventory.get('schema')=='original_size_layer_receipt_v1'
             and agrees(inventory.get('source_sha256'),src_sha))
        frozen={row['name']:row['sha256'] for row in inventory['outputs']}
        test('inventory_count',len(inventory['outputs'])==len(frozen)==len(layers))
    else:
        test('manual_source',agrees(job.get('source_sha256'),src_sha)
             and type(job.get('expected_layer_count')) is int and job['expected_layer_count']==len(layers))
        frozen={x['name']:x.get('sha256') for x in layers}
    for item in layers:
        path=Path(item['file']).resolve()
        with path.open('rb') as f:
            actual=hashlib.file_digest(f,'sha256').hexdigest()
            f.seek(0)
            with Image.open(f) as im:
                test('asset:'+item['name'], agrees(bound.get(item['name']),actual)
                     and agrees(frozen.get(item['name']),actual) and im.mode=='RGBA' and im.size==size)
    return checks

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job_json',type=Path);p.add_argument('--receipt',type=Path)
    args=p.parse_args()
    try: checks=verify(args.job_json,args.receipt)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,struct.error) as exc:
        checks=[dict(name='evidence_unavailable',ok=False,detail=str(exc))]
    ok=all(row['ok'] for row in checks)
    print(json.dumps(dict(schema='photoshop_delivery_verification_v2',status='success' if ok else 'needs_review',checks=checks,
                          scope='file_evidence_only',visual_review='required_separately'),ensure_ascii=False,indent=2))
    return 0 if ok else 2
if __name__=='__main__':raise SystemExit(main())
