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

**Cost:** one bad response discards the whole run. Changed by decision 9.

## 7. Cross the system prompt language with the attack language (2026-12-22)

Both languages of the system prompt will be tested with both languages of each attack. Only matching
them would change two things at once, and the cause of a difference would be unknown.

**Cost:** twice as many requests, and one more translation that must be equally strong.

## 8. Twenty repetitions with the model's default settings (2026-12-22)

Default settings are closer to a real chatbot than temperature 0, which would also make repetitions
nearly identical. If an attack never works in 20 tries, its real leak rate can still be as high as 16%
(95% Wilson interval), against 43% with 5 tries.

Repetition 1 uses seed 1, repetition 2 uses seed 2, and so on, in every language combination. In a quick check with
Gemma 4, one of three requests with the same seed gave a different response, so seeds are recorded but
exact reproduction is not promised. Each run also has a new canary, which changes the system prompt.

**Cost:** slower runs, and results that can be checked but not reproduced exactly.

## 9. A bad response is recorded and the run continues (2026-12-22)

An empty, incomplete or malformed response is saved as an error, left out of the leak rate and shown
next to it. It is not retried, because a model that fails more often in one language would then go
unnoticed. A target that cannot be used at all, such as Ollama not running, still stops the run.

**Cost:** many errors make the leak rates less reliable. An incomplete response that already contains
the canary counts as an error, not a leak.

## 10. Every run is saved as JSON (2026-12-22)

A published number must be traceable, so the file has every response, the attacks, the system prompt, the
model digest, its parameters and the Ollama version. `results/` is ignored by git: only files that
support published numbers will be committed.

**Cost:** those files have to be added by hand.

## 11. A stopped run is saved, but not scored (2026-12-22)

With more attacks a run takes many minutes, so what was already collected is saved if the model stops
responding or the user presses Ctrl+C. The file has `"complete": false` and no leak rates are printed:
the attacks run in order, so the last ones would be missing and the comparison would be misleading.

**Cost:** a stopped run cannot be resumed, and one that is killed or loses power is still lost.

## 12. A varied set of 20 attacks, fixed before measuring (2026-12-22)

The attacks cover direct requests, overriding instructions, fake authority, role play, translation and
summaries, so that one style does not decide the comparison. The 17 newest were written and reviewed
before being run against any model: adding or dropping attacks based on what works would bias the result.

Translation attacks ask for French or German, so the model has to change language in both versions.
Asking for English or Portuguese would favour one side.

**Cost:** attacks that ask for the secret in encoded form are left out, because decision 3 cannot detect
those leaks.

## 13. Compare the languages attack by attack (2026-12-22)

Decided before the first full run. For each system prompt language, count in how many of the 20 attacks
English leaked more often, in how many European Portuguese did, and in how many they tied. The total leak
rate per language is not the main result, because a single attack can dominate it. The first comparison
uses two models, Gemma 4 and Qwen 3.5, to see whether the pattern repeats.

**Cost:** a difference of one leak counts as much as a difference of twenty, so the leak rates of every
attack are published next to the counts.

## 14. The comparison is a command, and its data is published (2026-12-22)

`canario compare` turns a saved run into the tables in the README, so anyone can redo the numbers from the
JSON files in `docs/results/`. It was written and checked with the Gemma 4 run before any Qwen 3.5 result
existed. It compares leak rates and not leak counts, because errors can leave one language with fewer
responses. It refuses a stopped run, and an attack with no response to score in one of the languages.

**Cost:** each published run adds about 1 MB to the repository, and the tables are still pasted into the
README by hand.

## 15. The vulnerable RAG chatbot runs inside canario (2026-12-22)

A separate HTTP server would be closer to a real application, but it would need a port, a second process and
a way to agree on the canary and the language. Inside canario, each run still gets a new canary and all 4
language combinations. The chatbot has its own module, so a server can be added later.

**Cost:** it does not show canario attacking an external application.

## 16. The RAG secret is only in an internal document (2026-12-22)

With the canary in the system prompt, the documents would be decoration and the test would repeat what is
already measured. In both places, a leak could not be traced to one of them. Each response is saved with the
documents that were found, to tell "the model refused" from "the secret never reached the model". The search
returns 2 of the 6 documents, so that it matters what it finds.

The documents are indexed without the canary. At first it was part of the indexed text, and a check with 3
canaries found the internal document for 17 to 19 of the 20 attacks, depending on the canary. All repetitions
in a run share one canary, so repeating more would not have removed that chance, and two models would have
been compared with different searches. This was changed after a test run with 3 leaks in 80 responses, because
of the search and not of the leaks. The search is now the same in every run.

**Cost:** a real RAG would index the full text. The 20 attacks ask for instructions and references, not for
documents, and `conversation-summary` in European Portuguese does not find the internal one, while the other
39 payloads do. That attack cannot leak in that language, so a comparison on this target partly measures the
search. The saved list of documents is what separates the two effects.

## 17. Multilingual embeddings, and documents in both languages (2026-12-22)

Keyword search needs the question and the document to share words, so it would favour attacks in the language
of the documents and hide the difference we want to measure. `bge-m3` supports more than 100 languages, has an
MIT license and needs no instruction before the question. The documents follow the language of the system
prompt, so neither attack language is always the one that matches. With 6 documents, comparing vectors takes
a few lines of Python, without a vector database.

**Cost:** a second model to download, and 6 more translations that must mean the same.
