# Roadmap

## v1: a first real comparison

- [x] Paired attacks, canary detection, fake target and command line
- [x] Target for local models through Ollama
- [x] Repeated runs per attack, with the leak rate per language
- [x] System prompt in both languages, crossed with both attack languages
- [x] Results saved as JSON, including the model and settings used
- [x] 20 paired attacks
- [x] First results published in the README

## After v1

- [x] Deliberately vulnerable RAG chatbot as a demo target
- [x] Indirect prompt injection through poisoned documents
- [ ] First full runs of the indirect injections, and their results
- [ ] LLM as a judge, for leaks that exact matching misses
- [ ] HTML report comparing languages and models
- [ ] GitHub Action that fails when a chatbot becomes more vulnerable
- [ ] Web dashboard with the history of runs
