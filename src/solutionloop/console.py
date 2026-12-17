"""One foreground checkpoint at a time. Never leave a blocked reader thread."""
import sys
import time
import json

from .domain.records import HumanFeedback
from .history import sanitized


def read_console(seconds):
    if not sys.stdin.isatty():
        return None
    import msvcrt
    end = time.monotonic()+seconds
    line = []
    while time.monotonic()<end:
        if not msvcrt.kbhit():
            time.sleep(min(0.03,max(0,end-time.monotonic())))
            continue
        ch = msvcrt.getwch()
        if ch in ("\r","\n"):
            print()
            return "".join(line)
        if ch in ("\x1a","\x04"):
            return None
        if ch=="\x03":
            raise KeyboardInterrupt
        if ch=="\b" and line:
            line.pop()
            print("\b \b",end="",flush=True)
        elif ch.isprintable() and len(line)<501:
            line.append(ch)
            print(ch,end="",flush=True)
    raise TimeoutError()


class Interaction:
    def __init__(self,reader=read_console):
        self.reader = reader
        self.closed = False
        self.previous = None
        self.trigger = None

    def available(self,budget):
        return not self.closed and budget.waited<budget.limits.human_seconds

    def present(self,diagnosis,candidate,check,target,gaps):
        if diagnosis:
            print("Diagnosis",sanitized(diagnosis))
        if candidate:
            if self.previous and self.previous.id!=candidate.id:
                old,new = self.previous.payload,candidate.payload
                before = getattr(old,"index",None) or old.query
                after = getattr(new,"index",None) or new.query
                label = "Changed" if before!=after else "Unchanged proposal"
                print(label,sanitized(before),"->",sanitized(after))
                print("Reason",sanitized(new.reason),"Trigger",sanitized(self.trigger),
                      "Evidence",sanitized(new.evidence))
            print("Candidate",candidate.id,sanitized(candidate.payload))
            self.previous = candidate
        if check:
            print("Verification",check.id,check.outcome,check.semantics,check.plan,check.constraints)
        print("Pending",target,"Gaps",sanitized(gaps))
        print("Enter to continue without intervention. Submit one public input:")
        print("evidence <fact> | correct <assumption> | clarify inclusive/exclusive (A1)")
        print("constraint single-column | constraint include-timestamp (P1)")
        print("Never enter secrets. Feedback may be sent to Lehmus.")

    def ask(self,budget,revision,stage):
        print(f"Remaining input time {budget.limits.human_seconds-budget.waited:.1f}s > ",end="",flush=True)
        def read(seconds):
            try:
                return self.reader(seconds)
            except EOFError:
                return None
            except TimeoutError:
                return False
        line,elapsed,expired = budget.wait(read)
        choice,kind,content = "continue","continue",""
        if expired or line is False or line is None:
            self.closed = True
            choice = "timeout" if expired or line is False else "eof"
            print(choice)
        elif line.strip() not in ("","continue"):
            command,_,value = line.strip().partition(" ")
            value = value.strip()
            if (command not in ("evidence","correct","clarify","constraint") or
                    not 0<len(value)<=500 or not value.isprintable()):
                choice = "invalid"
            else:
                choice,kind,content = "submit",command,value
                content = json.loads(sanitized(content))[:500]
        feedback = HumanFeedback(revision=revision,stage=stage,choice=choice,kind=kind,
            content=content,author="operator" if self.reader is read_console else "scripted",
            wait_ms=int(elapsed*1000))
        if choice=="submit":
            self.trigger = feedback
        return feedback
