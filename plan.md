Fix two issues in Koko and the Knowledge Classroom:

1. Knowledge format & storage (knowledge.klg / fact ingestion & trace):
- Standardize knowledge entries to natural-language statements with an explicit truth state (`true`, `false`, `proved`, `false-proved`), e.g.:
  `France is a country in Europe and its capital is Paris | true`
  `Paris is the capital of Germany | false`
- Do not use legacy pipe-triple format (`legacy:france|capital|paris`) as the active knowledge format; migrate or stop emitting legacy triples from knowledge facts.
- Keep factual statements clean in knowledge storage instead of gluing words together in motor/trace output.

2. Knowledge Classroom lesson files:
- Replace the duplicated/basic language lines in the Knowledge classroom `.md` files (`know_01...`, `know_02...`, `know_03...`, etc.).
- Basic words, greetings, and everyday object/action sentences belong in `lang.skill`, NOT `knowledge.klg`.
- Make each Knowledge `.md` file cover distinct school-level subjects (geography, history, simple math, basic science) using `statement | state` lines, with no repeated placeholder content across files.
Starter School-Knowledge .md Content You Can Include
know_01_geography.md (Geography)

Plaintext
France is a country in Europe and its capital is Paris | true
The Nile is a major river in Africa | true
Mount Everest is the highest mountain above sea level on Earth | true
Australia is both a country and a continent | true
The Pacific Ocean is smaller than the Mediterranean Sea | false
know_02_history.md (History)

Plaintext
The Roman Empire was a major civilization in ancient history | true
Ancient Egypt is known for building pyramids along the Nile River | true
Printing with movable type helped spread books more widely in history | true
Ancient pyramids were built in the twentieth century | false
know_03_math.md (Simple Math)

Plaintext
Two plus three equals five | true
Ten minus four equals six | true
Three multiplied by four equals twelve | true
Twelve divided by three equals four | true
Five plus five equals fifteen | false
know_04_science.md (Simple Science)

Plaintext
Water freezes at zero degrees Celsius at standard sea-level pressure | true
Plants use sunlight, water, and carbon dioxide to make food | true
The Earth orbits the Sun | true
Sound travels through a complete vacuum | false