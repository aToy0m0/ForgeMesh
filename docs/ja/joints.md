[English](../joints.md) · **日本語**

# 取付部と可動域の検査

[一覧](index.md) / [操作](guide.md)

部品ごとに一意な名前を持つ静的 GLB を用意し、python mesh.py assembly.glb で部品名を確認します。付属サンプルは単一メッシュです。以下の例を実際の名前と座標に置き換え、joints.json として保存し、python joints.py assembly.glb joints.json を実行します。

```json
{
  "elbow": {
    "motion": "hinge",
    "moving": ["Forearm"],
    "mount": "UpperArm",
    "obstacles": ["Chest", "Guard"],
    "pivot": [0.3, 1.1, 0],
    "axis": [0, 0, 1],
    "samples": [-15, 0, 15, 30, 45],
    "min_gap": 0.005,
    "max_mount_gap": 0.003
  }
}
```

- 親の変換後のワールド座標を使います。hinge は右手系の度数、slide は正規化した軸に沿う符号付き移動距離です。組み込み経路を調べるには挿入前から着座までの距離を指定します。
- moving の子孫も一緒に動きます。先頭の部品と固定側 mount の表面距離を測ります。固定側と障害物は指定したメッシュだけが対象です。周辺の固定部品も個別に列挙します。
- 各姿勢で障害物への最短距離を返します。min_gap 未満の相手は blocked に入ります。mount_near が false なら先頭部品は取付部から max_mount_gap を超えて離れています。例はメートル単位で仮に 5 mm と 3 mm を設定しています。

距離ゼロには接触と交差の両方が含まれます。近接だけでは同軸度や固定強度を保証できません。完全に内包された形状、測定点の間、指定外の部品は見逃す可能性があります。接触付近では刻みを細かくして現物形状も確認します。
