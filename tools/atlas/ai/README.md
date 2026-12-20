# A small investigation someone else can check

An AI can propose an explanation. The useful contribution is a prediction another reader can test on their own files. Try this with any model or without one. No external service is needed.

1. Give the investigator [one question](investigation.md). Keep expected answers out of its inputs where practical. Record prior exposure when the answer was already public.
2. Ask for a plausible alternative and a result that would rule out the proposed answer. Make the wrong case specific enough to run.
3. Give [a separate reviewer](review.md) the raw inputs, question and checks. Have them write down their result before reading the proposed conclusion.
4. Compare the observations. If both answers could pass the same test, keep the ambiguity. If a check is broken, report that first.

[See a withdrawn placement](worked-example.md). A model changing its mind is not verification. A second model reading the same claim is not an independent source.

Keep the original files local. Treat model responses as untrusted text. Do not execute submitted commands or send game files, saves or private indexes to a service. No model needs permission to write to the game or the MAP.

## How this folder was made

AI coding assistants (Anthropic Claude through Claude Code, and OpenAI Codex) drafted most of the code, tests and documentation in `tools/atlas/`, under the contributor's direction. The contributor chose the scope, ran every command and expected value on their own machine, and reviewed each change before submitting it. Commits carry no AI co-author trailers. This note is the attribution instead.
