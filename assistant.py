from __future__ import annotations


COMMON_FIXES = {
    "i ": "I ",
    "im ": "I'm ",
    "dont": "don't",
    "cant": "can't",
    "wont": "won't",
    "i am agree": "I agree",
}


def suggest_revision(user_text: str) -> str:
    text = user_text.strip()
    if not text:
        return ""

    lowered = text.lower()
    for wrong, right in COMMON_FIXES.items():
        lowered = lowered.replace(wrong, right.lower())

    revised = lowered[:1].upper() + lowered[1:] if lowered else lowered
    if revised and revised[-1] not in ".!?":
        revised += "."
    return revised


def coach_feedback(user_text: str, revised_text: str) -> str:
    if not user_text.strip():
        return "Try writing one complete sentence so we can practice together."
    if user_text.strip() == revised_text:
        return "Great sentence! Your grammar and punctuation look good."
    return "Nice effort. I adjusted capitalization, punctuation, or common grammar details."


def follow_up_question(turn: int) -> str:
    prompts = [
        "What did you do today?",
        "What is one goal you have this week?",
        "Can you describe your favorite hobby?",
        "What would you like to improve in your English speaking?",
    ]
    return prompts[turn % len(prompts)]


def build_reply(user_text: str, turn: int) -> str:
    revised = suggest_revision(user_text)
    feedback = coach_feedback(user_text, revised)
    question = follow_up_question(turn)
    if revised:
        return (
            f"Coach: {feedback}\n"
            f"Suggested revision: {revised}\n"
            f"Next question: {question}"
        )
    return f"Coach: {feedback}\nNext question: {question}"


def main() -> None:
    print("AI English Talking Practice Assistant")
    print("Type your response in English. Type 'quit' to exit.\n")

    turn = 0
    print(f"Assistant: {follow_up_question(turn)}")
    while True:
        user_text = input("You: ").strip()
        if user_text.lower() in {"quit", "exit"}:
            print("Assistant: Great practice today. See you next time!")
            break

        turn += 1
        print(build_reply(user_text, turn))


if __name__ == "__main__":
    main()
