[English](../parts.md)　/　**日本語**

# 原画の線を一枚の外板に落とし込む

[資料一覧](index.md)　·　[表面の仕上げ](finishes.md)　·　[断面の検査](inspection.md)

![同じ外板の照明を変えた2枚と断面図。A と C は山、B は谷。](../folds.png)

暗い帯は、面が折れて光が届かなくなった部分にも現れます。上のカバーでは **A が56.31°の山、B が37.87°の谷、C が63.43°の山** です。照明を回すと明るい面が変わり、3本の線が一枚の外板のどこを通っているか確認できます。

## 見えている範囲を切り出す

1. 原画全体と縮尺を残し、部品の見えている画素をグレースケールまたは透明度付きの PNG に切り出します。左上の位置も保存し、手前の部品に隠れた部分はマスクから除きます。
2. 線を両端まで追い、外周、面の折れ、くぼみ、部品の重なり、影のどれに当たるかを考えます。一方向の画像から判断できない奥行きは仮説として記録します。
3. 面ごとに境界を決めます。短い上辺に左右の斜辺がつながっているとき、長辺の位置に段差があるとは限りません。別方向の原画や組み付けの形から、隣の面とのつながりを決めます。
4. 元の縮尺で組み付けた状態に戻し、照明、断面、隣の関節の動きを確認します。輪郭だけでは、内部の面がどこで盛り上がり、どこでくぼむかは分かりません。

## 線を横切る明るさの変化を測る

立体化する前に、線がまっすぐな箇所の両端を決めます。次の例では上の画像にある山 A を、光の向きが異なる2枚で測ります。

```bat
python line_profile.py docs/folds.png 219 120 116 226
python line_profile.py docs/folds.png 740.5 120 637.5 226
```

左上が原点で、最初の画素の中心は (0.5, 0.5) です。線を上から下へ指定した場合、右側が正になります。両端の順序を逆にすると数列も逆向きになります。切り抜いた画像で透明部分をまたぐ場合は元の画像を使います。

線の中央52%に等間隔で31か所を取り、垂直方向へ0.5画素刻みで測った明るさの中央値を JSON の `signal` に、上下の四分位点を `low` と `high` に出力します。各位置を双一次補間し、元の8ビットの赤・緑・青にそれぞれ0.2126、0.7152、0.0722を掛けた和を用います。既定の範囲は線の両側に4画素ずつで、`--radius` で1〜32の整数を指定できます。

両端の明るさは1枚目で約129から158へ、2枚目で約109から129へ変化します。形が同じでも照明によって数値は変わります。明るさの変化で境界を探し、山と谷の向きや角度は断面で確認します。

## 折れのある外板を作る

[ビルド](README.md)の後、リポジトリのルートで次の Python コードを実行します。新しい出力先を使ってください。座標の単位は cm です。隣り合う面で同じ辺の両端の頂点番号を共有します。

```python
from pathlib import Path
from parts import Assembly
from solid import Solids

out = Path("cover")
out.mkdir()
a = Assembly()
a.material("enamel", "d68942")
a.group("Cover")
profile = [(-8, 0), (-5, 3), (0, 2), (4, 4), (8, 1)]
points = [[x, y, z] for x in (-5, 5) for y, z in profile]
faces = [[i, i + 5, i + 6, i + 1] for i in range(4)]
a.fold("shell", "enamel", points, faces, [0, 0, -0.8])
stats = a.export(out / "source", measure_folds=True)
for edge in stats["parts"][0]["fold"]["edges"]:
    if "angle_deg" in edge:
        print(edge["vertices"], edge["kind"], round(edge["angle_deg"], 2))
Solids(out / "source.glb").write(out / "model.glb", face_sources=True)
```

`back` で外板全体を平行移動して裏面を作ります。外周を側壁で閉じ、折れ線のところはつないだままにします。全頂点の巡回方向を逆にしても、反転した座標系で作っても、山と谷の判定は変わりません。各面は平面内で頂点を同じ向きにたどり、裏面への移動方向から見たときに穴や重なりのない一枚につなげます。ねじれる面は実際に折れる部分で分割し、開口部は立体にしてから切削します。

既存のレシピには `forge.exe cover/source.json --measure-folds` を使えます。GLB も出力するにはオプションの前に出力パスを入れます。指定すると外板ごとに `fold` が返ります。

| 項目 | 読み方 |
|---|---|
| `facets` | 入力順に、作成時の座標系での外向き法線、面積（cm²）、裏面までの移動量を法線に投影した距離（cm）を返します。 |
| `edges` | 頂点番号、隣り合う面番号、辺の長さ（cm）です。外周 `rim` には面が一つだけ接します。 |
| `angle_deg` | 面法線が向きを変える角度です。正は山 `ridge`、負は谷 `valley`、ゼロは平坦なつなぎ目 `flat` です。絶対値が0.0001°未満ならゼロに丸めます。外周では省略します。 |

値は切削前の面から求めます。法線方向の距離は平行移動した平面までの値です。縁やくぼみの近くに残る肉厚は[完成したモデルの断面](inspection.md)で確認します。丸めた稜線には複数の短い折れがあるため、全体の角度を読むときは両側の代表面の法線を比較します。

```bat
python studio.py cover/model.glb cover/key.png --eye 1 0.46 0.59 --lighting softbox --light-angle -40 --size 692 422 --aa 2 --rays 12
python studio.py cover/model.glb cover/return.png --eye 1 0.46 0.59 --lighting softbox --light-angle 145 --size 692 422 --aa 2 --rays 12
python studio.py cover/model.glb cover/strip.png --eye 1 0.46 0.59 --lighting strip --light-angle 145 --size 692 422 --aa 2 --rays 12
```

`strip` では広い光に細長い二つの光源の反射が加わります。角度を変えると、面を描くときの法線に従って反射の筋が動きます。表面を粗くすると反射は広がって弱まり、レイを有効にすると反射方向に物がある場所では消えます。白い筋だけでは山か谷かを判断できません。角度の符号と、組み立てた部品の断面も確認してください。

主光源は画面内で反時計回りに回転します。カメラは固定します。組み立て後に稜線が丸く見えたら、グループごとの[法線を分ける角度](finishes.md)も確認してください。

## 組み付けた部品の見える部分を比較する

上面の例として、幅160、高さ100画素の白いマスクを作ります。次の JSON を `cover/views.json` として保存します。

```bat
python -c "from PIL import Image; Image.new('L',(160,100),255).save('cover/target.png')"
```

```json
[
  {
    "eye": "y", "up": "-x", "origin": [100, 70],
    "size": [200, 140], "px_per_unit": 1000,
    "parts": {
      "plate": {
        "sources": ["Cover_shell"],
        "masks": [{"file": "target.png", "offset": [20, 20]}]
      }
    }
  }
]
```

```bat
python part_views.py cover/model.glb cover/views.json cover/comparison
```

この例の投影は16,000画素で、IoU は1.0です。オフセットを [24, 20] に変え別のフォルダへ出力すると、位置固定では約0.951です。移動量は [4, 0] で、中心を合わせた場合は1.0です。

- [GLB のカメラ軸](guide.md)を使います。縮尺は1 mあたりの画素数です。`origin` は画像内でのワールド原点、`offset` は画像左上からの画素数です。パスは JSON からの相対指定です。グレースケールまたはアルファ値が127より大きい画素を選択します。
- 検査設定で `face_sources` を有効にするか、`solid.py --face-sources` または `Solids.write` の `face_sources=True` を使います。完成した組立 GLB の `primitive.extras.forgeMeshFaceSources` には元の部品 ID、プリミティブ内の先頭三角形の番号、個数が残ります。照合はベイク前に行います。
- `view-00.png` は奥行き判定後の16ビットの ID 画像で、0は背景です。`scores.json` の `source_ids` から読み取れます。`parts` に空オブジェクトを指定すると ID を一覧にできます。はめ込み部を含む装甲などでは複数の ID や切り抜きをまとめて扱えます。
- まず位置固定の `missing`、`overlap`、`extra`、`iou` を見ます。`shift_px` は投影像の重心を原画の重心に合わせる整数画素の移動量です。`centered_iou` は移動後に画面外へ出た画素も面積に含めます。投影が隠れると両方とも null です。画面端に投影が接すると `clipped` が立ちます。
- 立体演算で消えた面の ID は選択できません。面が残っていても方向によっては隠れます。非公開の設計では切り抜き、部品名、計測結果、閲覧ページもローカルに保管してください。

## 二つの関節を同時に動かす

[作業灯の例](README.md)を `demo` に作成した状態で、次のコマンドを実行します。

```bat
python paired.py demo/assembly/model.glb demo/checks.json Yoke Head demo/paired.json --intervals 12 10
```

各軸の両端と基準姿勢を含む全組み合わせを調べます。追従部品は連動させ、ほかの独立した軸は基準姿勢に置きます。問題が出たら二つの角度や移動量、干渉範囲、取付条件の逸脱を確認します。指定した動作の途中まで検証するには[姿勢間の隙間検査](mechanics.md#姿勢と姿勢の間を確認する)も使ってください。
