"""Command line.

  localllm setup               download the two models and check their sha256 (~/.llm-local/models)
  localllm "question"          answer once (the pipeline is chosen automatically)
  localllm --mode math "..."   choose the pipeline: math, logic, choice or chat
  localllm                     interactive mode
  localllm stop                stop the servers this command started
  localllm status              show whether the servers are running

Environment variables
  LOCALLLM_HOME          default ~/.llm-local (models/ and run/ live here)
  LOCALLLM_SERVER_BIN    path to llama-server (default: found on PATH)
"""
import sys

from . import chat, config, models, server, solvers

MODES = ("auto", "math", "logic", "choice", "chat")


def main(argv):
    if not argv:
        return chat.repl()
    if argv[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return None
    if argv[0] == "setup":
        return models.setup()
    if argv[0] == "stop":
        for role in config.MODELS:
            server.stop(role)
        print("止めた。")
        return None
    if argv[0] == "status":
        for role, m in config.MODELS.items():
            state = "起動中" if server.healthy(m["port"]) else "停止"
            print(f"{role:5s} {m['file']:28s} port {m['port']}: {state}")
        return None
    mode = "auto"
    if argv[0] == "--mode":
        if len(argv) < 3 or argv[1] not in MODES:
            sys.exit(f"--mode は {', '.join(MODES)} のどれかと質問を続けて書く。")
        mode, argv = argv[1], argv[2:]
    return solvers.answer(" ".join(argv), mode)


def run():
    main(sys.argv[1:])


if __name__ == "__main__":
    run()
