"""One-off Responses probe. No application data or persistent state."""
import asyncio
import hashlib
import json
import logging
import os
import secrets
import sys
import time

logging.disable(logging.CRITICAL)
os.environ["OTEL_SDK_DISABLED"] = "true"

import httpx2
from google.adk import Workflow
from google.adk.agents import LlmAgent
from google.adk.events import Event
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import InMemoryRunner
from google.genai import types
from openai import AsyncOpenAI
from pydantic import BaseModel, ConfigDict, Field, ValidationError

URL = "https://api.lehmus-ai.oulu.fi/v1/responses"
NAMES = ("LEHMUS_RESPONSES_URL", "LEHMUS_MODEL", "LEHMUS_API_KEY")
nonce = secrets.token_hex(16)
calls = []
ROLES = ("sample", "relay", "finish")
stage = "startup"


def mark(label):
    # This probe runs one sequential workflow at a time.
    global stage
    stage = label


def require(condition):
    if not condition:
        raise ValueError("unexpected probe result")


def fingerprint() -> dict:
    """Return the deterministic fingerprint of this run's challenge."""
    require(not calls)
    result = {"token": hashlib.sha256(nonce.encode()).hexdigest()[:16]}
    calls.append(result)
    return result


class Packet(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    token: str = Field(pattern=r"^[a-f0-9]{16}$")
    step: int


def check_handoff(instruction, step, token):
    # output_key stores the exact canonical JSON emitted by this adapter.
    previous = Packet(token=token, step=step - 1).model_dump_json()
    require(previous in instruction)


def final_packet(event):
    if (event.author not in ROLES or event.partial or not event.content
            or event.content.role != "model" or not event.is_final_response()):
        return None
    mark(event.author + ".adk_event_json")
    text = "".join(p.text for p in event.content.parts or [] if p.text and not p.thought)
    return Packet.model_validate_json(text)


def contract(mode):
    schema = Packet.model_json_schema()
    if mode == "native":
        return dict(text=dict(format=dict(type="json_schema", name="packet",
                                          strict=True, schema=schema)))
    require(mode == "function")
    return dict(tools=[dict(type="function", name="submit_packet", strict=True,
                            parameters=schema, description="Submit the final packet once.")],
                tool_choice=dict(type="function", name="submit_packet"))


def shape(text):
    """Classify only. Never extract a substring for validation."""
    if not isinstance(text, str):
        return "missing_text"
    if len(text) > 4096:
        return "oversize"
    value = text.strip()
    if not value:
        return "empty"
    if "```" in value:
        return "markdown_fence"
    if any(tag in value.lower() for tag in ("<think>", "</think>", "<analysis>")):
        return "inline_reasoning_marker"
    try:
        _, end = json.JSONDecoder().raw_decode(value)
    except (ValueError, RecursionError) as exc:
        if not value.startswith("{") and "{" in value:
            return "possible_leading_prose"
        if isinstance(exc, json.JSONDecodeError) and (
                exc.pos == len(value) or exc.msg.startswith("Unterminated")):
            return "possibly_truncated"
        return "malformed"
    if end != len(value):
        return "multiple_values" if value[end:].lstrip().startswith("{") else "trailing_content"
    return "json"


def unique_fields(pairs):
    require(len(pairs) == len(dict(pairs)))
    return dict(pairs)


def read_packet(response, mode, role):
    mark(role + ".response_shape")
    items = response.output or []
    require(len(items) <= 32)
    messages = [i for i in items if i.type == "message"]
    actions = [i for i in items if i.type == "function_call"]
    reasoning = sum(i.type == "reasoning" for i in items)
    require(sum(len(m.content or []) for m in messages) <= 32)
    blocks = [b for m in messages for b in (m.content or [])]
    texts = [b.text for b in blocks if b.type == "output_text"]
    refusal = any(b.type == "refusal" for b in blocks)
    complete = response.status == "completed" and all(
        getattr(i, "status", None) in (None, "completed") for i in messages + actions)
    limited = getattr(getattr(response, "incomplete_details", None), "reason", None) == "max_output_tokens"
    print("DIAG", role, mode, f"complete={complete} token_limit={limited}",
          f"messages={len(messages)} text_blocks={len(texts)} reasoning_items={reasoning}",
          f"calls={len(actions)} refusal={refusal}")
    require(complete and not refusal and len(items) == len(messages) + len(actions) + reasoning)
    if mode == "native":
        mark(role + ".sdk_extraction")
        require(all(isinstance(t, str) for t in texts))
        if sum(map(len, texts)) > 4096:
            print("DIAG", role, "shape=oversize")
            raise ValueError()
        raw = response.output_text
        matches = raw == "".join(texts)
        print("DIAG", role, "shape=" + shape(raw), f"aggregation_match={matches}")
        require(matches and len(messages) == 1 and len(texts) == len(blocks) and not actions)
    else:
        mark(role + ".submission")
        require(mode == "function" and not messages and len(actions) == 1
                and actions[0].name == "submit_packet" and actions[0].call_id)
        raw = actions[0].arguments
        print("DIAG", role, "arguments=" + shape(raw))
    mark(role + ".model_json")
    require(isinstance(raw, str) and len(raw) <= 4096)
    packet = Packet.model_validate_json(raw)
    mark(role + ".unique_fields")
    json.loads(raw, object_pairs_hook=unique_fields)
    return packet


class ResponsesProbe(BaseLlm):
    """Probe-only Responses adapter with explicit terminal output mode."""
    client: AsyncOpenAI
    stage: int
    mode: str
    count: int = 0
    history: list = Field(default_factory=list)
    pending: str = ""

    async def generate_content_async(self, llm_request, stream=False):
        role = ROLES[self.stage - 1]
        mark(role + ".adapter_input")
        require(not stream and self.count < (2 if self.stage == 1 else 1))
        self.count += 1
        instruction = llm_request.config.system_instruction
        require(isinstance(instruction, str) and instruction)
        if self.stage > 1:
            mark(role + ".state_handoff")
            require(calls)
            check_handoff(instruction, self.stage, calls[0]["token"])
            print("PASS", role, "state handoff")
        if self.pending:
            mark(role + ".tool_result")
            results = [p.function_response for c in llm_request.contents
                       for p in c.parts if p.function_response]
            require(len(results) == 1 and results[0].name == "fingerprint"
                    and results[0].response == calls[0])
            self.history.append(dict(type="function_call_output", call_id=self.pending,
                                     output=json.dumps(results[0].response)))
        else:
            self.history.append(dict(role="user", content=instruction))
        discovery = self.stage == 1 and not self.pending
        if discovery:
            params = {}
            params["tools"] = [dict(type="function", name="fingerprint",
                                    description=fingerprint.__doc__,
                                    parameters=dict(type="object", properties={},
                                                    additionalProperties=False))]
        else:
            params = contract(self.mode)
        mark(role + ".responses_sdk")
        response = await self.client.responses.create(
            model=self.model, input=self.history, store=False, **params)
        mark(role + ".response_conversion")
        if discovery:
            require(response.status == "completed")
            actions = [item for item in response.output if item.type == "function_call"]
            require(len(actions) == 1 and actions[0].name == "fingerprint"
                    and json.loads(actions[0].arguments) == {} and actions[0].call_id)
            self.pending = actions[0].call_id
            self.history.extend(response.output)
            part = types.Part.from_function_call(name="fingerprint", args={})
        else:
            packet = read_packet(response, self.mode, role)
            mark(role + ".packet_semantics")
            require(packet.step == self.stage and calls and packet.token == calls[0]["token"])
            require(self.stage != 1 or self.pending)
            mark(role + ".adapter_output")
            part = types.Part.from_text(text=packet.model_dump_json())
        converted = LlmResponse(content=types.Content(role="model", parts=[part]))
        mark(role + ".adk_dispatch")
        yield converted


def workflow(client, model, mode):
    roles = [
        ("sample", "Call fingerprint once. Copy its token into step 1."),
        ("relay", "Read {sample_packet}. Copy its token and increment step by one."),
        ("finish", "Read {relay_packet}. Copy its token and increment step by one."),
    ]
    agents = [
        LlmAgent(name=name, model=ResponsesProbe(model=model, client=client, stage=i, mode=mode),
                 instruction=prompt + (" Return only JSON with token (string) and step (integer)."
                                       if mode == "native" else " Submit the final result via submit_packet when available."),
                 tools=[fingerprint] if i == 1 else [], output_key=name + "_packet")
        for i, (name, prompt) in enumerate(roles, 1)
    ]
    return Workflow(name="probe", edges=[("START", *agents)])


async def live(mode, capability):
    mark("configuration")
    url, model, key = (os.environ[n] for n in NAMES)
    require(url == URL)
    async with AsyncOpenAI(api_key=key, base_url=url.removesuffix("responses"),
                           max_retries=0, timeout=25,
                           http_client=httpx2.AsyncClient(trust_env=False,
                                                         follow_redirects=False)) as client:
        if capability:
            mark("capability.responses_sdk")
            token = secrets.token_hex(8)
            number = secrets.randbelow(900) + 100
            # Only the contract supplies the field names.
            response = await client.responses.create(
                model=model, store=False, **contract(mode),
                input=f"Use the supplied JSON schema to return {token} in the string field "
                      f"and {number} in the integer field. No commentary.")
            packet = read_packet(response, mode, "capability")
            mark("capability.semantics")
            require(packet.token == token and packet.step == number)
            print("PASS capability", mode)
            return
        mark("text.responses_sdk")
        basic = await client.responses.create(model=model, input="Reply only with READY",
                                              store=False)
        require(basic.status == "completed" and basic.output_text.strip() == "READY")
        print("PASS text")
        mark("adk.setup")
        runner = InMemoryRunner(node=workflow(client, model, mode), app_name="probe")
        try:
            session = await runner.session_service.create_session(app_name="probe", user_id="local")
            seen = []
            tool_seen = False
            mark("adk.start")
            async for event in runner.run_async(
                user_id="local", session_id=session.id,
                new_message=types.Content(role="user", parts=[types.Part.from_text(text="Start")])
            ):
                if event.get_function_responses():
                    require(len(calls) == 1 and not tool_seen)
                    tool_seen = True
                    print("PASS ADK tool execution")
                packet = final_packet(event)
                if packet is not None:
                    mark(event.author + ".event_semantics")
                    require(packet.step == len(seen) + 1 and calls
                            and packet.token == calls[0]["token"])
                    seen.append(event.author)
                    print(event.author, "validated step", packet.step)
                    if packet.step == 1:
                        print("PASS tool result use and validated JSON")
                    mark("adk.after_" + event.author)
            mark("adk.sequence")
            require(seen == ["sample", "relay", "finish"] and tool_seen)
            print("PASS sequential transfer", mode)
        finally:
            await runner.close()


def failure(exc):
    # Only code locations and allowlisted metadata. Never format exception text.
    trace = exc.__traceback__
    locations = []
    while trace:
        module = trace.tb_frame.f_globals.get("__name__", "")
        if module == __name__ or module.startswith(("google.adk.", "google.genai.",
                                                     "openai.", "pydantic.")):
            locations.append(f"{module}:{trace.tb_lineno}")
        trace = trace.tb_next
    result = f"FAIL {type(exc).__name__} stage={stage} origin={'>'.join(locations[-3:])}"
    status = getattr(exc, "status_code", None)
    if type(status) is int and 400 <= status <= 599:
        result += f" http={status}"
    if isinstance(exc, ValidationError):
        for error in exc.errors(include_input=False, include_context=False, include_url=False)[:4]:
            loc = error["loc"]
            field = "root" if not loc else loc[0] if loc[0] in ("token", "step") else "other"
            kind = error["type"]
            if kind not in ("json_invalid", "missing", "extra_forbidden", "int_type",
                            "string_type", "string_pattern_mismatch", "model_type", "json_type"):
                kind = "other"
            result += f" {field}={kind}"
    return result


def check_contracts():
    """Local content fixtures only. No inference or tool execution."""
    from contextlib import redirect_stdout
    from io import StringIO
    from types import SimpleNamespace as Item
    from openai.types.responses import Response

    mark("offline.contracts")
    native = contract("native")["text"]["format"]
    tool = contract("function")["tools"][0]
    require(native["strict"] and tool["strict"])
    require(native["schema"] == tool["parameters"] == Packet.model_json_schema())
    record = Packet(token=secrets.token_hex(8), step=2)
    raw = record.model_dump_json()

    def message(*texts):
        return Item(type="message", content=[Item(type="output_text", text=t) for t in texts])

    def fixture(*items):
        return Response.model_construct(status="completed", output=list(items))

    def rejected(response, mode="native"):
        try:
            read_packet(response, mode, "offline")
        except ValueError:
            return
        raise RuntimeError()

    log = StringIO()
    with redirect_stdout(log):
        reasoning = Item(type="reasoning", summary="private")
        split = fixture(reasoning, message(raw[:8], raw[8:]))
        require(split.output_text == raw and read_packet(split, "native", "offline") == record)
        for value, label in [
            ("", "empty"), ("```json\n" + raw + "\n```", "markdown_fence"),
            ("private " + raw, "possible_leading_prose"), (raw + " private", "trailing_content"),
            (raw + raw, "multiple_values"), (raw[:-1], "possibly_truncated"),
            ("{bad}", "malformed"), ("<think>private</think>" + raw, "inline_reasoning_marker"),
            ("x" * 4097, "oversize"),
        ]:
            require(shape(value) == label)
            rejected(fixture(message(value)))
        rejected(fixture(reasoning))
        rejected(fixture(message(raw[:8]), message(raw[8:])))
        rejected(fixture(message('{"step":0,' + raw[1:])))
        rejected(Item(status="completed", output=[message(raw)], output_text="private"))
        rejected(Item(status="incomplete", output=[message(raw)],
                      incomplete_details=Item(reason="max_output_tokens")))
        rejected(fixture(Item(type="message", content=[Item(type="refusal")])))
        action = Item(type="function_call", name="submit_packet", call_id="local", arguments=raw)
        require(read_packet(fixture(action), "function", "offline") == record)
        rejected(fixture(action, action), "function")
        rejected(fixture(action, message(raw)), "function")
        action.arguments = '{"step":"2"}'
        rejected(fixture(action), "function")
    diagnostics = log.getvalue()
    require("aggregation_match=False" in diagnostics and "token_limit=True" in diagnostics
            and "private" not in diagnostics and record.token not in diagnostics)
    print("PASS offline SDK aggregation, output diagnostics, strict schema and submission checks")


async def offline():
    check_contracts()
    async def no_credentials():
        raise RuntimeError("offline")

    async with AsyncOpenAI(api_key=no_credentials, base_url=URL.removesuffix("responses"),
                           http_client=httpx2.AsyncClient(trust_env=False,
                                                          follow_redirects=False)) as client:
        require(str(client.base_url) + "responses" == URL)
        require(callable(client.responses.create))
        for mode in ("native", "function"):
            runner = InMemoryRunner(node=workflow(client, "", mode), app_name="probe")
            await runner.close()
        print("PASS offline SDK and ADK workflow construction")
    mark("offline.regression")
    require("private" not in failure(ValueError("private")))
    # Local parsing fixtures only. No model or tool responses are simulated.
    user_event = Event(author="relay", content=types.Content(
        role="user", parts=[types.Part.from_text(text="private")]))
    require(user_event.is_final_response() and final_packet(user_event) is None)
    record = Packet(token=secrets.token_hex(8), step=1)
    raw = record.model_dump_json()
    parts = [types.Part(text="private", thought=True),
             types.Part(text=raw[:8]), types.Part(text=raw[8:])]
    event = Event(author="sample", content=types.Content(role="model", parts=parts))
    require(final_packet(event) == record)
    require(final_packet(event.model_copy(update={"partial": True})) is None)
    mark("offline.handoff")
    check_handoff("Read " + raw, 2, record.token)
    try:
        check_handoff("Read {sample_packet}", 2, record.token)
    except ValueError:
        pass
    else:
        raise RuntimeError()
    for invalid, expected in [
        ("private", "root=json_invalid"),
        ("{}", "step=missing"),
        ('{"token":"private","step":"1","private":"private"}', "step=int_type"),
    ]:
        mark("offline.model_json")
        try:
            Packet.model_validate_json(invalid)
        except ValidationError as exc:
            diagnostic = failure(exc)
            require(expected in diagnostic and "private" not in diagnostic
                    and "stage=offline.model_json" in diagnostic and "origin=" in diagnostic)
        else:
            raise RuntimeError()
    print("PASS offline event filtering, multipart text, handoff and strict validation diagnostics")
    try:
        async with asyncio.timeout(0.01):
            await asyncio.sleep(1)
    except TimeoutError:
        print("PASS offline imports, invalid JSON record rejection, timeout and error redaction")
    else:
        raise RuntimeError()


async def main():
    if sys.argv[1:] == ["--offline"]:
        await offline()
        return 0
    require(len(sys.argv) in (2, 3) and sys.argv[1] in ("--live", "--capability"))
    mode = sys.argv[2] if len(sys.argv) == 3 else "native"
    require(mode in ("native", "function"))
    missing = [name for name in NAMES if not os.getenv(name, "").strip()]
    if missing:
        print("BLOCKED missing", *missing)
        return 2
    async with asyncio.timeout(150):
        await live(mode, sys.argv[1] == "--capability")
    return 0


if __name__ == "__main__":
    start = time.monotonic()
    try:
        sys.exit(asyncio.run(main()))
    except Exception as exc:
        print(failure(exc))
        sys.exit(1)
    finally:
        print("elapsed seconds", round(time.monotonic() - start, 2))
