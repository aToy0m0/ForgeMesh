[English](../finishes.md)　/　**日本語**

# 装甲の面と金属の仕上げ

[資料一覧](index.md)　/　[機械の造形](mechanics.md)　/　[接地と動作](contact.md)

![同じ作業灯を塗装、青銅、傾けた状態で比較](../finishes.png)

## 材質を変えてみる

[ビルド](README.md#作業灯を作る)後、新しいフォルダー名を指定します。

```bat
python lamp_study.py study --language ja
```

WebGL 2 対応ブラウザーで `study/finish.html` を開きます。灯体をクリックするか、一覧で **enamel** を選びます。**チタン** を選び、粗さを変えて角度ごとの映り込みを確認します。**元の材質** を押すと仕上げ前のベイクと比較できます。**この材質を戻す** はページの作成時に設定した値に戻します。ドラッグで回転、Shift とドラッグで移動、ホイールで拡大します。

**設定を保存** で全材質の JSON を保存できます。**設定を開く** では同じ材質名一式を持つ保存済み設定を読み込みます。**GLB を保存** は単独表示中や元の材質との比較中でも、現在の編集内容を反映した全体を書き出します。照明とカメラはプレビュー用です。保存した JSON はコマンドや可動モデルにも使えます。

ページは形状と見本を内蔵しています。モデルと同じ範囲で管理してください。設定を保存せずにページを閉じると変更は失われます。

## 形を先に決める

1. [原画との照合](guide.md)でカメラの縮尺と前景マスクを固定します。`python contours.py model.glb views.json edges.json --band 8` で8ピクセル幅の帯ごとに輪郭を比較できます。正は出過ぎ、負は不足です。ずれの中央値を mm で読み、ずれが最大の位置に見える部品 `peak_node` を確認します。片方にしか前景がない走査線は別に記録されます。原画が画面外で切れていると値が偏ります。
2. 主な塊が合ったら斜めからも見ます。関節の裏に暗い受け面を置き、動かして、装甲の縁に光が乗るか、必要な隙間が残るか、見せたい形が隠れていないかを確認します。面の内側の溝や反射は輪郭一致率に出ません。
3. 一緒に動く板の境目は同一グループ内に溝を彫ります。互いに動く板は剛体グループを分け、取付条件を設けます。

次の例では円筒の曲面に浅い溝を彫ります。座標、間隔、幅、深さの単位は cm です。ツールのルートから Python で実行します。

```python
from parts import Assembly, Y, Z
from trace_path import surfaces, trace

a = Assembly()
a.material("coat", "dadcde")
a.material("trim", "273441")
a.group("Shell")
a.barrel("Body", "coat", -Y*10, Y*10, 6, 0, 64)
skin = surfaces(a)
guide = [[-4,-6,0], [4,0,0], [4,5,0]]
path = trace(a, skin, guide, Z, spacing=1)
a.groove("Access", "trim", path, Z, width=.18, depth=.13, floor_ratio=.6)
a.export("shell")
```

```bat
python assemble.py shell.json panel --strict
```

近くに複数の線を引くときは、切削前の形状を使い回せます。投影線が面を外れたり深さが急変したりすると処理は止まります。輪郭の手前で線を短くするか、投影する側ごとに線を分けます。仕上がりは[断面](inspection.md)で確かめます。`checks.json` に `"normal_angle_degrees": {"Shell": 24}` と書くと立体演算後の法線の分割角度を指定できます。数値だけなら全グループ共通、既定値は33度です。面取り部分の反射と出力後の法線を確認します。

## 設定ファイルを使う

ForgeMesh で材質ごとに1つの UV アクセサーとプリミティブを持つ静的 GLB をベイクしておきます。コマンドでは変更する材質だけを指定できます。

```json
{
  "enamel": {"preset": "bronze", "repeat": 4},
  "slate": {"preset": "gunmetal", "color": "243b49", "repeat": 8},
  "alloy": {"preset": "steel", "repeat": 6},
  "titanium": {"preset": "titanium", "repeat": 7}
}
```

| 設定 | 内容 |
|---|---|
| `preset` | `titanium`、`steel`、`gunmetal`、`aluminium`、`bronze`、`enamel`。個別の値が優先されます。 |
| `color` | sRGB の16進6桁。GLB には線形に変換して保存します。 |
| `metal`、`rough` | 金属度と粗さ。0〜1で指定します。塗膜の金属度を低くし、素地が露出する箇所だけ高くすると違いが出ます。 |
| `pattern` | `satin`、`brushed`、`cast`、`weathered`、`none` |
| `relief` | 法線マップの強さ。0〜2。 |
| `repeat` | UV の倍率。0.05〜20。大きいほど模様が細かくなります。 |

```bat
python finish_editor.py study/SM_Lamp.glb adjust.html --recipe study/finish.json --language ja
python alloy.py study/SM_Lamp.glb alloy.glb --recipe study/finish.json
python alloy.py study/swing/rig coated --recipe study/finish.json --size 256
python studio.py coated frame.png --pose Swing --step 24 --ground --aa 2
```

`finish.cpp` が繰り返し可能な色、粗さ・金属度、接空間法線のタイルを生成します。GLB 内では模様ごとに3枚の PNG を共有します。粗さは緑、金属度は青に入ります。赤は予備です。解像度は32〜2048の2の累乗で指定し、既定は512、シードは17です。

可動モデルではローカルの支点、親子関係、各フレームのキーを維持します。指定した材質名は一式のどこかに存在する必要があります。各部品にローカル座標で UV を投影するため、投影面の境で模様の方向が変わる場合があります。無地のベイク、設定、シード、解像度を一緒に保存し、再調整は無地のデータから始めます。CPU 描画で再生できるのは対応形式で生成した埋め込みマップです。
