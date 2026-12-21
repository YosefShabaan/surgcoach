"""Read the video sample table without loading the compressed picture data."""
from pathlib import Path
import struct, io, json, hashlib
import numpy as np
from fractions import Fraction

def check(ok, detail):
    if not ok:
        raise ValueError(detail)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def boxes(f, stop):
    while f.tell() < stop:
        start = f.tell()
        n, tag = struct.unpack(">I4s", f.read(8))
        if n == 1:
            n, = struct.unpack(">Q", f.read(8))
        end = stop if n == 0 else start + n
        check(f.tell() <= end <= stop, "Invalid MP4 box length")
        yield tag, end - f.tell()
        f.seek(end)

def children(blob, kind):
    f = io.BytesIO(blob)
    return [f.read(n) for tag,n in boxes(f,len(blob)) if tag == kind]

def onebox(blob, kind):
    parts=children(blob,kind)
    check(len(parts)==1, f"Expected one {kind!r} atom")
    return parts[0]

def number(blob, offset):
    return struct.unpack_from(">I",blob,offset)[0]

def times_from_index(path, frames):
    """Return relative presentation ticks in display order. Reject ambiguous edits."""
    with open(path,'rb') as fp:
        movies = []
        for tag,n in boxes(fp,Path(path).stat().st_size):
            check(tag!=b'moof',"Fragmented movie needs full decoding")
            if tag==b'moov':
                check(n<128*1024**2, "Unexpected moov size")
                movies.append(fp.read(n))
    check(len(movies)==1 and not children(movies[0],b'mvex'),"Expected a single static movie")
    tracks = []
    for tr in children(movies[0],b'trak'):
        media=onebox(tr,b'mdia')
        if onebox(media,b'hdlr')[8:12]==b'vide':
            tracks.append((tr,media))
    check(len(tracks)==1, "Ambiguous video track")
    tr, media=tracks[0]
    mdhd=onebox(media,b'mdhd')
    check(mdhd[0] in (0,1),"Media header version")
    scale=number(mdhd,20 if mdhd[0] else 12)
    table=onebox(onebox(media,b'minf'),b'stbl')
    sz=onebox(table,b'stsz')
    check(number(sz,8)==frames and 0<frames<1000000, "Sample count mismatch")
    def expand(atom, signed=False):
        k=number(atom,4)
        check(len(atom)==8+8*k,"Truncated timestamp table")
        pairs=np.frombuffer(atom,dtype='>u4',offset=8).reshape(-1,2)
        counts=pairs[:,0].astype('int64')
        check(counts.sum()==frames and (counts>0).all(),"Timestamp sample count mismatch")
        data=pairs[:,1].view('>i4') if signed else pairs[:,1]
        return np.repeat(data.astype('int64'),counts)
    delta=expand(onebox(table,b'stts'))
    check((delta>0).all(),"Nonpositive sample duration")
    pts=delta.cumsum()-delta
    if children(table,b'ctts'):
        c=onebox(table,b'ctts')
        check(c[0] in (0,1),"Unknown composition offsets")
        pts+=expand(c,c[0]==1)
    pts.sort()
    if children(tr,b'edts'):
        e=onebox(onebox(tr,b'edts'),b'elst')
        check(number(e,4)==1 and e[0] in (0,1),"Complex edit list")
        duration,start,rate=struct.unpack_from(">QqI" if e[0] else ">IiI",e,8)
        mv=onebox(movies[0],b'mvhd')
        mvclock=number(mv,20 if mv[0] else 12)
        check(rate==65536 and start==int(pts[0]) and duration*25==frames*mvclock,"Trimmed or offset presentation")
    pts-=pts[0]
    check(scale>0 and (pts*25==np.arange(frames)*scale).all(),"Table diverges from 25 Hz grid")
    return pts,scale,sha(movies[0])
import pandas as pd, gzip
from collections import deque
from pathlib import Path
from fractions import Fraction

PHASES = "Preparation CalotTriangleDissection ClippingCutting GallbladderDissection GallbladderPackaging CleaningCoagulation GallbladderRetraction".split()
TOOLS = "Grasper Bipolar Hook Scissors Clipper Irrigator SpecimenBag".split()
EDA="cholec80_eda_26968e3a10db"
GROUPS="surgery_groups_3861edf822f3"
IDENTITY="cholec80_video_identity_60fee6c812d0.csv"

def write_once(path,blob):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    if not path.exists():
        with path.open("xb") as f:
            f.write(blob)
    check(sha(path.read_bytes())==sha(blob),f"File differs from expected content: {path.name}")

def c80_json(x):
    return (json.dumps(x,sort_keys=True,indent=2)+"\n").encode()

def as_csv(x):
    return x.to_csv(index=False,lineterminator="\n").encode()

def snapshot(folder):
    raw=(folder/"manifest.json").read_bytes()
    check(sha(raw)[:12]==folder.name[-12:], "Snapshot version changed")
    m=json.loads(raw)
    def read(name):
        b=(folder/name).read_bytes()
        check(sha(b)==m.get("sha256",m)[name],"Corrupted input: "+name)
        return pd.read_csv(io.BytesIO(gzip.decompress(b) if name.endswith(".gz") else b))
    return read

def split_check(c):
    check(c.case_id.is_unique and c.surgery_group.notna().all(), "Missing or duplicate case")
    check(c.surgery_group.is_unique and c.drive_md5.is_unique, "Duplicate or cross-split surgery/media")
    check(set(c.split)=={"train","val","test","REVIEW"},"Unexpected partition")
    check(set(c.loc[c.split.eq("REVIEW"),"case_id"])=={"video15","video37"},"Case holds differ")

def build(home):
    project=Path(home)/"SurgCoach"
    ed=snapshot(project/"reports"/EDA)
    reg=snapshot(project/"processed"/GROUPS)
    cases=reg("case_registry.csv")[["case_id","surgery_group","source_hold","c80_reference"]]
    identity=(project/"metadata"/IDENTITY).read_bytes()
    check(sha(identity)[:12]=="60fee6c812d0","Unexpected Drive identity list")
    profiles=ed("stream_profiles.csv")
    ts=ed("timestamps.csv")
    for t in (profiles,ts,pd.read_csv(io.BytesIO(identity))):
        cases=cases.merge(t,on="case_id",validate="1:1")
    check(sorted(cases.case_id)==[f"video{i:02d}" for i in range(1,81)],"Incomplete inventory")
    check((cases.video_bytes==cases.bytes).all() and cases.drive_md5.str.len().eq(32).all(),"Media identity mismatch")
    check((cases.status=="OK").all() and (cases.timing=="OK").all() and cases.first_rgb_ok.all(),"Video probe failed")
    check(cases.time_base_x.eq("1/90000").all() and cases.time_base_y.eq("1/90000").all()
          and cases.avg_fps.eq(25).all() and cases.first_pts.eq(0).all(),"Clock changed")
    check((cases.loc[cases.scope=="FULL","checked_frames"]==cases.loc[cases.scope=="FULL","reported_frames"]).all(),"Count mismatch")
    cases["split"]=cases.c80_reference.mask(cases.source_hold,"REVIEW")
    cases["time_base"]=cases.time_base_x
    cases=cases[["case_id","surgery_group","split","c80_reference","drive_md5","video_bytes","width","height",
                 "reported_frames","time_base","first_pts","scope","checked_frames"]].sort_values("case_id").reset_index(drop=True)
    split_check(cases)
    c=cases.set_index("case_id")
    phases=ed("phase_runs.csv").sort_values(["case_id","first_frame"]).copy()
    exceptions=ed("unmatched_phase_ids.csv")
    check(len(exceptions)==2 and set(exceptions.case_id)=={"video15","video37"} and
          not exceptions.has_tool_row.any(),"Review new exceptions")
    annotations=ed("annotation_audit.csv")
    check(len(annotations)==240 and annotations.status.eq("OK").all(),"Review source annotations")
    anchors=ed("matched_tool_anchors.csv.gz").sort_values(["case_id","Frame"]).reset_index(drop=True)
    check(anchors[TOOLS].isin([0,1]).all().all() and not anchors.duplicated(["case_id","Frame"]).any(),"Tools must be explicit binary observations")
    check(set(phases.case_id)==set(c.index)==set(anchors.case_id),"Label coverage")
    phases["source_stop_exclusive"]=phases.stop_exclusive
    phases["phase_id"]=phases.phase.map({p:i for i,p in enumerate(PHASES)})
    check(not phases.phase_id.isna().any(),"Unknown phase")
    for key,r in c.iterrows():
        sub=phases[phases.case_id==key]
        n=int(r.reported_frames)
        a=sub.first_frame.to_numpy()
        b=sub.stop_exclusive.to_numpy()
        check(a[0]==0 and (b>a).all() and np.array_equal(b[:-1],a[1:]) and
              np.array_equal(b-a,sub.frames),"Non-contiguous phases: "+key)
        extra=exceptions.loc[exceptions.case_id==key]
        check(b[-1]==n+len(extra) and a[-1]<n,"Unexpected phase end: "+key)
        if len(extra):
            x=extra.iloc[0]
            check(x.source_frame==n and x.last_decoded_frame==n-1 and x.phase==sub.phase.iloc[-1],"Review exception")
            phases.loc[sub.index[-1],"stop_exclusive"]=n
        block=anchors.loc[anchors.case_id==key]
        idx=block.Frame.to_numpy()
        check(np.array_equal(idx,np.arange(0,n-1,25)) and n-1-idx[-1]==25,"Unexpected tool coverage: "+key)
        selected=np.searchsorted(a,idx,side="right")-1
        check(np.array_equal(sub.phase.to_numpy()[selected],block.Phase.to_numpy()),"Tool-phase mismatch: "+key)
    phases["frames"]=phases.stop_exclusive-phases.first_frame
    phases["split"]=phases.case_id.map(c.split)
    anchors["split"]=anchors.case_id.map(c.split)
    anchors["surgery_group"]=anchors.case_id.map(c.surgery_group)
    anchors["phase_id"]=anchors.Phase.map({p:i for i,p in enumerate(PHASES)})
    anchors["nominal_ms"]=anchors.Frame*40   # grid only. The reader validates actual PTS.
    anchors["source_zero_vector"]=anchors[TOOLS].sum(axis=1).eq(0)
    anchors["observed_history"]=anchors.groupby("case_id").cumcount()+1
    check(len(anchors)==184498 and int(anchors.source_zero_vector.sum())==23101,"Anchor count/zero mismatch")
    for held,name in [(False,"observed_anchors.csv.gz"),(True,"held_anchors.csv.gz")]:
        prior=reg(name).sort_values(["case_id","Frame"])
        cols=["case_id","surgery_group","Frame","Phase"]+TOOLS
        check(anchors.loc[anchors.split.eq("REVIEW")==held,cols].reset_index(drop=True).equals(prior[cols].reset_index(drop=True)),
              "Changed registry: "+name)
    support=[]
    for group,b in anchors.groupby("split"):
        for typ,names in [("phase",PHASES),("tool",TOOLS)]:
            for label in names:
                sel=b.Phase.eq(label) if typ=="phase" else b[label].eq(1)
                support.append([group,typ,label,int(sel.sum()),int(b.loc[sel,"case_id"].nunique()),len(b)])
    sup=pd.DataFrame(support,columns=["split","target","label","positive_anchors","surgeries_positive","anchors"])
    check((sup.loc[sup.split!="REVIEW","positive_anchors"]>0).all(),"Unsupported class")
    cases["anchors"]=cases.case_id.map(anchors.groupby("case_id").size())
    cases["explicit_zero"]=cases.case_id.map(anchors.groupby("case_id").source_zero_vector.sum())
    stats=[]
    for s in ["train","val","test","REVIEW"]:
        v=cases[cases.split==s]
        stats.append([s,len(v),int(v.reported_frames.sum()),int(v.anchors.sum()),int(v.explicit_zero.sum()),int((v.anchors-2).sum())])
    totals=pd.DataFrame(stats,columns=["split","surgeries","in_range_frames","anchors","explicit_zero","windows_T3"])
    keep=anchors.split!="REVIEW"
    info={"scope":"Cholec80 only. Phase and observed tool presence. No CVS, triplets or clinical judgments.",
          "split":"Versioned single-source proposal. Do not mix datasets or use for training without sign-off.",
          "sources":[EDA,GROUPS,IDENTITY],"phase_order":PHASES,"tool_order":TOOLS,
          "source_phase_rows":int(ed("phase_counts.csv")[PHASES].sum().sum()),
          "usable_frame_ids_including_holds":int(phases.frames.sum()),"excluded_source_rows":len(exceptions),
          "observed":len(anchors),"nonheld":int(keep.sum()),"held":int((~keep).sum()),
          "missing_tool_labels":"Unknown. No carry-forward. No negative imputation.",
          "clock":"Frame = zero-based display index. nominal_ms is a target. Confirm PTS in the reader.",
          "preprocess":"PyAV BILINEAR 224x224 RGB float32 CHW /255. Optional ImageNet normalization. No random transforms.",
          "prior_full_timelines":int(cases.scope.eq("FULL").sum()),"prior_prefix_only":int(cases.scope.eq("PREFIX").sum())}
    check(info["source_phase_rows"]-info["usable_frame_ids_including_holds"]==len(exceptions),"Unexplained mismatch")
    files={"case_split.csv":as_csv(cases),"phase_intervals.csv":as_csv(phases),
           "anchors.csv.gz":gzip.compress(as_csv(anchors.loc[keep]),compresslevel=6,mtime=0),
           "held_anchors.csv.gz":gzip.compress(as_csv(anchors.loc[~keep]),compresslevel=6,mtime=0),
           "exceptions.csv":as_csv(exceptions),"support.csv":as_csv(sup),
           "split_totals.csv":as_csv(totals),"dataset.json":c80_json(info)}
    manifest=c80_json({n:sha(b) for n,b in files.items()})
    out=project/"processed"/("cholec80_phase_tools_"+sha(manifest)[:12])
    for name,blob in files.items():
        write_once(out/name,blob)
    write_once(out/"manifest.json",manifest)
    return out

import torch, av, random
from torch.utils.data import DataLoader, IterableDataset, get_worker_info

def safe_path(home,r):
    p=Path(home)/"cholec"/"Cholec80"/"videos"/(r.case_id+".mp4")
    check(p.stat().st_size==int(r.video_bytes),r.case_id+": wrong file size")
    return p

def indexed(home,r):
    p=safe_path(home,r)
    ticks,scale,h=times_from_index(p,int(r.reported_frames))
    check(Fraction(1,scale)==Fraction(r.time_base),"Clock denominator")
    return dict(case_id=r.case_id,frames=len(ticks),time_base=str(Fraction(1,scale)),
                last_rel_pts=int(ticks[-1]),moov_sha256=h,status="INDEX_OK")

def decoded(home,r):
    p=safe_path(home,r)
    clock=Fraction(r.time_base)
    total=0
    with av.open(str(p),mode="r") as src:
        check(len(src.streams.video)==1,"Unexpected track count")
        stream=src.streams.video[0]
        stream.codec_context.thread_count=2
        check(stream.frames==r.reported_frames and stream.time_base==clock,"Changed video stream")
        for i,frame in enumerate(src.decode(stream)):
            check(frame.pts is not None and not frame.is_corrupt and frame.time_base==clock
                  and (frame.width,frame.height)==(r.width,r.height),f"{r.case_id} invalid frame {i}")
            rel=(frame.pts-int(r.first_pts))*clock
            check(rel*25==i and i<r.reported_frames,f"{r.case_id} PTS mismatch at {i}")
            total+=1
            yield i,frame,rel
    check(total==r.reported_frames,f"{r.case_id}: unexpected EOF")

def rgb_tensor(frame,normalize=False):
    """Shared deterministic input transform. A window uses the same transform at every step."""
    rgb=frame.reformat(width=224,height=224,format="rgb24",interpolation="BILINEAR").to_ndarray()
    x=torch.from_numpy(rgb.copy()).permute(2,0,1).contiguous().float()/255.
    if normalize:
        x=(x-x.new_tensor([.485,.456,.406])[:,None,None])/x.new_tensor([.229,.224,.225])[:,None,None]
    return x

def history(buffer,index,value):
    if buffer and index!=buffer[-1][0]+25:
        buffer.clear()
    buffer.append((index,value))

class PhaseTools(IterableDataset):
    """Each item has one target at t and T observed images ending at t."""
    def __init__(self,home,folder,split="train",cases=None,T=1,common=None,normalize=False,
                 enable_test=False,seed=None):
        super().__init__()
        check(split in ("train","val","test") and (split!="test" or enable_test),"Partition is locked or invalid")
        check(type(T)==int and T>=1,"T must be a positive integer")
        self.T=T
        self.common=T if common is None else common
        check(type(self.common)==int and self.common>=T,"common must be >= T")
        check(seed is None or split=="train","Shuffle training surgeries only")
        load=snapshot(Path(folder))
        case=load("case_split.csv")
        split_check(case)
        eligible=case.loc[case.split.eq(split)]
        if cases is not None:
            check(isinstance(cases,(tuple,list)) and len(set(cases))==len(cases) and set(cases)<=set(eligible.case_id),
                  "Duplicate, held or cross-partition surgery")
            eligible=eligible[eligible.case_id.isin(cases)]
        check(len(eligible)>0 and eligible.anchors.min()>=self.common,"No eligible window")
        a=load("anchors.csv.gz")
        a=a[a.case_id.isin(eligible.case_id)]
        check(a.split.eq(split).all() and a[TOOLS].isin([0,1]).all().all(),"Target partition or label mismatch")
        self.labels={}
        self.rows=list(eligible.itertuples(index=False))
        for r in self.rows:
            b=a.loc[a.case_id==r.case_id]
            check(len(b)==r.anchors and np.array_equal(b.Frame,np.arange(r.anchors)*25)
                  and b.surgery_group.eq(r.surgery_group).all(),"Incomplete anchor list")
            check(np.array_equal(b.phase_id.map(dict(enumerate(PHASES))),b.Phase),"Wrong class order")
            self.labels[r.case_id]=b[["Frame","phase_id"]+TOOLS].to_numpy(np.int64)
        self.home=Path(home)
        self.normalize=normalize
        self.seed=seed
        self.epoch=0

    def __len__(self):
        return sum(r.anchors-self.common+1 for r in self.rows)

    def __iter__(self):
        rows=list(self.rows)
        if self.seed is not None:
            random.Random(self.seed+self.epoch).shuffle(rows)
        worker=get_worker_info()
        if worker:
            rows=rows[worker.id::worker.num_workers]
        for r in rows:
            buf=deque(maxlen=self.common)
            labels=self.labels[r.case_id]
            j=0
            for idx,frame,elapsed in decoded(self.home,r):
                if j==len(labels) or idx<int(labels[j,0]):
                    continue
                check(idx==int(labels[j,0]) and elapsed*1000==idx*40,"Skipped anchor")
                target=labels[j]
                j+=1
                history(buf,idx,rgb_tensor(frame,self.normalize))
                if len(buf)<self.common:
                    continue
                win=list(buf)[-self.T:]
                yield dict(case_id=r.case_id,frame=idx,pts=int(frame.pts),time_base=r.time_base,
                           time_ms=int(elapsed*1000),window_ids=torch.tensor([i for i,x in win]),
                           x=torch.stack([x for i,x in win]),phase=int(target[1]),
                           tools=torch.tensor(target[2:],dtype=torch.float32))
            check(j==len(labels),"Unconsumed labels")

def loader(home,folder,batch_size=4,workers=0,**settings):
    return DataLoader(PhaseTools(home,folder,**settings),batch_size=batch_size,
                      num_workers=workers,drop_last=False)

def probe13(home,folder,exhaustive=False):
    """Compare a single-frame batch and trailing windows at equal endpoints."""
    config=dict(home=home,folder=folder,cases=["video13"],common=3,batch_size=4)
    base=next(iter(loader(**config,T=1)))
    seq=loader(**config,T=3)
    check(len(seq.dataset)==979 and base["frame"].tolist()==[50,75,100,125],"Anchor grid")
    count=0
    for batch in seq:
        x=batch["x"]
        check(x.shape[1:]==(3,3,224,224) and torch.isfinite(x).all() and x.min()>=0 and x.max()<=1,"Invalid tensor")
        check(torch.equal(batch["window_ids"],batch["frame"][:,None]+torch.tensor([-50,-25,0])),"Noncausal window")
        check(batch["tools"].shape==(len(x),7) and torch.all((batch["phase"]>=0)&(batch["phase"]<7)),"Labels")
        if count==0:
            check(torch.equal(x[:,-1],base["x"][:,0]) and all(torch.equal(batch[k],base[k]) for k in
                  ["pts","tools","phase","frame","time_ms"]),"Different baseline/temporal targets")
            first_hash=sha(x[0,0].numpy().tobytes())
        count+=len(x)
        if not exhaustive:
            break
    check(count==(979 if exhaustive else 4),"Incomplete probe")
    return dict(case="video13",windows_checked=count,exhaustive=exhaustive,
                first_anchor=50,last_anchor=int(batch["frame"][-1]),first_frame_input_sha256=first_hash,
                last_time_ms=int(batch["time_ms"][-1]),same_first_batch=True,
                T=3,device="CPU",av_version=av.__version__,torch_version=str(torch.__version__),
                phase_order=PHASES,tool_order=TOOLS)

def inspect_case(home,r,full=False):
    if not full:
        return indexed(home,r)
    for i,f,t in decoded(home,r):
        pass
    return dict(case_id=r.case_id,frames=i+1,time_base=r.time_base,last_rel_pts=int(f.pts-r.first_pts),status="DECODE_OK")

def audit_media(home,folder,full=False,only=None):
    """Checkpoint successes only. A failed case is never counted as a pass."""
    folder=Path(folder)
    rows=snapshot(folder)("case_split.csv")
    split_check(rows)
    if only is not None:
        check(len(only)>0 and set(only)<=set(rows.case_id),"Unknown videos")
        rows=rows[rows.case_id.isin(only)]
    kind="decode" if full else "index"
    report=Path(home)/"SurgCoach"/"reports"/("cholec80_"+kind+"_v1_"+folder.name[-12:])
    data=[]
    for r in rows.itertuples(index=False):
        try:
            p=safe_path(home,r)
            stamp=dict(drive_md5_reference=r.drive_md5,bytes=p.stat().st_size,mtime_ns=p.stat().st_mtime_ns)
            cache=report/(r.case_id+"_"+sha(c80_json(stamp))[:12]+".json")
            if cache.is_file():
                out=json.loads(cache.read_bytes())
                check(all(out[k]==v for k,v in stamp.items()) and out["case_id"]==r.case_id and
                      out["frames"]==r.reported_frames and out["status"]==kind.upper()+"_OK","Stale checkpoint")
            else:
                out={**inspect_case(home,r,full),**stamp}
                write_once(cache,c80_json(out))
            data.append(out)
        except Exception as exc:
            data.append(dict(case_id=r.case_id,status="CHECK",error=str(exc)[:180]))
        if len(data)%10==0 or full:
            print(kind,len(data),"/",len(rows),r.case_id,data[-1]["status"],flush=True)
    table=pd.DataFrame(data)
    csv=as_csv(table)
    write_once(report/("coverage_"+sha(csv)[:12]+".csv"),csv)
    print(kind,table.status.value_counts().to_dict(),report)
    if table.status.eq("CHECK").any():
        print(table.loc[table.status.eq("CHECK"),["case_id","error"]].head(5).to_string(index=False))
    return table
