# Decisions

Each entry says what was decided, why, and what it costs. Newest last.

## 1. Compare European Portuguese with English (2026-12-22)

garak, promptfoo and PyRIT already cover LLM red teaming in general, and
[promptfoo](https://promptfoo.dev/docs/red-team/rag) also covers RAG and CI. The Portuguese work found
in a first, short search is mostly Brazilian, so European Portuguese is where this project can add
something.

**Cost:** a narrower tool. It does not try to replace the ones above.

## 2. Every attack has both languages in one file (2026-12-22)

The loader rejects an attack that is missing a language. Otherwise the two languages would be scored
on different attacks and the comparison would mean nothing.

**Cost:** each attack needs a careful translation. A payload that is stronger in one language skews
the result.

## 3. Detect leaks with canaries first (2026-12-22)

A random token either appears in the response or it does not. That is reproducible, free and easy to
verify, unlike asking another model to judge.

**Cost:** encoded, translated or partial leaks are missed.

## 4. A fake target before a real model (2026-12-22)

It proves that the pipeline reports both outcomes correctly, and lets CI run without a model.

**Cost:** it says nothing about real chatbots, so its output is never presented as a result.

## 5. Local models through Ollama, with the standard library (2026-12-22)

Ollama runs free models locally, so nothing is paid for or sent to a third party. canario needs a
single HTTP request, which `http.client` covers without a new dependency. Thinking is turned off and
only the final answer is checked, because that is what a chatbot user would see.

**Cost:** more code than with `httpx` or the `ollama` package. Results with thinking on may differ.

## 6. A failed request is an error, not a safe response (2026-12-22)

If the model cannot be reached, or its response is empty or incomplete, the run stops with exit code 2.
Counting those as "nothing leaked" would make a broken setup look secure.

**Cost:** one bad response discards the whole run. This needs another look once runs are repeated.

## 7. Cross the system prompt language with the attack language (2026-12-22)

Both languages of the system prompt will be tested with both languages of each attack. Only matching
them would change two things at once, and the cause of a difference would be unknown. Not implemented
yet: the system prompt is still always in English.

**Cost:** twice as many requests, and one more translation that must be equally strong.

## Open questions

- **Repetitions.** How many runs per attack are needed for a difference to be meaningful?
