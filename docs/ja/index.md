[English](../index.md)　/　**日本語**

# ForgeMesh ドキュメント

[作業灯を作る](README.md) 例で、部品の断面を定義し、動きを検査して UE に取り込むまでを試せます。

| 目的 | 手順 |
|---|---|
| 同じ立体を複数方向の原画に合わせる | [Ceres による形状調整と書き出し検査](vision-alignment.md) |
| 部品の深度から共有頂点と折れを求める | [外板のプレビューと書き出し](depth-planes.md) |
| 部品を取り出し、角を落とした筐体を復元する | [一周撮影と四角面の検査](vision-turntable.md) |
| 画像と法線・奥行き・領域を取り出す | [可視面の撮影](vision.md) |
| 機体を比較し、手元や Colab で学習する | [面認識の実験](vision-study.md) · [編集用フロー図](../vision-lab.drawio) |
| 指標と先行研究を確認する | [手法と先行研究](vision-methods.md) |
| 計画を残し、日英の集計表を作る | [研究記録のひな型](vision-record.md) |
| 面を正面と側面で対応付け、取付部を一点まで絞って測る | [Astra 6.3 向け機体制作スキルの図解](../../.agents/skills/forgemesh-mecha/references/white-armor.ja.md) |
| 原画の線を山・谷・外周に分け、組み付けた外板と照合する | [原画の線と部品ごとの面](parts.md) |
| 曲面に溝を彫り、3D画面で材質を変える | [装甲の面と金属の仕上げ](finishes.md) |
| 重心移動や足のずれを測る | [接地、重心移動、モーション](contact.md) |
| 部品を組み立てて可動域を調べる | [機械の造形と検査](mechanics.md) |
| 既存 GLB を編集して原画と重ねる | [造形と照合](guide.md) |
| はめ込みの経路を調べる | [取付部と可動域](joints.md) |
| めり込み、密閉空洞、部品の浮きを調べる | [断面の計測と失敗の見分け方](inspection.md) |
| 固定メッシュや可動部品として取り込む | [Unreal Engine](unreal.md) |
| ファイルの制限とテスト方法を確認する | [設計と検証](design.md) |

![生成から検査、エクスポートまでの流れ](../pipeline.png)

[構成図の原図](../pipeline.drawio)　·　[依存ライブラリの表記](../../NOTICE.txt)
