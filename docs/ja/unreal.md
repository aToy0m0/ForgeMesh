[English](../unreal.md)　/　**日本語**

# Unreal Engine に取り込む

[作業灯を作る](README.md)　/　[機構と検査](mechanics.md)　/　[資料一覧](index.md)

固定したまま使うときは単一メッシュ、可動部を残すときは部品別の書き出しを選びます。ここでは作業灯の例で両方のファイルを用意します。最初の3行は ForgeMesh で実行します。

```bat
python bake.py demo/assembly/model.glb demo/SM_Lamp.glb --name SM_Lamp
python diagnose.py demo/SM_Lamp.glb
python rigid.py demo/assembly/model.glb demo/rig --checks demo/checks.json --steps 24
```

UE 5.9 エディタで動作確認しています。**Python Editor Script Plugin**、**Editor Scripting Utilities**、**Interchange**、**Sequencer Scripting** が使える状態で、新しい空のレベルを開いてください。以下はエディタの Python で順に実行します。`replace-with-tool-folder` は `ue_mesh.py` があるフォルダに置き換えます。保存先には未使用のパスを使います。

```python
from pathlib import Path
import sys

root = Path("replace-with-tool-folder").resolve(strict=True)
sys.path.insert(0, str(root))
from ue_mesh import import_static

mesh = import_static(root / "demo/SM_Lamp.glb", "/Game/LampStatic")
```

## 固定メッシュの確認

`mesh` はマテリアル別のセクションを持つ1個の Static Mesh です。インポータは Nanite と法線・接線の再計算を無効にし、高精度の接線基底と UV を指定します。LOD 0 の三角形数、寸法、マテリアルの割り当てを確認します。UV0 は繰り返し用の箱投影です。重なりのないライトマップ UV は別途用意してください。

[金属仕上げ](finishes.md)を取り込むには、`study/SM_Lamp_Finish.glb` と新規の取り込み先を `import_static` に渡します。色は sRGB、粗さと金属度はそれぞれ結合マップの緑と青です。結合マップと法線マップは線形で取り込まれたか確認します。

## 部品とシーケンス

[時刻付きの旋回](contact.md)を試すときは、`study/swing/coated` と新しい保存先を `import_rigid` に渡します。`make_sequence` の動作名を `"Swing"` にして `fps` を省略すれば記録済みの再生速度を使います。速度指定のない従来形式の既定値は24です。最初のキーを表示するには `rig.show("Swing", 0)` を使います。`rig.show()` は基準姿勢に戻るため、動作開始時の姿勢と異なる場合があります。

こちらは任意です。同じ見た目の2体が重ならないよう、上の固定メッシュをレベルに配置する前に試します。

```python
from ue_rig import import_rigid
from ue_sequence import make_sequence

rig = import_rigid(root / "demo/rig", "/Game/LampRig")
rig.show("Focus", 12)
rig.show()
seq = make_sequence(rig, "Focus", "/Game/LampRig/Motion", "LS_Focus", fps=24)
```

`rig.json` は親に対する位置（cm）と回転（四元数）を保存します。部品ごとの GLB は支点が原点です。各部品を Movable の Static Mesh Actor として親子付けし、インポート時に三角形数とセクション数を照合します。

- `rig.show("Focus", 12)` で中間姿勢、`rig.show()` で初期姿勢を確認します。
- `LS_Focus` を開き、0〜24フレームの全25姿勢を再生します。シーケンスは現在のレベルのアクタに結び付きます。各フレームの9つの変換チャンネルに一定補間キーを置き、検査していない中間値を補間で作らない設定です。
- より細かく動かす場合は `assemble.py` と `rigid.py` の `--steps` を両方増やし、再検査します。フレームレートは再生時間に合わせて指定します。

既定では自動保存しません。失敗すると未保存のアセットが残ることがあります。内容と参照先を確認後、必要なアセットとレベルを一緒に保存してください。スケルタルメッシュ、物理拘束、ゲームの入力処理は生成しません。
