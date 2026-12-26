[English](../vision-study.md) · **日本語**

# 撮影から始める、再現できる面認識の比較実験

**問い**　機体の画像と背景を除いたマスクだけで、どこまでが同じ面かを判定できるか。形状が分かっているモデルを撮影し、学習・調整・最終評価を分けて確かめます。出力は内部境界の確率と領域番号です。この予測器には実寸の奥行きやリグを求める機能はありません。撮影条件が分かっている複数方向の画像があれば、方向別の境界予測を[筐体の復元](vision-turntable.md)に使えます。

[撮影形式](vision.md)　·　[ノートブック](../../vision/surface-lab.ipynb)　·　[研究記録のひな型](vision-record.md)　·　[手法と先行研究](vision-methods.md)

![親設計でデータを分け、学習と調整だけを任意でColabに渡す。設定を凍結してから評価し、手元で集計する。](../vision-lab.png)

[編集用のフロー図](../vision-lab.drawio)

## 1 · 自作データだけで全工程を通す

最初に [Windows 用のビルド](README.md) を済ませてください。以下はリポジトリ直下で Python 3.12 を使う例です。CPU で試せます。GPU での学習には [PyTorch の選択画面](https://pytorch.org/get-started/locally/) で構成に合うものを選んでください。

```console
python -m pip install -r requirements.txt
python -m pip install "scipy>=1.15,<2" "scikit-image>=0.25,<1" "torch>=2.6,<3"
python test_capture.py
python vision/test_coupons.py
python vision/test_harness.py
```

新しい出力名を指定します。この例では機体用の入力枠に多角形の試験片を入れて、全工程とファイル形式を確認します。更新は6回だけで、精度評価には使えません。

```console
python vision/coupons.py sample-flat --profile flat --sides 4 --seed 11 --views 4
python vision/coupons.py sample-fold --profile peak --sides 5 --seed 12 --views 4
python vision/coupons.py sample-source --profile cap --sides 6 --seed 13 --views 4
python vision/coupons.py sample-val --profile peak --sides 7 --seed 14 --views 4 --paint none
python vision/coupons.py sample-a --profile cap --sides 8 --seed 15 --views 4 --paint double
python vision/coupons.py sample-b --profile flat --sides 9 --seed 16 --views 4 --paint dashed
python vision/harness.py prepare comparison --scope smoke --metric covering --arms links-fixtures links-mix --seeds 17 42 --steps 6 --interval 3 --plates sample-flat/views.npz --fixtures sample-fold/views.npz --machines sample-source/views.npz --validation sample-val/views.npz --test sample-a/views.npz sample-b/views.npz
python vision/harness.py fit comparison --device cpu
python vision/harness.py score comparison
python vision/harness.py review comparison review
python vision/report.py review/scores.json second-review
```

**review/ja.md** と **review/README.md** を開きます。試験片6種類、画像24枚、乱数シード2個の小さな例です。両方の ZIP に日英の表と数値が入り、同じ環境で再出力した ZIP のハッシュは一致するはずです。外部への送信はありません。

## 2 · 実際の比較を計画する

[研究記録のひな型](vision-record.md) を学習前に埋めます。まず機体全体を用意します。同じ設計の部位、左右反転、視点、ポーズ、改訂版は同じ区分に置きます。関連する部品はいくつあっても、統計上は一つの親設計として扱います。利用権が確認できた素材に限ってください。

1. [撮影手順](vision.md) で親ごと、または部位ごとに画像を作ります。`--smooth` は色を4点で計算し、形状は画素中心で判定します。元 GLB のハッシュ、設計の系統、コマンド、単位と撮影条件を手元に記録します。
2. 上の例の入力を、板、治具、機体、検証用の設計、最終評価用の独立した設計2種以上に置き換えます。元が同じ GLB のノードは同じ親として扱います。同じ系統のモデルを書き出し直すとハッシュが変わり得ます。系統ごとに代表を一つ選ぶか、別途系統ごとに再集計してください。
3. 下の例では、各更新で治具枠の半分を機体画像に入れ替えます。初期設定は1実行につき1,200更新、100更新ごとの検証です。

```console
python vision/harness.py prepare study --arms links-fixtures links-mix --metric covering --seeds 17 42 73 --plates plates.npz --fixtures fixtures.npz --machines machines.npz --validation validation.npz --test design-a.npz design-b.npz design-c.npz
python vision/harness.py fit study
python vision/harness.py score study
python vision/harness.py review study review-copy
```

先頭の条件が比較の基準です。乱数シードと更新回数を揃えて比較します。`--metric` で主指標を指定します。方向別の境界を学ぶ方式では covering を選ぶと面積を重視して領域化も調整します。単体部品専用の検証画像があれば `--scope isolated --metric pq` で領域化を広く探索できます。この二つの拡張には links 系を使います。fit では `--device cpu` または `--device cuda` を指定できます。

**中断したとき**　fit は計画、ソース、学習データの一致を検査し、検証済みの実行を飛ばして、途中保存から再開します。最初の保存前に中断した場合は未完了の実行フォルダを研究ディレクトリの外に保全し、fit を再実行します。計画、選定、最終評価データが変わる場合は新しい研究として開始します。採点中の障害では、評価開始の記録を残し、原因を記載して同じ選定で再試行します。完了した結果は上書きできません。ハッシュは偶発的な変更の検知に使います。ファイルと履歴を同時に編集できる人の操作までは保証しません。

## 3 · Colab または手元のノートブックで1本ずつ学習する

[surface-lab.ipynb](../../vision/surface-lab.ipynb) を Jupyter で開くか、[Google Colab](https://colab.research.google.com/) に読み込み、新しいランタイムで上から順に実行します。CLI と同じ学習コードを展開します。PyTorch、NumPy、SciPy、scikit-image、Pillow が必要です。パッケージの自動導入、Drive の接続、事前学習済み重みの取得は行いません。

| MODE | 操作と出力 |
|---|---|
| `example` | 自動生成した配列で4更新する動作確認です。データの送信はありません。 |
| `local` | 作業フォルダに training.npz を置き、同じ場所に experiment.zip を保存します。実行ごとに新しい場所を使います。 |
| `upload` | 画面で求められたときに学習用ファイルを選びます。終了前に非公開の ZIP をダウンロードします。 |

**データの範囲**　training.npz には撮影画像、形状の教師データ、検証用の画像が入ります。外部への持ち出しが許可された場合だけ upload を使ってください。held-out.npz、モデル、原画、認証情報、ログは手元に置きます。自分が作った信頼できるチェックポイントだけを読み込んでください。

- ARM、SEED、STEPS、INTERVAL を計画に合わせます。EXPECTED_SHA256 には計画の training の値を入れます。上の機体用の例では COVERING、単体部品の探索では ISOLATED を有効にします。通常の直接結合では両方を無効にします。
- 1,200更新の途中で一度止めるなら INTERVAL を100、STOP を500にして、書き出しセルまで実行します。保存した後、新しいランタイムで RESUME を True、STOP を0にし、同じ学習ファイルと保存した latest.pt を渡します。local では両方を新しい作業フォルダに置きます。仮想マシンの終了で一時保存が消えることがあります。
- 完了した ZIP を fit の前に `python vision/harness.py receive study experiment.zip` で1本ずつ取り込みます。固定の3ファイルから学習設定と重みを検証します。ZIP 内のコードは実行しません。その後は fit で不足分の学習、手元での調整と固定を済ませ、score、review の順に進めます。
- ZIP を開けることを確認し、GPU の利用後はランタイムを解放します。共有するノートブックの出力は消します。資源と利用時間は変動します。[Colab 公式 FAQ](https://research.google.com/colaboratory/faq.html) と [ファイル操作の公式例](https://colab.research.google.com/notebooks/io.ipynb) も参照してください。

## 4 · 固定したモデルを使う

```console
python vision/infer.py study/models/links-mix-17 crop.png prediction
python vision/bundle.py calibrate study/training.npz ensemble study/links-mix-17 study/links-mix-42 study/links-mix-73 --covering
python vision/infer.py ensemble crop.png ensemble-prediction
```

透過画像ではアルファが正の領域を前景とします。不透明な画像では全面が前景です。縦横比を保ち、入力の縮尺を記録してください。`confidence.npy` に境界確率、`edges.png` に二値の境界、`regions.png` に背景0の16ビット領域番号が入ります。深度を見やすくする疑似色は判定に使いません。

複数モデルの予測確率を平均してから調整する方法と、個々のモデルを採点してスコアを平均する方法は結果が異なります。どちらで得た成績かを明記します。形状に反映する前に、機体全体、複数の部位、広い平面、細い縁、未知の設計で見比べます。
