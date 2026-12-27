[English](../../README.md)　/　**日本語**

![ForgeMesh。白い装甲と濃紺のフレーム、青緑の発光部を持つ人型機体が両足で踏み込む姿勢](../posed.png)

*ForgeMesh で可動式の 3D モデルにポーズを付けて描画しました。下の四面図は同じ機体の基準姿勢です。*

# ForgeMesh

**原画から、組み付けて動かせる機械を作る。** ForgeMesh は部品ごとに面を作り、隙間や可動域を確かめて Unreal Engine に書き出せるローカルのモデリングツールです。

[同梱スキル](../../.agents/skills/forgemesh-mecha/SKILL.md)　·　[作業灯を作る](#作業灯を作る)　·　[材質](finishes.md)　·　[動作](contact.md)　·　[Unreal Engine](unreal.md)　·　[面認識の実験](vision-study.md)　·　[資料一覧](index.md)

## 四面図から一つの機体へ

**Before**　·　画像生成で用意した原画

![白い人型機体の原画。左から正面、左側面、背面、右側面](../../.agents/skills/forgemesh-mecha/references/drawing.png)

**After**　·　ForgeMesh で同じ 3D モデルを四方向から平行投影

![保存したモデルを原画と同じ向きと縮尺で描画した四面図](../../.agents/skills/forgemesh-mecha/references/turnaround.png)

各ビューの中心、縮尺、接地線を揃えています。正面と側面で頭部、肩幅、足の開きを見比べ、背面からも組み付けを確認します。

## Astra 6.3 で機体の面と組み付けを読む

[ForgeMesh 同梱スキル](../../.agents/skills/forgemesh-mecha/SKILL.md)は、一枚の外板を面ごとに読む手順をまとめています。[図解付きの例](../../.agents/skills/forgemesh-mecha/references/white-armor.ja.md)では、五つの面を正面と側面で対応付け、組み付けた断面から角の下の隙間を測ります。

> 機体全体を四方向から比較します。面が折れる線、別部品が始まる線、平面上の塗装を見分け、断面で組み付けを確認してください。

**複数方向から復元**　[機体と部品を一周撮影](vision-turntable.md)し、編集可能な筐体を復元できます。上面のくぼみは追加の5方向から調べます。OpenCV で輪郭のずれを、libigl で四角面のねじれを調べられます。

**4面図に合わせる**　[複数の部品を Ceres で連動させ](vision-alignment.md)、全方向に共通の立体を調整します。書き出したモデルを輪郭や目印と照合し、接触判定が変わった組も確認できます。

**深度から立体化**　[縦横の断面を確認](depth-planes.md)し、面の内側の点から傾きと共有頂点を計算します。ブラウザで立体を回して確かめ、編集用の四角面を保ったまま一枚の閉じた外板として書き出します。

**面認識の実験**　自分で撮影したモデルから [面の境界を学習](vision-study.md) できます。設計や照明を変え、塗装だけの平面で誤分割を確認し、[日英の研究記録](vision-record.md) を手元で作れます。[Colab 用のノートブック](../../vision/surface-lab.ipynb) も用意しています。

リポジトリのルートから [POSIX スクリプト](../../.agents/skill.sh)で日本語の手順を読み、原画の線を測れます。計測には [Python の依存パッケージ](../../requirements.txt)を使います。

```sh
sh .agents/skill.sh ja
sh .agents/skill.sh trace
```

人型機体は参照画像として掲載しています。次の作業灯では編集可能なレシピを使い、組み立てから書き出しまで試せます。

| 造形 | 測定 | 出力 |
|---|---|---|
| 非対称の断面をつないだ装甲に、回転体、曲げ管、軸穴、段差のない塗装を追加します。 | 保存した GLB から空洞、取り付け部の離れ、干渉を検出します。原画とも複数の方向から比較できます。 | オフラインの3D画面で確認し、UE向けの単一メッシュや可動部品とシーケンスに書き出せます。 |

C++20 で形状を生成・加工し、画像を描画します。Python が工程をつなぎ、立体の演算には Manifold を使います。Blender、クラウド上のAI、APIキーは不要です。写真一枚からの全自動復元には対応していません。

## 作業灯を作る

<div align="center">
  <img src="../lamp.png" alt="ForgeMesh で作った作業灯と、灯体・回転台・基台の分解表示" width="100%">
</div>

Windows x64、Visual Studio 2022 の **x64 Native Tools コマンドプロンプト**、RapidJSON 1.1、Python 3.12 を使います。プロジェクト直下で実行し、インクルードパスは `rapidjson/document.h` が入ったフォルダーに置き換えます。

```bat
set "RAPIDJSON_INCLUDE=path\to\include"
build.cmd
python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt
```

1回で組み立て、検査、3D表示、UE向けの固定・可動両形式の出力まで試すには、次のコマンドで作った `workshop/review.html` を開きます。

```bat
python project.py workshop --lamp --axes --language ja
```

### 工程を個別に実行する

[2軸の作業灯](../../lamp.py) を新しいフォルダーに生成します。各動作は両端と途中の23点で検査します。

```bat
python lamp.py demo
python assemble.py demo/lamp.json demo/assembly --checks demo/checks.json --steps 24 --strict
python present.py demo/assembly/model.glb demo/review.html --checks demo/checks.json --steps 24 --axes --language ja
```

**`demo/review.html`** を開いて、オレンジの灯体をクリックします。正負の角度ボタンで首振りを試し、次に回転台を単独表示して軸穴を確認します。**Focus** を選んでスライダーを動かすと、下に傾けたときのすき間を mm で確認できます。

![作業灯の組み立て、分解、首振り、背面](../lamp-views.png)

| 出力 | 確認する内容 |
|---|---|
| `demo/lamp.json` と `demo/checks.json` | 編集対象の断面、支点、すき間の制約、姿勢 |
| `demo/assembly/model.glb` | それぞれ原点を持つ3つの剛体 |
| `demo/assembly/report.json` | 面のつながり、取り付け部、動作の検査結果 |
| `demo/assembly/pose_Focus.glb` | 下に向けた状態の静的メッシュ |
| `demo/assembly/preview.png` | 基準姿勢のCPU描画 |

必須検査に失敗すると `assemble.py` は原因をJSONで返し、指定した出力フォルダーを残しません。再試行は別の出力先にします。測定点の間だけで起こる接触は、別途 [部品間の追加検査](mechanics.md#姿勢と姿勢の間を確認する) で調べられます。

## 原画の線と面を読む

![同じ外板を照明を変えて描いた2枚と、折れ角を測った断面図](../folds.png)

[作例の外板](parts.md)を作り、光を回して両側の山と中央の谷をたどります。原画の切り出し位置を残して、取り付けた状態で一枚ずつ照合できます。二つの関節を同時に動かす検査も用意しています。

## 材質を変えて動かす

![作業灯の塗装と青銅仕上げ、動作中の一場面](../finishes.png)

```bat
python lamp_study.py study --language ja
```

**`study/finish.html`** で作業灯の部品をクリックし、鋼のヘアライン、鋳肌、青銅の擦れなどを試せます。設定を保存して次のビルドに再利用したり、テクスチャ付き GLB を保存したりできます。

**`study/swing/review.html`** で2秒間の旋回を再生します。接地図には重心、推定圧力中心、基台のずれが表示されます。UE 向けの可動モデルには検査した各時点のキーが入ります。

## 目的別のガイド

- [装甲と材質](finishes.md)で曲面に溝を彫り、法線と金属の反射を調整します。
- [重心と動作](contact.md)で連動するカバーや、接地中の足のずれを確認します。
- [機械の造形](mechanics.md)で関節、伸縮リンク、足裏の接地を設定します。
- [原画との照合](guide.md)で原画と投影図をドラッグして比較し、はみ出した部品を特定します。
- [組み付けの検査](joints.md)で差し込み経路と面の距離を調べます。
- [断面の実例](inspection.md)でめり込み、密閉空洞、取付部の浮きを見分けます。
- [UE連携](unreal.md)で静的メッシュや可動アクター、レベルシーケンスを作ります。
- [設計とテスト](design.md)で制限や確認項目を調べます。

確認用HTMLには形状が埋め込まれます。非公開の設計は入力資料と生成物の両方を公開先の外で管理してください。

[資料一覧](index.md)　·　[依存ライブラリの表示](../../NOTICE.txt)
