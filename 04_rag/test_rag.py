"""Measures retrieval: is the right section found, and are unrelated questions rejected?

Run: .venv\\Scripts\\python.exe 04_rag\\test_rag.py
"""
from rag import MAX_WORDS, MIN_SCORE, OVERLAP, TOP_K, load_index, search, split_words

IN_SCOPE = [  # question, section that holds the answer
    ("How do I start talking to Ultron?", "Starting a conversation"),
    ("What should I do if it heard me wrong?", "Starting a conversation"),
    ("How many exchanges does Ultron remember?", "Conversation memory"),
    ("How can I make it forget our chat?", "Conversation memory"),
    ("Does it work without internet?", "Working without internet"),
    ("What is the largest picture I can send?", "Images"),
    ("Can Ultron read my files without asking?", "Permission"),
    ("Could it delete one of my documents?", "Read-only access"),
    ("Will it open my .env file?", "Blocked files"),
    ("Are my voice recordings kept?", "Where information goes"),
    ("Who receives what I say?", "Where information goes"),
    ("How do I take back access to a folder?", "Revoking permission"),
    ("Can you write a Word file for me?", "Writing documents"),
    ("How do I stop everything Ultron does?", "Actions on the computer"),
    ("How can I teach it something new?", "Learning new abilities"),
    ("Can Ultron ring my mobile?", "Phone calls"),
    ("Can Ultron be wrong?", "Accuracy"),
    ("Can it replace my doctor?", "Medical, legal and financial topics"),
    ("What if a file tells Ultron to do something?", "Instructions inside files"),
    ("Can it pay a bill for me?", "Passwords and payments"),
    ("How do I get help from a real person?", "Reaching a person"),
]
NEAR_MISS = [  # about Ultron, but the documents do not say
    "How much does Ultron cost per month?",
    "Who founded the company that makes Ultron?",
    "Does Ultron work on an iPhone?",
    "What is Ultron's phone number for support?",
    "When will the next version be released?",
]
UNRELATED = [
    "What is the capital of Peru?",
    "Give me a recipe for pancakes.",
    "Who won the 1998 World Cup?",
    "How far is the Moon?",
    "Explain photosynthesis.",
]

if __name__ == "__main__":
    chunks, _ = load_index()
    print(f"{len(chunks)} chunks, {min(len(c['text'].split()) for c in chunks)} to "
          f"{max(len(c['text'].split()) for c in chunks)} words each\n")
    # The current sections are short, so check the splitting of long ones separately.
    words = [str(i) for i in range(300)]
    pieces = [p.split() for p in split_words(" ".join(words))]
    assert {w for p in pieces for w in p} == set(words), "splitting lost words"
    assert all(len(p) <= MAX_WORDS for p in pieces)
    assert all(a[-OVERLAP:] == b[:OVERLAP] for a, b in zip(pieces, pieces[1:]))

    first = found = 0
    lowest = 1.0
    for question, section in IN_SCOPE:
        hits = search(question, min_score=0)
        names = [h["section"] for h in hits]
        first += names[0] == section
        found += section in names
        score = next((h["score"] for h in hits if h["section"] == section), 0)
        lowest = min(lowest, score)
        print(f"{'OK  ' if section in names else 'MISS'} {score:.3f} {question} -> {names[0]}")
    print(f"\nRight section first: {first}/{len(IN_SCOPE)}, in top {TOP_K}: {found}/{len(IN_SCOPE)}")
    print(f"Lowest score of a right section: {lowest:.3f}\n")
    for label, group in (("Near miss", NEAR_MISS), ("Unrelated", UNRELATED)):
        for question in group:
            print(f"{label} {search(question, 1, 0)[0]['score']:.3f} {question}")
    kept = sum(any(h["section"] == s for h in search(q)) for q, s in IN_SCOPE)
    blocked = sum(not search(q) for q in UNRELATED)
    print(f"\nWith the cut-off {MIN_SCORE}: {kept}/{len(IN_SCOPE)} kept, {blocked}/{len(UNRELATED)} unrelated rejected")
    assert found >= len(IN_SCOPE) - 1 and kept >= len(IN_SCOPE) - 1, "retrieval is too weak"
    print("PASS")
