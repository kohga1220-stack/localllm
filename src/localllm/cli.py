"""Command line.

  localllm setup               download the two models and check their sha256 (~/.llm-local/models)
  localllm "question"          answer once (the pipeline is chosen automatically)
  localllm --mode math "..."   choose the pipeline: math, logic, choice or chat
  localllm                     interactive mode
  localllm stop                stop the servers this command started
  localllm status              show whether the servers are running
  localllm --neutrino2 ...     the same commands with Neutrino-2 instead of the two GGUF models

Environment variables
  LOCALLLM_HOME          default ~/.llm-local (models/ and run/ live here)
  LOCALLLM_SERVER_BIN    path to llama-server (default: found on PATH)
  LOCALLLM_BACKEND       llama (default) or neutrino2 (the same as --neutrino2)
"""
import sys

from . import chat, config, models, neutrino2, server, solvers

MODES = ("auto", "math", "logic", "choice", "chat")


def main(argv):
    if argv[:1] == ["--neutrino2"]:
        config.BACKEND, argv = "neutrino2", argv[1:]
    if config.BACKEND not in ("llama", "neutrino2"):
        sys.exit("LOCALLLM_BACKEND は llama か neutrino2。")
    if not argv:
        return chat.repl()
    if argv[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        return None
    if argv[0] == "setup":
        return (neutrino2 if config.BACKEND == "neutrino2" else models).setup()
    if argv[0] == "stop":
        for role in config.MODELS:
            server.stop(role)
        neutrino2.stop()
        print("止めた。")
        return None
    if argv[0] == "status":
        for role, m in config.MODELS.items():
            state = "起動中" if server.healthy(m["port"]) else "停止"
            print(f"{role:5s} {m['file']:28s} port {m['port']}: {state}")
        state = "起動中" if neutrino2.healthy() else "停止"
        print(f"n2    {neutrino2.FILES[0]['file']:28s} port {neutrino2.PORT}: {state}")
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
