"""
Command-line entry point.

Provide a CLI for running the Deep Agent.
"""

import argparse

from Financial_Agent import run_interactive_mode, run_single_chat


def main():
    """Run the CLI entry point."""
    parser = argparse.ArgumentParser(description="Agent REPL interactive mode")
    parser.add_argument("-i", "--interactive", action="store_true", help="Start interactive mode")
    parser.add_argument(
        "--debug", action="store_true", help="Enable debug mode and show node execution"
    )
    parser.add_argument(
        "-r", "--run", type=str, metavar="PROMPT", help="Run a single turn with the supplied prompt"
    )

    args = parser.parse_args()

    if args.run:
        run_single_chat(args.run, debug=args.debug)
    elif args.interactive:
        print("Starting interactive mode...\n")
        run_interactive_mode(debug=args.debug)
    else:
        # Default to a single-turn example.
        print("Running the default single-turn example...\n")
        run_single_chat("Hello, what is the weather like today?", debug=args.debug)


if __name__ == "__main__":
    main()
