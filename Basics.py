"""Run Arbor's offline math and logic tools with standard Python."""
from arbor.basics import solve

if __name__ == "__main__":
    print("Arbor | Offline math and logic | /quit to exit")
    print("Try 1/3 + 2/5, solve 2x+3=11, or True AND NOT False")
    while True:
        try:
            line = input("You> ").strip()
        except (KeyboardInterrupt, EOFError):
            break
        if line == "/quit":
            break
        if line:
            print("Local solver>", solve(line) or "Unsupported format. See docs/BASICS.md.")
