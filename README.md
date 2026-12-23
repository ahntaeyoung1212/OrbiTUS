# OrbiTUS

<img src="packaging/icon.png" width="128" alt="OrbiTUS icon">

English | [日本語](#日本語)

OrbiTUS is a free educational app for quantum-chemistry calculations with buttons only: no command line and no programming.
You load a molecule or a crystal, look at it in 3D, and calculate energy levels and orbitals, optimized structures, vibrations and spectra, excited states, reaction paths, band structures and more.
The calculations run on your own computer with [PySCF](https://pyscf.org/) and [CrystOD](https://pypi.org/project/CrystOD/).

It is made for the course "Computational Materials Science" (Department of Materials Science and Technology, Faculty of Advanced Engineering, Tokyo University of Science).

## Download

Get the installer from the [Releases](https://github.com/ahntaeyoung1212/OrbiTUS/releases/latest) page. You do not need to install Python or PySCF.

| OS | English edition | Standard edition (starts in Japanese) | Requirements |
|---|---|---|---|
| macOS | `OrbiTUS-0.3.0-en-macOS-arm64.dmg` | `OrbiTUS-0.3.0-macOS-arm64.dmg` | Mac with Apple silicon (M1 or later), macOS 12.3 or later |
| Windows | `OrbiTUS-0.3.0-en-Windows-x64-Setup.exe` | `OrbiTUS-0.3.0-Windows-x64-Setup.exe` | Windows 10 (version 1809 or later) or Windows 11, 64-bit |

Both editions contain both languages. You can switch the language in "Settings" at any time.

## Install and start

**macOS.** Open the `.dmg` file and drag OrbiTUS into the Applications folder. The app is not notarized by Apple, so the first start needs one extra step:
on macOS 15 or later, close the warning, open System Settings → Privacy & Security, and click "Open Anyway";
on macOS 12 to 14, hold down the control key, click the app, and choose "Open".

**Windows.** Double-click the `Setup.exe` file. The installer has no code signature, so the Windows protection screen appears: click "More info", check the file name, and click "Run anyway". Then start OrbiTUS from the Start menu.

**First calculation.** Choose a molecule from "Samples" (for example water) and press "① Calculate energy levels". Click a level in the diagram to see the shape of that molecular orbital.

## Learn more

- [Manual](docs/MANUAL.md): all features, the conventions behind the numbers, how the results were checked, the limits, and how to run from source and build the app.
- [HTTP API](docs/API.md) of the local server.

## License

MIT License ([LICENSE](LICENSE)). OrbiTUS uses PySCF, geomeTRIC, CrystOD, 3Dmol.js, pywebview, pymatgen, spglib, seekpath and phonopy; their licenses and the source of the D3(BJ) data are listed in the [manual](docs/MANUAL.md#license-and-acknowledgments).

---

# 日本語

[English](#orbitus) | 日本語

OrbiTUS は，量子化学計算をボタン操作だけで行える，無料の教育用アプリです．コマンドラインもプログラミングも要りません．
分子や結晶を読み込み，3D で見ながら，エネルギー準位と軌道，構造緩和，振動とスペクトル，励起状態，反応経路，バンド構造などを計算できます．
計算は，[PySCF](https://pyscf.org/) と [CrystOD](https://pypi.org/project/CrystOD/) を使って，自分のパソコンの中で行われます．

東京理科大学 先進工学部 マテリアル創成工学科の講義「マテリアル計算科学」のために作りました．

## ダウンロード

インストーラーは [Releases](https://github.com/ahntaeyoung1212/OrbiTUS/releases/latest) にあります．Python や PySCF を別に入れる必要はありません．

| OS | 標準版 (日本語で起動) | 英語版 | 必要な環境 |
|---|---|---|---|
| macOS | `OrbiTUS-0.3.0-macOS-arm64.dmg` | `OrbiTUS-0.3.0-en-macOS-arm64.dmg` | Apple シリコン (M1 以降) の Mac，macOS 12.3 以降 |
| Windows | `OrbiTUS-0.3.0-Windows-x64-Setup.exe` | `OrbiTUS-0.3.0-en-Windows-x64-Setup.exe` | Windows 10 (バージョン 1809 以降) または Windows 11，64 ビット |

どちらの版にも 2 つの言語が入っています．言語は「設定」でいつでも切り替えられます．

## インストールと起動

**macOS．** `.dmg` ファイルを開き，OrbiTUS を「アプリケーション」フォルダにドラッグします．Apple の公証を受けていないので，最初の起動だけ，ひと手間が要ります．
macOS 15 以降では，警告を閉じてから「システム設定」→「プライバシーとセキュリティ」を開き，「このまま開く」を押します．
macOS 12〜14 では，control キーを押しながらアプリをクリックし，メニューの「開く」を選びます．

**Windows．** `Setup.exe` ファイルをダブルクリックします．インストーラーにはコード署名がないので，Windows の保護の画面が出ます．「詳細情報」を押し，ファイル名を確かめてから，「実行」を押します．そのあと，スタートメニューから OrbiTUS を起動します．

**最初の計算．** 「サンプル分子」から分子 (たとえば水) を選び，「① エネルギー準位を計算」を押します．図の準位をクリックすると，その分子軌道の形が表示されます．

## 詳しい説明

- [マニュアル](docs/MANUAL.ja.md)：すべての機能，数値の定義と約束，結果の検証のまとめ，制限，ソースからの起動とビルドの方法．
- ローカルサーバーの [HTTP API](docs/API.md) (英語)．

## ライセンス

MIT License ([LICENSE](LICENSE))．OrbiTUS は，PySCF，geomeTRIC，CrystOD，3Dmol.js，pywebview，pymatgen，spglib，seekpath，phonopy を使っています．それぞれのライセンスと，D3(BJ) のデータの出どころは，[マニュアル](docs/MANUAL.ja.md#ライセンスと謝辞) に書いてあります．
