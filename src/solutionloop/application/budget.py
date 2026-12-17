from time import monotonic

from ..domain.records import Limits, Usage, require


class Exhausted(Exception):
    """Local limit reached before required work completed."""


class Budget:
    def __init__(self, limits=Limits(), clock=monotonic):
        self.limits = limits
        self.clock = clock
        self.start = clock()
        self.counts = dict(models=0, tools=0, revisions=0)
        self.tokens = 0
        self.reported = 0
        self.correction_used = False
        self.waited = 0.0

    def check(self):
        remaining = self.remaining()
        if remaining <= 0:
            raise Exhausted()
        return remaining

    def remaining(self):
        return self.limits.seconds - (self.clock() - self.start - self.waited)

    def charge(self, name):
        self.check()
        require(name in self.counts)
        if self.counts[name] >= getattr(self.limits, name):
            raise Exhausted()
        self.counts[name] += 1

    def wait(self, read):
        self.check()
        allowance = self.limits.human_seconds - self.waited
        require(allowance>0)
        start = self.clock()
        try:
            answer = read(allowance)
        finally:
            elapsed = self.clock()-start
            self.waited += elapsed
        return answer, elapsed, elapsed>=allowance

    def usage(self):
        wall = self.clock()-self.start
        return Usage(**self.counts, active_ms=int((wall-self.waited)*1000),
                     human_ms=int(self.waited*1000),wall_ms=int(wall*1000),
                     tokens=self.tokens if self.reported == self.counts["models"] else None)
