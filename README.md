# localllm

16GB のメモリしかない Mac で、日本語・算数・論理・コードをターミナルから聞くための小さなローカル LLM 構成です。
2つの GGUF モデル（合計 5.68 GB）を [llama.cpp](https://github.com/ggml-org/llama.cpp) の `llama-server` で動かし、
質問の種類ごとに決まった手順で答えます。モデルとデータはこのリポジトリに含めず、`localllm setup` でダウンロードします。

*English summary: a terminal assistant for a 16 GB Apple Silicon Mac. It routes each question to a fixed pipeline
(arithmetic, ordering logic, Japanese multiple choice, free chat) built on LFM2-8B-A1B (Q4_K_M) and Qwen3.5-0.8B (Q6_K)
served by llama.cpp. The numbers below were measured on a Mac mini M4 16 GB; no comparison with other assistants is claimed.*

## 必要なもの

- Apple Silicon の Mac（測定は Mac mini M4、メモリ 16GB）
- `llama-server`（llama.cpp。測定に使ったのは Homebrew の build 12977、commit 1579b0254）
- Python 3.10 以上（標準ライブラリだけで動きます）
- `curl`、ディスクの空き 6GB 程度

## 使い方

```sh
brew install llama.cpp
git clone <this repository> && cd localllm
python3 -m pip install .         # localllm コマンドが入る（入れずに python3 -m localllm でも動く: PYTHONPATH=src）
localllm setup                   # モデル2つを ~/.llm-local/models に取得し、sha256 を確かめる
localllm "りんごが3個あり、5個もらった。全部でいくつ？"
localllm                         # 対話モード
localllm stop                    # 立てたサーバーを止める
```

対話モードのコマンド: `/math` `/logic` `/choice` `/chat`（種類を指定）、`/auto`（自動に戻す）、`/mem`（覚えている会話の量）、
`/reset`（会話を消す）、`/quit`。1回だけ聞くときの種類の指定は `localllm --mode logic "..."`。

環境変数: `LOCALLLM_HOME`（既定 `~/.llm-local`）、`LOCALLLM_SERVER_BIN`（`llama-server` の場所。既定は PATH から探す）。

## しくみ

| 種類 | 手順 | 使うモデル |
|---|---|---|
| 算数 | 主モデルが段階的に解き、最後の `Answer: <数>` を読む（temperature 0、最大 768 トークン） | 主モデル |
| 論理（並べ方の問題） | **v4**: 主モデルに各文と選択肢を Python の比較式へ書き直させ、Python が並べ方を全通り調べる。条件を満たす並べ方が1通りで、正しい選択肢が1つのときだけ答える。決まらなければ **K2**: 思考役 → 主モデル（長い指示）→ 主モデル（短い指示）の順に、答えが出たところで止める | 主モデル、必要なときだけ思考役 |
| 日本語の選択問題 | 選択肢を `(A) ...` の形に直し、記号1つだけを答えさせる（最大 32 トークン） | 主モデル |
| そのほか（雑談・文章・コード） | 普通の対話。temperature 0.3、最大 1024 トークン、システムプロンプトなし。会話は主モデルのトークン数で 7040 まで覚え、超えたら古い往復から忘れる | 主モデル |

- 主モデル: [LiquidAI/LFM2-8B-A1B](https://huggingface.co/LiquidAI/LFM2-8B-A1B) の Q4_K_M（5.045 GB）
- 思考役: [Qwen/Qwen3.5-0.8B](https://huggingface.co/Qwen/Qwen3.5-0.8B) の Q6_K（0.639 GB、[unsloth の GGUF](https://huggingface.co/unsloth/Qwen3.5-0.8B-GGUF)）
- 思考役は論理で K2 に進んだときだけ立て、答えたら止めます。
- v4 が式を評価する前に、`ast` で `pos["..."]`・`n`・整数・比較・`and/or/not`・`+ -`・`abs()` 以外を拒否します。モデルが書いた任意のコードは実行しません。
- v4 が使えるのは、BIG-Bench Hard の logical_deduction と同じ形（文のあとに `Options:` の行、続けて `(A) ...`）の問題だけです。ほかの形では K2 が答えます。
- 振り分けの規則そのものは測定していません。間違えたときは種類を指定してください。

## 測定結果

Mac mini M4 16GB で測った値だけを載せます。どれも1回だけ測ったもので、ほかのアシスタントとの比較はしていません。

| 種類 | 問題 | 結果（95% 信頼区間） | 応答時間 |
|---|---|---|---|
| 算数 | GSM8K test から無作為に 300 問 | 262/300 = 87.3%（83.1–90.6） | 中央値 2.0 秒、p95 4.7 秒 |
| 日本語の選択問題 | JCommonsenseQA v1.1 valid から無作為に 300 問 | 263/300 = 87.7%（83.5–90.9） | 中央値 0.25 秒 |
| 論理 | BIG-Bench Hard logical_deduction 200 問（3・5・7 個がそれぞれ 27・62・111 問） | v4＋K2 151/200 = 75.5%（69.1–80.9）、K2 だけでは 128/200 = 64.0%（57.1–70.3） | 中央値 7.4 秒、p95 77.7 秒 |
| コード | HumanEval+ 164 問 | 114/164 = 69.5%（62.1–76.0） | 中央値 2.3 秒、p95 4.8 秒 |
| コード（日本語） | JHumanEval 164 問 | 109/164 = 66.5%（58.9–73.2） | 中央値 2.2 秒、p95 5.2 秒 |
| 文章 | ELYZA-tasks-100 のうち 50 問 | 平均 3.08 / 5（後述のとおり LLM による採点） | 中央値 2.3 秒、p95 7.3 秒 |

測定の条件と注意
- 論理は、v4＋K2 と K2 だけを同じ 200 問で比べ、v4＋K2 が 30 問で勝ち 7 問で負けた（McNemar 正確検定 p = 0.0002）。
- コードは pass@1（1問1回、seed 0、temperature 0.3、上のチャットの設定のまま）。生成されたコードは macOS の `sandbox-exec` で、ネットワークと一時フォルダ以外への書き込みを止めて実行した。
- 文章は、各問の採点基準（eval_aspect）に沿って Claude（Anthropic の LLM）が回答を伏せた状態で 5 段階で採点した。人による採点ではない。
  15 問を採点し直すと 13 問が同点、残り 2 問も 1 点差だった。
- 算数・日本語の選択問題・論理は `-c 4096`、`--cache-ram` なしの設定で測った。今の設定（`-c 8192`、主モデル `--cache-ram 512`、
  思考役 `--cache-ram 0`）では、別の 150 問（算数 100・日本語の選択 50）の答えが測定時とすべて一致し、論理の 200 問のうち 20 問を
  解き直した答えも測定時とすべて一致した。コードと文章は今の設定で測った。
- 速さ: 主モデルの生成速度の中央値は、測定のたびに約 84〜90 トークン/秒だった。ただし、論理 200 問を続けて解いた終わりに
  73.8 トークン/秒まで落ちたことがある。同じ問題を同じ順で解き直すと再現せず、原因は分かっていない。
- メモリ: 論理で2つとも立てても、モデルのファイルは合計 5.68 GB。`--cache-ram` を入れてから、論理 138 問を続けて解いたときの swap は約 0.9 GB だった。
- ベンチマークのスクリプトとデータは、このリポジトリに含めていない。

## テスト

モデルを使わずに、偽のサーバーで手順を確かめます。

```sh
PYTHONPATH=src:tests python3 -m unittest discover -s tests
```

## ライセンス

- このリポジトリのコード: [MIT License](LICENSE)
- モデルはこのリポジトリに含めず、`localllm setup` が Hugging Face から取得します。モデルにはそれぞれのライセンスが適用されます。
  - LFM2-8B-A1B: [LFM Open License v1.0](https://huggingface.co/LiquidAI/LFM2-8B-A1B/blob/main/LICENSE)。
    年間売上 1,000 万米ドル以上の組織による商用利用は許諾されていません。条件は原文を確認してください。
  - Qwen3.5-0.8B: [Apache License 2.0](https://huggingface.co/Qwen/Qwen3.5-0.8B/blob/main/LICENSE)
- 論理の例題（few-shot）は、このプロジェクトで書いたもので、BIG-Bench / BBH の問題ではありません。
