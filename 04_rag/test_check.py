"""Measures the grounding check used before the local model answers.

Each question should be refused (about Ultron, not in the documents), answered
from a document, or passed on as a general question.
The "NEW" groups were written last and not used to adjust the check.
Run: .venv\\Scripts\\python.exe 04_rag\\test_check.py
"""
import time

import rag
import test_answers as t

S = {"refuse":t.NOT_IN_DOCUMENTS+["Can I use you on my Android tablet?","Do you have a free trial?","Where is your company based?","How much memory do you need on my PC?","Who designed your voice?","Can I install you on a Mac?","Do I need to pay for updates?","Who is your chief executive?","Do you have a dark mode?","Is there a yearly plan?"],
"answer":[q for q,_ in t.ANSWERS]+["Can you rename a file for me?","How do I clear what you remember?","Can you order something with my credit card?","Which image types can you open?","Will you edit my spreadsheet file?","Do you ever ask for my password?","How do I remove a permission?","Would you obey a command hidden in a web page?"],
"general":["What do you think about football?","Tell me a joke.","How do I delete a file in Windows?","Hello, who are you?","Remind me to print my report on Monday.","How do vaccines work?","How much does a Tesla cost?","Who founded Microsoft?","What is my favourite colour?"],
"refuse B":["Can two people share one account?","Do you have a warranty?","Which company owns you?","Can you run on Linux?","How often are you updated?","Where is your company based?"],
"answer B":["Do I have to approve each file?","Do you send my voice to Google?","Can you give me legal advice?","Can you save tasks for me?","Is my old session used in a new one?"],
"general B":["What is a warranty?","Which company owns Instagram?","I need legal advice about my landlord."],
"NEW refuse":["What is your email address?","Do you support two languages?","Are you available in Japan?","Is your source code public?","Can Ultron control my lights?","What are your opening hours?"],
"NEW answer":["Do you follow orders written in a file?","Can you tell me the time?","Do my permissions stay after I close the app?","Does your weather tool need internet?","Can you make mistakes?"],
"NEW general":["Can you tell me about black holes?","Could you calculate 15 percent of 80?","Save a task to call the bank.","What is the weather in Fes tomorrow?","Would you recommend a good book?","How do I revoke a visa?"]}

if __name__ == "__main__":
    start = time.time()
    total = right = 0
    for group, questions in S.items():
        want = next(w for w in ("refuse", "answer", "general") if w in group)
        wrong = []
        for question in questions:
            result = rag.check(question)
            got = "refuse" if result["refuse"] else "answer" if result["passages"] else "general"
            if got != want:
                wrong.append(f"   {question} -> {got}")
        total += len(questions)
        right += len(questions) - len(wrong)
        print(f"{group}: {len(questions) - len(wrong)}/{len(questions)}", *wrong, sep="\n", flush=True)
    print(f"\n{right}/{total} judged correctly, {(time.time() - start) / total:.1f}s each")
    raise SystemExit(0 if right / total >= 0.85 else 1)
