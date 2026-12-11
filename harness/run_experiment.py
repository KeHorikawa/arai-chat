"""辞書・プロンプト評価ハーネス

harness/config.toml に定義した「アーム（プロンプト×辞書の組み合わせ）」を
同じフレーズ集に対して実行し、各アームの出力（段落）と消費トークン（表）を比較する。

使い方（リポジトリ直下で）:
    python harness/run_experiment.py              # 実行（APIの料金がかかる）
    python harness/run_experiment.py --dry-run    # APIを呼ばず、組み立てたプロンプトを表示
    python harness/run_experiment.py --config harness/other.toml

旧リポジトリ streamlit_arai-chat の experiment/prompt_dict_lab から移植した。主な変更:
- モデル名と推論の強さは dialect/settings.toml から読む（config には書かない）
- APIキーは環境変数 OPENAI_API_KEY、無ければリポジトリ直下の .env.local から読む
- プロンプトの組み立ては「テンプレート末尾の空白を除き、{dict_content} を文字列として置き換える」だけ
  （Phase 1 の TypeScript 側も同じ規則にする）
- config 内のパスはリポジトリ直下基準
- 結果に実行時のコミットを記録する
"""

import argparse
import os
import subprocess
import sys
import tomllib
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
HARNESS_DIR = REPO_DIR / "harness"
SETTINGS_PATH = REPO_DIR / "dialect" / "settings.toml"
ENV_LOCAL_PATH = REPO_DIR / ".env.local"
PLACEHOLDER = "{dict_content}"


# ── 設定・入力の読み込み ─────────────────────────────────────────────────


def resolve(rel_path: str) -> Path:
    """config 内の相対パスをリポジトリ直下基準で解決する。"""
    return (REPO_DIR / rel_path).resolve()


def load_toml(path: Path) -> dict:
    if not path.exists():
        sys.exit(f"エラー: 設定ファイルが見つかりません: {path.relative_to(REPO_DIR)}")
    with open(path, "rb") as f:
        return tomllib.load(f)


def read_env_local(name: str) -> str | None:
    """.env.local から KEY=VALUE を1つ読む（依存を増やさないための最小実装）。"""
    if not ENV_LOCAL_PATH.exists():
        return None
    for line in ENV_LOCAL_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip().removeprefix("export ").strip() == name:
            return value.strip().strip("'\"") or None
    return None


def load_api_key() -> str:
    api_key = os.environ.get("OPENAI_API_KEY") or read_env_local("OPENAI_API_KEY")
    if not api_key:
        sys.exit(
            "エラー: OPENAI_API_KEY が見つかりません。"
            "環境変数で渡すか、リポジトリ直下の .env.local に書いてください（.env.example 参照）。"
        )
    return api_key


def load_phrases(path: Path) -> list[str]:
    phrases = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        phrases.append(line[2:] if line.startswith("- ") else line)
    return phrases


# ── プロンプトの組み立て（アプリと同じ規則） ─────────────────────────────


def build_instructions(prompt_template: str, dict_content: str) -> str:
    """テンプレート末尾の空白・改行を除き、{dict_content} を辞書の全文で置き換える。

    .format() は使わない（プロンプトに波かっこが入ると壊れ、TS 側とずれるため）。
    辞書の中身は加工せずにそのまま差し込む。
    """
    return prompt_template.rstrip().replace(PLACEHOLDER, dict_content)


def load_instructions(arm: dict) -> str:
    template = resolve(arm["prompt"]).read_text(encoding="utf-8")
    dict_content = resolve(arm["dict"]).read_text(encoding="utf-8") if arm.get("dict") else ""
    if arm.get("dict") and PLACEHOLDER not in template:
        sys.exit(f"エラー: アーム {arm['name']} のプロンプトに {PLACEHOLDER} がありません。")
    return build_instructions(template, dict_content)


# ── 実行時のコミットの記録 ───────────────────────────────────────────────


def git_state(paths: list[str]) -> str:
    """実行時の HEAD と、評価に使ったファイルが未コミットかどうかを返す。"""
    try:
        head = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=REPO_DIR, capture_output=True, text=True, check=True,
        ).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "（コミット無し）"
    dirty = subprocess.run(
        ["git", "status", "--porcelain", "--", *paths],
        cwd=REPO_DIR, capture_output=True, text=True,
    ).stdout.strip()
    return f"`{head}`" + ("（評価に使ったファイルに未コミットの変更あり）" if dirty else "")


# ── API 実行 ────────────────────────────────────────────────────────────


def run_arm(client, model, reasoning_effort, arm, phrases, max_output_tokens):
    instructions = load_instructions(arm)
    extra = {"reasoning": {"effort": reasoning_effort}} if reasoning_effort else {}
    results = []
    for i, phrase in enumerate(phrases, 1):
        response = client.responses.create(
            model=model,
            instructions=instructions,
            input=phrase,
            max_output_tokens=max_output_tokens,
            **extra,
        )
        r = {
            "phrase": phrase,
            "output": response.output_text.strip(),
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
            "total_tokens": response.usage.total_tokens,
            "cached_tokens": response.usage.input_tokens_details.cached_tokens,
        }
        results.append(r)
        print(
            f"[{arm['name']}] {i}/{len(phrases)} "
            f"入力:{r['input_tokens']}(キャッシュ:{r['cached_tokens']}) 出力:{r['output_tokens']}"
        )
        print(f"  Q: {phrase}")
        print(f"  A: {r['output']}")
    return results


# ── 結果の書き出し ──────────────────────────────────────────────────────


def totals(results):
    t_in = sum(r["input_tokens"] for r in results)
    t_out = sum(r["output_tokens"] for r in results)
    t_total = sum(r["total_tokens"] for r in results)
    t_cached = sum(r["cached_tokens"] for r in results)
    return t_in, t_out, t_total, t_cached


def format_qualitative(arm_names, all_results, phrases):
    """フレーズごとに各アームの出力を段落で並べた定性比較。

    チャット回答は改行や箇条書きを含むため、表ではなく見出し＋段落で書く。
    """
    lines = []
    for i, phrase in enumerate(phrases):
        lines.append(f"#### {i + 1}. {phrase}")
        lines.append("")
        for name, results in zip(arm_names, all_results):
            lines.append(f"**{name}**")
            lines.append("")
            lines.append(results[i]["output"])
            lines.append("")
        lines.append("---")
        lines.append("")
    return "\n".join(lines)


def format_arm_token_table(arm_name, results):
    lines = [f"#### {arm_name}", ""]
    lines.append("| # | 入力Tok | キャッシュ | 出力Tok | 合計Tok |")
    lines.append("|---|---------|-----------|---------|---------|")
    for i, r in enumerate(results, 1):
        lines.append(
            f"| {i} | {r['input_tokens']} | {r['cached_tokens']} | {r['output_tokens']} | {r['total_tokens']} |"
        )
    t_in, t_out, t_total, t_cached = totals(results)
    lines.append(f"| **合計** | {t_in:,} | {t_cached:,} | {t_out:,} | {t_total:,} |")
    lines.append("")
    return "\n".join(lines)


def format_token_summary(arm_names, all_results):
    lines = ["### アーム合計", ""]
    lines.append("| アーム | 入力Tok | キャッシュ | キャッシュ率 | 出力Tok | 合計Tok |")
    lines.append("|--------|---------|-----------|------------|---------|---------|")
    for name, results in zip(arm_names, all_results):
        t_in, t_out, t_total, t_cached = totals(results)
        rate = t_cached / t_in * 100 if t_in else 0
        lines.append(f"| {name} | {t_in:,} | {t_cached:,} | {rate:.1f}% | {t_out:,} | {t_total:,} |")
    lines.append("")
    return "\n".join(lines)


def resolve_result_file(title: str) -> Path:
    results_dir = HARNESS_DIR / "results"
    results_dir.mkdir(exist_ok=True)
    slug = title.replace(" ", "_")
    n = 1
    while True:
        path = results_dir / f"{slug}_run{n}.md"
        if not path.exists() or not path.read_text(encoding="utf-8").strip():
            return path
        n += 1


# ── main ────────────────────────────────────────────────────────────────


def main():
    parser = argparse.ArgumentParser(description="辞書・プロンプト評価ハーネス")
    parser.add_argument("--config", default="harness/config.toml", help="設定ファイル（リポジトリ直下基準）")
    parser.add_argument("--dry-run", action="store_true", help="APIを呼ばず、組み立てたプロンプトを表示して終わる")
    args = parser.parse_args()

    settings = load_toml(SETTINGS_PATH)
    config = load_toml(resolve(args.config))
    if "model" in config:
        sys.exit("エラー: config にモデル名を書かないでください。モデル名は dialect/settings.toml だけに置きます。")

    model = settings["model"]
    reasoning_effort = settings.get("reasoning_effort")  # 無ければモデルの既定値
    title = config.get("title", "experiment")
    max_output_tokens = config.get("max_output_tokens", 300)
    arms = config.get("arms", [])
    if not arms:
        sys.exit("エラー: config に [[arms]] が定義されていません。")

    phrases = load_phrases(resolve(config["phrases"]))
    print(f"実験: {title}")
    print(f"モデル: {model}（推論: {reasoning_effort or '既定'}） / フレーズ数: {len(phrases)} / アーム数: {len(arms)}\n")

    if args.dry_run:
        for arm in arms:
            instructions = load_instructions(arm)
            print(f"=== アーム: {arm['name']}（{len(instructions)}文字） ===")
            print(instructions)
            print()
        print("（dry-run のため API は呼んでいません）")
        return

    from openai import OpenAI  # dry-run では不要なので、ここで読み込む

    client = OpenAI(api_key=load_api_key())

    used_paths = ["dialect", args.config, config["phrases"]]
    commit = git_state(used_paths)

    arm_names = [a["name"] for a in arms]
    all_results = []
    for arm in arms:
        print(f"=== アーム実行中: {arm['name']} ===")
        all_results.append(run_arm(client, model, reasoning_effort, arm, phrases, max_output_tokens))
        print()

    output = [f"# 実験結果: {title}", ""]
    output.append("## 設定")
    output.append("")
    output.append(f"- 実行時のコミット: {commit}")
    output.append(f"- モデル: `{model}`、推論: `{reasoning_effort or '既定'}`（dialect/settings.toml）")
    output.append(f"- 出力上限: {max_output_tokens}（{args.config}）")
    output.append(f"- フレーズ: `{config['phrases']}`（{len(phrases)}件）")
    for arm in arms:
        output.append(f"- アーム `{arm['name']}`: prompt=`{arm['prompt']}` / dict=`{arm.get('dict', '—')}`")
    output.append("")
    output.append("## 出力比較（定性評価）")
    output.append("")
    output.append(format_qualitative(arm_names, all_results, phrases))
    output.append("## トークン比較")
    output.append("")
    output.append(format_token_summary(arm_names, all_results))
    output.append("### フレーズ別トークン内訳")
    output.append("")
    for name, results in zip(arm_names, all_results):
        output.append(format_arm_token_table(name, results))

    result_file = resolve_result_file(title)
    result_file.write_text("\n".join(output), encoding="utf-8")
    print(f"結果を保存しました: {result_file.relative_to(REPO_DIR)}")


if __name__ == "__main__":
    main()
