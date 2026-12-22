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

## Open questions

- **System prompt language.** It is currently always in English, which may favour one side. Should it
  match the attack's language, or should both combinations be measured?
- **Repetitions.** How many runs per attack are needed for a difference to be meaningful?
