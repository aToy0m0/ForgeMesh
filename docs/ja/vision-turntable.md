[English](../vision-turntable.md) · **日本語**

# 一周分の画像から筐体を復元する

隣の装甲に隠れた部品も、単体で撮れば裏側まで確認できます。まず、組み付けた状態と部品単体を同じ方向から撮影し、同じ倍率で見える画素数を比べます。復元には部品単体を拡大した別の画像を使います。

対象は水平断面が長方形で、四隅を同じ長さで45°に落とせる単一の筐体です。幅、奥行き、中心位置、角の切り落とし量は高さごとに変えられます。出力は編集用の外形です。くぼみ、貫通穴、途中で断面の軸が回る形状、複雑な曲面、裏の取り付け具は別途設計してください。原画1枚からは、カメラの条件や背面の正確な見え方を特定できません。

[既存の組立モデルを調整する](vision-alignment.md)　·　[撮影形式](vision.md)　·　[境界を学習する](vision-study.md)　·　[メッシュの検査](README.md)　·　[資料一覧](index.md)

## 1　小さな例で一周撮る

[ビルド手順](README.md)に沿って本体を作り、基本の依存パッケージを入れます。リポジトリ直下に次の例を `make_case.py` として保存し、同じ場所で実行します。寸法の単位は cm です。出力には未使用の名前を指定してください。

```python
from pathlib import Path
from parts import Assembly

if any(Path("case" + ext).exists() for ext in (".glb", ".json")):
    raise FileExistsError("Choose a new example name")

body = Assembly()
body.material("shell", "DECBB3")
body.group("enclosure")
body.block("housing", "shell", [0, -2, 0], [8, 3, 5], corner=.5)
body.group("rear")
body.block("key", "shell", [0, 3, 0], [3, 1, 3])
body.export("case")
```

```console
python make_case.py
python vision/turntable.py case.glb --list
python vision/turntable.py case.glb orbit --solid enclosure_housing --solid rear_key --views 24 --size 256 --smooth
```

手元で `orbit/index.html` を開きます。`rear_key` を選び、機体をドラッグするか矢印キーを押すと、0°では筐体に隠れていた部品が180°で手前に現れます。右の単体画像は拡大表示です。可視率の計算には全体の撮影と同じ中心・倍率を使います。この倍率で単体にしても画素がない場合は「—」を表示します。

| ファイル | 内容 |
|---|---|
| `cameras.json` | 撮影順、方位角、カメラの方向、中心位置（m）、倍率（px/m）、元ファイルのハッシュ、JST 時刻 |
| `assembly/000.png` | 全体の先頭画像。0°は−Y側から撮影し、+X側に向かって一周。上方向は+Z |
| `part-001/000.png` | 1番目に選んだ部品の拡大画像。回転中の倍率は一定。アルファが正の画素が部品 |
| `part-001/support.npz` | 全体と同倍率の可視領域 `visible` と単体の領域 `isolated`。角度、行、列の順の真偽値配列 |

グループを指定する場合は `--node` を使います。番号はグループ指定、部品指定の順です。`--smooth` で色を高解像度から縮小し、マスクは画素ごとに中心で判定します。`--targets --size 88` を加えると学習用のファイルも保存できます。同じ設計から作った全方向の画像と部品は、学習・検証・評価のうち一つだけに入れます。実際の部品名やカメラ位置、撮影画像を含む出力先は非公開で管理してください。

## 2　復元して入力と照合する

```console
python vision/shell.py orbit fitted --series 1 --views 24 --save-views
python vision/shell.py orbit eight --series 1 --views 8
python vision/shell.py orbit baseline --series 1 --views 4 --method box
python vision/shell.py orbit shading --series 1 --views 4 --method gradient
```

`--series 0` は全体です。全体が条件に合う単一形状のときに使います。水平一周を0°から等間隔で撮り、最後に360°を重ねないようにします。一部の角度だけを使う場合は、撮影枚数を割り切れる数を指定します。

| 方式 | 枚数 | 角を決める手がかり |
|---|---:|---|
| `orbit` | 8、12、24 | 向きを変えたときの見かけの幅 |
| `box`、`fixed` | 4 | 角を落とさない、または断面の短辺の12％を一律に落とす |
| `gradient`、`canny` | 4 | 色の変化量、または OpenCV の検出結果。反対側の画像も使って線をたどる |
| `learned`、`combined` | 4 | `--model` で指定した信頼できる方向別境界モデル。単独で使うか色の変化量と半々で平均 |

方位角の余弦、正弦の絶対値を `a`、`b` とします。幅 `w`、奥行き `d`、各辺に沿う切り落とし量 `c` の断面は、画像上で `a w + b d − 2 c min(a,b)` の幅に見えます。真正面・真横とその反対だけでは `c` の項が消えます。斜めからも撮ると角の大きさを絞り込めます。高さごとの寸法を最小二乗法で求め、変化する高さを2〜8か所に絞ります。隣り合う断面を平らな帯でつなぎ、表示用の対角線を面の折れとして扱いません。

出力は `shell.json`、`shell.glb` と、断面座標（cm）、入力ハッシュ、検査結果、JST 時刻を記録した `fit.json` です。原点は撮影時の中心です。空の画像、枠に触れた輪郭、内側の線が長く途切れる場合、メッシュの異常、入力と再投影の重なり（IoU）が1方向でも0.90を下回る場合は保存を止めます。この数値は入力との整合性を調べる基準です。復元精度の評価には使わなかった仰角の画像を確保してください。

## 3　輪郭のずれと四角面のねじれを調べる

以下は任意の機能です。使うパッケージだけを追加してください。

```console
python -m pip install opencv-python-headless
python vision/mask_review.py orbit/part-001/000.png fitted/views/000.png contour
python -m pip install libigl
python vision/quad_review.py fitted/shell.json quads.json
```

- `--save-views` で、復元した立体を同じカメラで描き直した画像を**復元時の順番**で残せます。方位角は `fit.json` で確認します。24枚から8枚を使った場合、再投影の1番は元画像の3番に対応します。比較時は中心・倍率・解像度をそろえます。
- OpenCV はアルファが正の領域を比較します。`contour/overlay.png` の青は欠け、赤は余分な部分です。`metrics.json` に IoU と、双方の輪郭から最も近い相手の輪郭までの距離の平均・95パーセンタイル（px）を保存します。上下左右に背景がある内側の画素を輪郭とし、穴も含みます。片方が空なら画像の対角線長を距離とし、両方が空なら IoU は1、距離は0です。[距離変換](https://docs.opencv.org/4.x/d7/d1b/group__imgproc__misc.html) · [Canny](https://docs.opencv.org/4.x/da/d22/tutorial_py_canny.html)
- libigl は設計した四角面の対角線どうしの距離を測ります。`ratio` は対角線の平均長で割った値、`gap_mm` は mm 単位の距離です。`angle_deg` は対角線の選び方を2通り試し、分割後の面の法線がなす角の大きい方です。帯の番号と位置、または面番号は0始まりです。端の蓋や四角以外の面は対象外です。枚数が0なら検査対象がありません。頂点は動かしません。[四角面の平面化](https://libigl.github.io/tutorial/#planarization)

実験では出力できなかった数を残し、共通して復元できた部品の成績も併記します。集計は親設計ごとに分けます。角度を増やしても、輪郭から見えないくぼみは残ります。手法の背景は[視体積](https://cir.nii.ac.jp/crid/1361137044532595200)、[複数視点での形状認識](https://arxiv.org/abs/1505.00880)、[PartNet](https://arxiv.org/abs/1812.02713)を参照してください。

## 4　真上と斜めから、隠れた穴を調べる

上面が平らな部品、くぼみがある部品、穴が貫通した部品でも、水平に一周したときの輪郭は同じになることがあります。OpenCV を使い、真上と仰角60°の4方向を追加で調べられます。対象は四隅を同じ長さで面取りした**1つの長方形の開口**です。壁は垂直、くぼみの底は水平と仮定します。実際に使う前に、推定に用いなかった方向からも確認してください。

単独で試せる次の例を `make_lid.py` として保存します。深さ12 mm のくぼみがある蓋を作ります。3節のパッケージを使います。最後の四角面検査は任意です。

```python
from pathlib import Path
from parts import Assembly, chamfered

def ring(z, inner=False):
    size = (4, 2.6, .4) if inner else (8, 6, .8)
    return [[x, y, z] for x, y in chamfered(*size)]

if Path("lid.json").exists() or Path("lid.glb").exists():
    raise FileExistsError("Choose a new name")

body = Assembly()
body.material("alloy", "A8B6C1", .32, .38)
body.group("lid")
body.skin("panel", "alloy", [ring(-2), ring(2), ring(2, True), ring(.8, True)], crease=1)
body.export("lid")
```

```console
python make_lid.py
python vision/turntable.py lid.glb horizontal --views 24 --size 256
python vision/shell.py horizontal envelope --views 24
python vision/opening.py capture lid.glb envelope detail --solid lid_panel
python vision/opening.py fit detail envelope recovered
python vision/quad_review.py recovered/shell.json recovered-quads.json
```

- **撮影**　元の GLB を使ってカメラを合わせ、RGBA 画像を撮ります。水平に撮影したときと同じ部品を選んでください。入力全体が単一部品の場合は `--solid` を省略できます。5枚は同じ倍率です。真上の画像では+Yが上です。斜め画像では+Zを上として、−Y、+X、+Y、−X側から撮ります。
- **推定**　5枚の画像、カメラ情報、照合用ハッシュ、先に推定した `fit.json` だけを読みます。上から下まで見通せることを前提に、上面の内側に透明な領域があれば貫通穴と推定します。透過の間違いも穴と判定し得ます。色の線で閉じた領域を検出した場合は、斜め画像で奥側の縁と底の境界を対にします。縦の落差は、仰角の余弦を掛けた長さで画像に現れます。3方向以上のずれが中央値から1.5画素以内のときに深さを求めます。
- **確認**　`recovered/result.json`、`shell.json`、`shell.glb` を確認してください。底の根拠が不足した場合は理由を記録し、元の推定外形を維持します。複数の開口や壁を突き抜ける形、投影の不一致を検出した場合は保存を止めることがあります。開口は座標軸に沿い、縦横とも24画素以上あることを想定しています。小さい形状、遮蔽や暗い照明は見逃しの原因になり、塗装、反射、影を境界と取り違える場合もあります。

[自動テスト](../../vision/test_opening.py)で、平らな蓋、くぼみ、貫通穴、塗装による閉じた線、不正な入力を検証できます。輪郭が合っていても深さが正しいとは限りません。
