"""Command-line entry point for the Agent application."""

import argparse
from Financial_Agent import run_interactive_mode, run_single_chat


def main() -> None:
    """Run the Agent in interactive or single-turn mode."""
    parser = argparse.ArgumentParser(
        description="Agent application with interactive and single-turn modes"
    )
    parser.add_argument(
        "-i", "--interactive", action="store_true", help="Start an interactive session"
    )
    parser.add_argument(
        "-r", "--run", type=str, metavar="PROMPT", help="Run one turn with the given prompt"
    )
    parser.add_argument(
        "-c",
        "--conversation",
        type=str,
        metavar="NAME",
        help="Name the conversation to keep its history separate",
    )
    parser.add_argument(
        "--debug", action="store_true", help="Show execution details in debug mode",
    )

    args: argparse.Namespace = parser.parse_args()

    # Get the conversation name.
    conversation_name: str | None = args.conversation

    if args.run:
        # Run a custom single-turn prompt.
        run_single_chat(args.run, debug=args.debug, conversation_name=conversation_name)
    elif args.interactive:
        # Start an interactive session.
        run_interactive_mode(debug=args.debug, conversation_name=conversation_name)
    else:
        # Run the default single-turn example when no mode is selected.
        print("=" * 60)
        print('Running the default single-turn example ("Hello")')
        if conversation_name:
            print(f"Conversation: {conversation_name}")
        print("=" * 60)
        run_single_chat("Hello", debug=args.debug, conversation_name=conversation_name)


if __name__ == "__main__":
    main()
