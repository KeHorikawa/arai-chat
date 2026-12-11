# arai-chat — 妙高市 方言チャットボット

新潟県妙高市（旧新井市）の方言「妙高弁」で、地元のおばあちゃんと話せるチャットボットです。
標準語を妙高弁に直す「翻訳モード」もあります。

いま公開中の版は Streamlit で動いています（旧リポジトリ [streamlit_arai-chat](https://github.com/KeHorikawa/streamlit_arai-chat)）。
このリポジトリは、それを **Next.js＋Vercel** へ移すための新しい本体です。
旧リポジトリは過去の実装記録として、そのまま残します。

## いまの状態

Phase 0（方言エンジンの切り出し）。アプリのコードはまだありません。進み具合は計画の冒頭「現在地」を見てください。

## 構成

| 場所 | 中身 |
|---|---|
| [`dialect/`](dialect/) | **方言エンジンの唯一の正**：辞書・会話プロンプト・翻訳プロンプト・設定。アプリもハーネスもここを読む |
| [`harness/`](harness/) | 辞書とプロンプトの評価装置（Python）。使い方は [harness/README.md](harness/README.md) |
| [`docs/streamlit-spec.md`](docs/streamlit-spec.md) | 現行 Streamlit 版の仕様の棚卸し |
| [`plans/`](plans/) | 移行計画（計画の正） |
| [`Documents/worklog/`](Documents/worklog/) | 実装ログ |
| `app/` | Next.js（Phase 1 で作る） |

## APIキーについて

キーは `.env.local` に置きます（`.env.example` を参照。`.gitignore` で除外済み）。**キーはコミットしないでください。**
