"""Build a review copy from typed aggregate scores only. Never upload anything."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo
import numpy as np

METRICS=("f1","bf1","pq","rq")
FULL=METRICS+("covering",)
ARMS=("tiny-plates","tiny-mix","context-plates","context-fixtures","context-mix",
      "context-geometry","links-plates","links-fixtures","links-mix")
EXTRA=("legacy","boundary-model","link-model","panel","panel-mix","panel-direct",
       "panel-mix-direct","assembly","assembly-direct","original","blend","panel-prior",
       "panel-mix-prior","assembly-prior","paint","paint-mix")
SCOPES=("assembly","isolated","controls","transfer","smoke")
KINDS=("separate","ensemble")
NBOOT=30000
SEED=202612


def require(condition):
    if not condition:
        raise ValueError("invalid score record or unsupported field")


def integer(n,lo=1,hi=1000000):
    require(type(n) is int and lo<=n<=hi)
    return n


def ratio(v):
    require(type(v) in (int,float) and 0<=v<=1 and math.isfinite(v))
    return round(v,8)


def vector(x,size):
    require(type(x) is list and len(x)==size)
    return x


def row(d,keys):
    require(type(d) is dict and set(d)==set(keys.split()))
    return d


def named(x,allowed):
    require(type(x) is str and x in allowed)
    return x


def checked(d):
    """Rebuild every field. User strings, identifiers, dates and paths have no slot."""
    row(d,"scope pooling members steps train views scores comparisons diagnostic flats")
    scope=named(d["scope"],SCOPES)
    pooling=named(d["pooling"],KINDS)
    members=integer(d["members"],1,32)
    steps=integer(d["steps"])
    train=[integer(n,0) for n in vector(d["train"],4)]
    require(type(d["views"]) is list and 2<=len(d["views"])<=128)
    views=[integer(n) for n in d["views"]]
    blocks=members if pooling=="separate" else 1
    require(type(d["scores"]) is dict and len(d["scores"])>=2)
    first=vector(next(iter(d["scores"].values())),blocks)
    sample=vector(first[0],len(views))[0]
    require(type(sample) is list and len(sample) in (len(METRICS),len(FULL)))
    width=len(sample)
    scores={}
    for arm,data in d["scores"].items():
        key=named(arm,ARMS+EXTRA)
        scores[key]=[[[ratio(v) for v in vector(vals,width)] for vals in vector(rep,len(views))]
                      for rep in vector(data,blocks)]
    require(type(d["comparisons"]) is list and 1<=len(d["comparisons"])<=24)
    comparisons=[]
    for pair in d["comparisons"]:
        a,b,k=vector(pair,3)
        require(a!=b and pair not in comparisons)
        comparisons.append([named(a,scores),named(b,scores),named(k,FULL[:width])])
    diagnostic={}
    require(type(d["diagnostic"]) is dict)
    for name,values in d["diagnostic"].items():
        actual,pred,hits,f1,pq=vector(values,5)
        total=integer(actual)+integer(pred)
        hits=integer(hits,0,min(actual,pred))
        require(.5*hits-1e-6<=ratio(pq)*total/2<=hits+1e-6)
        diagnostic[named(name,ARMS+EXTRA)]=[actual,pred,hits,ratio(f1),ratio(pq)]
    require(len({v[0] for v in diagnostic.values()})<=1)
    flats={}
    require(type(d["flats"]) is dict and (not d["flats"] or set(d["flats"])==set(scores)))
    for arm,values in d["flats"].items():
        count,splits,fp=vector(values,3)
        flats[named(arm,scores)]=[integer(count),integer(splits,0,count),ratio(fp)]
    require(len({v[0] for v in flats.values()})<=1)
    return dict(scope=scope,pooling=pooling,members=members,steps=steps,train=train,
                views=views,scores=scores,comparisons=comparisons,diagnostic=diagnostic,flats=flats)


def differences(d):
    """Pair by replicate and design, then resample design averages."""
    n=len(d["views"])
    take=np.random.default_rng(SEED).integers(0,n,size=(NBOOT,n))
    for a,b,k in d["comparisons"]:
        delta=(np.array(d["scores"][a])-np.array(d["scores"][b])).mean(0)[:,FULL.index(k)]
        leave=(delta.sum()-delta)/(n-1)
        lo,hi=np.percentile(delta[take].mean(1),[2.5,97.5])
        yield a,b,k,delta.mean(),lo,hi,leave.min(),leave.max(),int((delta>0).sum())


def unique(pairs):
    d=dict(pairs)
    require(len(d)==len(pairs))
    return d


def read(path):
    if path.stat().st_size>4_000_000:
        raise ValueError("aggregate file too large")
    return checked(json.loads(path.read_text(encoding="utf8"),object_pairs_hook=unique))



def markdown(d,ja=False):
    def t(en,jp):
        return jp if ja else en
    n=len(d["views"])
    total=sum(d["views"])
    width=len(next(iter(d["scores"].values()))[0][0])
    units=t("separate runs","独立実行") if d["pooling"]=="separate" else t("averaged predictions","予測の平均")
    batch=", ".join(str(k) for k in d["train"])
    lines=["[English](README.md) · [日本語](ja.md)","",
           "# ForgeMesh Vision · "+t("Surface study","面認識の実験")+" · "+d["scope"],""]
    if d["scope"]=="smoke":
        lines += [t("> **Execution check only.** These scores do not estimate model quality.",
                    "> **実行経路の確認専用です。** この数値から精度を判断できません。"),""]
    lines += [
        t(f"**{n} parent designs** · {total} reserved views · {d['members']} {units} · {d['steps']} updates per member",
          f"**親設計 {n} 種**　評価 {total} 枚　{units} {d['members']} 本　各 {d['steps']} 更新"),"",
        t(f"Available images by role (plates, fixtures, machine views, validation) are {batch}.",
          f"板、治具、機体画像、検証用に用意した枚数は順に {batch} です。"),"",
        t("## Results","## 結果"),"",
        "| "+t("Condition","条件")+" | "+" | ".join(k.upper() for k in FULL[:width])+" |",
        "|---|"+"---:|"*width]
    for arm,v in d["scores"].items():
        mean=np.mean(v,axis=(0,1))
        lines.append("| "+arm+" | "+" | ".join(f"{s:.4f}" for s in mean)+" |")
    lines += ["",t("## Paired differences","## 同じ設計での差"),"",
              t("| Candidate − comparison | Metric | Difference | 95% interval | Leave one out | Positive |",
                "| 候補 − 比較先 | 指標 | 差 | 95% 区間 | 1設計ずつ除いた範囲 | 正の設計数 |"),
              "|---|---|---:|---:|---:|---:|"]
    for a,b,k,m,lo,hi,l,h,positive in differences(d):
        lines.append(f"| {a} − {b} | {k.upper()} | {m:+.4f} | {lo:+.4f} … {hi:+.4f} | "
                     f"{l:+.4f} … {h:+.4f} | {positive}/{n} |")
    lines += ["",t("## Variation across designs and runs","## 設計別・実行別のばらつき"),"",
              t("| Condition | F1 by design | PQ by design | Run SD, F1 / PQ |",
                "| 条件 | 設計ごとの F1 | 設計ごとの PQ | 実行間の標準偏差 F1 / PQ |"),
              "|---|---|---|---|"]
    for arm,v in d["scores"].items():
        arr=np.array(v)
        cols=[", ".join(f"{v:.3f}" for v in arr.mean(0)[:,j]) for j in (0,2)]
        sd="—" if len(v)==1 else " / ".join(f"{s:.4f}" for s in arr.mean(1).std(0,ddof=1)[[0,2]])
        lines.append(f"| {arm} | {cols[0]} | {cols[1]} | {sd} |")
    if d["flats"]:
        lines += ["",t("## Painted flat controls","## 塗装だけの平面"),"",
                  t("Excluded from the folded-design table. Split rate and foreground edge rate measure different errors.",
                    "上の立体表と別に計測。面の誤分割と、前景に余分な線を出す誤りを区別します。"),"",
                  t("| Condition | False splits | Mean false edge pixels |",
                    "| 条件 | 誤分割 | 前景内の偽境界画素率の平均 |"),"|---|---:|---:|"]
        for arm,(count,splits,fp) in d["flats"].items():
            lines.append(f"| {arm} | {splits} / {count} | {fp:.2%} |")
    if d["diagnostic"]:
        lines += ["",t("## One previously seen crop","## 既知の切り抜き 1 枚"),"",
                  t("Reference from a prior model projection on shared foreground. Use this as a diagnostic only.",
                    "以前のモデルの投影と共通の前景で比較。独立した正解ではないため診断に限ります。"),"",
                  t("| Condition | Matches | Predicted | Unmatched predictions | F1 | PQ |",
                    "| 条件 | 一致 | 予測領域 | 未対応の予測 | F1 | PQ |"),"|---|---:|---:|---:|---:|---:|"]
        for arm,(actual,pred,hits,f1,pq) in d["diagnostic"].items():
            lines.append(f"| {arm} | {hits} / {actual} | {pred} | {pred-hits} | {f1:.4f} | {pq:.4f} |")
    lines += ["",t("## Interpretation","## 読み方"),"",
        t("F1 counts exact internal boundary pixels on both sides. BF1 allows one pixel in either axis with one-to-one matching. PQ is the sum of IoU above 0.5 divided by half the combined count of predicted and reference regions. RQ uses the number of matches in place of their IoU sum. Higher scores are better.",
          "F1 は内部境界の両側の画素を厳密に照合。BF1 は各軸 1 画素までを一対一で照合。PQ は IoU が 0.5 を超える組の IoU 合計を、予測と参照の合計領域数の半分で割ります。RQ は分子を一致数に換えた値です。値が大きいほど良好です。"),"",
        t("Each view is scored separately. Average within designs, pair runs and give each design equal weight. Resample paired design differences 30,000 times with NumPy seed 202612. Intervals are descriptive percentile ranges. Few designs make population claims fragile. Related views are not independent replicates. An interval spanning zero leaves the direction unresolved. Multiple comparisons are exploratory.",
          "画像別に採点し、同じ親設計で平均、対応する実行を平均し、親設計を等しく重み付けします。NumPy の乱数種 202612 で設計別の差を 30,000 回復元抽出した記述的な百分位区間です。設計数が少なく、同じ物体の別角度は独立試行に数えません。区間が 0 をまたぐ場合は差の向きが未確定です。複数の比較は探索的です。"),"",
        t("Synthetic visibility labels approximate geometry. This record does not establish accuracy on real photographs or 3D reconstruction. Inspect the method, licensing, scope and release policy before distribution.",
          "合成した可視領域は幾何形状の近似です。実写の精度や 3D 復元精度は評価していません。配布前に手法、権利、適用範囲、公開条件を確認してください。"),"",
        "[PQ](https://arxiv.org/abs/1801.00868) · [Variance](https://arxiv.org/abs/2103.03098) · "
        "[Data leakage](https://arxiv.org/abs/2207.07048) · [scores.json](scores.json)"]
    if width==len(FULL):
        lines.extend(["",t("Covering averages each reference region’s best IoU, weighted by its visible area.",
                            "Covering は各参照面の最大 IoU を可視面積で重み付けした平均です。")+
                         " [Segmentation covering](https://eecs.berkeley.edu/Pubs/TechRpts/2009/EECS-2009-129.pdf#page=58)"])
    return "\n".join(lines)+"\n"


def publish(d,destination):
    d=checked(d)
    if destination.exists():
        raise FileExistsError(destination)
    payload={"README.md":markdown(d),"ja.md":markdown(d,True),
             "scores.json":json.dumps(d,ensure_ascii=True,indent=2,allow_nan=False)+"\n"}
    payload["SHA256SUMS"]="".join(hashlib.sha256(body.encode()).hexdigest()+"  "+name+"\n"
                                   for name,body in payload.items())
    with TemporaryDirectory(dir=destination.parent) as tmp:
        stage=Path(tmp)/"review"
        stage.mkdir()
        with ZipFile(stage/"review.zip","w") as pack:
            for name,body in payload.items():
                (stage/name).write_bytes(body.encode("utf8"))
                info=ZipInfo(name,date_time=(1980,1,1,0,0,0))
                info.create_system=0
                pack.writestr(info,body.encode("utf8"))
        stage.rename(destination)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scores",type=Path)
    parser.add_argument("destination",type=Path)
    args=parser.parse_args()
    publish(read(args.scores),args.destination)
    print("Created a local review copy. Nothing was uploaded.")
