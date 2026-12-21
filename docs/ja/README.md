[English](../../README.md) · **日本語**

<div align="center">

# ForgeMesh

**形をつくる。輪郭で測る。部品を直す。**

`C++20`　·　`Python`　·　`Windows x64`　·　`glTF 2.0`

[はじめる](#quick-start)　 /　 [操作ガイド](guide.md)　 /　 [設計と検証](design.md)

<img src="../pipeline.png" width="880" alt="入力、造形、輪郭の測定、出力の流れ">

</div>

ForgeMesh は、AIエージェントと人が JSON を介してメカの形状を調整するローカルツールです。断面から装甲を起こし、既存の静的 GLB を部品名で編集できます。正投影の原画から作ったマスクがあれば、形がはみ出す場所と足りない場所を色分けし、次に調整する部品を絞れます。

<table>
<tr>
<td width="54%"><img src="../probe.png" alt="付属サンプルを再読込した斜め、正面、側面、上面の4方向プレビュー"></td>
<td>

### PROBE / 01

付属の [設計データ](../../probe.json) から生成した静的モデル。

| 指標 | 値 |
|---|---:|
| 部品数 | 18 |
| 材質 | 4 |
| 三角形 | 4,608 |
| 高さ | 66 cm |

青いセンサーの形を変えるには、`sensor` の `rings` を変更して再生成します。

</td>
</tr>
</table>

## Quick start

Visual Studio の **x64 Native Tools Command Prompt** で、RapidJSON 1.1 のヘッダーを指定します。プレビューと既存モデルの編集には Python 3.12、NumPy、Pillow を使います。

```bat
set "RAPIDJSON_INCLUDE=path\to\include"
build.cmd
python -m pip install numpy pillow
forge.exe probe.json probe.glb
python preview.py probe.glb
```

生成した `probe.glb` を Unreal Engine のコンテンツブラウザへインポートできます。生成にエディタの起動や AI サービスの認証は不要です。

## Tools

| 目的 | コマンド |
|---|---|
| 断面定義を検査 | `forge.exe probe.json` |
| 部品名と範囲を取得 | `python mesh.py probe.glb` |
| 名前を指定して変形 | `python mesh.py probe.glb edits.json result.glb` |
| 原画と比較 | `python compare.py result.glb views.json diff.png` |
| 幅と奥行きを推定 | `python fit.py result.glb views.json fitted.glb` |

[取付部と可動域の検査](joints.md) では、ヒンジとスライドの指定姿勢で表面間の隙間を測れます。

**対応範囲**　静的な三角形メッシュが対象です。輪郭評価にはカメラの向き、縮尺、基準点、二値マスクを指定します。リグ、アニメーション、写真からの自動復元には対応していません。

[ドキュメント一覧](index.md)　·　[依存ライブラリの表示](../../NOTICE.txt)
