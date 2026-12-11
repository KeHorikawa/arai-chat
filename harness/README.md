# harness — 辞書・プロンプト評価ハーネス

方言辞書（`dialect/dict.txt`）とプロンプトの改訂案を、**同じ問いかけに対する返答を並べて**比べる道具です。
アプリと同じ `dialect/` を読むので、評価したものがそのまま本番に入ります。

旧リポジトリ `streamlit_arai-chat` の `experiment/prompt_dict_lab` から、必要な部品だけを移植しました。

## 準備

```bash
# リポジトリ直下で
uv venv .venv --python 3.11          # または python3 -m venv .venv
uv pip install --python .venv/bin/python -r harness/requirements.txt

cp .env.example .env.local           # OPENAI_API_KEY= のあとにハーネス用のキーを書く
```

- APIキーは、環境変数 `OPENAI_API_KEY` を先に見て、無ければリポジトリ直下の `.env.local` から読みます。
- `.env.local` は `.gitignore` で除外されています。**キーは絶対にコミットしないでください。**
- ハーネス用のキーは、本番とは別の OpenAI プロジェクトで作ります（計画「決めたことと理由」参照）。

## 実行

```bash
.venv/bin/python harness/run_experiment.py --dry-run   # APIを呼ばず、組み立てたプロンプトを表示（無料）
.venv/bin/python harness/run_experiment.py             # 実行（APIの料金がかかる）
```

結果は `harness/results/<title>_run<n>.md` に保存されます。同じ title で実行すると run 番号が増え、上書きはしません。
中身は、①問いかけごとの返答の並び ②トークン数の比較 ③実行時のコミット です。

## ファイルの役割

| ファイル | 役割 |
|---|---|
| `dialect/settings.toml` | **モデル名**とアプリが使う値。ハーネスはここからモデル名を読む |
| `harness/config.toml` | 評価のためだけの値：title、出力上限（300）、問いかけ、アーム |
| `harness/phrases/` | 評価に使う問いかけ（1行1つ。`#` と空行は無視） |
| `harness/candidates/` | 改訂案を試すあいだだけ置く場所。ふだんは空 |
| `harness/results/` | 実行結果。採用・不採用にかかわらず残す |

**アーム**は「プロンプト1つ × 辞書1つ」の組み合わせです。アームが1つなら基準の記録、2つなら比較になります。

## プロンプトの組み立て規則

**テンプレートの末尾の空白・改行を取り除き、`{dict_content}` を辞書の全文で置き換える。それだけです。**

- Python の `.format()` は使いません。プロンプトに波かっこが入ると壊れ、アプリ（TypeScript）側とずれるためです。
- アプリも同じ規則で組み立てます（Phase 1 で、両者が同じ文字列になることをテストで確かめます）。

## 辞書を改訂するときの手順

常に **「今の正」と「改訂案」の2つ** を比べます。

1. `dialect/dict.txt` をコピーして `harness/candidates/dict_next.txt` を作り、直す
   ```bash
   cp dialect/dict.txt harness/candidates/dict_next.txt
   ```
2. `harness/config.toml` の `title` を変え、アームを2つにして実行し、結果を読む
   ```toml
   title = "2027-01-15_dict_next"

   [[arms]]
   name = "current"
   prompt = "dialect/chat_prompt.txt"
   dict = "dialect/dict.txt"

   [[arms]]
   name = "candidate"
   prompt = "dialect/chat_prompt.txt"
   dict = "harness/candidates/dict_next.txt"
   ```
   返答には毎回ぶれがあるので、**2〜3回実行して**（run1〜run3）比べます。1回だけでは、ぶれと改善の区別がつきません。
3. 判断する
   - **採用**：候補で `dialect/dict.txt` を上書きして候補を消す。コミットの説明に結果ファイル名を書く
   - **不採用**：候補を消し、結果だけ残す
4. `config.toml` のアームを1つ（current）に戻す

プロンプトを改訂するときも同じ手順です（`harness/candidates/chat_prompt_next.txt` を作り、アームの `prompt` を差し替える）。

## 決まり

- **評価に使う問いかけ（phrases）は固定する。** 変えたら基準を取り直す（前の結果と比べられなくなるため）。
- **モデル名は `dialect/settings.toml` だけに置く。** `config.toml` に `model` を書くとエラーで止まります。
  モデルを変えたら返答も変わるので、基準を取り直す。
- 基準の結果にはタグ `dict-baseline` が付いています。当時の辞書は `git show dict-baseline:dialect/dict.txt` で取り出せます。

## いまの限界（計画で「いまはやらない」としたもの）

- 1回きりのやりとりしか評価しない（複数ターンの会話は評価しない）
- 翻訳モードの評価用の問いかけが無い
- 採点は人が読んで行う（自動採点はしない）
