"""Run an interview in the terminal: python chat_cli.py [--role ...] [--type behavioral|technical|mixed] [--n 3]

Terminal interface for testing the backend.
Type 'skip' to move on, or 'quit' to stop.
"""
import argparse
import json

from src.interview import run_turn, start_interview


def show_panel(p):
    slots = "  ".join(f"{k}={v}" for k, v in p["slots"].items())
    print(f"   [{p['stage']} | Q{p['question_number']}/{p['n_questions']} | difficulty {p['difficulty']} | "
          f"follow-ups {p['probes_used']}/{p['probe_limit']} | {slots}]")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--role", default="software engineer")
    ap.add_argument("--type", default="behavioral", choices=["behavioral", "technical", "mixed"])
    ap.add_argument("--n", type=int, default=3, help="number of questions")
    ap.add_argument("--job", default=None, help="optional job description text")
    args = ap.parse_args()

    try:
        state, first = start_interview(args.role, args.type, args.job, args.n)
    except ValueError as error:
        ap.error(str(error))
    print(f"\nInterviewer: {first}\n")
    while True:
        try:
            answer = input("You: ")
        except (EOFError, KeyboardInterrupt):
            print("\nStopped.")
            return
        if answer.strip().lower() == "quit":
            return
        out = run_turn(state, answer)
        print(f"\nInterviewer: {out['reply']}")
        show_panel(out["panel"])
        print()
        if out["done"]:
            print("--- Scorecard ---")
            print(json.dumps(out["scorecard"], indent=2))
            return


if __name__ == "__main__":
    main()