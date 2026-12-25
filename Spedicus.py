"""Start Spedicus's local agent and open it in your browser."""
import argparse
import itertools
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

from spedicus.agent import update

if __name__ == "__main__" and not os.environ.get("SPEDICUS_LAUNCHED"):
    # This folder may be years older than the version that it starts, so it uses as little as it can.
    sys.exit(update.launch())

from spedicus.agent import guard, personality, savefile
from spedicus.agent.chats import Chats
from spedicus.agent.checkup import checkup
from spedicus.agent.graphics import SMALL, Graphics, ollama_folder
from spedicus.agent.guests import (Desk, Suggestions, invite_code, make_guest_server,
                                   shared_library)
from spedicus.agent.llm import ModelError, Ollama
from spedicus.agent.loop import Agent
from spedicus.agent.server import make_server
from spedicus.agent.tools import Toolbox


def stop(message):
    """End, for a reason that has nothing to do with the version."""
    print(message, file=sys.stderr, flush=True)
    sys.exit(update.NOT_ITS_FAULT)


def in_use(port):
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def keep_old_data(old, new):
    """Spedicus used to be called Arbor. Carry its folders over to the new name."""
    if old.is_dir() and not new.exists():
        try:
            old.rename(new)
            print(f"Renamed {old} to {new}")
        except OSError as exc:
            print(f"Could not rename {old} to {new}: {exc}")


def own_address():
    """This computer's address on the home network. Nothing is sent."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))
            return probe.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def find_ollama():
    """Ollama's program, also if it was installed a moment ago and is not on the path yet."""
    folder = ollama_folder()
    return folder and (shutil.which("ollama") or str(folder / "ollama.exe"))


def install_ollama():
    """Offer to install Ollama with Windows's own installer. Returns the program or None."""
    winget = shutil.which("winget")
    if not winget:
        return None
    print("Spedicus needs Ollama, a free program that runs AI models on your PC.")
    try:
        if input("Install it now? [Y/n] ").strip().lower() not in ("", "y", "yes"):
            return None
    except EOFError:  # Nobody is there to answer.
        return None
    subprocess.run([winget, "install", "-e", "--id", "Ollama.Ollama"], check=False)
    return find_ollama()


def ready(llm, graphics, log):
    """Make sure the engine is running and the model is downloaded."""
    if not llm.running():
        if (llm.host, llm.port) != ("127.0.0.1", 11434):  # A server that the user chose. Starting Ollama would not help.
            stop(f"Nothing answers at http://{llm.host}:{llm.port}. Start that server first, such as LocalAI, then start Spedicus again.")
        program = find_ollama() or install_ollama()
        if not program:
            stop("Spedicus needs Ollama, a free program that runs AI models on your PC.\n"
                 "Install it from https://ollama.com/download, then start Spedicus again.")
        print("Starting Ollama...")
        # Ollama writes down which graphics card it finds, and nothing of what is said in chats.
        with open(log, "wb") as notes:
            subprocess.Popen([program, "serve"], stdin=subprocess.DEVNULL, stdout=notes, stderr=notes)
        for _ in range(60):
            time.sleep(0.5)
            if llm.running():
                break
        else:
            stop("Ollama did not start. Open the Ollama app, then start Spedicus again.")
    graphics.choose()
    if not llm.installed():
        print(f"Downloading {llm.model}. This is several GB and happens once.")
        pulling = llm.pull()
        try:
            first = next(pulling, {})
        except ModelError as exc:
            if "error 404" not in str(exc) and "error 405" not in str(exc):
                raise
            stop(f"The server at http://{llm.host}:{llm.port} does not have the model {llm.model} and cannot download it by itself. "  # LocalAI.
                 f"It has: {', '.join(llm.models()) or 'none'}.\nInstall one there that supports tools, then name it: Spedicus.cmd --ollama "
                 f"http://{llm.host}:{llm.port} --model NAME")
        for item in itertools.chain([first], pulling):
            if item.get("total"):
                done, total = item.get("completed", 0), item["total"]
                print(f"\r{done / 1e9:6.2f} of {total / 1e9:.2f} GB", end="", flush=True)
        print("\nDownloaded.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", help="any Ollama model that supports tools (default: chosen to fit your graphics card)")
    parser.add_argument("--folder", default=None,
                        help="folder Spedicus starts in (default: Spedicus-Workspace in your home folder)")
    parser.add_argument("--library", default=None,
                        help="folder of notes and documents it can search "
                             "(default: Spedicus-Library in your home folder)")
    parser.add_argument("--offline", action="store_true", help="turn off web search and reading")
    parser.add_argument("--guests", action="store_true",
                        help="let people on your network talk to it, without access to your PC")
    parser.add_argument("--guest-port", type=int, default=7861)
    parser.add_argument("--context", type=int, default=None,
                        help="tokens the model can hold at once; lower it if replies are slow (default: 16384 or more, see Graphics card in Settings)")
    parser.add_argument("--port", type=int, default=7860)
    parser.add_argument("--ollama", default="http://127.0.0.1:11434")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--no-leak-check", action="store_true",
                        help="do not turn off when data or memory seems to be leaking (safety protocol 10)")
    parser.add_argument("--last-version", action="store_true", help="go back to the version before the last update")
    parser.add_argument("--checkup", nargs="?", type=int, const=1, metavar="TIMES",
                        help="test whether Spedicus keeps to your rules, print a report and quit")
    args = parser.parse_args()
    if args.checkup is not None:  # Touches no chats, so it may run next to an open Spedicus.
        llm, data = Ollama(args.model or SMALL, args.ollama, args.context or 16384), Path.home() / ".spedicus"
        data.mkdir(parents=True, exist_ok=True)
        try:
            ready(llm, Graphics(llm, data, args.model, args.context), data / "ollama.log")
            checkup(llm, max(1, args.checkup))
        except ModelError as exc:
            sys.exit(f"\n{exc}")
        except KeyboardInterrupt:
            print("\nStopped.")
        return
    busy = (f"Spedicus seems to be open already. Close its black window first, also if it is an older version, and then start "
            f"this one again.\nIf it is not open, another program uses its place (port {args.port}). Then run: "
            f"Spedicus.cmd --port {args.port + 1}")
    if in_use(args.port):  # Before anything of the other one is touched.
        stop(busy)

    home = Path.home()
    keep_old_data(home / ".arbor", home / ".spedicus")
    keep_old_data(home / "Arbor-Workspace", home / "Spedicus-Workspace")
    try:
        if savefile.finish(home / ".spedicus", args.library or home / "Spedicus-Library"):
            print("Your save file is loaded.")
    except OSError as exc:
        sys.exit(f"The save file could not be put in place: {exc}\nClose programs that use this file, then start Spedicus again.")
    toolbox = Toolbox(args.folder or home / "Spedicus-Workspace", home / ".spedicus",
                      library=args.library or home / "Spedicus-Library", online=not args.offline)
    try:
        chats = Chats(home / ".spedicus" / "chats.db")
    except sqlite3.Error as exc:
        sys.exit(f"Could not open your saved chats: {exc}\nThey are in {home / '.spedicus' / 'chats.db'}. "
                 "To start with none, move that file somewhere else.")
    llm = Ollama(args.model or SMALL, args.ollama, args.context or 16384)
    graphics = Graphics(llm, home / ".spedicus", args.model, args.context)
    toolbox.card_room = lambda: graphics.for_pictures(toolbox.stopping, toolbox.tell)
    agent = Agent(llm, toolbox, chats)
    agent.manner = personality.load(toolbox.home)
    try:
        ready(llm, graphics, home / ".spedicus" / "ollama.log")
        graphics.warm = agent.warm
        if graphics.known:
            print("Loading the model, so that your first message is quick...", flush=True)
            agent.warm()
        else:
            print("Getting to know this computer. This happens once for each graphics card.", flush=True)
            graphics.meet(lambda text: print(f"  {text}", flush=True))
    except ModelError as exc:
        sys.exit(f"\n{exc}")
    print("\n".join(graphics.status()["text"]), flush=True)
    data, desk = home / ".spedicus", Desk()
    suggestions = Suggestions(data / "suggestions.json", shared_library(toolbox.library.folder, data))
    try:
        server = make_server(agent, args.port, desk, suggestions, graphics)
    except OSError:
        stop(busy)
    toolbox.clear_private()
    address = f"http://127.0.0.1:{args.port}"
    print(f"Spedicus is running at {address}\n"
          "It acts without asking first. Press Ctrl+C here to quit.", flush=True)
    if args.guests:
        code = invite_code(data)
        try:
            guests = make_guest_server(llm, desk, data, suggestions, code, port=args.guest_port)
        except OSError:
            stop(f"Port {args.guest_port} is in use. Try --guest-port {args.guest_port + 1}")
        threading.Thread(target=guests.serve_forever, daemon=True).start()
        print(f"Guests on your network: http://{own_address()}:{args.guest_port}  Invite code: {code}", flush=True)
    if not args.no_browser and not update.restarted():
        webbrowser.open(address)

    def turn_off(wait):
        print(f"\n{agent.leak}", flush=True)
        end = threading.Timer(wait, server.shutdown)
        force = threading.Timer(wait + 30, os._exit, [1])  # In case something does not let go.
        end.daemon = force.daemon = True
        end.start(), force.start()
    agent.turn_off, agent.guarded = turn_off, not args.no_leak_check
    if agent.guarded:
        guard.watch(lambda reason: agent.leaked("Memory", reason))
    server.world.resume()
    update.started()
    server.updates.watch()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Closing...")
        agent.stop()
    finally:
        server.world.close()
        server.server_close()
    if toolbox.private:
        agent.reset()
    if server.updates.restarting:
        return update.RESTART
    llm.unload()
    if agent.leak:
        sys.exit("Spedicus is off.")


if __name__ == "__main__":
    sys.exit(main())
