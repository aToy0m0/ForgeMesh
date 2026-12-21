[English](../guide.md) · **日本語**

# 造形と照合の手順

[一覧](index.md) / [設計](design.md)

## 1　断面から作る

空いている出力名で、グループのない小さな試料を作ります。可動部品の作り方は [機械の造形と検査](mechanics.md) にあります。

```bat
forge.exe probe.json probe.glb
python mesh.py probe.glb
```

![試料の正投影図](../probe.png)

[サンプル](../../probe.json) の parts 配列で id を探します。各部品は局所 Z 軸のまわりに断面を並べた立体です。

| フィールド | 内容 |
|---|---|
| id / material | 一意の部品名と登録済みの材質名。半角英数字と下線で1〜64文字 |
| at | 右手系 Z 上、cm 単位での XYZ 位置 |
| rings | 高さが増える順の [高さ, X半径, Y半径]。中心ずれ X, Y を末尾に追加可能 |
| rotate | XYZ 順に適用する回転角。度単位、既定はゼロ |
| segments | 周方向の分割数。3〜512、既定32 |
| power | 1 は菱形、2 は楕円、4 以上は角丸矩形。最大16 |

端に近接した大小の断面を追加すると斜面を作れます。半径は 0.001 cm 以上とし、端部は自動で閉じます。材質は [サンプル](../../probe.json) と同じ形式の不透明 PBR を指定します。生成すると部品は材質別にまとまり、GLB 内では単一の Model ノードになります。個々の部品を直す場合は生成元 JSON を使います。forge.exe は同名の出力を上書きします。

## 2　既存 GLB を直す

`python mesh.py input.glb` が返す名前、最小座標、最大座標を確認します。値は GLB ノードのローカル座標で、通常は Y 上、メートル単位です。親や自身の変換前なので、シーンの見かけ寸法とは異なる場合があります。

次の内容を edits.json に保存し、上の `probe.glb` で実行すると、上に行くほど幅が狭くなります。

```json
[{
  "node": "Model",
  "pivot": [0, 0, 0],
  "profile": {"along":"y", "across":"x", "knots":[[0.3,1],[0.66,0.85]]},
  "scale": [1,1,1],
  "rotate": [0,0,0],
  "move": [0,0,0]
}]
```

各節点は [位置, 倍率]。節点間は線形補間、範囲外は端の倍率を使います。断面変形、正の軸別拡縮、XYZ 回転（度）、平行移動の順です。支点の既定値は局所境界箱の中心です。1ノードにつき1操作を指定します。左右の部品は両方を列挙します。子ノードは追従しません。元の GLB を残して毎回別名で出力してください。

```bat
python mesh.py probe.glb edits.json edited.glb
```

## 3　正投影図と比較する

白を機体、黒を背景としたマスクを用意し、次の views.json と同じフォルダに置きます。カメラは指定した軸の正側または負側から原点を見ます。画像の左上を基準に、ワールド原点が映るピクセルを origin に指定します。マスクはグレースケールに変換し、127より明るい画素を前景とします。透明度は使いません。

ForgeMesh の機械モデルを GLB にすると正面は `x`、左は `-z`、背面は `-x`、右は `z` から見ます。画面の上は `y` です。上面図は `eye` に `y`、`up` に `-x` など直交する向きを選びます。`px_per_unit` は通常 1 m あたりの画素数です。縦横で図面の縮尺が違う場合は `[横, 縦]` も指定できます。補正時も等倍の比較を別に残してください。下の2方向は試料用です。

```json
[
  {"eye":"z", "origin":[320,440], "px_per_unit":600, "mask":"front.png"},
  {"eye":"-x", "origin":[320,440], "px_per_unit":600, "mask":"side.png"}
]
```

```bat
python compare.py probe.glb views.json before.png
python fit.py probe.glb views.json fitted.glb
python compare.py fitted.glb views.json after.png
```

灰色は重なり、橙は余分な形、水色は不足です。clipped が true なら余白を増やし、同じ基準で両方を測り直します。extra_by_node はカメラから見える余分な画素の多い順です。欠けた領域は部品に自動帰属しません。既存の画像や GLB を出力先に指定すると比較・編集コマンドは停止します。preview.py は生成器専用で、同名 PNG を上書きします。
