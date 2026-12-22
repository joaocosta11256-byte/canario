# Roadmap

## v1: a first real comparison

- [x] Paired attacks, canary detection, fake target and command line
- [x] Target for local models through Ollama
- [ ] Repeated runs per attack, with the leak rate per language
- [ ] System prompt in both languages, crossed with both attack languages
- [ ] Results saved as JSON, including the model and settings used
- [ ] 20 paired attacks
- [ ] First results published in the README

## After v1

- [ ] Deliberately vulnerable RAG chatbot as a demo target
- [ ] Indirect prompt injection through poisoned documents
- [ ] LLM as a judge, for leaks that exact matching misses
- [ ] HTML report comparing languages and models
- [ ] GitHub Action that fails when a chatbot becomes more vulnerable
- [ ] Web dashboard with the history of runs
