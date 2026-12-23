"""Start Arbor's local agent and open it in your browser."""
import argparse
import shutil
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

from arbor.agent.llm import ModelError, Ollama
from arbor.agent.loop import Agent
from arbor.agent.server import make_server
from arbor.agent.tools import Toolbox


def ready(llm):
    """Make sure the engine is running and the model is downloaded."""
    if not llm.running():
        program = shutil.which("ollama")
        if not program:
            sys.exit("Arbor needs Ollama, a free program that runs AI models on your PC.\n"
                     "Install it from https://ollama.com/download, then start Arbor again.")
        print("Starting Ollama...")
        subprocess.Popen([program, "serve"], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            time.sleep(0.5)
            if llm.running():
                break
        else:
            sys.exit("Ollama did not start. Open the Ollama app, then start Arbor again.")
    if not llm.installed():
        print(f"Downloading {llm.model}. This is several GB and happens once.")
        for item in llm.pull():
            if item.get("total"):
                done, total = item.get("completed", 0), item["total"]
                print(f"\r{done / 1e9:6.2f} of {total / 1e9:.2f} GB", end="", flush=True)
        print("\nDownloaded.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="qwen3.5:9b", help="any Ollama model that supports tools")
    parser.add_argument("--folder", default=Path.home() / "Arbor-Workspace",
                        help="folder Arbor starts in")
    parser.add_argument("--context", type=int, default=16384,
                        help="tokens the model can hold at once; lower it if replies are slow")
    parser.add_argument("--port", type=int, default=7860)
    parser.add_argument("--ollama", default="http://127.0.0.1:11434")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    llm = Ollama(args.model, args.ollama, args.context)
    try:
        ready(llm)
    except ModelError as exc:
        sys.exit(f"\n{exc}")
    agent = Agent(llm, Toolbox(args.folder, Path.home() / ".arbor"))
    try:
        server = make_server(agent, args.port)
    except OSError:
        sys.exit(f"Port {args.port} is in use. Arbor may already be open; "
                 f"if not, try: python Arbor.py --port {args.port + 1}")
    address = f"http://127.0.0.1:{args.port}"
    print(f"Arbor is running at {address}\n"
          "It acts without asking first. Press Ctrl+C here to quit.", flush=True)
    if not args.no_browser:
        webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        agent.stop()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
